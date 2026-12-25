# Leakage-safe zone-to-zone Marathon journey-duration forecast — forecast_v4

Separate zone-to-zone taxi experiment under `outputs/taxi_marathon/forecast_v4/`.
Prior work (road-link CBMA/CatBoost/XGBoost/SVR; taxi original/audit_v2/
october_controls_v3) preserved. No commit/push. Contract in
`FORECAST_CONTRACT.md` (written before modeling). Reproduce: `HANDOFF_forecast.md`.

## Headline answer

**Does scheduled Marathon information improve advance zone-to-zone journey-
duration forecasts beyond historical patterns?**

**No, not on net — the finding is negative/mixed.** Adding course-exposure event
features to a model that already has pickup/dropoff zones, departure window and a
historical duration reference does **not** reduce minutes-MAE on the withheld
races; it is slightly WORSE overall (CatBoost operational: +0.045 min,
95% CI [0.029, 0.059], excludes 0). Event features help **only** on the subset
of pairs whose durations actually increased, and hurt on pairs that got shorter,
netting out to no gain. The strong, reproducible result is that a **24-hour-ahead
operational reference** (that year's pre-race October medians) plus a plain
CatBoost cuts error ~25% below the reference baseline — but that gain comes from
historical/current-level patterns, **not** from the Marathon event flag.

## 1. Consistency checks resolved (correction log: `results/s1_correction_log.json`)

- **Lenox Hill 2023 W→E, canonical MIN_TRIPS=30**: the Oct-22 control has n=29 <30
  and is excluded. **Primary (3 eligible Oct controls)**: baseline 4.58 min,
  marathon 14.88 min (n=113), **+10.30 min, +224.7%**, distance 1.70 vs 0.72 mi.
  All-4-days sensitivity: +226.5% (kept separate). The v3 report's +226.7% used
  the ineligible day; corrected here (minor).
- **October vs November reference, identical common pairs (n=13,083)**:
  - difference of aggregate medians = **−0.42 pp** (−7.97 vs −7.54);
  - median of paired per-pair differences = **−0.27 pp** (this is the value v3
    reported; label clarified — it is the paired median, not the difference of
    medians).
  - The small central tendency **hides large per-pair dispersion**: paired-change
    IQR [−5.69, +3.90] pp, |change|>5 pp for **48%** of pairs, >10 pp for 21%,
    estimated direction flips for 7.9%. Aggregate conclusion (baseline choice
    barely moves the median) stands, but individual pairs can move a lot.
  - **No material pipeline error found; no regeneration required.**

## 2. Forecasting contract (see `FORECAST_CONTRACT.md`)

Unit = (year, directed pu→do zone pair, departure window) on Marathon Sunday.
Target = **day-level median trip duration in minutes**. Issue time = **24 h ahead**
(Saturday); the Marathon date/course are publicly scheduled, so an event flag and
course-proximity are legitimately available; **no closure-time metadata exists**,
so exposure is zone-level only. Predicts typical completed-taxi journey duration,
not an address-to-address ETA.

## 3. Partitions (chronological, event-year grouped)

Exclude 2012/2020 (no in-person race). Train 2009–2017 (8 races), validate
2018–2019 (2), **evaluate 2021–2025 (5 withheld races)**. Each race carries its
own October control Sundays. 107,009 rows (82k train / 13k val / 12k eval);
2,184 pairs; eval marathon cells = 2,508 across 648 pairs. Because all years were
explored descriptively before, this is a **retrospective evaluation on withheld
years**, not a pristine test. Preprocessing/reference profiles fit on training
only (frozen) or pre-issue October (operational).

## 4. Prediction-time safety

Features: zones, boroughs, window, `is_marathon`, course-exposure class/flags,
and a historical duration reference + trip-count summary. **Excluded**: the row's
own completed duration/distance, future demand/traffic/weather, any eval-target
statistic, post-race days as an advance reference. Two declared references,
applied identically to every model/baseline:
- **frozen**: pair medians from TRAINING ordinary-October history (+ borough,
  window fallbacks);
- **operational**: that eval-year's PRE-RACE October pair medians (24 h-ahead
  legitimate), reconstructed by timestamp.

## 5. Baselines & models (matched; `models/feature_lists.json`, seed 42)

Reference baseline; Marathon analogue (ratio by course-exposure class, learned
from train races only — event-aware reference); CatBoost no-event / event;
XGBoost no-event / event. Event variants add ONLY course-exposure features; same
rows, non-event inputs, samples, budget (depth {4,6}, 400 iters, MAE loss, early
stop on validation). Selection = validation MAE (never eval).

Training uses ordinary-October Sundays (is_marathon=0) AND Marathon Sundays
(is_marathon=1) so the event-feature comparison is meaningful. The bare
`is_marathon` flag is near-constant within eval (all targets are Marathon
Sundays), so any event signal must come from **course geography**, not calendar.

