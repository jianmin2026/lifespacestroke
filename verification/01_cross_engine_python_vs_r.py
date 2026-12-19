import os, sys, json
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parent
os.chdir(root)
sys.path.insert(0,str(root.parent/'src'))
os.environ.update(TMPDIR=str(root),MPLCONFIGDIR=str(root/'.mpl'),XDG_CACHE_HOME=str(root/'.cache'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1')
import matplotlib as mpl
mpl.use("Agg")
import numpy as np, pandas as pd, sklearn, scipy
import lifespacestroke as ls
from lifespacestroke import prediction_model as pm
from lifespacestroke.synthetic_cohort import generate_demo_cohort as demo
from scipy.special import expit
assert ls.__version__ in ('1.0.0', '1.0.1')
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

import subprocess
rng=np.random.default_rng(20261218)
rows=[]
for i in range(240):
    j=i%3
    r=dict(id=i,education=['illiterate','primary','secondary_plus'][j],
        mmse=[17,20,24][j]+[-1,0,1][i//3%3],bi=[0,40,41,60,61,99,100][i%7],
        tug=[.1,14.99,15,15.01,300][i%5],lsa_total=[0,59,60,61,120][i%5],
        gds15=i%16,mfes=[0,7.99,8,10][i%4],ssrs=[12,22,23,44,45,66][i%6],
        follow=60+[-11,-10,-9,-5,-4,0,5][i%7])
    for k in range(1,6):
        r[f'ls{k}_reached']=int(i%10<3 or rng.random()<.85)
        r[f'ls{k}_freq']=[2,4,1][i%10] if i%10<3 else rng.integers(1,5)
        r[f'ls{k}_ind']=2 if i%10<3 else rng.choice([1,1.5,2])
    for prefix,n,high in [('g',15,2),('m',14,11),('item',10,5)]:
        for k in range(1,n+1):r[prefix+str(k)]=rng.integers(int(prefix=='item'),high)
    r.update(item5=rng.integers(5,21),item6=rng.integers(10),item7=rng.integers(10))
    rows.append(r)
d=pd.DataFrame(rows)
for j,(key,val) in enumerate(dict(lsa_total=121,bi=-1,tug=0,mmse=31,gds15=16,mfes=11,ssrs=67,ls1_freq=5,ls2_ind=3,ls3_reached=2).items()):
    d.loc[j::40,key]=val
    if key.startswith('ls1') or key.startswith('ls2'):d.loc[j::40,key[:4]+'reached']=1
d.loc[12::40,'tug']=-1
d.loc[13::40,'mmse']=999
d.to_csv('raw240.csv',index=False)
d=pd.read_csv('raw240.csv')
batch=ls.score_cohort_dataframe(d)
z=batch['data']
out=z['lsa_total lsa_m lsa_e lsa_i lsa_restricted lsa_boundary_60 bi tug mmse gds15 mfes ssrs cognitive_impairment tug_impaired gds15_positive fear_of_falling ssrs_low'.split()].copy()
out['lt60']=ls.score_cohort_dataframe(d,inclusive_cutoff=False)['data'][Y]
out['qc_total']=ls.score_cohort_dataframe(d[['lsa_total']])['data'].lsa_total
def items(r):
    def seq(p,n):return [r[p+str(k)] for k in range(1,n+1)]
    a={**ls.score_gds15(seq('g',15)),**ls.score_mfes(seq('m',14)),
       **ls.score_ssrs({k:v for k,v in r.items() if k.startswith('item')}),**ls.evaluate_lsa_change(60,r['follow'])}
    return {k:float(a[k]) for k in 'gds15_total gds15_positive mfes_mean mfes_indoor_mean mfes_outdoor_mean mfes_indoor_outdoor_gap fear_of_falling ssrs_total ssrs_objective ssrs_subjective ssrs_utilization ssrs_low delta_lsa mcid_decline high_risk_decline'.split()}
out=out.join(pd.DataFrame(map(items,d.to_dict('records'))).add_prefix('item_'))
out['bi_dependent']=[float(ls.score_barthel(x)['bi_dependent']) if pd.notna(x) else np.nan for x in out.bi]
out.to_csv('python_scores.csv',index=False)
assert ((out.lsa_total==60)&(out.lt60==0)&(out[Y]==1)).any()
b=pm.fit_and_validate_model(demo(450,2026),Y,P,random_state=42,n_bootstrap=200)['model_bundle']
e=shift(2027)
e.to_csv('shifted.csv',index=False)
pd.DataFrame([dict(feature=k,weight=v,median=b['train_medians'][k],intercept=b['intercept_raw']) for k,v in b['coefficients_raw'].items()]).to_csv('bundle.csv',index=False)
stats={}
for m in ['transport','intercept_only','logistic_recalibration']:
    if m!='transport':
        res=pm.recalibrate_model_bundle(b,e[:225],method=m,validation_df=e[225:])
        a,t=res['recalibration_params']['alpha_intercept'],res['recalibration_params']['beta_slope']
        model=res['updated_bundle']
        metrics=res['heldout_after_metrics']
        stats[m+'_alpha']=[a]
        stats[m+'_beta']=[t]
    else:
        model=b
        a,t=0,1
        metrics=pm._recalibration_metrics(e[Y].values[225:],lp(b,e)[225:])
    stats[m+'_prob']=expit(lp(model,e)[225:])
    stats[m+'_equation']=expit(a+t*lp(b,e)[225:])
    for k in ['brier','calibration_intercept','calibration_slope','auc']:stats[m+'_'+k]=[metrics[k]]
version=subprocess.check_output(['Rscript','--vanilla','01_independent_r_reference.R'],text=True).strip()
ref=pd.read_csv('r_scores.csv')
results=[]
def compare(k,x,y,tol,n):
    x,y=np.asarray(x,float),np.asarray(y,float)
    assert x.shape==y.shape and np.array_equal(np.isnan(x),np.isnan(y)),k
    diff=abs(x-y)
    results.append(dict(metric=k,N=n,comparisons=len(x),masked=int(np.isnan(x).sum()),exact_pct=100*float(np.mean((x==y)|np.isnan(x))),
        max_abs_diff=float(np.nanmax(diff)),tolerance=tol,passed=bool(np.nanmax(diff)<tol),
        python=float(x[0]) if len(x)==1 else None,R=float(y[0]) if len(y)==1 else None))
assert set(out)==set(ref)
for k in out:compare(k,out[k],ref[k],1e-12,240)
rs=pd.read_csv('r_metrics.csv')
assert set(stats)==set(rs.metric)
pairs=[]
for k,x in stats.items():
    y=rs.loc[rs.metric==k,'value'].values
    compare(k,x,y,1e-4,225)
    if len(x)>1:
        pairs.extend(dict(metric=k,row=i,python=p,R=q) for i,(p,q) in enumerate(zip(x,y),226))
pd.DataFrame(pairs).to_csv('probability_pairs.csv',index=False)
pd.DataFrame(results).to_csv('cross_engine_table.csv',index=False)
Path('cross_engine_verification.json').write_text(json.dumps(dict(seed=20261218,R=version,sklearn=sklearn.__version__,package=ls.__version__,qc=batch['qc'],results=results,
    exact='numeric equality including matched missing masks',prob='six-decimal exported coefficients',equation='unrounded alpha + beta * lp',slope_penalty_C=1e6),indent=2,allow_nan=False))
assert all(v['passed'] for v in results),[v for v in results if not v['passed']]
