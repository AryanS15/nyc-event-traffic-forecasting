"""Conditional pilot: run with the adjacent .venv/bin/python. See config.json."""
import json, pickle, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from shapely.geometry import shape, LineString
from shapely.ops import transform
from catboost import CatBoostRegressor, Pool
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parent
O=P/'results'; O.mkdir(exist_ok=True)
CFG={'seed':42,'radius_m':1500,'event_padding_hours':2,'max_event_hours':12,
 'train_end':'2026-05-01','validation_end':'2026-07-01','purge_hours':30,
 'horizons':[30,60,120],'timezone_assumption':'America/New_York',
 'speed_unit_assumption':'mph; not explicitly confirmed by downloaded dictionary',
 'schedule_assumption':'Retrospective scheduled fields treated as known in advance',
 'geometry_assumption':'Current official permit areas and DOT polylines treated as historically stable',
 'traffic_rule':'positive speed <=100 and positive travel_time; zero/zero excluded; no imputation of target',
 'scope':'Single unambiguously matched permit area; valid intervals <=12 hours; no inferred road connectivity',
 'tuning_depths':[4,6],'iterations':350,'model_training_sample':250000,'model_validation_sample':100000}
(P/'config.json').write_text(json.dumps(CFG,indent=2))
def project(g): return transform(lambda x,y,z=None:(np.asarray(x)*84400,np.asarray(y)*111100),g)
def decode(s):
    out=[]; pos=lat=lon=0
    while pos<len(s):
        vals=[]
        for _ in range(2):
            v=shift=0
            while True:
                b=ord(s[pos])-63; pos+=1; v|=(b&31)<<shift; shift+=5
                if b<32: break
            vals.append(~(v>>1) if v&1 else v>>1)
        lat+=vals[0];lon+=vals[1];out.append((lon/1e5,lat/1e5))
    return out
def local(s):
    return pd.to_datetime(s,errors='coerce').dt.tz_localize('America/New_York',ambiguous='NaT',nonexistent='NaT').dt.tz_convert('UTC')
def prepare():
    a=pd.read_csv(next(P.parent.glob('nyc_permitted_events*.csv')),dtype={'cemsid':str})
    areas={}
    for r in json.loads((P/'permit_areas.json').read_text()): areas.setdefault(r.get('cemsid'),[]).append(r)
    a['area']=a.cemsid.fillna('').str.strip(' ,')
    a=a[a.area.map(lambda x:x in areas and len(areas[x])==1)].copy()
    a['start']=local(a.start_date_time);a['end']=local(a.end_date_time)
    a=a[(a.end>=a.start)&((a.end-a.start)<=pd.Timedelta(hours=12))].copy()
    a=a.drop_duplicates(['event_id','start','end','area'])
    a['eid']=a.event_id.astype(str)+'_'+a.start.astype(str)
    roads={}
    for r in json.loads((P/'road_geometry.json').read_text()):
        if r.get('encoded_poly_line'):
            try: roads[str(r['link_id'])]=project(LineString(decode(r['encoded_poly_line'])))
            except (ValueError,IndexError): pass
    mapping=[]
    for k in a.area.unique():
        g=project(shape(areas[k][0]['multipolygon']))
        center=g.representative_point()
        for road,line in roads.items():
            dist=center.distance(line)
            if dist<=CFG['radius_m']: mapping.append((k,road,dist))
    m=pd.DataFrame(mapping,columns=['area','road','distance'])
    a=a.merge(m,on='area');a.to_parquet(O/'mapped_events.parquet',index=False)
    print('mapped event-road rows',len(a),flush=True)
    # Global temporal overlap components prevent any retained event crossing splits.
    intervals=a[['eid','start','end']].drop_duplicates().sort_values('start')
    groups={};end=None;group=-1
    for r in intervals.itertuples():
        left=r.start-pd.Timedelta(hours=2);right=r.end+pd.Timedelta(hours=2)
        if end is None or left>end: group+=1
        end=max(end,right) if end is not None else right
        groups[r.eid]=group
    a['group']=a.eid.map(groups)
    bounds=a.groupby('group').agg(lo=('start','min'),hi=('end','max'))
    cuts=[pd.Timestamp(CFG[x],tz='UTC') for x in ['train_end','validation_end']]
    embargo=pd.Timedelta(hours=CFG['purge_hours'])
    bounds['split']=[('train' if hi+embargo<cuts[0] else 'validation' if lo-embargo>=cuts[0] and hi+embargo<cuts[1] else 'test' if lo-embargo>=cuts[1] else 'purged') for lo,hi in zip(bounds.lo,bounds.hi)]
    bounds.to_csv(O/'event_group_splits.csv');a['split']=a.group.map(bounds.split)
    a=a[a.split!='purged']
    counts=a.groupby('split').eid.nunique().to_dict()
    (O/'retained_event_counts.json').write_text(json.dumps(counts,indent=2))
    if any(counts.get(s,0)<3 for s in ['train','validation','test']):
        raise RuntimeError('Event overlap components leave fewer than 3 events in a partition: '+str(counts))
    chunks=[]
    for f in sorted((P.parent/'raw_data').glob('*.csv')):
        d=pd.read_csv(f,usecols=['speed','travel_time','data_as_of','link_id'],dtype={'link_id':str})
        d=d[d.link_id.isin(roads)&d.speed.between(0,100,inclusive='right')&(d.travel_time>0)].copy()
        if d.empty:continue
        d['time']=local(d.data_as_of).dt.ceil('15min');d=d.dropna(subset=['time'])
        chunks.append(d.groupby(['link_id','time']).speed.mean().reset_index())
    t=pd.concat(chunks).groupby(['link_id','time']).speed.mean().reset_index().rename(columns={'link_id':'road'})
    t.to_parquet(O/'traffic_bins.parquet',index=False)
    return a,t,cuts
