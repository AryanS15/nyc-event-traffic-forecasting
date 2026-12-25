"""Narrow correction: rebuild historical-reference FEATURES so that, for EVERY
row (train/val/eval), every contributing observation predates the row's 24h-ahead
issue time, with NO target self-contribution and NO post-issue / future / val /
eval contribution.

Reuses the v5 dataset (same rows, target, geography, calendar, course features).
Only ref_dur / ref_n are recomputed. Rows with no eligible preceding history get
an earlier-history fallback that is itself pre-issue; if none exists they are
marked `supported=False` and excluded from FITTING (never filled from own/future
/val/eval observations).

Chronological design (24h-ahead): a row issued the Saturday before target_date
may use any Sunday CELL whose own target_date < issue, drawn from the full
history up to that instant (prior Sundays of the same season across ALL years
that precede it in calendar time) — restricted to data a forecaster would hold:
  level 1 (pair):   prior cells for (pu,do,window), date < issue
  level 2 (boro):   prior cells for (pu_boro,do_boro,window), date < issue
  level 3 (window): prior cells for (window), date < issue
All levels use ONLY cells with date < issue. For TRAIN rows this also excludes
their own day and any later training Sunday (fixes v5 frozen self/future). For
VAL/EVAL rows, cells may include earlier TRAIN and earlier same-split Sundays
that already occurred before issue — all legitimately pre-issue.
"""
import json
import numpy as np
import pandas as pd
from cfg6 import V5_DATASET, RES, MARATHON_DATE

d = pd.read_parquet(V5_DATASET)
d['dt'] = pd.to_datetime(d.pickup_date)
d['issue'] = d['dt'] - pd.Timedelta(days=1)
# chronological order of all cells
d = d.sort_values('dt').reset_index(drop=True)

# Precompute per-cell arrays for fast masked medians at each level.
cells = d[['dt', 'pu_zone', 'do_zone', 'pu_boro', 'do_boro', 'window', 'y_dur', 'n_trips']].copy()
cells = cells.rename(columns={'y_dur': 'cdur', 'n_trips': 'cn'})

# Build sorted per-group chronological lists for pair, boro, window levels.
def group_prior_median(level_keys):
    """Return two arrays (ref_dur, ref_n) where each row uses the median over
    cells in the same group with dt < issue (strictly pre-issue)."""
    ref_d = np.full(len(d), np.nan); ref_n = np.full(len(d), np.nan)
    key = list(map(tuple, d[level_keys].values))
    dts = d['dt'].values.astype('datetime64[ns]')
    iss = d['issue'].values.astype('datetime64[ns]')
    cdur = d['y_dur'].values; cn = d['n_trips'].values
    from collections import defaultdict
    idxby = defaultdict(list)
    for i, k in enumerate(key):
        idxby[k].append(i)
    for k, members in idxby.items():
        members = sorted(members, key=lambda i: dts[i])
        md = dts[members]; vd = cdur[members]; vn = cn[members]
        for j, i in enumerate(members):
            prior = md < iss[i]            # strictly before issue; excludes self & later
            if prior.any():
                ref_d[i] = np.median(vd[prior])
                ref_n[i] = np.median(vn[prior])
    return ref_d, ref_n


pair_d, pair_n = group_prior_median(['pu_zone', 'do_zone', 'window'])
boro_d, boro_n = group_prior_median(['pu_boro', 'do_boro', 'window'])
win_d, win_n = group_prior_median(['window'])

d['ref6_pair'] = pair_d; d['ref6_pair_n'] = pair_n
d['ref6_boro'] = boro_d; d['ref6_win'] = win_d; d['ref6_win_n'] = win_n
d['ref_dur'] = d.ref6_pair.fillna(d.ref6_boro).fillna(d.ref6_win)
d['ref_n'] = d.ref6_pair_n.fillna(d.ref6_win_n)
d['ref_src'] = np.where(d.ref6_pair.notna(), 'pair_prior',
               np.where(d.ref6_boro.notna(), 'boro_prior',
               np.where(d.ref6_win.notna(), 'window_prior', 'unsupported')))
d['supported'] = d.ref_src != 'unsupported'

d.to_parquet(RES / 'dataset_v6.parquet', index=False)

summ = dict(
    n_rows=len(d),
    supported=int(d.supported.sum()), unsupported=int((~d.supported).sum()),
    ref_src_counts={k: int(v) for k, v in d.ref_src.value_counts().items()},
    unsupported_by_split={k: int(v) for k, v in d[~d.supported].groupby('split').size().items()},
    supported_by_split={k: int(v) for k, v in d[d.supported].groupby('split').size().items()},
    eval_marathon_supported=int(d[(d.split == 'eval') & (d.is_marathon == 1) & d.supported].shape[0]),
    eval_marathon_total=int(d[(d.split == 'eval') & (d.is_marathon == 1)].shape[0]),
    note=('Every reference level uses ONLY cells with date < issue. No target '
          'self-contribution, no post-issue/future/val/eval contribution. '
          'Unsupported rows (no eligible prior history) excluded from fitting.'))
(RES / 'reference_build_summary.json').write_text(json.dumps(summ, indent=2, default=str))
print(json.dumps(summ, indent=2, default=str))
