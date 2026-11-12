"""Additional held-out diagnostics; thresholds fixed at 5 source-speed units."""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parent/'results'
d=pd.read_parquet(P/'predictions.parquet')
event=d[d.eid!='none'].groupby('eid').y.mean()
noimpact=set(event[event>=-5].index)
rows=[]
for horizon,g in d.groupby('horizon'):
    for name,part in [('all',g),('event',g[g.event_count>0]),('ordinary',g[g.event_count==0]),('no_impact_event',g[g.eid.isin(noimpact)]),('issued_before_slowdown',g[(g.event_count>0)&g.pre_slowdown])]:
        for col in [x for x in d if x.startswith('pred_')]:
            if part.empty:continue
            err=part[col]-part.y
            cbma=np.abs(part.pred_cbma-part.y).mean()
            rows.append(dict(horizon=horizon,stratum=name,model=col,n=len(part),mae=np.abs(err).mean(),rmse=np.sqrt((err**2).mean()),improvement_cbma_pct=100*(1-np.abs(err).mean()/cbma)))
pd.DataFrame(rows).to_csv(P/'additional_metrics.csv',index=False)
event_diag=d[d.eid!='none'].groupby(['eid','horizon']).agg(n=('y','size'),mean_deviation=('y','mean'),min_deviation=('y','min'),pre_slowdown_share=('pre_slowdown','mean'))
event_diag.to_csv(P/'event_diagnostics.csv')
for model in ['event','no_event','schedule']:
    s=pd.read_csv(P/(model+'_shap.csv'))
    s['input_group']=s.feature.map(lambda x:'event' if x in ['category','venue','distance','relative','duration','event_count'] else 'recent_traffic' if x in ['recent','past30','trend'] else 'historical_calendar_road')
    s.groupby('input_group').mean_abs_shap.sum().to_csv(P/(model+'_shap_groups.csv'))
    fig,ax=plt.subplots(figsize=(7,5))
    s.sort_values('mean_abs_shap').plot.barh(x='feature',y='mean_abs_shap',ax=ax,legend=False)
    ax.set_xlabel('Mean absolute SHAP (source speed units; not causal)')
    fig.tight_layout();fig.savefig(P/(model+'_shap.png'));plt.close(fig)
print(pd.DataFrame(rows).to_string(index=False))