def run():
    a,t,cuts=prepare()
    train=t[t.time<cuts[0]-pd.Timedelta(hours=30)].copy()
    def keys(d):
        q=d.time.dt.tz_convert('America/New_York');d['dow']=q.dt.dayofweek;d['slot']=q.dt.hour*4+q.dt.minute//15
    keys(t);keys(train)
    normal=train.groupby(['road','dow','slot']).speed.median();fallback=train.groupby('road').speed.median()
    pickle.dump({'normal':normal,'fallback':fallback,'config':CFG},open(O/'preprocessing.pkl','wb'))
    t['normal']=[normal.get((r,d,s),fallback.get(r,np.nan)) for r,d,s in zip(t.road,t.dow,t.slot)]
    # Only exact past completed bins; gaps remain missing rather than bridging outages.
    base=t.rename(columns={'time':'issue','speed':'recent','normal':'issue_normal'})
    past=t[['road','time','speed']].copy();past['time']+=pd.Timedelta(minutes=30)
    base=base.merge(past.rename(columns={'time':'issue','speed':'past30'}),on=['road','issue'],how='left')
    base['trend']=base.recent-base.past30
    examples=[]
    for h in CFG['horizons']:
        d=base.copy();d['time']=d.issue+pd.Timedelta(minutes=h)
        d=d.merge(t[['road','time','speed','normal']],on=['road','time'])
        d['horizon']=h;d['split']=np.where(d.time<cuts[0],'train',np.where(d.time<cuts[1],'validation','test'))
        keep=np.ones(len(d),bool)
        for c in cuts:keep &= ~((d.issue<c+pd.Timedelta(hours=30))&(d.time>c-pd.Timedelta(hours=30)))
        d=d[keep].copy();d['category']='none';d['venue']='none';d['distance']=2000.;d['relative']=0.;d['duration']=0.;d['event_count']=0;d['eid']='none'
        # Aggregate exposures onto unique road/issue/horizon targets; nearest venue supplies categorical features.
        for road,es in a.groupby('road'):
            idx=d.index[d.road==road]
            times=d.loc[idx,'time']
            columns=['category','venue','distance','duration','eid','relative','event_count']
            arrays={c:d.loc[idx,c].to_numpy(copy=True) for c in columns}
            for e in es.sort_values('distance',ascending=False).itertuples():
                hit=((times>=e.start-pd.Timedelta(hours=2))&(times<=e.end+pd.Timedelta(hours=2))).to_numpy()
                arrays['event_count'][hit]+=1
                for c,v in zip(columns[:5],[e.event_type,e.area,e.distance,(e.end-e.start).total_seconds()/60,e.eid]):arrays[c][hit]=v
                arrays['relative'][hit]=(times[hit]-e.start).dt.total_seconds()/60
            for c in columns:d.loc[idx,c]=arrays[c]
        # Remove any examples exposed to purged components by reusing original mapped windows.
        original=pd.read_parquet(O/'mapped_events.parquet')
        valid=set(a.eid)
        remove=np.zeros(len(d),bool)
        for road,es in original[~original.eid.isin(valid)].groupby('road'):
            positions=np.flatnonzero(d.road.to_numpy()==road)
            target=d.iloc[positions].time;issue=d.iloc[positions].issue
            for e in es.itertuples():
                remove[positions]|=((target>=e.start-pd.Timedelta(hours=2))&(issue<=e.end+pd.Timedelta(hours=2))).to_numpy()
        d=d.iloc[np.flatnonzero(~remove)]
        d['y']=d.speed-d.normal;d['pre_slowdown']=(d.recent>=d.issue_normal-5)
        examples.append(d)
    d=pd.concat(examples,ignore_index=True).dropna(subset=['normal','y'])
    d.to_parquet(O/'examples.parquet',index=False)
    (O/'example_hash.txt').write_text(hashlib.sha256(pd.util.hash_pandas_object(d[['road','issue','time','horizon','split']],index=False).values.tobytes()).hexdigest())
    fit(d)
