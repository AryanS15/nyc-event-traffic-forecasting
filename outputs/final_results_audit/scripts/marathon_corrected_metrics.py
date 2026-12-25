"""Final audit: corrected marathon metrics on the 831 clean rows.

Uses:
  - no_event predictions from the saved file (valid: never touch event cols).
  - event predictions recomputed with corrected inputs (this audit).
  - normal + historical analogue from the saved file.

Reports MAE/RMSE by horizon per model, paired event-no_event deltas, and
event/day cluster bootstrap CIs on the event-no_event difference (clustering
on event-day, not rows). Also a controlled v1-vs-v2 event comparison under
identical corrected inputs (training-geometry effect, inference held fixed).
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/final_results_audit/results'
df = pd.read_parquet(OUT / 'marathon_corrected_predictions.parquet')

# Speed columns to evaluate against actual (observed speed).
# Reused-from-source (valid): no_event families, normal, analogue.
# Recomputed-this-audit: event families (corrected inputs).
MODELS = {
    'normal': 'speed_normal',
    'analogue': 'speed_analogue',
    'catboost_no_event': 'speed_catboost_no_event',
    'xgboost_no_event': 'speed_xgboost_no_event',
    'catboost_v1_event_corrected': 'speed_catboost_v1_event_corrected',
    'catboost_v2_event_corrected': 'speed_catboost_v2_event_corrected',
    'xgboost_event_corrected': 'speed_xgboost_event_corrected',
}

actual = df['actual']

rows = []
for h, g in df.groupby('horizon'):
    for name, col in MODELS.items():
        err = g[col] - g['actual']
        rows.append(dict(horizon=int(h), model=name, n=len(g),
                         mae=float(np.abs(err).mean()),
                         rmse=float(np.sqrt((err ** 2).mean()))))
# overall (all horizons)
for name, col in MODELS.items():
    err = df[col] - df['actual']
    rows.append(dict(horizon='all', model=name, n=len(df),
                     mae=float(np.abs(err).mean()),
                     rmse=float(np.sqrt((err ** 2).mean()))))
metrics = pd.DataFrame(rows)
metrics.to_csv(OUT / 'marathon_corrected_metrics.csv', index=False)

# --- Paired event - no_event deltas (per family) ---
pairs = [
    ('catboost_v1', 'speed_catboost_v1_event_corrected', 'speed_catboost_no_event'),
    ('catboost_v2', 'speed_catboost_v2_event_corrected', 'speed_catboost_no_event'),
    ('xgboost', 'speed_xgboost_event_corrected', 'speed_xgboost_no_event'),
]
delta_rows = []
for h, g in df.groupby('horizon'):
    for fam, ev_col, ne_col in pairs:
        ev_mae = float(np.abs(g[ev_col] - g['actual']).mean())
        ne_mae = float(np.abs(g[ne_col] - g['actual']).mean())
        delta_rows.append(dict(horizon=int(h), family=fam,
                               event_mae=ev_mae, no_event_mae=ne_mae,
                               delta_event_minus_no_event=ev_mae - ne_mae))
pd.DataFrame(delta_rows).to_csv(OUT / 'marathon_event_vs_noevent.csv', index=False)

# --- Cluster bootstrap on event-no_event MAE difference ---
# Cluster unit = (road, issue_local) event-day block is a single day here, so
# cluster on road (8 clusters) since all rows share one event-day (2026-11-01).
# Report with the caveat that n_clusters is small (single marathon day).
rng = np.random.default_rng(42)
clusters = df['road'].unique()
boot_rows = []
for fam, ev_col, ne_col in pairs:
    for h in [30, 60, 120]:
        sub = df[df['horizon'] == h]
        diffs = []
        for _ in range(2000):
            samp = rng.choice(clusters, size=len(clusters), replace=True)
            parts = [sub[sub['road'] == c] for c in samp]
            b = pd.concat(parts)
            ev_mae = np.abs(b[ev_col] - b['actual']).mean()
            ne_mae = np.abs(b[ne_col] - b['actual']).mean()
            diffs.append(ev_mae - ne_mae)
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        boot_rows.append(dict(family=fam, horizon=h,
                              mean_delta=float(np.mean(diffs)),
                              ci_lo=float(lo), ci_hi=float(hi),
                              n_clusters=len(clusters),
                              excludes_zero=bool(lo > 0 or hi < 0)))
pd.DataFrame(boot_rows).to_csv(OUT / 'marathon_event_bootstrap.csv', index=False)

# --- Controlled v1 vs v2 event (same corrected inputs) ---
v1v2 = []
for h, g in df.groupby('horizon'):
    v1 = float(np.abs(g['speed_catboost_v1_event_corrected'] - g['actual']).mean())
    v2 = float(np.abs(g['speed_catboost_v2_event_corrected'] - g['actual']).mean())
    v1v2.append(dict(horizon=int(h), v1_event_mae=v1, v2_event_mae=v2,
                     v2_minus_v1=v2 - v1))
pd.DataFrame(v1v2).to_csv(OUT / 'marathon_v1_vs_v2_controlled.csv', index=False)

print('=== Corrected marathon metrics (831 clean rows) ===')
print(metrics.to_string(index=False))
print('\n=== Event - no_event deltas (negative = event helps) ===')
print(pd.DataFrame(delta_rows).to_string(index=False))
print('\n=== Cluster bootstrap (road clusters, single marathon day) ===')
print(pd.DataFrame(boot_rows).to_string(index=False))
print('\n=== v1 vs v2 event, identical corrected inputs ===')
print(pd.DataFrame(v1v2).to_string(index=False))
