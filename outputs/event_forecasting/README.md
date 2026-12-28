# Event-associated traffic forecasting: prerequisite findings

## Completed pilot results

Training and held-out evaluation completed. The checks in `verify.py` passed:
unique forecast keys, exact horizons, disjoint road/time targets across splits,
disjoint primary events, and identical test coverage for every model. Saved
examples total 8,362,927; test coverage is 2,063,819 forecasts on 93 roads and
1,864 primary events. Of these, 409,775 forecasts are event-associated.

**Event information did not consistently improve held-out performance.**
All-period MAE for no-event versus event-aware CatBoost is 4.727 versus 4.789
at 30 minutes, 5.490 versus 5.505 at 60, and 6.376 versus 6.366 at 120.
On event-associated observations, no-event versus event-aware MAE is 4.806
versus 4.918, 5.611 versus 5.672, and 6.465 versus 6.479 respectively.
The event-aware model is worse at all three horizons in that stratum and in
the issue-time pre-slowdown stratum. No significance or causal claim is made.
Units are conditional on the explicitly recorded mph assumption.

Normal-speed all-period MAE is 8.108/8.094/8.093 at 30/60/120 minutes.
CBMA is 8.113/8.099/8.098; schedule-only CatBoost is 7.989/7.978/7.983.
Recent-traffic CatBoost without events improves MAE over normal by
41.70%/32.17%/21.22%, and over CBMA by 41.73%/32.21%/21.26%.
These are observational forecasting improvements, not evidence of event causation.
SHAP separates event, recent-traffic and historical/calendar/road inputs;
event inputs have much smaller aggregate mean absolute attribution in this fit.
Normal speed itself is a strong historical input, so grouped SHAP magnitudes
should not be interpreted as independent contributions.

Complete results are under `results/`: `metrics.csv` includes MAE/RMSE,
event-macro averages, sample/event counts, normal-baseline improvements and
impossible-speed/bounding diagnostics. `additional_metrics.csv` adds no-impact
and CBMA comparisons. Models are `event.cbm`, `no_event.cbm`, `schedule.cbm`;
forecast-level predictions are `predictions.parquet`. Per-model importance,
SHAP files, event diagnostics, validation trials, preprocessing objects and
the split/row manifests are saved alongside them. Earlier prerequisite notes
below describe the investigation history; this section is the final run status.

## Conditional model experiment

`train.py` now implements a reproducible conditional pilot, superseding the
earlier blanket statement that no venue mapping is available. Official permit
areas (`c5vm-g2dk`) join directly through CEMS IDs. Only unique single-area
matches and valid events lasting at most 12 hours enter this experiment.
Official DOT encoded geometry repairs the truncated text coordinate fields.
These are NYC-owned data, not Google Maps data; the encoding format is simply
decoded locally. Geometry is current, so historical stability is assumed.
The venue anchor is an interior representative point of its actual permit area;
distances are to the road polyline in an approximate local metric projection.
The 1.5 km radius is fixed in advance. Multiple exposures are counted; nearest
venue supplies category, venue and relative-time features. Secondary categories
are not individually encoded. Event-macro diagnostics use the primary venue.

Run after fetching supporting files and installing requirements:

```sh
PA_2026/event_forecasting/.venv/bin/python PA_2026/event_forecasting/fetch_sources.py
PA_2026/event_forecasting/.venv/bin/python PA_2026/event_forecasting/train.py
PA_2026/event_forecasting/.venv/bin/python PA_2026/event_forecasting/verify.py
PA_2026/event_forecasting/.venv/bin/python PA_2026/event_forecasting/evaluate.py
```

The experiment assumes mph, America/New_York naive timestamps, issue-time
availability of scheduled fields and stable geometries. The official traffic
dictionary does not establish all these assumptions. Results are therefore
conditional retrospective estimates, not certified operational forecast accuracy.
Ambiguous and nonexistent local times are dropped; timestamps are converted to
UTC before forecast alignment. Positive speed <=100 and positive travel time
are required. Completed 15-minute bins are averaged; targets require actual
future observations. No interpolation or future traffic enters features.
Recent speed and a 30-minute difference are target-road-only inputs; no road
connectivity is inferred. No attendance or subway observations are used.

