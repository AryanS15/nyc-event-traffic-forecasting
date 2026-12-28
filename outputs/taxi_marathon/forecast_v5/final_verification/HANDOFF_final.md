# HANDOFF — forecast_v5 final verification

Focused review under `outputs/taxi_marathon/forecast_v5/final_verification/`.
No retraining/tuning. v4, v5, and all earlier project outputs UNTOUCHED. Nothing
committed/pushed.

## Reproduce
```sh
cd outputs/taxi_marathon/forecast_v5/final_verification/scripts
python3 verify.py          # reference provenance + eligibility (reads dataset_v5 + scripts)
python3 metrics_final.py    # recompute metrics, contrasts, final table, v4->v5 changes
```
Reads only saved v5 artifacts (dataset_v5.parquet, pred_rolling.parquet,
models/selection_rolling.json, feature_lists_v5.json). Writes to ../results/ and
FINAL_VERIFIED_RESULTS.md.

## Outputs (results/)
- reference_provenance.json      (0 rolling self/future violations; frozen disclosure)
- eligibility_audit.json         (MIN_TRIPS = retrospective scoring support)
- final_results_table.csv        (primary: rolling ref, Marathon-only, 5 races)
- matched_contrasts.csv          (A->B, B->C, A->C; sign: negative=improvement; CIs)
- oncourse_cohort.json           (advance-identifiable on-course pairs)
- equal_vs_pooled.json, selection_verification.json, v4_v5_changes.json
Report: FINAL_VERIFIED_RESULTS.md

## Verified bottom line
- Rolling reference is prediction-time safe for ALL rows (0 violations, reconstructed).
- Frozen reference: training rows self-contribute (disclosed, feature not target);
  val/eval use training-only.
- MIN_TRIPS>=30 is retrospective scoring support -> conclusions limited to the
  2,508 scorable Marathon cells; advance-eligible-but-unscorable count not
  reconstructable from saved artifacts.
- CatBoost: A 1.478 / B 1.477 / C 1.432 min MAE. Flag adds ~0 (CI spans 0);
  course adds -0.045 min (-2.7 s), CI [-0.069,-0.026]. XGBoost: no benefit.
- v4->v5 metric change NOT attributable to the leakage fix alone (reference,
  features, training data all changed) -> unresolved attribution.

## Corrected wording (in FINAL_VERIFIED_RESULTS.md)
leakage "rarely equals target" -> direct reconstruction; MIN_TRIPS advance ->
retrospective; v4->v5 "caused by leakage fix" -> unresolved; "A has no event
knowledge" -> A has calendar race-date signal.

## Unresolved blockers (not fixable without new data / runs, out of scope here)
1. Advance-eligible-but-unscorable cell count needs the full pair universe x
   issue-time reference availability (not in saved artifacts).
2. Clean v4->v5 attribution needs a controlled ablation (explicitly not run).
3. Deployment claim needs a genuinely unseen year, closure-time metadata, and
   more race replicates (only 5).
No material scoring error found; corrections are wording/attribution only.
```
