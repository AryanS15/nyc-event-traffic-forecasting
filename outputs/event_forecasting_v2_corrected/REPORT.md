> **SUPERSEDED (final audit, session 12).** The marathon `event`-variant
> numbers in this file were produced with three defects in
> `scripts/tree_marathon_case.py`: the in_window year-1900 datetime bug (the
> marathon was never encoded), a wrong no-event sentinel (`''`/`9e9` vs
> train.py `'none'`/`2000`), and duration in hours instead of minutes; plus 8
> DST-crossing rows (839 vs 831). `no_event`, `normal`, and analogue numbers
> here remain valid. For definitive, corrected results see
> `outputs/final_results_audit/FINAL_RESULTS.md`.

# CatBoost v2 (corrected) — incorporating the 2025 NYC Marathon route

A SEPARATE, versioned experiment. The original `outputs/event_forecasting/`
(frozen CatBoost v1), CBMA, analogue, and all raw data are unchanged. EXPLORATORY:
the general test and the 2026-11-01 marathon were already inspected, so these are
not untouched final tests. Scripts: `catboost_v2_corrected.py` (build+train),
`catboost_v2_evaluate.py`, `catboost_v2_plot.py`.

## 1. Why the 2025 marathon was absent from the original CatBoost training

Traced `event_id 823664` ("2025 TCS NYC Marathon", Athletic Race / Tour,
2025-11-02) through the frozen pipeline:
- **Normalized:** yes.
- **Matching rule (the cause):** `train.py` admits an event only if its `cemsid`
  resolves to **exactly one** permit-area polygon (`len(areas[x])==1`), then uses
  that polygon's centroid for a ≤1.5 km road match. The race's `cemsid` is
  **multi-valued** (`'3566, 0, 4990, 149, 139, 0, 4993, 2593, 2592, 0, 2644,
  3440'` — the many permit areas along the 26.2-mile route), so it matched **no
  single area** and was dropped before road matching. The corrected route is a
  LineString, which the frozen matcher never consumed.
- **Included instead:** its single-venue associated permits — "Viewing Area" /
  borough staging (category **Special Event**) — 11 of 47 matched a unique CEMS
  area. So the frozen trees saw marathon-adjacent *staging* exposure mislabeled
  as Special Event at park distances, never the race as Athletic Race / Tour on
  the route.
- **Not rebuilt after the route correction:** `mapped_events.parquet`,
  `examples.parquet`, splits, and the fitted `*.cbm` — none incorporated the
  corrected geometry (it lived only in the marathon-analogue folder).

## 2. Documented geometry correction

- 2025 route from the analogue experiment (`route_2025.geojson`, 42.36 km, 194
  vertices). Provenance: shared 98%+ with the verified official 2026 NYRR KML;
  Bronx segment uses the OLD 2025 routing (E135→Alexander→E138→Madison Ave Bridge,
  no 2026 E141/Third-Ave detour) reconstructed from the event's own permit text.
  Differences from 2026 are confined to the Bronx and touch none of the matched
  monitored roads.
- Established spatial rule **1.5 km** (verified in `config.json: radius_m=1500`),
  NOT the 150 m CBMA rule. Corrected mapping written to a new folder; original
  mapping preserved. Nearest-venue-supplies-features rule kept; no grade-separated
  crossing assumed to connect; proximity not treated as impact.

## 3. Rebuilt preparation (geometry-only)

Applied to the frozen `examples.parquet` (unchanged on disk) without full raw
re-prep: for 2025-marathon-window rows (08:00–18:00 ET ±2 h) on roads ≤1.5 km of
the corrected route, set the event exposure to the race **where the race is the
nearest venue** (it is 0–5.4 m for the core roads, nearer than the park staging
polygons), preserving the superseded permit's provenance in
`correction_provenance.csv`. Independent occurrence kept distinct from road-scoped
exposure; no double count (nearest wins, as in v1).

- **Window rows on matched roads: 3,155; set to the race: 2,320; across 17
  roads.** All in the **train** split (2025-11-02 < train_end 2026-05-01).
- Cutoffs/embargo unchanged (train_end 2026-05-01, val_end 2026-07-01, 30 h purge).
- **2025 marathon is now in training; the 2026 marathon remains entirely outside
  train/val/test** (after data end 2026-09-30) — cannot leak.

## 4. Feature representation (audited, geometry-only)

Existing event features (presence/category/distance/scheduled-relative-time/
duration/count) are reused unchanged. `relative` is minutes from the **event-wide**
08:00 start (scheduled hours), explicitly NOT local runner-passage or closure
times (not available; not invented). Recent-traffic inputs stop at issue time;
normal-speed and preprocessing remain training-only. No new feature family was
added — any such redesign would be a separately labeled, validation-selected
experiment.

## 5. Matched retraining

Retrained `no_event` and `event` CatBoost on the corrected examples with the
**same** seed (42), feature lists, 250k/100k train/val sample rows, depths {4,6},
350 trees, 35-round early stop, RMSE, selected by validation RMSE. Both chose
depth 6 (val RMSE no_event 8.1176, event 8.1142).

