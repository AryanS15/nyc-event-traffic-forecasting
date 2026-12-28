"""Session 14: ONE defensible, illustrative marathon road-link example.

Source: final audited predictions ONLY
  outputs/final_results_audit/results/marathon_corrected_predictions.parquet
  (CatBoost v1 with repaired event inputs). No retrain/tune; originals untouched.

Outputs (outputs/final_results_audit/results/):
  demo_candidate_table.csv        all eligible road/time/horizon comparisons
  demo_preferred_candidates.csv   event-closer + slowdown + neighbor-supported
  demo_selection_rates.json       how often event beats no_event (disclosure)
  demo_selected_example.json      the single chosen example + traversal times
  demo_selected_timeseries.csv    neighbor series backing the time-series plot
  demo_timeseries.png             actual/no-event/event speeds, gaps left blank
  demo_location_map.png           link geometry (projected CRS)
  DEMO_EXPLANATION.md             copyable presentation text

Selection criteria (disclosed, retrospective & illustrative):
  eligible  = timing_ok (UTC target-issue==horizon) AND in_window_corrected
              (genuine marathon features) AND finite recent/past30/actual/normal
              AND positive speeds.
  preferred = event prediction closer to actual than no-event AND a genuine
              slowdown (actual<normal) AND neighbor-supported (adjacent same-road
              target bins share the slowdown sign) AND low local volatility.
This demo does NOT override the broader finding that event features do not
consistently improve forecasts; it is one retrospective covered-road section.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[3]
AUD = ROOT / 'outputs/final_results_audit/results'
GEOM = ROOT / 'outputs/event_forecasting/road_geometry.json'

CB_NE = 'speed_catboost_no_event'
CB_EV = 'speed_catboost_v1_event_corrected'

df = pd.read_parquet(AUD / 'marathon_corrected_predictions.parquet')

# ---- link metadata / geometry ------------------------------------------------
geo = {}
for r in json.load(open(GEOM)):
    lid = str(r.get('link_id'))
    if lid not in geo:
        geo[lid] = dict(link_name=r.get('link_name', ''),
                        borough=r.get('borough', ''),
                        poly=r.get('encoded_poly_line', ''))
df['link_name'] = df['road'].map(lambda r: geo.get(r, {}).get('link_name', ''))
df['borough'] = df['road'].map(lambda r: geo.get(r, {}).get('borough', ''))


def decode(s):
    out = []; pos = lat = lon = 0
    while pos < len(s):
        vals = []
        for _ in range(2):
            v = shift = 0
            while True:
                b = ord(s[pos]) - 63; pos += 1; v |= (b & 31) << shift; shift += 5
                if b < 32: break
            vals.append(~(v >> 1) if v & 1 else v >> 1)
        lat += vals[0]; lon += vals[1]; out.append((lon / 1e5, lat / 1e5))
    return out


to2263 = Transformer.from_crs(4326, 2263, always_xy=True).transform  # NY State Plane ft
FT_PER_MILE = 5280.0


def link_length_mi(lid):
    poly = geo.get(lid, {}).get('poly', '')
    if not poly:
        return None, None
    line = transform(to2263, LineString(decode(poly)))
    return line.length / FT_PER_MILE, line


# ---- eligible comparison set -------------------------------------------------
elig = df[df['timing_ok'] & df['in_window_corrected']].copy()
elig = elig[np.isfinite(elig['recent']) & np.isfinite(elig['past30'])
            & np.isfinite(elig['actual']) & np.isfinite(elig['normal'])
            & (elig['actual'] > 0)].copy()
elig['abs_err_no_event'] = (elig[CB_NE] - elig['actual']).abs()
elig['abs_err_event'] = (elig[CB_EV] - elig['actual']).abs()
elig['event_improvement_abserr'] = elig['abs_err_no_event'] - elig['abs_err_event']
elig['event_closer'] = elig['abs_err_event'] < elig['abs_err_no_event']
elig['actual_minus_normal'] = elig['actual'] - elig['normal']
elig['slowdown'] = elig['actual_minus_normal'] < 0

rate_overall = float(elig['event_closer'].mean())
rate_by_h = {int(k): round(float(v), 4) for k, v in elig.groupby('horizon')['event_closer'].mean().items()}
n_by_h = {int(k): int(v) for k, v in elig.groupby('horizon').size().items()}

cand = elig[['road', 'link_name', 'borough', 'issue_local', 'target_local', 'horizon',
             'normal', 'recent', 'past30', 'actual', CB_NE, CB_EV, 'speed_normal',
             'abs_err_no_event', 'abs_err_event', 'event_improvement_abserr',
             'event_closer', 'actual_minus_normal', 'slowdown']
            ].sort_values('event_improvement_abserr', ascending=False)
cand.to_csv(AUD / 'demo_candidate_table.csv', index=False)


def neighbor_window(road, horizon, target_local, k=2):
    same = elig[(elig.road == road) & (elig.horizon == horizon)].sort_values('target_local').reset_index(drop=True)
    pos = same.index[same['target_local'] == target_local]
    if len(pos) == 0:
        return same.iloc[0:0]
    i = int(pos[0])
    return same.iloc[max(0, i - k):min(len(same), i + k + 1)]


def neighbor_stats(row):
    w = neighbor_window(row.road, row.horizon, row.target_local)
    if len(w) == 0:
        return 0, 0, np.nan
    same_sign = int((np.sign(w['actual_minus_normal']) == np.sign(row['actual_minus_normal'])).sum())
    cv = float(w['actual'].std() / w['actual'].mean()) if w['actual'].mean() else np.nan
    return same_sign, len(w), cv


pref = cand[cand['event_closer'] & cand['slowdown'] & (cand['actual_minus_normal'] < -2)].copy()
stats = pref.apply(lambda r: neighbor_stats(r), axis=1, result_type='expand')
pref['neighbors_same_sign'] = stats[0]
pref['neighbors_total'] = stats[1]
pref['neighbor_cv'] = stats[2]
pref['neighbor_frac'] = pref['neighbors_same_sign'] / pref['neighbors_total'].clip(lower=1)
pref = pref[(pref['neighbor_frac'] >= 0.8) & (pref['neighbors_total'] >= 5)]
# Defensible demo: stable neighborhood (low cv) AND accurate event prediction.
pref = pref.sort_values(['neighbor_cv', 'abs_err_event'])
pref.to_csv(AUD / 'demo_preferred_candidates.csv', index=False)

sel_rates = dict(n_eligible=int(len(elig)),
                 event_beats_no_event_overall=round(rate_overall, 4),
                 event_beats_no_event_by_horizon=rate_by_h, n_by_horizon=n_by_h,
                 n_slowdown_event_closer=int((cand['event_closer'] & cand['slowdown']).sum()),
                 n_preferred_stable=int(len(pref)))
(AUD / 'demo_selection_rates.json').write_text(json.dumps(sel_rates, indent=2))

# ---- choose the single example ----------------------------------------------
sel = pref.iloc[0]
road = sel['road']; horizon = int(sel['horizon']); target_local = sel['target_local']
full = df[(df.road == road) & (df.target_local == target_local) & (df.horizon == horizon)].iloc[0]

length_mi, line = link_length_mi(road)

# traversal times conditional on mph assumption and geometry-derived length
UNIT_NOTE = ('mph: supported but UNCONFIRMED (source dictionary states no unit; '
             'value quantization is integer km/h converted to mph). Length: '
             'geometry-derived in EPSG:2263 (NY State Plane ft), approximate; '
             'no authoritative link-length field exists in source metadata.')


def tmin(speed_mph):
    if length_mi is None or speed_mph is None or speed_mph <= 0:
        return None
    return float(length_mi / speed_mph * 60.0)


t_ne = tmin(full[CB_NE]); t_ev = tmin(full[CB_EV])
t_obs = tmin(full['actual']); t_norm = tmin(full['normal'])

selected = dict(
    road=road, link_name=full['link_name'], borough=full['borough'],
    direction=('southbound' if ' S ' in f" {full['link_name']} " else
               'northbound' if ' N ' in f" {full['link_name']} " else 'unknown'),
    endpoints=full['link_name'],
    issue_local=full['issue_local'], target_local=target_local,
    issue_utc=str(full['issue_utc']), target_utc=str(full['target_utc']),
    horizon_min=horizon, true_gap_min=float(full['true_gap_min']),
    marathon_features=dict(category=full['category'], venue=full['venue'],
                           distance_m=float(full['distance']),
                           relative_min_from_start=float(full['relative']),
                           duration_min=float(full['duration']),
                           event_count=int(full['event_count'])),
    recent_mph=round(float(full['recent']), 2), past30_mph=round(float(full['past30']), 2),
    normal_mph=round(float(full['normal']), 2), actual_mph=round(float(full['actual']), 2),
    pred_no_event_mph=round(float(full[CB_NE]), 2),
    pred_event_mph=round(float(full[CB_EV]), 2),
    abs_err_no_event_mph=round(abs(float(full[CB_NE] - full['actual'])), 3),
    abs_err_event_mph=round(abs(float(full[CB_EV] - full['actual'])), 3),
    link_length_mi=round(length_mi, 4) if length_mi else None,
    link_length_note=UNIT_NOTE,
    traversal_min=dict(no_event=round(t_ne, 2) if t_ne else None,
                       event=round(t_ev, 2) if t_ev else None,
                       observed_derived=round(t_obs, 2) if t_obs else None,
                       normal_reference=round(t_norm, 2) if t_norm else None),
    traversal_comparisons_min=dict(
        A_event_minus_no_event=round(t_ev - t_ne, 2) if (t_ev and t_ne) else None,
        B_event_minus_normal=round(t_ev - t_norm, 2) if (t_ev and t_norm) else None,
        C_observed_minus_normal=round(t_obs - t_norm, 2) if (t_obs and t_norm) else None),
    selection_note=('Retrospective, illustrative covered-road section. Chosen as '
                    'event-closer + genuine slowdown + neighbor-supported + lowest '
                    'local volatility. NOT representative of overall performance.'),
)
(AUD / 'demo_selected_example.json').write_text(json.dumps(selected, indent=2, default=str))

# ---- time-series series (gaps left as NaN) ----------------------------------
series = df[(df.road == road) & (df.horizon == horizon) & df.timing_ok].copy()
series = series.sort_values('target_local')
ts = series[['target_local', 'actual', CB_NE, CB_EV, 'normal', 'in_window_corrected']].copy()
ts = ts.rename(columns={CB_NE: 'pred_no_event', CB_EV: 'pred_event'})
ts.to_csv(AUD / 'demo_selected_timeseries.csv', index=False)

fig, ax = plt.subplots(figsize=(11, 4.5))
x = range(len(ts))
ax.plot(x, ts['actual'], 'o-', color='black', label='actual', ms=4)
ax.plot(x, ts['pred_no_event'], 's--', color='tab:blue', label='predicted (no event)', ms=3)
ax.plot(x, ts['pred_event'], '^--', color='tab:red', label='predicted (event-aware)', ms=3)
ax.plot(x, ts['normal'], ':', color='gray', label='normal reference')
# mark the selected target
j = list(ts['target_local']).index(target_local)
ax.axvline(j, color='green', alpha=0.3, lw=6)
ax.set_xticks(list(x)[::2])
ax.set_xticklabels(list(ts['target_local'])[::2], rotation=60, fontsize=7)
ax.set_ylabel('speed (mph, unit unconfirmed)')
ax.set_title(f"{full['link_name']}  (link {road}, {full['borough']})  horizon {horizon} min\n"
             f"2026-11-01 marathon window; selected target {target_local} highlighted")
ax.legend(fontsize=8, loc='upper right')
fig.tight_layout(); fig.savefig(AUD / 'demo_timeseries.png', dpi=130); plt.close(fig)

# ---- location map (projected geometry) --------------------------------------
if line is not None:
    xs, ys = line.xy
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.plot(xs, ys, '-', color='tab:red', lw=2)
    ax.plot(xs[0], ys[0], 'go', ms=8, label='endpoint A')
    ax.plot(xs[-1], ys[-1], 'bs', ms=8, label='endpoint B')
    ax.set_aspect('equal'); ax.set_xlabel('easting ft (EPSG:2263)'); ax.set_ylabel('northing ft')
    ax.set_title(f"{full['link_name']}\nlink {road}, {full['borough']}  ~{length_mi:.2f} mi (geometry-derived)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(AUD / 'demo_location_map.png', dpi=130); plt.close(fig)

print('=== SELECTION DISCLOSURE ===')
print(json.dumps(sel_rates, indent=2))
print('\n=== SELECTED EXAMPLE ===')
print(json.dumps(selected, indent=2, default=str))