def fit(d):
    cats=['road'];common=['road','normal','dow','slot','horizon'];event=['category','venue','distance','relative','duration','event_count'];traffic=['recent','past30','trend']
    tr=d.split=='train';va=d.split=='validation';te=d.split=='test'
    if not all([tr.any(),va.any(),te.any()]): raise RuntimeError('Insufficient non-overlapping event split coverage')
    test=d[te].copy();test['pred_normal']=0.
    # Training-only category and aligned time profile, one contribution per event/road/time.
    d['relative_bin']=(d.relative//30).astype(int)
    e=d[tr & d.event_count.gt(0)].drop_duplicates(['eid','road','time'])
    profile=e.groupby(['category','relative_bin']).y.mean()
    test['pred_cbma']=[profile.get((c,int(r//30)),0.) if n else 0. for c,r,n in zip(test.category,test.relative,test.event_count)]
    tuning=[]
    train_idx=d[tr].sample(min(250000,int(tr.sum())),random_state=42).index
    val_idx=d[va].sample(min(100000,int(va.sum())),random_state=42).index
    pd.DataFrame({'row':train_idx}).to_csv(O/'model_training_rows.csv',index=False)
    pd.DataFrame({'row':val_idx}).to_csv(O/'model_validation_rows.csv',index=False)
    for name,features in [('no_event',common+traffic),('event',common+traffic+event),('schedule',common+event)]:
        cat=[c for c in cats+['category','venue'] if c in features]
        best=None;score=np.inf
        for depth in CFG['tuning_depths']:
            model=CatBoostRegressor(iterations=350,depth=depth,learning_rate=.08,loss_function='RMSE',random_seed=42,thread_count=4,verbose=False,allow_writing_files=False)
            model.fit(d.loc[train_idx,features],d.loc[train_idx,'y'],cat_features=cat,eval_set=(d.loc[val_idx,features],d.loc[val_idx,'y']),early_stopping_rounds=35)
            rmse=float(np.sqrt(np.mean((model.predict(d.loc[val_idx,features])-d.loc[val_idx,'y'])**2)))
            tuning.append(dict(model=name,depth=depth,validation_rmse=rmse,iterations=model.tree_count_))
            if rmse<score:best=model;score=rmse
        best.save_model(str(O/(name+'.cbm')));test['pred_'+name]=best.predict(test[features])
        pd.DataFrame({'feature':features,'importance':best.feature_importances_}).to_csv(O/(name+'_importance.csv'),index=False)
        sample=test[features].sample(min(1000,len(test)),random_state=42)
        shap=best.get_feature_importance(Pool(sample,cat_features=cat),type='ShapValues')[:,:-1]
        pd.DataFrame({'feature':features,'mean_abs_shap':np.abs(shap).mean(axis=0)}).to_csv(O/(name+'_shap.csv'),index=False)
        print(name,'validation RMSE',score,flush=True)
    pd.DataFrame(tuning).to_csv(O/'tuning.csv',index=False)
    test.to_parquet(O/'predictions.parquet',index=False)
    metrics=[]
    for h,g in test.groupby('horizon'):
        for label,part in [('all',g),('event',g[g.event_count>0]),('ordinary',g[g.event_count==0]),('pre_slowdown_event',g[(g.event_count>0)&g.pre_slowdown])]:
            if part.empty:continue
            for col in [c for c in test if c.startswith('pred_')]:
                err=part[col]-part.y
                base_mae=np.abs(part.y).mean()
                event_err=part.assign(error=np.abs(err)).query('eid != "none"').groupby('eid').error.mean()
                raw=part.normal+part[col];bounded=raw.clip(lower=0)-part.speed
                metrics.append(dict(horizon=h,stratum=label,model=col,n=len(part),events=part.loc[part.eid!='none','eid'].nunique(),mae=float(np.abs(err).mean()),rmse=float(np.sqrt((err**2).mean())),event_macro_mae=float(event_err.mean()),improvement_normal_pct=float(100*(1-np.abs(err).mean()/base_mae)),negative_speed_predictions=int((raw<0).sum()),over_100_predictions=int((raw>100).sum()),bounded_mae=float(np.abs(bounded).mean())))
    m=pd.DataFrame(metrics);m.to_csv(O/'metrics.csv',index=False)
    fig,ax=plt.subplots();v=m[m.stratum=='all'].pivot(index='horizon',columns='model',values='mae');v.plot.bar(ax=ax);ax.set_ylabel('MAE (assumed mph)');fig.tight_layout();fig.savefig(O/'mae.png');plt.close(fig)
    print(m.to_string(index=False),flush=True)
if __name__=='__main__':
    import sys
    if '--cached' in sys.argv:fit(pd.read_parquet(O/'examples.parquet'))
    else:run()