## 6. Results (EXPLORATORY)

### General test — corrected v2 vs frozen v1, identical observations
Sanity check: **v2_no_event == v1_no_event exactly** (max diff 0.0) — the
correction only touches the event model, as it must.

| horizon | stratum | normal | no_event (v1=v2) | v1 event | v2 event | v2event−v2noevent | v2event−v1event |
|---|---|---:|---:|---:|---:|---:|---:|
| 30 | all | 8.108 | 4.727 | 4.789 | 4.790 | +0.063 | +0.001 |
| 30 | event | 7.878 | 4.806 | 4.918 | 4.908 | +0.102 | −0.010 |
| 60 | all | 8.094 | 5.490 | 5.505 | 5.518 | +0.027 | +0.012 |
| 120 | all | 8.093 | 6.376 | 6.366 | 6.361 | −0.014 | −0.005 |

The 2025-marathon correction is a tiny fraction of 5.2 M training rows, so general
test barely moves (differences ≤0.01 mph; event still slightly ≥ no_event).

### Marathon 2026 — speed MAE, identical targets (631 of 839 rows event-matched ≤1.5 km)

| horizon | normal | analogue | v1 no_event | v1 event | v2 no_event | v2 event |
|---|---:|---:|---:|---:|---:|---:|
| 30 | 9.504 | 8.291 | 5.284 | 5.560 | 5.284 | **5.335** |
| 60 | 9.716 | 8.388 | 6.112 | 6.327 | 6.112 | **6.086** |
| 120 | 9.789 | 8.216 | 7.288 | 7.568 | 7.288 | **7.207** |

- The corrected event model (**v2 event**) improved over the original event model
  (**v1 event**) at every horizon on the marathon (e.g. 7.207 vs 7.568 at 120).
- v2 event now **matches or slightly beats no_event at 60/120 min** (6.086 vs
  6.112; 7.207 vs 7.288) and nearly closes the gap at 30 (5.335 vs 5.284). So the
  geometry correction **removed most of the event-feature penalty on the marathon**
  and turned it marginally positive at longer horizons — but the effect is small.
- Recent-traffic models still dominate normal/analogue. "Lower MAE" = more accurate
  forecasts, **not** a traffic-speed reduction.

### Per-road deviation (covered window 08:00–14:45, h30; mph from normal)

| road | bins | actual dev | v1 event pred dev | v2 event pred dev |
|---|---:|---:|---:|---:|
| 4616226 | 3 | −43.60 | −38.07 | −37.32 |
| 4616329 | 28 | −3.49 | −2.46 | +0.63 |
| 4616220 | 7 | +1.49 | −2.07 | −2.12 |
| 4616332 | 28 | +6.52 | +2.48 | +3.08 |
| 4616257 | 28 | +7.30 | +3.34 | +4.41 |
| 4616318 | 28 | +13.25 | +7.14 | +8.66 |
| 4616271 | 28 | +15.23 | +9.31 | +10.30 |

Most monitored highways ran **faster** than normal in the window (positive
deviations); two ran slower (one on only 3 bins). v2 event's predicted deviations
move toward the actual (larger positive) on the faster roads vs v1, but still
under-shoot. Associations on adjacent OPEN highways, not the closed deck; closure
status unknown; not attributed to the marathon.

## Answers

- **Why absent originally?** The frozen matcher required a single-CEMS permit-area
  match; the race's multi-area CEMS string matched none, so it was dropped. Only
  its single-venue staging permits (Special Event) entered.
- **Now included?** Yes — 2,320 training examples across 17 roads
  (Brooklyn/Manhattan Gowanus/BQE/FDR + TBB/approach links), all in the train split.
- **Did corrected event info help?** General forecasts: no meaningful change
  (correction is a tiny data fraction; event still ~ no_event). Marathon: the
  corrected event model beat the original event model at all horizons and closed
  the event-vs-no-event gap, slightly helping at 60/120 min — a small, not
  decisive, improvement.
- **What remains uncertain?** One marathon per year ⇒ no generalization or
  significance; the 2025 Bronx splice is a ~0.5 km manual reconstruction; closure
  status unknown; mph/timezone are the inherited assumptions; the 2026 window is
  morning–early-afternoon only (export ends ~14:56); event-wide scheduled timing
  (not local passage/closure) is used.

## Limitations & proposed untouched evaluation
These are EXPLORATORY (already-inspected test + marathon). A genuinely untouched
confirmation would require a **later period not yet examined** — e.g. a future
NYC Marathon (Nov 2027) or post-2026-09-30 traffic once collected — held out
entirely from training, tuning, and inspection. That period has **not** been
validated here; it is only proposed.

## Files (`outputs/event_forecasting_v2_corrected/`)
`config.json`, `results/{no_event.cbm,event.cbm,tuning.csv,predictions.parquet,
*_importance.csv, correction_provenance.csv, general_comparison.csv,
marathon_comparison.csv, marathon_road_deviations.csv,
marathon_predictions_v2.parquet, eval_summary.json, v2_vs_v1_comparison.png}`.
Original experiment untouched.
