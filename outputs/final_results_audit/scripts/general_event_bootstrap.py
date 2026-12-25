"""Final audit: event-CLUSTER bootstrap for general-test event-no_event.

Clusters on event id (eid), NOT rows. Vectorized: precompute per-event sum of
|event error|, sum of |no_event error|, and row counts; each bootstrap draws
events with replacement and forms the pooled MAE difference from those sums.

MAE(event) - MAE(no_event): negative = event features reduce MAE. CI excluding
0 = reliable sign. Restricted to event stratum (event_count>0).
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
EF = ROOT / 'outputs/event_forecasting/results'
XG = ROOT / 'outputs/tree_models_xgb/results'
OUT = ROOT / 'outputs/final_results_audit/results'

key = ['road', 'issue', 'time', 'horizon']
cb = pd.read_parquet(EF / 'predictions.parquet',
                     columns=key + ['y', 'eid', 'event_count',
                                    'pred_event', 'pred_no_event'])
xg = pd.read_parquet(XG / 'predictions.parquet',
                     columns=key + ['pred_event', 'pred_no_event'])
df = cb.merge(xg, on=key, suffixes=('_cb', '_xgb'))
df = df[df.event_count > 0].copy()

rng = np.random.default_rng(42)
N_BOOT = 1000
rows = []
for h in [30, 60, 120]:
    sub = df[df.horizon == h]
    for fam, ev_c, ne_c in [('catboost', 'pred_event_cb', 'pred_no_event_cb'),
                            ('xgboost', 'pred_event_xgb', 'pred_no_event_xgb')]:
        ev_err = np.abs(sub[ev_c] - sub['y'])
        ne_err = np.abs(sub[ne_c] - sub['y'])
        agg = pd.DataFrame({'eid': sub['eid'].values,
                            'ev': ev_err.values, 'ne': ne_err.values,
                            'cnt': 1}).groupby('eid').sum()
        ev_sum = agg['ev'].to_numpy()
        ne_sum = agg['ne'].to_numpy()
        cnt = agg['cnt'].to_numpy()
        n_ev = len(agg)
        point = float(ev_sum.sum() / cnt.sum() - ne_sum.sum() / cnt.sum())
        idx = rng.integers(0, n_ev, size=(N_BOOT, n_ev))
        ev_tot = ev_sum[idx].sum(axis=1)
        ne_tot = ne_sum[idx].sum(axis=1)
        c_tot = cnt[idx].sum(axis=1)
        diffs = ev_tot / c_tot - ne_tot / c_tot
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        rows.append(dict(family=fam, horizon=h, n_events=int(n_ev),
                         point_delta=point, boot_mean=float(diffs.mean()),
                         ci_lo=float(lo), ci_hi=float(hi),
                         excludes_zero=bool(lo > 0 or hi < 0),
                         event_helps=bool(point < 0 and hi < 0)))
res = pd.DataFrame(rows)
res.to_csv(OUT / 'general_event_bootstrap.csv', index=False)
print('=== Event-cluster bootstrap: MAE(event)-MAE(no_event), event stratum ===')
print('(cluster unit = eid; negative = event helps)')
print(res.to_string(index=False))
