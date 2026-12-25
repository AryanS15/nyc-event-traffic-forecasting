# HANDOFF — forecast_v5 (audit & correction of forecast_v4)

Separate work under `outputs/taxi_marathon/forecast_v5/`. Reuses audited Sunday
extracts read-only. forecast_v4 and all earlier phases UNTOUCHED. No commit/push.

## Reproduce (in order)
```sh
cd outputs/taxi_marathon/forecast_v5/scripts
python3 audit_v4.py         # verify 3 concerns from v4 code/artifacts -> v4_audit.json
python3 build_v5.py         # leakage-safe dataset + ordinary-Nov rows (~1 min)
python3 train_v5.py         # A/B/C x {frozen,rolling} x {CatBoost,XGBoost} (~3-4 min)
python3 eval_v5.py          # minutes MAE, A/B/C contrasts, cohorts, common-vs-v4
python3 strata_and_demo.py  # retrospective vs issue-time-identifiable + demo + plot
```
Config `cfg5.py`; contract `CONTRACT_v5.md`.

## Key outputs (results/)
- v4_audit.json, v4_reference_leakage_rows.csv  (feature + leakage audit)
- dataset_v5.parquet, dataset_v5_summary.json   (185,823 rows; keys unique)
- pred_frozen.parquet, pred_rolling.parquet
- metrics_overall_v5.csv, contrasts_ABC.csv, equal_year_v5.json, strata_course_v5.csv
- strata_retrospective.csv, cohort_issuetime_identifiable.csv
- common_vs_v4.json, demo_v5.json
models/: {frozen,rolling}_{cat,xgb}_{A_noevent,B_flag,C_flag_course}.{cbm,json},
         selection_*.json, feature_lists_v5.json
figures/: abc_catboost_rolling.png

## Bottom line
- v4 "no-event" secretly included is_marathon -> it measured course-vs-(flag+ref).
- v4 operational reference leaked for ORDINARY-October rows (self + later Sundays);
  November Marathon EVAL targets were safe. v5 uses a strict rolling reference.
- Corrected A/B/C (CatBoost, rolling, Marathon cohort):
  A 1.478, B 1.477, C 1.432 min MAE.
  B-A (flag) ~= 0 [CI -0.012,0.010]; C-B (course) -0.045 [-0.069,-0.026];
  C-A (total) -0.046 [-0.066,-0.021]. XGBoost: no benefit.
- Marathon FLAG adds nothing over calendar; COURSE geography adds a small,
  CatBoost-only, CI-excludes-0 improvement (~3% of MAE). Not robust across
  families. Needs a genuinely unseen year + closure metadata before any claim.

## Cautions
- 5 eval race-years only -> wide CIs; one race moves them.
- Course effect small and XGBoost-negative; also appears on 'far' pairs ->
  partly general, not purely course. Hypothesis, not established mechanism.
- Exposure zone-level under 2026 route (approximate pre-2025); no closure schedule.
- Prediction-time boundary kept: completed duration/distance are targets only;
  rolling reference uses strictly prior Sundays. Retrospective eval on withheld
  years, not a pristine test.
```
