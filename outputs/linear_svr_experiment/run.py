"""Read-only reuse of boosted-tree examples; all writes stay in this directory."""
import os
from pathlib import Path
P=Path(__file__).resolve().parent
os.environ['MPLCONFIGDIR']=str(P/'.mplcache')
import json,hashlib,warnings,joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler,OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.svm import LinearSVR
from sklearn.exceptions import ConvergenceWarning
S=P.parent/'event_forecasting';R=S/'results'
O=P/'results';O.mkdir(exist_ok=True)
CFG={'seed':42,'C':[0.01,0.1,1.0],'epsilon':[0.0,0.5,2.0],
 'max_iter':20000,'tol':0.0001,'training_cap':250000,'validation_cap':100000,
 'selection':'validation MAE','units':'mph assumption inherited; not independently confirmed',
 'timezone':'America/New_York assumption inherited','scope':'same full held-out observations as boosted trees',
 'sampling':'Reuse existing tree sample and add one training row for every uncovered primary event.'}
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def main():
    files=['examples.parquet','predictions.parquet','event_group_splits.csv','preprocessing.pkl','mapped_events.parquet','model_training_rows.csv','model_validation_rows.csv']
    before={f:digest(R/f) for f in files}
    (P/'config.json').write_text(json.dumps(CFG,indent=2))
    d=pd.read_parquet(R/'examples.parquet')
    assert not d.duplicated(['road','issue','horizon']).any()
    assert not d.groupby(['road','time']).split.nunique().gt(1).any()
    assert not d[d.eid!='none'].groupby('eid').split.nunique().gt(1).any()
    assert ((d.time-d.issue).dt.total_seconds()/60==d.horizon).all()
    groups=pd.read_csv(R/'event_group_splits.csv',parse_dates=['lo','hi'])
    for r in groups[groups.split!='purged'].itertuples():
        c1=pd.Timestamp('2026-05-01',tz='UTC');c2=pd.Timestamp('2026-07-01',tz='UTC');gap=pd.Timedelta(hours=30)
        assert (r.hi+gap<c1 if r.split=='train' else r.lo-gap>=c1 and r.hi+gap<c2 if r.split=='validation' else r.lo-gap>=c2)
    t=pd.read_parquet(R/'traffic_bins.parquet')
    # Verify saved issue/past values against completed traffic bins, not future bins.
    probe=d.sample(10000,random_state=42)
    for col,lag in [('recent',0),('past30',30)]:
        z=probe[['road','issue',col]].copy();z['time']=z.issue-pd.Timedelta(minutes=lag)
        z=z.merge(t,on=['road','time'],how='left')
        assert np.allclose(z[col],z.speed,equal_nan=True)
    history=t[t.time<pd.Timestamp('2026-05-01',tz='UTC')-pd.Timedelta(hours=30)].copy()
    q=history.time.dt.tz_convert('America/New_York');history['dow']=q.dt.day_of_week;history['slot']=q.dt.hour*4+q.dt.minute//15
    med=history.groupby(['road','dow','slot']).speed.median();fallback=history.groupby('road').speed.median()
    q=probe.time.dt.tz_convert('America/New_York')
    expected=[med.get((r,w,s),fallback.get(r,np.nan)) for r,w,s in zip(probe.road,q.dt.day_of_week,q.dt.hour*4+q.dt.minute//15)]
    assert np.allclose(expected,probe.normal,equal_nan=True)
    del t,history
    tr=pd.read_csv(R/'model_training_rows.csv').row.to_numpy()
    va=pd.read_csv(R/'model_validation_rows.csv').row.to_numpy()
    candidates=d[(d.split=='train')&(d.eid!='none')]
    covered=set(d.loc[tr,'eid']);extra=candidates[~candidates.eid.isin(covered)].groupby('eid').head(1).index
    tr=np.unique(np.r_[tr,extra]);pd.DataFrame({'row':tr}).to_csv(O/'training_rows.csv',index=False)
    pd.DataFrame({'row':va}).to_csv(O/'validation_rows.csv',index=False)
    assert d.loc[tr,'split'].eq('train').all() and d.loc[va,'split'].eq('validation').all()
    test=d[d.split=='test'].copy();old=pd.read_parquet(R/'predictions.parquet')
    keys=['road','issue','horizon']
    assert test[keys].reset_index(drop=True).equals(old[keys].reset_index(drop=True))
    assert np.allclose(test.y,old.y)
    for c in old.filter(regex='^pred_'):test[c]=old[c].to_numpy()
    del old
    trials=[]
    common=['normal','dow','slot','horizon','recent','past30','trend'];ev=['distance','relative','duration','event_count']
    for name,num,cat in [('svr_no_event',common,['road']),('svr_event',common+ev,['road','category','venue'])]:
        features=num+cat
        prep=ColumnTransformer([('num',Pipeline([('impute',SimpleImputer(strategy='median',add_indicator=True)),('scale',StandardScaler())]),num),('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),('encode',OneHotEncoder(handle_unknown='ignore',sparse_output=True))]),cat)],sparse_threshold=1.0)
        x=prep.fit_transform(d.loc[tr,features]);v=prep.transform(d.loc[va,features]);best=None;score=np.inf
        for C in CFG['C']:
            for eps in CFG['epsilon']:
                model=LinearSVR(C=C,epsilon=eps,loss='squared_epsilon_insensitive',dual=False,max_iter=CFG['max_iter'],tol=CFG['tol'],random_state=42)
                with warnings.catch_warnings(record=True) as ws:
                    warnings.simplefilter('always');model.fit(x,d.loc[tr,'y'])
                pred=model.predict(v);mae=float(np.abs(pred-d.loc[va,'y']).mean())
                converged=not any(issubclass(w.category,ConvergenceWarning) for w in ws)
                trials.append(dict(model=name,C=C,epsilon=eps,validation_mae=mae,validation_rmse=float(np.sqrt(np.mean((pred-d.loc[va,'y'])**2))),converged=converged,n_iter=int(model.n_iter_)))
                if converged and mae<score:score=mae;best=model
        if best is None:raise RuntimeError('No converged candidate: '+name)
        pipe=Pipeline([('preprocess',prep),('model',best)]);joblib.dump(pipe,O/(name+'.joblib'))
        test['pred_'+name]=pipe.predict(test[features])
        pd.DataFrame({'feature':prep.get_feature_names_out(),'coefficient':best.coef_}).to_csv(O/(name+'_coefficients.csv'),index=False)
        print(name,'validation MAE',score,flush=True)
    pd.DataFrame(trials).to_csv(O/'tuning.csv',index=False)
    test.to_parquet(O/'predictions.parquet',index=False)
    noimpact=set(test[test.eid!='none'].groupby('eid').y.mean().loc[lambda x:x>=-5].index)
    rows=[]
    for h,g in test.groupby('horizon'):
        for label,z in [('all',g),('event',g[g.event_count>0]),('ordinary',g[g.event_count==0]),('no_impact',g[g.eid.isin(noimpact)]),('pre_slowdown',g[(g.event_count>0)&g.pre_slowdown])]:
            if z.empty:continue
            for col in test.filter(regex='^pred_'):
                err=z[col]-z.y;raw=z.normal+z[col]
                macro=z.assign(err=np.abs(err)).query('eid != "none"').groupby('eid').err.mean()
                rows.append(dict(horizon=h,stratum=label,model=col,n=len(z),events=z.loc[z.eid!='none','eid'].nunique(),mae=np.abs(err).mean(),rmse=np.sqrt((err**2).mean()),event_macro_mae=macro.mean(),improvement_normal_pct=100*(1-np.abs(err).mean()/np.abs(z.y).mean()),improvement_cbma_pct=100*(1-np.abs(err).mean()/np.abs(z.pred_cbma-z.y).mean()),negative_speed_predictions=int((raw<0).sum()),above_100_predictions=int((raw>100).sum()),bounded_mae=np.abs(raw.clip(lower=0)-z.speed).mean()))
    m=pd.DataFrame(rows);m.to_csv(O/'metrics.csv',index=False)
    fig,ax=plt.subplots(figsize=(10,5));m[m.stratum=='all'].pivot(index='horizon',columns='model',values='mae').plot.bar(ax=ax);ax.set_ylabel('MAE (assumed mph)');ax.legend(bbox_to_anchor=(1.02,1));fig.tight_layout();fig.savefig(O/'comparison.png');plt.close(fig)
    audit={'source_hashes':before,'sources_unchanged':all(digest(R/f)==v for f,v in before.items()),'test_n':len(test),'training_n':len(tr),'added_training_rows_for_event_coverage':len(extra),'training_events_covered':int(d.loc[tr].query('eid != "none"').eid.nunique()),'total_training_primary_events':candidates.eid.nunique(),'sampled_history_normal_verified':True,'sampled_issue_time_features_verified':True,'splits_verified':True}
    (O/'audit.json').write_text(json.dumps(audit,indent=2));assert audit['sources_unchanged']
    print(m[m.stratum=='all'].to_string(index=False),flush=True)
if __name__=='__main__':main()
