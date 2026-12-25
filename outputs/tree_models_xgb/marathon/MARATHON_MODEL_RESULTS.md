> **SUPERSEDED (final audit, session 12).** The marathon `event`-variant
> numbers in this file were produced with three defects in
> `scripts/tree_marathon_case.py`: the in_window year-1900 datetime bug (the
> marathon was never encoded), a wrong no-event sentinel (`''`/`9e9` vs
> train.py `'none'`/`2000`), and duration in hours instead of minutes; plus 8
> DST-crossing rows (839 vs 831). `no_event`, `normal`, and analogue numbers
> here remain valid. For definitive, corrected results see
> `outputs/final_results_audit/FINAL_RESULTS.md`.

# 2026 NYC Marathon — CatBoost/XGBoost case-study results (extracted)

Exact results read from the completed tree experiment. No model was retrained, no
setting changed, no prior result overwritten. EXPLORATORY retrospective case: the
2026-11-01 data was already inspected; one event establishes no generalization.

## Sources & calculation

- Predictions: `outputs/tree_models_xgb/marathon/marathon_predictions.parquet`
  (produced by `scripts/tree_marathon_case.py`; CatBoost reused from
  `outputs/event_forecasting/results/*.cbm`, XGBoost from
  `outputs/tree_models_xgb/results/*.json`).
- Metrics table: `marathon_model_results.csv`; per-road window:
  `marathon_road_deviations.csv` (both via `scripts/marathon_results_extract.py`).
- Each row = one (road, issue_local, target_local, horizon) on 2026-11-01.
  `actual` = observed 15-min speed; `normal` = training-only road/dow/slot median
  reference; predictions are in **speed** space; MAE/RMSE are |pred−actual| /
  sqrt(mean sq) in mph. `% vs normal` = 100·(MAE_normal − MAE_model)/MAE_normal
  (positive = more accurate than normal). `event − no_event` = MAE difference
  within a family (positive = event-aware worse).
- **Identical observations:** all 7 models are present on all 839 rows, so the
  common-observation set equals the full set (300/284/255 at 30/60/120). No
  subsetting was needed; this is marathon-only, not mixed with the general test.
- **CBMA: not available** for the marathon. The CatBoost experiment's CBMA
  baseline exists only on its general test set (targets end 2026-10-01), not on
  2026-11-01; it is listed N/A rather than fabricated.

## Results table (marathon-only, identical observations)

| Horizon | Model/variant | n forecasts | n roads | MAE (mph) | RMSE (mph) | % vs normal (MAE) | event − no_event MAE |
|---|---|---:|---:|---:|---:|---:|---:|
| 30 | normal speed | 300 | 8 | 9.504 | 13.004 | 0.0 | |
| 30 | CBMA | 300 | 8 | N/A | N/A | N/A | (not available 2026-11-01) |
| 30 | historical analogue | 300 | 8 | 8.291 | 11.792 | +12.76 | |
| 30 | CatBoost no-event | 300 | 8 | **5.284** | 7.404 | **+44.41** | |
| 30 | CatBoost event-aware | 300 | 8 | 5.560 | 7.600 | +41.50 | +0.277 (worse) |
| 30 | XGBoost no-event | 300 | 8 | 6.095 | 8.435 | +35.87 | |
| 30 | XGBoost event-aware | 300 | 8 | 6.587 | 8.961 | +30.69 | +0.493 (worse) |
| 60 | normal speed | 284 | 8 | 9.716 | 13.205 | 0.0 | |
| 60 | CBMA | 284 | 8 | N/A | N/A | N/A | (not available) |
| 60 | historical analogue | 284 | 8 | 8.388 | 12.041 | +13.67 | |
| 60 | CatBoost no-event | 284 | 8 | **6.112** | 8.291 | **+37.10** | |
| 60 | CatBoost event-aware | 284 | 8 | 6.327 | 8.457 | +34.88 | +0.216 (worse) |
| 60 | XGBoost no-event | 284 | 8 | 6.657 | 9.011 | +31.49 | |
| 60 | XGBoost event-aware | 284 | 8 | 7.032 | 9.416 | +27.63 | +0.376 (worse) |
| 120 | normal speed | 255 | 8 | 9.789 | 12.964 | 0.0 | |
| 120 | CBMA | 255 | 8 | N/A | N/A | N/A | (not available) |
| 120 | historical analogue | 255 | 8 | 8.216 | 11.818 | +16.07 | |
| 120 | CatBoost no-event | 255 | 8 | **7.288** | 9.583 | **+25.55** | |
| 120 | CatBoost event-aware | 255 | 8 | 7.568 | 9.816 | +22.69 | +0.279 (worse) |
| 120 | XGBoost no-event | 255 | 8 | 7.498 | 10.015 | +23.40 | |
| 120 | XGBoost event-aware | 255 | 8 | 7.569 | 10.086 | +22.68 | +0.071 (worse) |