## 6. Results in minutes (eval years 2021–2025; `results/metrics_*.csv`)

Overall MAE (cell-weighted; each pair-year-window counts once):

| model | frozen MAE | operational MAE |
|---|---|---|
| reference baseline | 1.73 | 1.90 |
| Marathon analogue | 1.88 | 1.65 |
| **CatBoost no-event** | 1.79 | **1.42** |
| CatBoost event | 1.80 | 1.47 |
| XGBoost no-event | 2.01 | 1.72 |
| XGBoost event | 2.01 | 1.72 |

Equal-year MAE tracks pooled closely (operational CatBoost no-event 1.40).
**Best model: CatBoost no-event, operational reference, 1.42 min MAE — ~25%
below the operational reference baseline.** Under the frozen reference, models
barely beat the plain reference (1.79 vs 1.73).

**Event − no-event MAE on identical rows** (`results/event_minus_noevent.csv`,
5-race year-cluster bootstrap):

| reference | family | Δ MAE (event−noevent) min | 95% CI | event helps? |
|---|---|---|---|---|
| frozen | CatBoost | +0.006 | [−0.009, +0.022] | no (CI spans 0) |
| frozen | XGBoost | 0.000 | [0, 0] | no |
| operational | CatBoost | +0.045 | [+0.029, +0.059] | **no (worse)** |
| operational | XGBoost | −0.009 | [−0.022, 0] | trivially, CI touches 0 |

**By observed-change sign** (operational, CatBoost; `figures/event_by_changesign.png`):
- pairs that got **longer** (n=507): event 3.13 vs no-event 3.25 — event helps;
- **small** change (n=1,132): 0.66 vs 0.68 — tie;
- pairs that got **shorter** (n=869): event 1.55 vs no-event 1.33 — event HURTS.

So event features add value exactly where durations rose (the intended case) but
degrade the larger "got shorter / unchanged" majority, netting to no overall
gain. Course-exposed cells have higher MAE than non-exposed (1.49 vs 1.02,
operational) — they are simply harder to predict.

Aggregation: overall numbers are **cell-weighted**; per-year and equal-year both
reported. Uncertainty resamples the **5 eval race-years** (clusters); with only 5
races, CIs are wide and a single race can move them — stated plainly. Deviation
(y − reference) comparisons are associations, not causal Marathon effects.
Predictions clipped to [0.5, 180] min for diagnostics only (bounds fixed a
priori); no implausible-prediction tuning on eval data.

## 7. Demonstration (`results/demo_examples.json`, operational ref, race window)

Rule: n_trips≥100, ref≥2 min; rank eval cells by observed deviation; take
p10 decrease / p50 small / p90 increase (increase is outcome-ranked → illustrative).

| case | pair | yr | ref→obs min | obs Δ | no-event pred (err) | event pred (err) |
|---|---|---|---|---|---|---|
| increase | Lenox Hill East→Yorkville East | 2025 | 4.63→5.80 | +1.17 | 6.54 (0.74) | **5.71 (0.09)** |
| small | Midtown East→UES South | 2023 | 6.97→6.82 | −0.15 | **6.71 (0.11)** | 6.36 (0.46) |
| decrease | →LaGuardia | — | 26.12→24.18 | −1.94 | **25.25 (1.07)** | 25.80 (1.62) |

Event features win the increase case, lose the small/decrease cases — the same
pattern as the aggregate.

## The five deliverable answers

1. **Pre-race references adequate?** Yes for all 15 held years (each has 4 Oct
   controls); operational 24 h-ahead reference is well-supported and is the
   strongest signal.
2. **Previous findings survive?** Yes — the descriptive v3/audit_v2 patterns hold,
   and the forecasting experiment confirms they are driven by historical/current
   level, not by the event flag.
3. **Does event info improve forecasts?** **No, net.** Overall event−no-event MAE
   is ≥0 (CI excludes 0 for the best model). It helps only on the minority of
   "got longer" pairs.
4. **Zone pairs supported for forecasting research?** Course-exposed directed
   pairs with ≥100 marathon-day trips and ≥3 pre-race control days (~hundreds of
   cells/year in Manhattan course-adjacent zones); these are where any event
   signal concentrates, though they are also the hardest to predict.
5. **Still missing before a production advance model?** Closure schedules with
   times (to replace zone-proximity with real exposure windows); intra-day
   timing / finer OD than zones; weather and demand covariates known at issue
   time; more event replicates (only 5 eval races → wide CIs); and a genuinely
   untouched holdout year chosen at train time.

## Leakage boundary (kept)
Completed-trip duration and actual driven distance are post-trip; they are used
only as targets/diagnostics, never as inputs. The operational reference uses only
October data preceding the Saturday issue time. No tuning was done on any proposed
held-out year.
