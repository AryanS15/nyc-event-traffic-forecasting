# Reference-leakage correction — forecast_v6_reference_fix

Narrow correction to forecast_v5: remove target self-contribution and
future-observation contribution from the historical-reference FEATURES used in
training. No retuning, no new families/datasets. v4, v5, final_verification and
all earlier outputs preserved. Nothing committed/pushed. Reproduce: `HANDOFF_v6.md`.

## Verified issue (scoped, not assumed)

From v5 code + `dataset_v5.parquet`:
- **Frozen reference** = median over all TRAIN ordinary-Sunday cells per
  (pair,window). For the **128,033 training-ordinary rows** this includes the
  row's OWN target day plus other same-training-year Sundays dated after it →
  self- and future-contribution. Train-marathon rows (15,584) are unaffected
  (frozen pool is ordinary-only).
- **Rolling reference** was pre-issue for 121,568 training rows but **fell back
  to the leaky frozen profile for 22,049 training rows**.
- **Validation/evaluation rows were NOT leaked**: the frozen pool is training-
  only, so val/eval references never contained their own or future-split
  observations. The 2,508 Marathon eval scores were therefore already clean —
  the leakage was confined to **training features** of models that used the
  frozen reference (directly, or via the rolling fallback).

**Affected models:** all 6 `frozen_*` v5 models (directly), and the 6 `rolling_*`
v5 models partially (via ~15% frozen-fallback training rows). Eval-only scoring
was valid, but the fitted models saw leaked training inputs, so they are retrained.

## 1. Correction

Rebuilt `ref_dur` / `ref_n` so that for EVERY row (train/val/eval) the reference
is the median over same-group cells with **date < issue time** (issue =
target_date − 1 day), across the full pre-issue history (chronological, 24h-ahead
consistent). Fallback levels pair → borough → window, **each pre-issue only**.
This excludes the target day and all later Sundays. Rows with no eligible
preceding history are marked `supported=False` and **excluded from fitting**
(never filled from own/future/val/eval data).

Distance features: v6 carries no completed-trip distance as an input (dropped in
v5 already). Count feature `ref_n` is now the prior-cell median trip count
(past-only). No target-derived category/zone summary uses the row's own/future
target.

## 2. Provenance (`results/provenance_v6.json`)

Contributor-level reconstruction. Across all 21,509 eval rows and 20k-row
samples of train/val: **0 self-contribution, 0 post-issue contribution, 0 train
rows pulling a val/eval cell**. Support (`results/reference_build_summary.json`):
183,772 supported, **2,051 unsupported (all training; excluded)**; 0 unsupported
in val/eval. All 2,508 Marathon eval cells remain supported.

## 3. Narrow rerun

Reused unchanged: target/units, 24h issue rule, year partitions
(train 2009–2017 / val 2018–2019 / eval 2021–2025), A/B/C feature sets,
v5-selected depths (CatBoost 6, XGBoost 4), seed 42, 400-iter budget, early
stopping on validation. Only reference features changed + unsupported training
rows dropped. Retrained the 6 CatBoost/XGBoost A/B/C models under the single
corrected reference. Unaffected/reusable: the v5 dataset rows, geography/calendar
/course features, and the eval cohort definition.

## 4. Reference correction vs sample removal

- **Sample change**: 2,051 training rows removed (1.4%); **eval cohort unchanged
  (2,508 cells)**, so no evaluation-eligibility change and no common-observation
  remap needed.
- **Controlled comparison** (`results/controlled_feature_comparison.json`):
  identical 141,566 retained training rows, CatBoost C, only the reference
  FEATURE swapped (v5 rolling vs v6 pre-issue). v6-ref MAE **1.507** vs v5-ref
  **1.452** → the leakage-free reference is **+0.055 min (+3.3 s) worse**. This
  isolates the feature correction: the v5 reference carried leaked signal that
  flattered training-time accuracy. (Row removal contributes little; it is 1.4%
  of rows and excluded from this controlled contrast.)

## 5. Final results — corrected pre-issue reference, Marathon-only, 5 races, 2,508 cells

Sign convention for contrasts: **negative = MAE reduction (improvement)**.