Global overlapping event-window components stay together. Temporal cutoffs are
May 1 and July 1, 2026, with 30-hour boundary purges. Components crossing a
boundary are excluded, including their exposed ordinary targets. Training-only
road/weekday/quarter-hour median normal speeds have road-median fallbacks.
Training normal profiles contain ordinary and event periods, so they represent
typical observed conditions rather than an estimated causal no-event counterfactual.
The script saves preprocessing, split manifests, example keys/hash, examples,
validation tuning results, models, predictions, metrics, importance, SHAP and plots.

Matched pooled CatBoost models use depths 4 and 6 with 350 maximum trees,
validation early stopping (35 rounds), seed 42 and four CPU threads.
For CPU feasibility, model fitting uses the same fixed-seed 250,000-row training
sample and the same 100,000-row validation sample for all three models. Their
source row indices are saved. CBMA and normal profiles use full training data.
All test examples are retained. To retrain models on saved examples without
repeating geometry preparation, run `train.py --cached`.
The event and no-event versions share traffic inputs and examples. Schedule-only
uses the same eligible observations but omits recent speeds. CBMA uses training
category/30-minute-relative-time means after deduplicating road/event/target;
unseen category/time groups fall back to zero deviation. This baseline is a
simple adaptation with no venue-specific fitting. Metrics evaluate conditional
observed-target coverage; missing targets and filtered zero measurements are
not represented. Test event averages and no-impact status are diagnostic labels,
never model inputs. No-impact is operationally mean deviation >= -5 over saved
event examples; pre-slowdown means issue-time speed >= normal minus 5. These
do not prove an event had no causal effect or that no earlier slowdown occurred.
Only a lower bound of zero is applied in bounded diagnostics; raw impossible
predictions remain in prediction files. Feature importance and SHAP are
predictive associations, not causal evidence.

"Ordinary" means no matched, retained event exposure under this experiment's
radius and window rules; unmatched events can still be present in the city.
The current geometry pull is capped at 500 source records and deduplicated by
link ID, so this is not guaranteed to include every historical road. Test results
cover 93 observed eligible roads, not all NYC streets. Confidence intervals and
geographic/venue transfer experiments have not been run. Pre-slowdown diagnostics
test only the issue-time criterion, not a claim that no slowdown had appeared at
any earlier point. These limitations constrain the original broader objective.

## Follow-up verification (November 12, 2026)

The full traffic scan completed: 12,031,569 records across 365 files,
including **10 empty daily files**. File presence does not imply daily coverage.
See `traffic_full_quality.csv` for per-file counts, timestamp ranges, invalid
values and duplicate road/timestamp counts. Run it using:

```sh
python3 -m venv PA_2026/event_forecasting/.venv
PA_2026/event_forecasting/.venv/bin/pip install -r PA_2026/event_forecasting/requirements.txt
PA_2026/event_forecasting/.venv/bin/python PA_2026/event_forecasting/full_check.py
```

An isolated environment with CatBoost and the listed dependencies was installed.
The older audit's installed-package flags describe the system Python, not this
environment. No model was trained.

Official sources downloaded:

- Traffic metadata: https://data.cityofnewyork.us/api/views/i4gi-tjb9.json
- Traffic dictionary: https://data.cityofnewyork.us/api/views/i4gi-tjb9/files/02907e84-631f-4c04-814e-6f7144cf8dd1
- Parks properties: https://data.cityofnewyork.us/resource/enfh-gkve.json?$limit=5000
- User-confirmed event source: https://data.cityofnewyork.us/d/bkfu-528j

The official dictionary defines DataAsOf as the last time data was received
from the link. It warns against stale sensor data and anomalous travel times.
It does not explicitly specify speed units or timestamp timezone. Received-at
semantics are therefore established, but local availability latency is not.
The official PDF is saved as `traffic_dictionary.pdf` and API metadata as
`traffic_metadata.json`.

The official parks response (`parks.json`) contains 2,061 property records.
156,919 event rows match an exact parent park name (before the colon), but
this does not locate named facilities inside the park. Candidate matches are
saved in `venue_parent_coverage.csv`. Park centroids were not silently substituted
for event venues. Matching coverage is not usable coordinate coverage.

The supplied methodology notes resolve CBMA as Category-Based Modeling Approach:
training-only category/relative-time average speed-deviation profiles with sparse
group fallbacks. This is a proposed NYC adaptation, not an exact reproduction
of a published road-link forecast. Existing CBMA forecast files remain absent.

