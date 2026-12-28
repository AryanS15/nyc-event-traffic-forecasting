# HANDOFF — forecast_v6_reference_fix

Narrow correction: leakage-free historical-reference features. v4, v5,
final_verification and earlier outputs UNTOUCHED. No commit/push. No retuning.

## Reproduce (in order)
```sh
cd outputs/taxi_marathon/forecast_v6_reference_fix/scripts
python3 build_refs_v6.py          # rebuild ref_dur/ref_n pre-issue only (~4 min)
python3 verify_provenance_v6.py   # contributor-level leakage check (~1 min)
python3 train_eval_v6.py          # retrain A/B/C CatBoost+XGBoost + controlled comparison (~2-3 min)
python3 final_metrics_v6.py       # final table, contrasts, on-course cohort
```
`cfg6.py` reuses v5 settings (partitions, A/B/C, depths 6/4, seed 42).
Reads v5 dataset + audited Sunday extracts read-only.

## Outputs (results/)
- dataset_v6.parquet, reference_build_summary.json
- provenance_v6.json   (0 self / 0 post-issue / 0 train<-val/eval)
- train_keys_v6.csv, eval_keys_v6.csv (sample identities)
- controlled_feature_comparison.json (v5-ref vs v6-ref, identical rows)
- final_results_table_v6.csv, contrasts_v6.csv, equal_vs_pooled_v6.json
- oncourse_cohort_v6.json, pred_v6.parquet
models/: v6_{cat,xgb}_{A_noevent,B_flag,C_flag_course}.{cbm,json} + 2 controlled models
Report: FINDINGS_v6.md

## Bottom line
- Leakage was in TRAINING reference features (frozen self/future contribution);
  the 2,508 eval scores were already clean. Affected models retrained.
- Corrected refs: 0 self/post-issue/cross-split contribution (verified);
  2,051 training rows unsupported -> excluded; eval cohort unchanged (2,508).
- Course benefit PERSISTS: CatBoost B->C -0.043 min (-2.6 s), CI [-0.076,-0.005];
  on-course cohort C-A -0.171 min (-10.3 s), CI [-0.259,-0.056]. Flag A->B ~= 0.
  XGBoost no benefit.
- Controlled same-rows test: leakage-free reference is +0.055 min worse in
  training -> v5 reference carried leaked signal; headline MAE rose ~0.07 min vs
  v5 mostly from the reference fix, not row removal (1.4%).

## Limitations / blockers (unchanged, documented)
5 explored eval races (wide CIs); zone-level exposure under 2026 route
(approximate pre-2025); scoring support needs future trip counts (retrospective
2,508-cell cohort; advance-eligible-unscorable count not reconstructable). Not
deployment-ready. No historical observations manufactured; prediction-time rule
not relaxed.
```
