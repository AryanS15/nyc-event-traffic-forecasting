# Separate linear SVR experiment

## Findings from the completed run

Both models selected C=0.01 and epsilon=0 using validation MAE. All 18
candidates converged (5–13 iterations). With squared epsilon-insensitive loss,
the selected epsilon-zero solution is effectively a regularized squared-error
linear model; it should not be described as demonstrating an advantage from a
nonzero acceptable-error band. The validation MAE was 5.51879 without events
and 5.50780 with events, but that small gain did not generalize overall.

Full-test no-event/event-aware SVR MAE at 30, 60 and 120 minutes is respectively
5.17375/5.19479, 5.65169/5.66455 and 6.34562/6.34644 (assumed mph).
Corresponding RMSE is 8.02186/8.03462, 8.71740/8.72375 and 9.62342/9.61967.
Thus event features slightly worsen overall MAE at all horizons. On event rows,
MAE is 5.20616/5.29740, 5.75196/5.80674 and 6.49651/6.49366: the 120-minute
event-only difference slightly favors events, but the effect is small. On the
issue-time pre-slowdown subset, event-aware MAE is worse at all three horizons.
No statistical significance is claimed.

SVR is worse than the existing no-event CatBoost at 30 and 60 minutes (CatBoost
MAE 4.72701 and 5.49035), but slightly better on all-period 120-minute MAE
(6.34562 versus 6.37562). It improves substantially on normal-speed and CBMA
baselines. This does not establish universal superiority: horizon, stratum,
metric and the documented 147-row training-coverage difference matter.

The training sample contains 250,147 rows and covers all 3,650 primary events
represented in eligible training examples. Evaluation uses 2,063,819 identical
held-out observations. Source hashes were unchanged. Raw negative predicted
speeds occur and remain visible in predictions and metric diagnostics; zero-bound
results are reported separately. Coefficients and their plots are associations.

All outputs live in this directory. The sibling `event_forecasting` directory
is read only; this script does not import its training module (which has write
side effects). Source SHA-256 hashes are checked before and after execution.

Run from the repository root, using the existing dependency environment read only:

```sh
PA_2026/event_forecasting/.venv/bin/python PA_2026/linear_svr_experiment/run.py
PA_2026/event_forecasting/.venv/bin/python PA_2026/linear_svr_experiment/diagnostics.py
```

Alternatively create a local `.venv` here and install this directory's requirements.
The original `results/examples.parquet`, predictions, traffic bins, preprocessing,
event mapping and split manifests must remain available in the sibling directory.

## Definition and verification

The target is observed future speed minus training-only normal speed, with
negative/zero/positive predictions allowed. Exact 30/60/120-minute horizons,
unique road/issue/horizon keys, disjoint road/target-time splits and primary
event splits are asserted. Original event overlap group boundaries and their
30-hour embargo are checked. A fixed 10,000-row sample verifies recent and
past-30-minute features against completed bins and recomputes normal profiles
from traffic history before the training cutoff minus 30 hours. Saved dates,
DST handling, speed filters and event mapping are inherited, not silently changed.

All preprocessing (median numeric imputation with missing indicators, standard
scaling, categorical most-frequent imputation and sparse one-hot encoding) is
fit on training rows only. Unseen categories are ignored safely. The explicitly
linear LinearSVR uses squared epsilon-insensitive loss with primal optimization.
Both versions search C={0.01,0.1,1} and epsilon={0,0.5,2}, selecting validation
MAE among converged fits (max 20,000 iterations, tolerance 1e-4).

The same original 250,000-row training sample is used with an added first row
for each otherwise uncovered primary training event; both SVR versions share
this augmented sample. The original 100,000-row validation sample is reused.
The original tree sample may omit events, so tree comparisons have slightly
different training coverage; this is recorded rather than retraining old models.
All models are evaluated on the identical full original held-out set.

Common features are road ID, normal speed, weekday, quarter-hour slot, horizon,
recent speed, speed 30 minutes earlier and their difference. Event-aware SVR
adds category, venue, distance, relative time, duration and nearby-event count.
No future speed is a feature. No attendance or subway measurements are used.
No new road topology or unsupported road attributes are invented.

## Interpretation limits

Source speed units (mph) and New York local timestamp semantics remain inherited
assumptions, not newly proven metadata. Schedule fields come from retrospective
records without publication histories, so this is conditional on schedules being
known at forecast time; strict historical availability cannot be certified.
Current official geometry is assumed historically stable. Ordinary means no
matched retained nearby event, not proof that no event occurred. Coverage is
partial NYC roads; no whole-route travel-time claim is made.

No-impact means held-out primary-event mean deviation >= -5, a descriptive
outcome stratum, not a causal absence of impact. Pre-slowdown means current speed
>= issue-time normal minus 5; it does not prove that slowdown never appeared
earlier. These thresholds match the tree experiment and are not test-tuned.
Event-macro metrics average primary-event MAEs equally; secondary overlapping
events are counted in features but not separately attributed in that metric.
Raw negative/impossible speed predictions remain saved; lower-bound-at-zero
diagnostics are separate. Coefficients describe standardized/encoded model
relationships, not causal effects. No Google Maps outputs are used.

## Outputs

`config.json`, `results/audit.json`, source hashes, sampled training/validation
row manifests, validation trials and convergence checks, fitted preprocessing
and model pipelines (`*.joblib`), coefficients, full forecast predictions,
MAE/RMSE and event-macro metrics by horizon/stratum, baseline percentage
improvements, impossible-speed diagnostics and the comparison plot are saved.
