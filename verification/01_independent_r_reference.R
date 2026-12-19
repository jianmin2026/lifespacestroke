options(digits=17)
d=read.csv("raw240.csv")
cols=function(p,n) as.matrix(d[paste0(p,seq_len(n))])
L=function(s) as.matrix(d[paste0("ls",1:5,"_",s)])
r=L("reached")
f=L("freq")
h=L("ind")
bad=apply((r!=0 & r!=1) | (r==1 & (f<1 | f>4 | (h!=1 & h!=1.5 & h!=2))),1,any)
mask=function(x) ifelse(bad,NA,x)
idx=function(v) mask(apply(v,1,function(z) max(c(0,which(z)))))
a=mask(drop((r*f*h)%*%(1:5)))
qc=function(x,l,u) ifelse(x>=l & x<=u,x,NA)
b=qc(d$bi,0,100)
t=ifelse(d$tug>0 & d$tug<=300,d$tug,NA)
m=qc(d$mmse,0,30)
g=qc(d$gds15,0,15)
mf=qc(d$mfes,0,10)
s=qc(d$ssrs,12,66)
cut=c(illiterate=17,primary=20,secondary_plus=24)[d$education]
G=cols("g",15)
revitems=c(1,5,7,11,13)
G[,revitems]=1-G[,revitems]
M=cols("m",14)
indoor=rowMeans(M[,1:10])
outdoor=rowMeans(M[,11:14])
S=cols("item",10)
delta=d$follow-60
out=data.frame(lsa_total=a,lsa_m=idx(r==1),lsa_e=idx(r==1 & h>=1.5),lsa_i=idx(r==1 & h==2),
 lsa_restricted=a<=60,lsa_boundary_60=a==60,lt60=a<60,qc_total=qc(d$lsa_total,0,120),
 bi=b,tug=t,mmse=m,gds15=g,mfes=mf,ssrs=s,cognitive_impairment=m<=cut,tug_impaired=t>=15,
 gds15_positive=g>=5,fear_of_falling=mf<8,ssrs_low=s<=22,bi_dependent=b<100,
 item_gds15_total=rowSums(G),item_gds15_positive=rowSums(G)>=5,item_mfes_mean=round(rowMeans(M),2),
 item_mfes_indoor_mean=indoor,item_mfes_outdoor_mean=outdoor,item_mfes_indoor_outdoor_gap=round(indoor-outdoor,2),
 item_fear_of_falling=rowMeans(M)<8,item_ssrs_total=rowSums(S),item_ssrs_objective=rowSums(S[,c(2,6,7)]),
 item_ssrs_subjective=rowSums(S[,c(1,3,4,5)]),item_ssrs_utilization=rowSums(S[,8:10]),item_ssrs_low=rowSums(S)<=22,
 item_delta_lsa=delta,item_mcid_decline=delta<= -5,item_high_risk_decline=delta<= -10)
write.csv(data.frame(lapply(out,as.numeric)),"r_scores.csv",row.names=FALSE)
e=read.csv("shifted.csv")
b=read.csv("bundle.csv")
X=as.matrix(e[b$feature])
for(j in seq_len(ncol(X))) X[is.na(X[,j]),j]=b$median[j]
lp=drop(X%*%b$weight)+b$intercept[1]
y=e$lsa_restricted
u=data.frame(lp,y)[1:225,]
v=226:450
offsetfit=glm(y~1+offset(lp),data=u,family=binomial())
joint=glm(y~lp,data=u,family=binomial())
stopifnot(offsetfit$converged,joint$converged)
rows=list()
for(method in c("transport","intercept_only","logistic_recalibration")){
  par=switch(method,transport=c(0,1),intercept_only=c(coef(offsetfit),1),logistic_recalibration=coef(joint))
  a=par[1]
  t=par[2]
  add=function(k,x) data.frame(metric=paste(method,k,sep="_"),value=sprintf("%.17g",x))
  l=drop(X[v,,drop=FALSE]%*%round(b$weight*t,6))+round(b$intercept[1]*t+a,6)
  p=plogis(l)
  obs=y[v]
  fit=glm(obs~l,family=binomial())
  stopifnot(fit$converged)
  pos=sum(obs)
  auc=(sum(rank(p)[obs==1])-pos*(pos+1)/2)/(pos*(225-pos))
  rows[[method]]=rbind(if(method!="transport") rbind(add("alpha",a),add("beta",t)),
      add("prob",p),add("equation",plogis(a+t*lp[v])),add("brier",mean((p-obs)^2)),
      add("calibration_intercept",coef(fit)[1]),add("calibration_slope",coef(fit)[2]),add("auc",auc))
}
write.csv(do.call(rbind,rows),"r_metrics.csv",row.names=FALSE)
cat(R.version.string)
