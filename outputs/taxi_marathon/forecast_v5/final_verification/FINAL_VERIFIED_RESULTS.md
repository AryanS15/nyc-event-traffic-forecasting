# Final verification — forecast_v5

Focused review of `outputs/taxi_marathon/forecast_v5/`. No retraining, no new
experiment, no tuning. v4, v5 and earlier outputs preserved; this review lives in
`forecast_v5/final_verification/`. Nothing committed or pushed. Reproduce:
`scripts/verify.py` then `scripts/metrics_final.py`.

## Declared primary setting
Rolling (operational) reference; **Marathon-only** evaluation cohort; CatBoost is
the headline family (XGBoost shown for completeness). 5 evaluation races
(2021–2025), 2,508 forecast cells, 648 directed zone pairs.

## 1. Reference provenance — verified by reconstructing contributors
(`results/reference_provenance.json`)

- **Rolling reference**: reconstructed every row's contributing source cells from
  the same (year, pair, window) and the `date < issue_time` rule. Across all
  **185,823 rows**: **0 self-contribution violations, 0 future-contribution
  violations** (not inferred from "reference ≠ target"). 30,135 rows fall back to
  the frozen profile; of the 2,508 eval-marathon cells, **2,149 use a genuine
  rolling-prior reference and 359 fall back to the training-only frozen profile**
  (both pre-issue safe).
- **Frozen reference** (`results/eligibility_audit.json` + provenance): pooled
  over TRAIN ordinary Sundays. **Disclosure:** for the 128,033 training ordinary
  rows this profile includes their own day and other same-training-year Sundays
  dated after them (in-training self/future contribution). For validation and
  evaluation rows the frozen profile is **training-only** (no self, no future) and
  is a valid pre-issue profile. The reference enters as a *feature*, not a target,
  so the in-training contribution is a disclosed modelling choice, not a scoring
  leak.
- **Marathon analogue**: learned only from training `is_marathon==1` rows
  (permissible historical races); applied to eval via ref×ratio. No future/eval
  races used.

## 2. Eligibility — advance vs retrospective (`results/eligibility_audit.json`)

The `MIN_TRIPS≥30` rule applies to the **target day's own completed trips**, so it
is **retrospective scoring support, not advance eligibility** (trip count is
unknown at issue time). Every saved eval cell already passed this filter, so the
results describe the **retrospectively-supported cohort of 2,508 cells**. The
number of advance-eligible-but-unscorable pairs **cannot be reconstructed from
saved artifacts** (it needs the full pair universe crossed with issue-time
reference availability). **Conclusions are therefore limited to the scorable
cohort**; no targets were fabricated for missing cells.

## 3. v4→v5 changes and attribution (`results/v4_v5_changes.json`)

Changed together between v4 and v5: (a) reference construction (leaky all-October
→ strict rolling); (b) event-feature definition (v4 "no-event" *contained*
`is_marathon`; v5 splits A/B/C); (c) added ordinary-November training rows;
(d) larger sample. Hyperparameters unchanged. **The saved common-key comparison
matches evaluation targets but not training inputs/features, so it does NOT
isolate the leakage fix as the cause of any v4→v5 metric change.** Attribution is
reported as **unresolved** (no new ablation per instructions). The earlier v5
claim that the change was "the reference leakage fix" is therefore **corrected to
unresolved attribution**.

## 4. Metrics, selection, uncertainty — recomputed from saved predictions

- Cohort behind every headline: **Marathon-only, rolling reference** (stated).
  v4's 1.42 was likewise Marathon-only.
- Selection: validation MAE (minutes); eval never used (`selection_verification.json`).
- Uncertainty: bootstrap over the **5 evaluation race-years** (cluster = race
  year), 2,000 resamples, seed 42. With only 5 clusters, intervals are wide and a
  single race can move them.
- Equal-year vs pooled agree closely (CatBoost C: pooled 1.432, equal-year 1.409).

**Disclosure on configuration A:** A is *not* ignorant of the event. It contains
calendar features `month`, `day_of_month` and `is_first_sun_nov`, which pinpoint
the scheduled race date. A→B therefore tests only whether an **explicit**
`is_marathon` flag adds anything over calendar variables that already encode the
date.