Roads = the 8 geography/coverage-eligible Gowanus/BQE/FDR links (Brooklyn/
Manhattan), selected before inspecting errors. All are within the frozen 1.5 km
rule of the official 2026 route, so event-aware variants received real marathon
features. These are monitored OPEN highways near the course, **not** the closed
race deck; closure status is unknown and not asserted.

## 1. Prediction accuracy — how well did CatBoost forecast marathon-day speeds?

CatBoost (no-event) is the most accurate model on marathon day: speed MAE **5.28
mph at 30 min, 6.11 at 60, 7.29 at 120** — i.e. **44.4% / 37.1% / 25.6% lower
forecast error than the normal-speed reference** at the three horizons (RMSE 7.40
/ 8.29 / 9.58). Accuracy decreases with horizon, as expected when the recent-
traffic signal (speeds observed up to issue time) ages. XGBoost is second
(MAE 6.09 / 6.66 / 7.50). Both tree families beat the historical analogue (8.29 /
8.39 / 8.22), which uses no recent traffic. "Lower MAE" means **more accurate
forecasts**, not slower or faster traffic.

## 2. Event information — did marathon features help or hurt?

**Hurt, slightly, at every horizon, in both families.** Event-aware minus no-event
MAE is positive throughout: CatBoost +0.277 / +0.216 / +0.279 mph; XGBoost +0.493
/ +0.376 / +0.071 mph (30/60/120). Adding the matched marathon features (category,
distance, scheduled relative time, duration) did not improve marathon-day
forecasts and marginally worsened them — consistent with the general-test finding
that event features did not help these tree models. No causal claim; associations
only.

## 3. Predicted speed changes per road — covered race window (08:00–14:45 local, horizon 30)

Mean actual, normal reference, and CatBoost (no-event) predicted speeds, with
actual and predicted deviations from normal (mph). Increases and decreases both
shown. Source: `marathon_road_deviations.csv`.

| Road | window bins | mean actual | mean normal | CatBoost pred | actual dev | CatBoost pred dev | direction |
|---|---:|---:|---:|---:|---:|---:|---|
| 4616226 | 3 | 3.10 | 46.70 | 7.17 | **−43.60** | −39.53 | slower (sparse: 3 bins) |
| 4616329 | 28 | 25.70 | 29.20 | 27.20 | −3.49 | −2.00 | slower |
| 4616220 | 7 | 48.51 | 47.01 | 45.18 | +1.49 | −1.83 | faster |
| 4616332 | 28 | 44.68 | 38.16 | 41.26 | +6.52 | +3.09 | faster |
| 4616257 | 28 | 38.13 | 30.83 | 34.59 | +7.30 | +3.76 | faster |
| 4616318 | 28 | 49.74 | 36.49 | 44.99 | +13.25 | +8.50 | faster |
| 4616271 | 28 | 38.57 | 23.34 | 33.38 | +15.23 | +10.04 | faster |

Reading: during the covered window, **most of these monitored highways ran FASTER
than their historical normal** (positive deviations on 5 of 7 roads), two ran
slower (one on only 3 observed bins). CatBoost's predicted deviations move in the
same direction as the actual on 6 of 7 roads but are smaller in magnitude (it
partially tracks, under-shoots the extremes). Do **not** read these as marathon-
caused: these are adjacent open highways (not the closed course), closure status
is unknown, Sunday free-flow and other factors are not separated, and the window
is partial-day (data ends ~14:56 local, so afternoon/evening is uncovered).

## Limitations

- Exploratory & retrospective; 2026-11-01 already inspected; one marathon is not
  generalization and supports no event-level significance.
- Partial-day coverage: 2026 export ends ~14:56 local → window truncated to
  ≤14:45; afternoon/evening not evaluated.
- Closure status unknown; deviations are associations, not causal effects;
  monitored OPEN highways, not the race deck.
- Road 4616226's window has only 3 observed bins — its −43.6 mph figure is a
  thin-sample observation, not a stable estimate.
- Trees were not trained on the corrected marathon route geometry (documented in
  TREE_MODELS_REPORT.md); incorporating it would be a separate versioned rebuild.
