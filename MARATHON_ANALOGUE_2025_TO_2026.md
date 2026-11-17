# Marathon 2025→2026 historical-analogue experiment (EXPLORATORY)

A **separate, exploratory, retrospective** experiment — NOT the frozen CBMA model
and NOT the CatBoost/SVR model-comparison. It corrects the 2025 marathon-location
error (the race had been represented by a single staging polygon) and tests
whether the 2025 marathon-day speed deviation transfers to a 2026 pre-event
forecast. All outputs are in `outputs/cbma/marathon_analogue/` (separate folder).
Frozen CBMA/CatBoost/SVR models, predictions, and reports are untouched. Nothing
committed.

Reproduce: `analogue_route_2025.py` → `analogue_candidates.py` →
`analogue_forecast.py` → `analogue_plots.py`.

## What changed vs the forensic audit / prior marathon work

- The audit said the 2025 marathon had "unresolved geometry." **Verified and
  refined:** the race event (eid 823664, Athletic Race / Tour, 2025-11-02) does
  carry a full NYC-DOT permit **street-text route**; only the *geocoder* collapsed
  it to one staging polygon (`permit_area:B088-EVENTAREA-8`). That original
  staging match is preserved on disk; this experiment adds a corrected route.
- The 2026 official KML was re-fetched **byte-identical** (132,602 bytes),
  confirming the prior 42.37 km geometry.
- **2025 ≠ 2026 in the Bronx:** 2025 used the OLD routing (Willis Ave Bridge →
  E135 St → Alexander Ave → E138 St → Madison Ave Bridge); 2026 adds the
  E141/Third Ave detour. The 2025 route was built from the verified 2026 line with
  only the Bronx splice replaced from the 2025 permit text — the 2026 route was
  NOT reused unchanged.

## 1. Corrected event geometry (`route_correction_v1.json`)

- `route_2025.geojson` (version `analogue_2025_v1`): 42.358 km (within 2% of the
  official 42.195 km). Shared non-Bronx vertices **identical** to the validated
  official 2026 line; Bronx segment differs (old routing). Validation goes beyond
  length: shared-section identity + Bronx-difference checks + 5-borough envelope.
- Residual uncertainty: the ~0.5 km Bronx splice is a manual reconstruction from
  permit text; the shared 98%+ is the official line. Race distinguished from
  ceremony/viewing/staging permits.

## 2. Comparable roads (`cross_year_candidates.csv`, `cross_year_summary.json`)

Both routes matched to monitored geometry at the frozen 150 m rule. **Exposure
changed between years: 0 links** (the Bronx micro-reroute touches no monitored
road). **8 eligible candidates** — comparable within 150 m **both** years,
non-dead, recovered geometry, and ≥20 valid positive bins on **both** race days:
`4616220, 4616226, 4616257, 4616271, 4616318, 4616319, 4616329, 4616332`
(Brooklyn/Manhattan Gowanus/BQE/FDR). All are grade-separated highways adjacent to
the surface course; **no link is labeled open or closed** (no closure schedule).
The 3 TBB Queens links are comparable but have **0** 2026 coverage → excluded.

Coverage (positive 15-min bins): 2025-11-02 = 64–92/road; 2026-11-01 = 42–56/road
(2026 export ends ~14:56 local). DST fall-back 01:00–01:59 on 2025-11-02 excluded
upstream (`unresolved_dst`), not the whole day.

## 3. Method (`analogue_forecast.py`)

Per road, per local 15-min slot `t` (clock-time alignment; both race days Sunday):
1. `normal_2025(t)` = mean positive speed over pre-event **2025 Sundays**
   (Oct 5/12/19/26 — **only up to 4 days; LIMITED support**, reported per slot).
2. `dev_2025(t)` = observed(2025-11-02, t) − normal_2025(t).
3. `normal_2026(t)` = mean over pre-event **2026 Sundays excluding 2025-11-02**
   (~50 days).
4. `pred_B(t)` = normal_2026(t) + dev_2025(t); `pred_A(t)` = normal_2026(t).
- Fallback: no 2025 support → deviation 0 (B=A), reason recorded. 819 target slots
  had full support; 20 fell back (no 2025-marathon obs that slot).
- No smoothing/alignment/threshold was chosen using 2026 race-day accuracy.
- **No recent-traffic input**, so for a given target the prediction is identical
  across 30/60/120 min; the three horizons are **not** independent evidence.

## 4. Evaluation (`metrics.json`, `metrics_by_road.csv`, `predictions.csv.gz`)

Identical roads/targets for A and B; 2026 targets ≤ 14:45 local; 839 forecasts.

| model | MAE (mph) | RMSE (mph) | n |
|---|---:|---:|---:|
| A — reference only | 9.23 | 12.23 | 839 |
| B — reference + 2025 deviation | **8.30** | **11.88** | 839 |

**All 8 roads received nonzero transferred adjustments.** Per-road A→B MAE:

| road | A MAE | B MAE | Δ | result |
|---|---:|---:|---:|---|
| 4616318 (GOW N) | 9.21 | 2.59 | −6.61 | **B much better** |
| 4616271 (BQE S) | 9.33 | 5.15 | −4.18 | **B better** |
| 4616226 (GOW S) | 18.33 | 16.95 | −1.38 | B better |
| 4616319 (GOW S) | 7.01 | 5.84 | −1.17 | B better |
| 4616257 (BQE N) | 7.07 | 7.71 | +0.64 | A better |
| 4616332 (FDR S) | 7.49 | 8.95 | +1.47 | A better |
| 4616329 (FDR N) | 13.04 | 14.96 | +1.92 | A better |
| 4616220 (GOW N) | 3.06 | 7.11 | +4.05 | A better |

**Mixed: 4 roads improved, 4 worsened.** The overall win is driven mainly by two
Gowanus/BQE links (4616318, 4616271) where the 2025 afternoon slowdown transferred
well (see `analogue_road_forecasts.png`: B tracks the sustained afternoon drop that
the flat reference A misses). Where B worsens (e.g. 4616220), the 2025 deviation
pattern did not recur in 2026.

## 5. Interpretation / limits

- This is **exploratory and retrospective** — the 2026 case was already inspected;
  it is **not** an untouched final test.
- **One marathon per year** cannot establish generalization or event-level
  significance. Deviations are **associated with marathon day, not proven causal**;
  these are adjacent OPEN highways near the course, not the closed deck, and the
  2025 reference rests on ≤4 Sundays.
- Horizons are identical per target (no recent-traffic feature); do not count the
  three horizons as independent.
- Clearly distinct from frozen CBMA (which never used the 2025 marathon — it fell
  back to zero via R3) and from CatBoost/SVR comparisons.

## Blockers encountered

None fatal. Geometry: resolved (official 2026 + permit-text 2025). Traffic quality:
adequate both days on 8 roads. Comparison history: **limited** (≤4 pre-event 2025
Sundays) — the main weakness, documented. Cross-year compatibility: fine (routes
differ only in the Bronx, affecting no monitored road).

## Files (`outputs/cbma/marathon_analogue/`)

route_2025.geojson, route_2026_verified.geojson, route_correction_v1.json,
cross_year_candidates.csv, cross_year_summary.json, normal_ref_profiles.csv,
deviations_2025.csv, predictions.csv.gz, metrics.json, metrics_by_road.csv,
analogue_road_forecasts.png, routes_2025_2026_map.png.