## FINAL RESULTS TABLE
Primary setting: rolling reference, Marathon-only cohort, 5 races, 2,508 cells.
Sign convention for contrasts: **negative = MAE reduction (improvement)**.

| Model/configuration | Eval races | Cells | MAE (min) | RMSE (min) | MAE reduction vs reference | MAE diff vs matched config |
|---|---:|---:|---:|---:|---:|---|
| Reference baseline (rolling) | 5 | 2508 | 1.938 | 2.989 | — | — |
| Marathon analogue (event-aware) | 5 | 2508 | 1.672 | 2.700 | 0.267 min (13.8%) | — |
| CatBoost A (calendar+history, incl. `is_first_sun_nov`) | 5 | 2508 | 1.478 | 2.435 | 0.461 min (23.8%) | — |
| CatBoost B (A + marathon flag) | 5 | 2508 | 1.477 | 2.409 | 0.461 min (23.8%) | B−A −0.0005 min (−0.03 s), CI [−0.012, 0.010] |
| CatBoost C (B + course features) | 5 | 2508 | 1.432 | 2.349 | 0.506 min (26.1%) | C−B −0.045 min (−2.70 s), CI [−0.069, −0.026]; C−A −0.046 min (−2.73 s), CI [−0.066, −0.021] |
| XGBoost A | 5 | 2508 | 1.809 | 2.870 | 0.129 min (6.7%) | — |
| XGBoost B | 5 | 2508 | 1.809 | 2.870 | 0.129 min (6.7%) | B−A 0.000 min, CI [0, 0] |
| XGBoost C | 5 | 2508 | 1.819 | 2.897 | 0.120 min (6.2%) | C−B +0.009 min (+0.55 s), CI [0.001, 0.016] (worse); C−A +0.009 min |

These are reductions in **prediction error (MAE)**, not predicted additional
journey time.

### Supporting table — advance-identifiable on-course cohort (`results/oncourse_cohort.json`)
Pairs flagged on-course from issue-time geography (min_course_rank==0).

| Cohort | Cells | Pairs | Races | MAE A (min) | MAE C (min) | C−A (min) | C−A (sec) | 95% CI (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| On-course pairs | 534 | 122 | 5 | 1.789 | 1.691 | −0.098 | −5.9 | [−0.175, −0.004] |

The on-course gain barely excludes zero and the whole-cohort course gain also
appears on far pairs in v5 diagnostics, so part of it is general model
improvement, not a pure course effect.

## Corrected wording
- "reference rarely equals target ⇒ safe" → replaced with direct contributor
  reconstruction (0 violations).
- "MIN_TRIPS is advance eligibility" → corrected to **retrospective scoring
  support**; cohort limited accordingly.
- "the v4→v5 change was caused by the leakage fix" → corrected to **unresolved
  attribution** (reference, features and training data all changed).
- "A has no event knowledge" → corrected: **A contains calendar variables that
  identify the scheduled race date.**

## Presentation-ready conclusion

**What does this experiment establish about the added forecasting value of
Marathon information?** On a retrospectively-supported cohort of 2,508
Marathon-Sunday zone-pair forecasts across five previously-explored races, a
model built from pickup/drop-off zones, calendar and a leakage-safe historical
duration reference predicts typical journey duration to about 1.48-minute MAE,
roughly 24% better than the reference baseline. Adding an explicit "it is a
Marathon" flag changes error by essentially zero (−0.03 seconds; CI spans zero),
because the calendar features already identify the first-Sunday-of-November race
date. Adding course-proximity geography gives a small, model-dependent
improvement for CatBoost only — about 2.7 seconds of MAE (0.045 min; 95% CI
[−0.069, −0.026] min), ~3% of error, and slightly larger (~5.9 s) on
advance-identifiable on-course pairs — while XGBoost shows no benefit. So
scheduled Marathon *timing* adds nothing beyond the calendar, and Marathon
*geography* adds at most a few seconds of error reduction for one model family.
Given five evaluation races, previously-explored years, approximate historical
course geometry, and a cohort limited to pairs with enough completed trips to
score, this is suggestive evidence of a small geographic signal, **not** a
deployment-ready delay forecaster.

No material scoring error was confirmed (eval references are prediction-time
safe); the corrections above are to wording and attribution, applied here without
retraining. The in-training frozen-reference contribution and the retrospective
support filter are disclosed rather than silently endorsed.