| Model/configuration | Races | Cells | MAE (min) | RMSE (min) | Reduction vs reference | vs v5 (min) |
|---|---:|---:|---:|---:|---:|---:|
| Reference baseline (pre-issue) | 5 | 2508 | 1.569 | 2.625 | — | −0.370 |
| Marathon analogue (event-aware) | 5 | 2508 | 1.528 | 2.571 | 0.041 (2.6%) | −0.143 |
| CatBoost A (calendar+history, incl. race-date calendar) | 5 | 2508 | 1.543 | 2.515 | 0.026 (1.7%) | +0.065 |
| CatBoost B (A + marathon flag) | 5 | 2508 | 1.550 | 2.565 | 0.019 (1.2%) | +0.073 |
| CatBoost C (B + course features) | 5 | 2508 | 1.507 | 2.485 | 0.062 (3.9%) | +0.075 |
| XGBoost A | 5 | 2508 | 1.820 | 3.019 | −0.251 | +0.011 |
| XGBoost B | 5 | 2508 | 1.820 | 3.019 | −0.251 | +0.011 |
| XGBoost C | 5 | 2508 | 1.936 | 3.289 | −0.367 | +0.118 |

Matched contrasts (year-cluster bootstrap, 5 races, 2000 reps, seed 42):

| family | A→B flag | B→C course | A→C total |
|---|---|---|---|
| CatBoost | +0.008 min (+0.5 s), CI [−0.001, 0.016] | **−0.043 min (−2.6 s), CI [−0.076, −0.005]** | −0.035 min (−2.1 s), CI [−0.062, −0.003] |
| XGBoost | 0.000, CI [0,0] | +0.116 min (+7.0 s), CI [0.093, 0.132] (worse) | +0.116 min (worse) |

Equal-year ≈ pooled (CatBoost C pooled 1.507, equal-year 1.490). These are
prediction-error reductions, not predicted added journey time.

### On-course cohort (advance-identifiable, scorable only; `results/oncourse_cohort_v6.json`)

| Cohort | Cells | Pairs | Races | MAE A | MAE C | C−A (min) | C−A (s) | 95% CI (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| On-course (min_course_rank==0) | 534 | 122 | 5 | 1.841 | 1.670 | −0.171 | −10.3 | [−0.259, −0.056] |

## Conclusions

1. **Which training features were affected?** The historical-reference features
   `ref_dur` and `ref_n` — specifically the frozen-profile values for the 128,033
   training-ordinary rows (self + future contribution) and the ~22,049 rolling
   rows that fell back to that profile. No other feature was target-derived.
2. **Does the corrected pipeline eliminate the leakage?** Yes — verified at the
   contributor level: 0 self-contribution, 0 post-issue, 0 val/eval-into-train,
   across train/val/eval. Unsupported rows are excluded, not back-filled.
3. **Did the small CatBoost course benefit persist?** **Yes.** B→C = −0.043 min
   (−2.6 s), CI [−0.076, −0.005] excludes zero; on advance-identifiable
   on-course pairs C−A = −0.171 min (−10.3 s), CI [−0.259, −0.056]. XGBoost still
   shows no benefit (worse). The Marathon flag still adds nothing over calendar
   (A→B ≈ 0).
4. **Correction vs sample removal?** The controlled same-rows comparison shows
   the feature correction alone makes training-time CatBoost C ~0.055 min worse
   (removing leaked signal); only 1.4% of training rows were removed and the eval
   cohort is unchanged, so sample removal is a minor contributor. The headline
   MAE rose ~0.07 min vs v5 primarily because v5's reference feature was leaky,
   not because of lost rows.
5. **Remaining limitations.** Five previously-explored evaluation races (wide
   year-cluster CIs); course exposure is zone-level under the 2026 route
   (approximate pre-2025); scoring support still depends on future completed-trip
   counts (retrospective cohort of 2,508 cells; advance-eligible-but-unscorable
   count not reconstructable); course benefit is small, CatBoost-only, and partly
   present on far pairs. **Not deployment-ready.**

A is NOT event-ignorant: it contains `month`, `day_of_month`, `is_first_sun_nov`,
which identify the scheduled race date; A→B measures only the explicit flag's
marginal value over that calendar signal.
