# Forecasting contract — zone-to-zone Marathon journey-duration (forecast_v4)

Declared BEFORE training or inspecting any new model result. Fixed for the
experiment. This is a separate zone-to-zone taxi experiment; all prior road-link
CBMA/CatBoost/XGBoost/SVR work is preserved.

## Unit of prediction
One row = (year, directed pickup→dropoff zone pair, departure-time window) on a
**Marathon Sunday**. Unique key: `(year, pu_zone, do_zone, window)`.

## Target and units
`y = median trip duration in MINUTES` for that directed pair in that departure
window on Marathon Sunday, computed from completed yellow-taxi trips that pass
the audited cleaning (`dur_valid`, `zone_matched`). This predicts the **typical
completed-taxi journey duration** for the pair/window — NOT an exact
address-to-address route ETA (zone endpoints vary within a zone).

Secondary target (diagnostics): `dev = y - reference`, the additional/reduced
minutes vs a declared historical normal-duration reference. Deviations are
**associations**, not proven causal Marathon effects.

## Forecast issue time and departure time
- **Departure time**: the Sunday race-window (07:00–17:00 local; a tighter
  race-morning 07:00–12:00 is also reported).
- **Issue time**: **24 hours before departure** — i.e. the forecast is issued on
  the Saturday before the race, using only information available by then.
  The Marathon date and course are **publicly scheduled far in advance**, so a
  "Marathon on Sunday" event flag and course-proximity attributes ARE available
  24 h ahead. No closure-time metadata is available, so exposure is zone-level
  proximity only (documented limitation; no closure schedule fabricated).

## Available features (prediction-time safe)
- pickup/dropoff zone IDs; borough; course-exposure class (on_course / ≤400 /
  ≤800 / ≤1600 m / far) under the 2026 route (approximate for pre-2025 years).
- departure window; `is_marathon` calendar flag (always 1 here — all rows are
  Marathon Sundays; see "beyond calendar" note).
- historical zone-pair duration summaries from the DECLARED reference
  (frozen-historical or operational-October; see below).
- historical trip-count and distance summaries available before issue time.
- event features (event-aware variants only): course-exposure class interacted
  with marathon, distance-to-course bucket, on-course indicator.

## Forbidden inputs (leakage)
- actual distance / completed duration of the trip being predicted;
- future observed demand, future traffic, realized weather;
- any statistic computed from EVALUATION-year targets;
- post-race November comparison days as an advance reference.

## Two references (declared, applied identically to all models/baselines)
1. **Frozen historical reference**: per (pu,do,window) median Marathon-Sunday
   duration AND per (pu,do,window) ordinary-October median, built from TRAINING
   years only. Fallbacks: pair→(pu borough,do borough,window)→window global.
2. **Operational reference**: for each evaluation year, the pair/window median
   over that year's PRE-RACE October Sundays (strictly before issue time),
   reconstructed by timestamp. Legitimate 24 h ahead; declared and applied to
   every model and baseline consistently.

Both settings are evaluated and never silently mixed.

## Geographic scope and minimum support
Directed pairs with ≥`MIN_TRIPS`=30 completed valid trips on the Marathon day
AND a usable reference (≥1 eligible control/ history cell). Zone-level only.

## Years
- Exclude 2012 (Sandy) and 2020 (COVID virtual) — no in-person race.
- **Train (fit models, profiles, preprocessing)**: 2009,2010,2011,2013,2014,
  2015,2016,2017 (8 races).
- **Validation (tuning, early stop, model selection)**: 2018, 2019 (2 races).
- **Evaluation (withheld from fitting)**: 2021,2022,2023,2024,2025 (5 races).
- Each race year carries its own control Sundays (event-year grouping). Because
  all years were previously explored descriptively, evaluation is a
  **retrospective evaluation on years withheld from model fitting**, NOT a
  pristine untouched test.

## Model-selection metric
Validation **MAE in minutes** (median target). Selection NEVER uses evaluation
years.

## Baselines and models (matched inputs/samples/budget)
1. Historical normal-duration baseline (reference prediction, no learning).
2. Historical Marathon analogue/adjustment (learned from earlier races only).
3. CatBoost no-event.
4. CatBoost event-aware.
5. XGBoost no-event / event-aware (resources permitting).
Event vs no-event variants share rows, non-event inputs, training samples,
seeds (42) and tuning budget. Feature lists, seeds, sample identities and configs
saved.

## "Beyond calendar" note
Every training/eval row is a Marathon Sunday, so a bare `is_marathon` flag is
constant and carries no information within this experiment. Event features add
value only if **course proximity / exposure class** (which pairs sit on or near
the course) predicts duration beyond pickup/dropoff identity and the historical
reference. The event-aware test is therefore: *does course-exposure geography
improve minutes-MAE over a model with the same zones + reference but no exposure
features?* We also include ordinary-October pair history so the model can learn
a pair's normal level; the event signal must beat that.

## Uncertainty
Resample evaluation race-years (and control days within year where used). With
only 5 evaluation races, year-level uncertainty is wide; reported, not hidden.
Do not treat thousands of pair observations as independent Marathons.

## Bounds
Predicted minutes clipped to [0.5, 180] for plausibility ONLY in diagnostics;
clip bounds are fixed a priori (not tuned on evaluation data). Unclipped
predictions retained for diagnostics.
