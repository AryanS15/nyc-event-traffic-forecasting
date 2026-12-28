# HANDOFF — forecast_v4 (leakage-safe zone-to-zone duration forecast)

Separate experiment under `outputs/taxi_marathon/forecast_v4/`. Reuses audited
harmonized Sunday extracts read-only. All prior work preserved. No models from
earlier phases touched. Nothing committed/pushed.

## Reproduce (in order)
```sh
cd outputs/taxi_marathon/forecast_v4/scripts
python3 s1_consistency_checks.py   # Lenox Hill + Oct-vs-Nov paired checks
python3 s1b_correction_notes.py    # correction log
python3 s2_build_dataset.py        # leakage-safe dataset + chronological split
python3 s3_train_eval.py           # baselines + CatBoost/XGBoost (no-event/event), 2 references (~1-2 min)
python3 s4_evaluate.py             # minutes MAE/RMSE, strata, event-minus-noevent, year-cluster CI
python3 s5_demo_plots.py           # demo examples + plots
python3 s6_manifest.py             # input manifest + artifact index
```
Config: `cfg4.py` (paths, dates, split TRAIN 2009-17 / VAL 2018-19 / EVAL
2021-25, MIN_TRIPS=30, windows, seed 42). Contract: `FORECAST_CONTRACT.md`.

## Key outputs (results/)
- s1_lenox_hill.json, s1_oct_vs_nov_paired.json, s1_oct_vs_nov_pairs.csv, s1_correction_log.json
- dataset.parquet, dataset_summary.json  (107,009 rows; keys unique)
- predictions_frozen.parquet, predictions_operational.parquet
- metrics_overall.csv, metrics_per_year.csv, metrics_strata.csv
- event_minus_noevent.csv, bootstrap_ci.json
- demo_examples.json, input_manifest.json
models/: {frozen,operational}_{cat,xgb}_{noevent,event}.{cbm,json}, selection_*.json, feature_lists.json
figures/: mae_frozen.png, mae_operational.png, event_by_changesign.png

## Answer
Scheduled Marathon info (course-exposure features) does NOT improve advance
zone-to-zone duration forecasts on net. Best model = CatBoost no-event with a
24h-ahead operational October reference: 1.42 min MAE, ~25% below the reference
baseline. Event-minus-no-event MAE >=0 (operational CatBoost +0.045 min, CI
[0.029,0.059]); event helps only on "got longer" pairs, hurts on "got shorter".
Driven by historical/current level, not the event flag.

## Cautions
- Only 5 eval races -> wide year-cluster CIs; one race can move them.
- Exposure is zone-level proximity under the 2026 route (approximate pre-2025);
  no closure schedule exists.
- "Longer/shorter", not "faster/slower" (no speed measure).
- Prediction-time boundary: completed duration/distance are targets/diagnostics
  only, never inputs. Operational ref uses only pre-issue October data.
- Retrospective evaluation on withheld years, not a pristine untouched test.
```
