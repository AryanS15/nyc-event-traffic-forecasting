"""Saved-run diagnostics; no model fitting or source writes."""
import os,json,platform,importlib.metadata
from pathlib import Path
P=Path(__file__).resolve().parent;O=P/'results'
os.environ['MPLCONFIGDIR']=str(P/'.mplcache')
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
d=pd.read_parquet(P.parent/'event_forecasting/results/examples.parquet')
rows=[]
for split,g in d.groupby('split'):
    rows.append({'split':split,'n':len(g),'issue_min':str(g.issue.min()),'issue_max':str(g.issue.max()),'target_min':str(g.time.min()),'target_max':str(g.time.max()),'roads':g.road.nunique(),'event_rows':int((g.event_count>0).sum()),'missing_recent':int(g.recent.isna().sum()),'missing_past30':int(g.past30.isna().sum()),'missing_trend':int(g.trend.isna().sum()),'max_target_definition_error':float((g.y-(g.speed-g.normal)).abs().max())})
pd.DataFrame(rows).to_csv(O/'data_diagnostics.csv',index=False)
for name in ['svr_no_event','svr_event']:
    c=pd.read_csv(O/(name+'_coefficients.csv'));c['magnitude']=c.coefficient.abs()
    c=c.nlargest(20,'magnitude').sort_values('coefficient')
    fig,ax=plt.subplots(figsize=(10,7));ax.barh(c.feature,c.coefficient);ax.set_xlabel('Encoded/scaled coefficient (not causal)');fig.tight_layout();fig.savefig(O/(name+'_coefficients.png'));plt.close(fig)
versions={'python':platform.python_version(),'packages':{p:importlib.metadata.version(p) for p in ['numpy','pandas','scikit-learn','scipy','joblib','matplotlib','pyarrow']}}
(O/'environment.json').write_text(json.dumps(versions,indent=2))
