"""Final audit: build the model/artifact provenance table."""
import hashlib
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/final_results_audit/results'


def sha(p):
    p = Path(p)
    if not p.exists():
        return 'MISSING'
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()[:16]


rows = [
    dict(model='CatBoost v1 no_event', family='catboost', variant='no_event',
         features='common+traffic', depth=6,
         path='outputs/event_forecasting/results/no_event.cbm',
         training='original; 2025 marathon race absent from mapped events',
         role='PRIMARY general-test model; marathon baseline (valid, event-free)'),
    dict(model='CatBoost v1 event', family='catboost', variant='event',
         features='common+traffic+event', depth=6,
         path='outputs/event_forecasting/results/event.cbm',
         training='original',
         role='event-feature test; marathon event (RE-INFERRED this audit)'),
    dict(model='CatBoost v1 schedule', family='catboost', variant='schedule',
         features='common+event', depth=6,
         path='outputs/event_forecasting/results/schedule.cbm',
         training='original', role='schedule-only ablation (weak, ~normal)'),
    dict(model='CatBoost v2 no_event', family='catboost', variant='no_event',
         features='common+traffic', depth=6,
         path='outputs/event_forecasting_v2_corrected/results/no_event.cbm',
         training='corrected 2025 marathon route exposure added to training',
         role='v2 baseline (predictions identical to v1 no_event: event cols unused)'),
    dict(model='CatBoost v2 event', family='catboost', variant='event',
         features='common+traffic+event', depth=6,
         path='outputs/event_forecasting_v2_corrected/results/event.cbm',
         training='corrected 2025 marathon route exposure added to training',
         role='v2 event; corrected-training effect isolated (RE-INFERRED this audit)'),
    dict(model='XGBoost no_event', family='xgboost', variant='no_event',
         features='common+traffic', depth=4,
         path='outputs/tree_models_xgb/results/no_event.json',
         training='reused v1 examples/splits/sample rows',
         role='second general-test model; marathon baseline (valid)'),
    dict(model='XGBoost event', family='xgboost', variant='event',
         features='common+traffic+event', depth=4,
         path='outputs/tree_models_xgb/results/event.json',
         training='reused v1 examples/splits/sample rows',
         role='event-feature test; marathon event (RE-INFERRED this audit)'),
    dict(model='XGBoost schedule', family='xgboost', variant='schedule',
         features='common+event', depth=4,
         path='outputs/tree_models_xgb/results/schedule.json',
         training='reused v1 examples', role='schedule-only ablation (weak)'),
]
for r in rows:
    r['sha256_16'] = sha(ROOT / r['path'])
prov = pd.DataFrame(rows)
prov.to_csv(OUT / 'provenance_table.csv', index=False)
print(prov[['model', 'depth', 'sha256_16', 'role']].to_string(index=False))
