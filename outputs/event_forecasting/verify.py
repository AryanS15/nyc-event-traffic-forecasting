"""Check saved forecast examples and matched prediction coverage."""
from pathlib import Path
import json
import pandas as pd
P=Path(__file__).resolve().parent/'results'
d=pd.read_parquet(P/'examples.parquet')
assert not d.duplicated(['road','issue','horizon']).any()
assert ((d.time-d.issue).dt.total_seconds()/60==d.horizon).all()
assert not d.groupby(['road','time']).split.nunique().gt(1).any()
assert not d[d.eid!='none'].groupby('eid').split.nunique().gt(1).any()
p=pd.read_parquet(P/'predictions.parquet')
assert len(p)==int(d.split.eq('test').sum())
assert p.filter(regex='^pred_').notna().all().all()
summary={'unique_forecast_keys':True,'exact_horizons':True,'disjoint_targets':True,
 'disjoint_primary_events':True,'identical_model_test_examples':True,
 'examples_by_split':d.groupby('split').size().to_dict(),
 'event_examples_by_split':d[d.event_count>0].groupby('split').size().to_dict(),
 'test_roads':p.road.nunique(),'test_primary_events':p.loc[p.eid!='none','eid'].nunique()}
(P/'verification.json').write_text(json.dumps(summary,indent=2))
print(summary)
