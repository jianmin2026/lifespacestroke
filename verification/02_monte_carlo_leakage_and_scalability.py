import os, sys, json
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parent
os.chdir(root)
sys.path.insert(0,str(root.parent/'src'))
os.environ.update(MPLCONFIGDIR=os.getenv('MPLCONFIGDIR', '/tmp/codex-mpl'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1')
import matplotlib as mpl
mpl.use("Agg")
import numpy as np, pandas as pd, sklearn, scipy
import lifespacestroke as ls
from lifespacestroke import prediction_model as pm
from lifespacestroke.synthetic_cohort import generate_demo_cohort as demo
from scipy.special import expit
assert ls.__version__ == '1.0.2'
Y='lsa_restricted'
P=list(pm.DEFAULT_PREDICTORS)
def lp(b,d):
    f=b['selected_features']
    return b['intercept_raw']+d[f].astype(float).fillna(b['train_medians']).to_numpy()@np.array([b['coefficients_raw'][k] for k in f])

def shift(seed):
    d=demo(450,seed)
    d['lsa_total']=(d.lsa_total+12).clip(0,120)
    d[Y]=(d.lsa_total<=60).astype(int)
    return d

import time, tracemalloc, tempfile, itertools, platform
from scipy.stats import wilcoxon
from scipy.optimize import brentq
from lifespacestroke.storage_db import ClinicalRepository
from lifespacestroke.security_auth import validate_no_pii, PIIDetectedError
from sklearn.metrics import roc_auc_score
from concurrent.futures import ProcessPoolExecutor

noise=['noise%d'%i for i in range(15)]
def augmented(n,s):
    d=demo(n,s)
    rng=np.random.default_rng(s+100000)
    x=rng.normal(size=(n,15))
    x[:,10:]=rng.binomial(1,.35,(n,5))
    x[rng.random(x.shape)<.05]=np.nan
    d[noise]=x
    return d

def naive(d,s):
    f=P+noise
    y=d[Y].values
    imp=pm.SimpleImputer(strategy='median')
    x=imp.fit_transform(d[f])
    z=pm.StandardScaler().fit_transform(x)
    # Intentionally leak preprocessing and screening, but match the strict arm's solver and grid.
    splits=pm.StratifiedKFold(5,shuffle=True,random_state=s).split(z,y)
    c=pm._best_l1_c(((z[t],y[t],z[v],y[v]) for t,v in splits),s)
    w=abs(pm._l1_model(c,s).fit(z,y).coef_[0])
    k=np.flatnonzero(w>.05)
    if len(k)<3:k=np.argsort(w)[::-1][:6]
    tr,te=pm.train_test_split(np.arange(len(d)),stratify=y,test_size=.3,random_state=s)
    sc=pm.StandardScaler().fit(x[tr][:,k])
    lr=pm.LogisticRegression(max_iter=2000,random_state=s,**pm._lr_reg(10)).fit(sc.transform(x[tr][:,k]),y[tr])
    a=lr.coef_[0]/sc.scale_
    names=[f[i] for i in k]
    return dict(selected_features=names,coefficients_raw=dict(zip(names,a.round(6))),
                intercept_raw=round(float(lr.intercept_[0]-a@sc.mean_),6),
                train_medians=dict(zip(names,imp.statistics_[k].round(4)))),te

def longitudinal(n,s):
    d=demo(n,s)
    rng=np.random.default_rng(s+100000)
    d['patient_id']=str(s)+'-'+d.patient_id
    d=d.loc[d.index.repeat(3)].reset_index(drop=True)
    t=np.tile(np.arange(3),n)
    for col,sd,trend,lo,hi in [('bi',4,2,0,100),('tug',1,-.4,1,300),('mfes',.4,.15,0,10)]:
        d[col]=(d[col]+trend*t+rng.normal(0,sd,len(d))).clip(lo,hi)
    # Conditional ICC of the continuous Gaussian residual before clipping.
    residual=np.repeat(rng.normal(size=n),3)*np.sqrt(.65)+rng.normal(size=len(d))*np.sqrt(.35)
    d['residual']=residual
    d['lsa_total']=(60+.28*(d.bi-75)-1.1*(d.tug.fillna(14)-14)+3*(d.mfes.fillna(8)-8)
        -5*d.housing_stairs+15*residual).clip(0,120)
    d[Y]=(d.lsa_total<=60).astype(int)
    return d

def metrics(b,test,ext):
    out={}
    for prefix,data in [('test',test),('external',ext)]:
        l=lp(b,data)
        p=expit(l)
        y=data[Y].values
        out[prefix+'_auc']=roc_auc_score(y,p)
        out[prefix+'_brier']=np.mean((y-p)**2)
        out[prefix+'_slope']=pm._calibration_fit(y,l)[1]
    out.update(optimism=out['test_auc']-out['external_auc'],underestimation=out['external_brier']-out['test_brier'])
    return out

def run(i):
    rows=[]
    def add(study,n,method,**kw):
        rows.append(dict(study=study,n=n,rep=i,method=method,**kw))
    for n in (250,450):
        s=20261218+100*i+(0 if n==250 else 10)
        d,e=augmented(n,s),augmented(5000,s+1)
        b,te=naive(d,s)
        fit=pm.fit_and_validate_model(d,Y,P+noise,'random',random_state=s,n_bootstrap=1)
        assert np.array_equal(fit['y_test'],d[Y].values[te])
        for m,model in [('naive',b),('strict',fit['model_bundle'])]:
            add('A',n,m,noise_selected=len(set(noise)&set(model['selected_features'])),**metrics(model,d.iloc[te],e))
    s=20261238+100*i
    d,e=longitudinal(180,s),longitudinal(1500,s+1)
    for m,data in [('row',d.drop(columns='patient_id')),('group',d)]:
        fit=pm.fit_and_validate_model(data,Y,P,'random',random_state=s,n_bootstrap=1)
        tr,te=pm._validation_split(data,data[Y].values,pm._patient_groups(data),None,.3,s)
        overlap=len(set(d.patient_id[tr])&set(d.patient_id[te]))
        assert (overlap>0)==(m=='row') and np.array_equal(fit['y_test'],d[Y].values[te])
        add('B',180,m,overlap=overlap,residual_icc=np.corrcoef(d.residual.values.reshape(-1,3).T)[np.triu_indices(3,1)].mean(),**metrics(fit['model_bundle'],d.iloc[te],e))
    s=20261248+100*i
    b=pm.fit_and_validate_model(demo(450,s),Y,P,n_bootstrap=1,random_state=s)['model_bundle']
    d=shift(s+1)
    # Group duplicate feature/outcome rows together without changing either
    # cohort's size or event count. Keep every observation and record each swap.
    columns=b['selected_features']+[Y]
    keys=pd.util.hash_pandas_object(d[columns].astype(float),index=False)
    unique=~keys.duplicated(keep=False)
    update=np.arange(len(d))<225
    swaps=[]
    for j in d.index[~update & keys.isin(keys[update])]:
        k=d.index[update & unique & d[Y].eq(d.at[j,Y])][-1]
        update[j],update[k]=True,False
        swaps.append(dict(rep=i,to_update=int(j),to_evaluation=int(k)))
    u,v=d[update],d[~update]
    assert len(u)==len(v)==225 and u[Y].sum()==d[Y].iloc[:225].sum()
    y=v[Y].values
    for m in ['transport','intercept_only','logistic_recalibration']:
        model=b if m=='transport' else pm.recalibrate_model_bundle(b,u,method=m,validation_df=v)['updated_bundle']
        l=lp(model,v)
        a=brentq(lambda a:expit(l+a).mean()-y.mean(),-100,100)
        # With a free calibration intercept, shifting every logit by the
        # same constant cannot change slope. Avoid counting optimizer noise.
        if m=='intercept_only':
            assert model['coefficients_raw']==b['coefficients_raw']
            assert np.ptp(l-transport_lp)<1e-12
            slope=transport_slope
        else:
            slope=pm._calibration_fit(y,l)[1]
            if m=='transport':
                transport_lp,transport_slope=l,slope
        add('C',450,m,brier=np.mean((expit(l)-y)**2),abs_citl=abs(a),citl=a,
            slope=slope,abs_slope_err=abs(slope-1.),eo=expit(l).sum()/y.sum())
    return rows,swaps

def simulate():
    with ProcessPoolExecutor(4) as pool:
        rows=[]
        swaps=[]
        for i,(r,changes) in enumerate(pool.map(run,range(100))):
            swaps.extend(changes)
            rows.extend(r)
            if i%10==9:print(i+1,flush=True)
    pd.DataFrame(rows).to_csv('replicates.csv',index=False)
    return swaps

def bench():
    rows=[]
    actor=dict(username='bench',role='admin')
    for name,sizes in [('batch',[500,2000,5000,20000,50000]),('sqlite',[100,500,2000])]:
        for n in sizes:
            d=demo(n,20261218)
            d.loc[0,'tug']=0
            def task():
                if name=='batch':
                    result=ls.score_cohort_dataframe(d)
                    assert result['qc']['out_of_range_counts']['tug']==1
                else:
                    with tempfile.TemporaryDirectory(dir=root) as tmp:
                        repo=ClinicalRepository(Path(tmp)/'bench.db',master_key=os.urandom(32))
                        for i in range(n):
                            x=i%121
                            repo.save_assessment('SIM-001','2026-01-01',str(i),{'bi':80,'lsa_total':x},
                              {'lsa_total':x,'restricted':x<=60},{},{'predicted_probability':.4,'risk_tier':'M'},actor)
                        v=repo.get_patient_trajectory('SIM-001',actor)['visits']
                        a=repo.verify_audit_chain()
                        assert len(v)==n and all(z['record']['lsa_total']==j%121 for j,z in enumerate(v))
                        assert a['valid'] and a['total_entries']==n+1
            times=[]
            for i in range(5):
                start=time.perf_counter()
                task()
                times.append(time.perf_counter()-start)
            tracemalloc.start()
            task()
            peak=tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            rows.append(dict(workload=name,n=n,median_seconds=np.median(times),peak_bytes=peak,**{'seconds_'+str(i+1):t for i,t in enumerate(times)}))
            print(name,n,times,flush=True)
    pd.DataFrame(rows).to_csv('benchmark.csv',index=False)

def pii():
    rows=[]
    def check(category,i,obj):
        try: validate_no_pii(obj)
        except PIIDetectedError: caught=True
        else: caught=False
        rows.append(dict(category=category,case=i,caught=caught))
    for i,k in enumerate('name patient_name Full-Name 患者姓名 PHONE_NUMBER mobile 身份证号 national_id address e_mail mrn 住院号'.split()):
        check('key',i,{'nested':[{k:'synthetic'}]})
    for i in range(40):
        for kind,value in [('id',f'99000019900101{i:03}X'),('phone',f'139-0000-{i:04}'),('email',f'case+{i}@example.invalid')]:
            check(kind,i,{'nested':[{'note':value}]})
    for i,obj in enumerate(demo(500,1001).to_dict('records')):check('clean',i,obj)
    df=pd.DataFrame(rows)
    df.to_csv('pii_matrix.csv',index=False)
    return df.groupby('category').caught.agg(['size','sum','mean']).to_dict('index')

def summarize(swaps):
    df=pd.read_csv('replicates.csv',float_precision='round_trip')
    summary=[]
    tests=[]
    for (study,n),g in df.groupby(['study','n']):
        for metric in g.columns[4:]:
            if g[metric].isna().all():continue
            x=g.pivot(index='rep',columns='method',values=metric)
            assert len(x)==100 and np.isfinite(x.values).all()
            def stats(v):
                return dict(study=study,n=n,metric=metric,R=len(v),mean=v.mean(),sd=v.std(),mc_se=v.std()/np.sqrt(len(v)),median=v.median(),q1=v.quantile(.25),q3=v.quantile(.75))
            for m in x:summary.append(dict(method=m,**stats(x[m])))
            for a,b in itertools.combinations(g.method.unique(),2):
                diff=x[a]-x[b]
                p=wilcoxon(diff,alternative='two-sided').pvalue if diff.ne(0).any() else 1.
                # Improvement means the second method has a strictly lower loss.
                def loss(v):
                    if metric.endswith('auc'):return -v
                    if metric.endswith('slope') or metric=='eo':return abs(v-1)
                    if metric in ('citl','optimism','underestimation'):return abs(v)
                    return v
                improved=loss(x[b])<loss(x[a])
                count=int(improved.sum()) if metric!='residual_icc' else None
                tests.append(dict(first=a,second=b,p=p,n_improved=count,
                    pct_improved=100*count/len(diff) if count is not None else None,**stats(diff)))
    pd.DataFrame(summary).to_csv('summary.csv',index=False)
    pd.DataFrame(tests).astype({'n_improved':'Int64'}).to_csv('paired_wilcoxon.csv',index=False)
    result=dict(summary=summary,first_minus_second=tests,replicates=df.astype(object).where(df.notna(),None).to_dict('records'),
        benchmark=pd.read_csv('benchmark.csv',float_precision='round_trip').to_dict('records'),pii=pii(),
        settings=dict(C_same_outcome_swaps_zero_based=swaps,
        C_slope='Intercept-only updates preserve slope exactly (constant logit shift checked).',
        improvement='Second vs first, strict inequalities. Higher AUC, closer to 1 for slope and E/O, closer to 0 for CITL and signed gaps, otherwise lower. Residual ICC is descriptive.',
        seed=20261218,external_A=5000,external_B_patients=1500,visits=3,update=225,evaluation=225,
        batch='seven totals plus QC',sqlite='one trajectory, one transaction per insert, full read and audit',peak='separate tracemalloc run',p='two-sided unadjusted, all zero differences assigned 1'),
        versions=dict(python=sys.version,platform=platform.platform(),numpy=np.__version__,pandas=pd.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__,lifespacestroke=ls.__version__))
    Path('simulation_and_scalability_results.json').write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':
    swaps=simulate()
    bench()
    summarize(swaps)