**Remaining requirement:** verified facility-level event coordinates (or an
explicitly redesigned park-level objective), plus authoritative speed units and
timestamp timezone confirmation. Training a venue-centered model before resolving
these would produce unsupported distance features and potentially incorrect
forecast horizons. No held-out improvement, predictions, or trained-model results
are claimed. Historical schedule availability remains an explicit limitation.

Run the dependency-free audit from the repository root:

```sh
python3 PA_2026/event_forecasting/audit.py
```

Results are written to `audit.json`. All event rows and all daily file headers
are inspected; traffic values are sampled from the first 200 rows per file.
This sample is biased toward the beginning of each file and cannot certify
full traffic coverage or DST behavior. Some files have fewer than 200 rows.

## Findings

There are 365 daily traffic files (3.70 GB), dated October 1, 2025 through
September 30, 2026, with consistent headers. Events have 184,136 records,
43,463 distinct IDs, and 9,109 distinct text locations. Repeated IDs require
occurrence-level reconciliation, not blind ID deduplication. There are 8,668
invalid/reversed event intervals. The file includes intervals outside its
nominal date range. Under a provisional New York local-time interpretation,
one event endpoint is nonexistent during the spring DST transition.

Among 71,000 sampled traffic records, 20,036 have both speed and travel time
zero, and 25,867 contain invalid/truncated geometry tokens. Zero/zero values
cannot safely be interpreted as stopped traffic without source documentation.
All sampled traffic timestamps lack timezone offsets. Units and timestamp
semantics are not established by CSV headers. No saved CBMA predictions,
forecast examples, targets, or splits were found in the workspace file inventory.
The default Python environment lacks pandas, NumPy, scikit-learn, XGBoost,
CatBoost, and SHAP.

## Why training is blocked

Event locations are free text without coordinates. Roads have partly truncated
polylines. A verified venue mapping (including a policy for multi-location and
route events) and repaired authoritative road geometry are required to define
road-event distances and nearby event exposure. Borough matching would not
implement the requested venue-centered objective. Source documentation must
establish speed units, timestamp timezone, and observation availability latency.
Schedule publication/version times are absent: retrospective permit records
cannot establish that every schedule field was available at forecast issuance.
Any eventual use must disclose a static-schedule availability assumption or
use an archived schedule source. CBMA comparison requires its actual predictions
or an agreed, documented algorithm; the acronym alone is insufficient.

No training, predictions, model metrics, importance, or SHAP results are claimed.
Whether event information improves held-out performance remains undetermined.

## Prespecified next implementation

After verified mappings and source semantics are supplied, aggregate valid
observations into 15-minute UTC bins, using only observations received by issue
time. Define target deviation as future observed speed minus training-only
road/day-of-week/time-bin normal speed, with road and global training fallbacks.
Exclude invalid measurements under source-supported rules; preserve a missingness
audit. Use completed bins as targets at 30/60/120 minutes and prohibit cross-split
reuse of target bins. Keep raw speed predictions for impossible-speed diagnostics.

Create occurrence-level event windows from two hours before start through two
hours after end. Spatially overlapping exposures should be aggregated onto unique
road/issue/horizon examples, retaining all nearby events. Assign overlapping
event windows to connected components before chronological train/validation/test
allocation (60/20/20 by time as an initial configuration); purge boundary examples
whose lookback or target interval crosses partitions. Report if a giant component
makes this split infeasible rather than splitting it silently. Include ordinary
period examples on the same measured roads. Fit every normal-speed estimate and
historical encoder on training only. Never refit them on validation or test.

Train pooled matched boosted trees with and without scheduled event features,
using identical examples, seeds, traffic inputs and validation tuning budgets.
Also fit schedule-only trees. Use target-road past speeds/trends; include neighboring
roads only if an authoritative directed topology is supplied. Compare normal-speed
and actual CBMA predictions on identical examples. Report MAE/RMSE by horizon,
event/ordinary periods, event-macro averages, no-impact and pre-slowdown strata,
with explicitly defined thresholds and sample sizes. Report baseline percentage
improvements, raw versus prespecified nonnegative-speed bounding, and importance
without causal interpretation. Save immutable split manifests and preprocessing
objects with model artifacts before test evaluation.
