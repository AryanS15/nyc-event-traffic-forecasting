# Corrected forecasting contract — forecast_v5

Written BEFORE rerunning models. Corrects three v4 issues (see
`results/v4_audit.json`): (1) v4 "no-event" contained `is_marathon`;
(2) v4 operational reference leaked for ordinary-October rows (self + later
Sundays); (3) "longer" stratum is retrospective. Prior results preserved; new
work under `forecast_v5/`. No commit/push.

## Target, unit, units
- Unit = (year, directed pu→do zone pair, departure window, target_date).
- Target y = that day's **median trip duration in MINUTES** for the pair/window,
  from `dur_valid & zone_matched` trips, requiring ≥ MIN_TRIPS=30.
- Predicts typical completed-taxi journey duration for the pair/window, NOT an
  address-to-address ETA.

## Issue and departure times
- Departure = the Sunday race window (07:00–17:00; morning 07:00–12:00 also run).
- Issue = **24 h before departure** (the preceding Saturday). The Marathon
  date/course are publicly scheduled, so an event flag + course proximity are
  available in advance; NO closure-time metadata exists (zone proximity only).

## Three matched feature configurations
- **A — no event information**: pu_zone, do_zone, pu_boro, do_boro, window,
  month, day_of_month, is_first_sunday_of_november(calendar, NOT labelled event),
  ref_dur, ref_n. **No** is_marathon, no course features, no event timing.
- **B — Marathon flag only**: A + `is_marathon` (0/1). No other event feature.
- **C — flag + course**: B + course-exposure features (pu_exp, do_exp,
  on_course flags, course_pair, min_course_rank, min_dist_course_m) + marathon×
  course interaction.
Identical rows, non-event features, samples, seed=42, tuning budget across A/B/C.
The shared historical reference contains **no Marathon-specific adjustment**.
The historical Marathon analogue is a **separate, event-aware baseline**.

Note on redundancy: A retains ordinary calendar features. The first Sunday of
November coincides with race day, so a flexible learner could in principle infer
race day from calendar. We therefore interpret B−A as the added value of an
EXPLICIT flag over calendar, and discuss this redundancy.

## References (leakage-safe; applied identically to A/B/C and baselines)
- **frozen_train**: per (pu,do,window) median duration from TRAINING years'
  ordinary Sundays only (fallbacks: borough-pair→window). Fixed; never uses
  validation/eval observations.
- **operational_rolling**: for each row, the pair/window median over ONLY the
  Sundays strictly BEFORE that row's issue time within the same season
  (October ± earlier November Sundays that precede issue). The target day NEVER
  contributes to its own reference; later Sundays NEVER contribute to earlier
  rows. If a row has <1 eligible prior Sunday cell, fall back to frozen_train
  (documented); never invent earlier history.
- November race-day rows legitimately use the full October control set (all
  precede the Saturday issue). Frozen (training-only) vs rolling (operational)
  references are reported separately and never mixed silently.

## Years / partitions (chronological, event-year grouped; reuse v4 where valid)
- Exclude 2012 (Sandy) and 2020 (COVID virtual).
- Train 2009,2010,2011,2013,2014,2015,2016,2017; Val 2018,2019;
  Eval 2021,2022,2023,2024,2025. Each race year carries its own control Sundays.
- Retrospective evaluation on years WITHHELD FROM FITTING (all years already
  explored), not a pristine untouched test.

## Event/control design (entanglement fix)
v4 used October (ordinary) vs November (marathon), so month⇄event were entangled.
v5 ADDS eligible **ordinary November Sundays** (non-first Sundays) as non-marathon
training/val/eval examples, so is_marathon varies WITHIN November too. All their
features stay issue-time-safe (rolling reference uses only prior Sundays).

## Support / eligibility
Cell kept if ≥30 valid trips. Eligibility uses only the cell's own trip count
(not future outcomes). Models compared on IDENTICAL rows within v5; a
common-with-v4 comparison is also reported to separate sample-composition change
from leakage/feature-definition change.

## Metric, selection, budget, uncertainty, bounds
- Minutes MAE; selection = validation MAE; CatBoost depth{4,6}, 400 iters, MAE
  loss, early stop on val; matched XGBoost. Eval accuracy never used for
  selection.
- Uncertainty = resample the (few) evaluation race-years; report wide CIs.
- Predictions clipped [0.5,180] for diagnostics only (bounds fixed a priori).

## Primary headline cohort
**Marathon-only eval cells** (the quantity of interest), reported explicitly;
ordinary-period performance reported separately. Every headline states its
cohort.
