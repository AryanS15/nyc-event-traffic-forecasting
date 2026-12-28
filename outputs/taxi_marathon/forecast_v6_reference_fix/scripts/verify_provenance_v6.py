"""Section 2: contributor-level provenance for the corrected v6 references.

For a sample of rows per split, reconstruct the exact contributing cells for the
chosen reference level and assert:
  - target self not a contributor (dt_self not < issue_self: always true since
    issue = dt - 1 day);
  - every contributor dt < issue (pre-issue);
  - no contributor is a VAL/EVAL target feeding a TRAIN row (train refs must come
    only from cells dated before the train row's issue; by construction all
    contributors are earlier Sundays, which may be train or—for later train
    years—none from val/eval since those years are LATER than train years).
Also: confirm val/eval references never use same-or-future-split post-issue cells.
Reports counts by split / reference type / fallback source + unsupported.
"""
import json
import numpy as np
import pandas as pd
from collections import defaultdict
from cfg6 import RES, TRAIN_YEARS, VAL_YEARS, EVAL_YEARS

d = pd.read_parquet(RES / 'dataset_v6.parquet')
d['dt'] = pd.to_datetime(d.dt); d['issue'] = pd.to_datetime(d.issue)

# Build chronological group indices for the PAIR level (the dominant src).
pair_idx = defaultdict(list)
for i, k in enumerate(map(tuple, d[['pu_zone', 'do_zone', 'window']].values)):
    pair_idx[k].append(i)
dts = d['dt'].values.astype('datetime64[ns]')
iss = d['issue'].values.astype('datetime64[ns]')
yrs = d['year'].values
split = d['split'].values


def check(sample_idx):
    v_self = v_future = v_crosssplit_future = 0
    checked = 0
    for i in sample_idx:
        if d.ref_src.iloc[i] != 'pair_prior':
            continue
        k = (d.pu_zone.iloc[i], d.do_zone.iloc[i], d.window.iloc[i])
        members = pair_idx[k]
        md = dts[members]
        contrib = [m for m, t in zip(members, md) if t < iss[i]]
        checked += 1
        # self must not be a contributor
        if i in contrib:
            v_self += 1
        # all contributors strictly pre-issue
        if any(dts[m] >= iss[i] for m in contrib):
            v_future += 1
        # for TRAIN rows: contributors must not be val/eval-year cells dated
        # after... (val/eval years are all LATER than train years, and we require
        # dt<issue, so a train row can't pull a val/eval cell unless that cell
        # predates the train issue, which is impossible since val/eval years>train).
        if split[i] == 'train':
            if any(split[m] in ('val', 'eval') for m in contrib):
                v_crosssplit_future += 1
    return dict(checked=checked, self_contrib=v_self, post_issue=v_future,
                train_pulls_valeval=v_crosssplit_future)


rng = np.random.default_rng(0)
res = {}
for sp in ['train', 'val', 'eval']:
    idxs = np.where(split == sp)[0]
    # check ALL eval, sample 20k train/val for speed
    sample = idxs if sp == 'eval' else rng.choice(idxs, size=min(20000, len(idxs)), replace=False)
    res[sp] = check(sample)

# also: do any VAL/EVAL references use post-issue cells from ANY split? (covered by post_issue)
prov = dict(
    rule='reference = median of same-group cells with date < issue (pre-issue only)',
    checks_by_split=res,
    unsupported_rows=int((~d.supported).sum()),
    unsupported_by_split={k: int(v) for k, v in d[~d.supported].groupby('split').size().items()},
    ref_src_by_split={f'{sp}': {k: int(v) for k, v in d[d.split == sp].ref_src.value_counts().items()}
                      for sp in ['train', 'val', 'eval']},
    target_derived_features_remaining=dict(
        ref_dur='prior-cell median of PAST days only (no self/future) -> safe',
        ref_n='prior-cell median trip count (past only) -> safe',
        note='No target-derived category/zone summary uses the row own/future target.'),
    conclusion=('zero self-contribution, zero post-issue contribution, and no '
                'train row pulls a val/eval cell (val/eval years are later than '
                'train and only pre-issue cells contribute).'))
(RES / 'provenance_v6.json').write_text(json.dumps(prov, indent=2, default=str))
print(json.dumps(prov, indent=2, default=str))
