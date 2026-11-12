# HANDOFF — PA_Project (NYC event-associated traffic forecasting)

Updated by an AI session continuing the teammate's previous work.
Repo: https://github.com/sulabhmittal/PA_Project — branch `main`.

---

## SESSION 4 UPDATE — Halloween Parade retrospective case study

Ran a backtest of the frozen CBMA baseline on the NYC Halloween Parade with the
new `DOT_Traffic_Speeds_20261112.csv`. Full writeup in `HALLOWEEN_CASE_STUDY.md`.
Nothing committed/pushed; source files preserved.

### New scripts (untracked)
- `scripts/halloween_prepare.py` — inspect + convert the new Socrata export to
  the pipeline daily-file schema; preserve STATUS as quality flag.
- `scripts/halloween_match.py` — identify parade + apply established event-road rule.
- `scripts/halloween_forecast.py` — frozen normal + CBMA forecasts + metrics.
- `scripts/halloween_plots.py` — per-road actual/normal/CBMA plots.

### Commands run
```sh
python3 scripts/halloween_prepare.py
python3 scripts/prepare_raw_traffic.py --input outputs/cbma/halloween/raw_daily \
        --output outputs/cbma/halloween/prepared
python3 scripts/halloween_match.py
python3 scripts/halloween_forecast.py
python3 scripts/halloween_plots.py
```

### Checks performed (actual)
- New data covers **2026-10-31 14:57 → 2026-11-01 14:56 local** (Oct 31 PM +
  after-midnight Nov 1). 36,960 rows, 125 links, 0 exact dups, 1 neg travel_time.
- STATUS column present: −101 (13,666; mostly the (0,0) no-read sentinel) vs 0
  (23,294 valid). Preserved as flag; confirms existing no-read policy.
- DST Nov-1 fall-back: 2,460 local-01:00–01:59 rows flagged `unresolved_dst` and
  excluded by the established cleaner (not guessed). 36,960 rows → 11,612 bins.
- Frozen model eligibility verified: training targets end 2026-06-13, case study
  is later → training strictly predates; profiles reused, NOT refit/tuned on the
  case dates.

### KEY FINDING (coverage blocker, reported not fabricated)
- The dataset's Village Halloween Parade record (`event_id 890485`) is dated
  **2025-10-31, not 2026**, and has **no geocoded geometry** (street-text,
  0 geocoder matches). No 2026 parade occurrence exists in the snapshot.
- Applying the established matching rule (150 m, EPSG:2263) to a manually
  reconstructed 6th-Ave corridor: **no monitored road within 150 m (or 500 m);**
  nearest 3 roads (607–1,068 m) are dead all-zero sensors. The monitored network
  does not cover the parade. Radius NOT widened.
- Therefore **no road receives a parade CBMA adjustment → CBMA == normal** on all
  92 covered roads. The parade-specific CBMA test is NOT possible with this data;
  this is a coverage limitation, not a model result.

### Case-study forecast metrics (92 roads, 9,000 rows; CBMA==normal here)
- Overall MAE 8.47 / RMSE 13.63 mph. By horizon 8.46–8.49 MAE. By phase:
  before 8.98, during 8.13, after 8.66 MAE.
- Per-road MAE 0.91 (best) → 47.9 (worst). **7 of 92 roads drift >20 mph** between
  the frozen training profile and the case date (e.g. 4616250: train ~16 vs
  actual ~64 mph) — stale-profile failure flagged.
- Travel-time delay NOT computed (no covered road is on the route; would mislead).

### Artifacts (under outputs/cbma/halloween/, gitignored)
raw_daily/, prepared/road_time_provisional.csv.gz, status_flags.csv.gz,
inspection.json, halloween_match.json, forecast_predictions.csv.gz, metrics.json,
metrics_by_horizon_phase.csv, metrics_by_road.csv, halloween_road_forecasts.png.

### EXACT next steps
1. To truly test event impact on the parade, the monitored-road network would
   need a surface-street source near the route (not in the DOT feed) OR a parade
   in the data whose route passes a monitored highway/arterial. Pick case-study
   events that intersect the 110 monitored links (e.g. events near West Side Hwy,
   FDR, Lincoln/Queens-Midtown tunnels).
2. Refresh/extend training profiles toward the case-study season to fix the ~7
   stale-profile roads before any dated backtest is trusted.
3. Obtain permit publication times to replace the retrospective-availability
   assumption.
4. (Unchanged) richer models (XGBoost/CatBoost/SVR/GNN) still NOT started, per
   prior instruction; reuse the session-3 labeled examples/splits.

---

## SESSION 3 UPDATE — event-road matching, final splits, two baselines + eval

Completed the next modeling stage (steps 2-6 of the prior plan). STOPPED before
any XGBoost/CatBoost/SVR/GNN model, as instructed. Nothing committed or pushed.

### New scripts (untracked)
- `scripts/match_events_to_roads.py` — event-geometry → road-polyline distances.
- `scripts/finalize_splits.py` — connected event-window groups + finalized splits
  + labeled forecast examples.
- `scripts/run_baselines.py` — Normal-speed + CBMA baselines and evaluation.
- `scripts/coverage_and_plots.py` — coverage assessment + plots.
- `scripts/verify_splits_and_baselines.py` — leakage/consistency verification.

### Commands run (in order)
```sh
python3 scripts/match_events_to_roads.py
python3 scripts/finalize_splits.py
python3 scripts/verify_splits_and_baselines.py
python3 scripts/run_baselines.py
python3 scripts/verify_splits_and_baselines.py   # re-run incl. predictions
python3 scripts/coverage_and_plots.py
```

### New artifacts (all under `outputs/cbma/modeling/`, gitignored)
- `event_road_distances.csv.gz` — geometry×road distances (≤1000 m), method/conf.
- `event_road_occurrence_matches.csv.gz` — occurrence→road at selected 150 m.
- `split_assignments_final.csv.gz` — connected event-window group → split.
- `forecast_examples_labeled.csv.gz` — upstream examples + `event_associated`,
  `event_types`, finalized `event_window_group`.
- `cbma_profiles.csv.gz`, `test_predictions.csv.gz`, `metrics.json`,
  `metrics_by_horizon_cohort.csv`, `coverage_summary.json`,
  `matching_summary.json`, `splits_summary.json`,
  `metrics_mae_rmse.png`, `event_vs_ordinary_deviation.png`,
  `verification_splits_baselines.json`.

### Step 2 — event→road matching (actual)
- Distances in EPSG:2263 (US ft → meters). 117 road polylines, 3,087 event
  MultiPolygons. 1,356 geometries have a road within 1000 m; 4,481 pairs.
- Map-reference snapshot hashes + road/event geometry hashes recorded in
  `matching_summary.json`. Proximity recorded as association, not impact.

### Step 4 — finalized leakage-safe splits (actual)
- Radius selected on TRAIN+VAL only: tightest candidate (from 150/200/300/500 m)
  with ≥30,000 attached train+val occurrences → **150 m** (favor precision; test
  never used). Coverage by radius recorded.
- 36,378 usable occurrences attached to measured roads; **15,198 connected
  event-window groups** (train 11,521 / val 1,932 / test 1,670). **75 boundary-
  crossing groups excluded** from event cohorts.
- Window = [start-60 min, end+120 min] (info buffer + max horizon).
- Verified: labeled example counts identical to upstream splits
  (train 6,204,383 / val 1,174,138 / test 1,251,684); **0 boundary straddles**;
  **0 event-split violations**; event groups referenced are non-boundary and
  split-consistent. Split boundaries + 120-min purge unchanged from session 1.

### Step 3 — usable overlap (actual, `coverage_summary.json`)
- 110 measured roads; **98 usable (≥50% bin coverage) / 12 intermittent (<50%)** —
  matches the project's documented ~100/10. Intermittent roads are kept (not
  zero-filled); missing readings are absent bins, not zero; positive slowdowns
  retained.
- **81 roads event-associated**; **8,254 distinct matched events** across 36,378
  occurrences. Event-type and geocoding-confidence counts recorded.
- Before/during/after event test-bin coverage: **42,282 / 89,955 / 42,952** —
  all three phases well covered.
- Sparsity limitation: the monitored network (110 roads, mostly highways/
  arterials) is small vs city-wide events, so only events near a monitored road
  can be assessed. Reported, not hidden.

### Steps 5-6 — baselines + evaluation (ACTUAL test metrics, mph)
Validation selected CBMA `min_support = 5` distinct event groups (event MAE:
{3:8.195, 5:8.177, 10:8.216, 20:8.239}). Both baselines use identical test rows;
ordinary examples get 0 adjustment so differences are event-only.

| cohort | model | MAE | RMSE | n |
|---|---|---|---|---|
| all | normal | 7.438 | 11.517 | 1,251,684 |
| all | cbma | 7.426 | 11.497 | 1,251,684 |
| event | normal | 7.604 | 11.919 | 163,459 |
| event | cbma | **7.516** | **11.769** | 163,459 |
| ordinary | normal/cbma | 7.413 | 11.456 | 1,088,225 |

- Event-group **macro** MAE (equal weight per group, 1,237 test groups):
  normal 7.931 → cbma **7.812**.
- CBMA beats normal-speed **on event periods** by ~0.09 mph MAE (~1.2%),
  consistent across 30/60/120 min; identical on ordinary periods (by design).
- Fallback usage on event test rows and all counts in `metrics.json`.

### Does the event baseline help / is coverage enough?
- YES, modestly: adding historical event-category deviation profiles lowers
  event-period MAE/RMSE at every horizon, and event-associated periods are
  measurably slower than normal (test deviation mean more negative for event
  cohort) — a real association.
- Coverage is ADEQUATE to proceed to richer models on the event cohort
  (36k occurrences, 8,254 events, 81 roads, all event phases covered), but the
  improvement is small and the monitored-road network is sparse. The event signal
  exists but is weak at this spatial granularity.

### Leakage controls (verified this session)
- Normal-speed + CBMA profiles fit on TRAIN only; min_support chosen on VAL only;
  TEST never used for any choice. No example straddles a purge boundary. Event
  labeling never moves an example across a split. Predictions are test-only and
  the normal baseline equals `training_normal_speed` exactly.

### LIMITATIONS to keep stating
- **Retrospective availability assumption:** event metadata is ASSUMED known
  ≥60 min before issue; this is NOT verified (snapshot has no publication times).
  Results are association under that assumption, not proof of advance knowledge.
- **Association, not causation.** Partial monitored coverage ≠ whole-route delay.
- Speed units (mph) and timestamp timezone remain provisional/unconfirmed.
- 117 (not 118) road polylines this run (live-feed drift, session 2).

### EXACT next steps (do NOT start yet — instruction was to stop after baselines)
1. Richer models on the SAME labeled examples/splits/targets: XGBoost, CatBoost,
   SVR, then GNN. Reuse `forecast_examples_labeled.csv.gz` identities and
   `split_assignments_final.csv.gz`; never regenerate a different test split.
2. Add features available at issue time only (recent lags, weekday/time-of-day,
   event_type one-hots, distance-to-road, concurrent-event count), honoring the
   ≥60-min availability assumption.
3. If possible, obtain permit publication/update times to replace the assumption.
4. Resolve remaining `cbma_config.json` nulls (now informed: radius 150 m,
   event window = [-60,+120] min, min_support 5) with recorded rationale.
5. Consider per-event-type and per-road breakdowns of the event lift; report
   events with no slowdown explicitly (already included in cohorts).

---

## SESSION 2 UPDATE — event inputs staged, geocoding regenerated

### What was blocking (from session 1) is now resolved
The event source and map-reference sources were located and wired in, so the
two previously-missing map intermediates now exist and spatial matching is
unblocked.

### Where the data came from
- Verified **permitted-events source** found in the workspace `event/` folder.
  CSV SHA-256 `20aa9c73…e91f5` matches the `source_sha256` recorded in
  `event_preparation/summary.json` — byte-identical to the file the previous
  session used. The bundled `SHA256SUMS.txt` verified OK for all 14 files.
- **Road-map package** (`road_map_package/`) was checked first for reusable
  reference data: it contains only LION streets/nodes (keyed by LION
  `SegmentID`), **0 overlap** with the DOT traffic `link_id` space, and no
  permit/park/athletic/traffic-link polygons — so it could NOT supply the map
  reference. Map sources were fetched fresh instead.

### Files staged (inputs; `data_set/` is gitignored, so untracked)
- `data_set/NYC_Permitted_Events_Historical_2026-11-12/` — extracted from the
  zip with `unzip -n` (never overwrite): CSV + JSON + `collection_manifest.json`
  + `raw/historical/schema.json` + `download_historical_events.py` + checksums.
- `data_set/nyc_map_reference/` — fetched by `scripts/fetch_nyc_map_sources.py`
  from the NYC Open Data URLs in `geocoding/summary.json` (network was available
  and reachable): permit_areas (3,370), park_properties (2,061),
  athletic_facilities (6,951), traffic_links (1,000 rows covering all 125
  project links), plus schemas + `manifest.json`.

### Commands run
```sh
unzip -n event/NYC_Permitted_Events_Historical_2026-11-12.zip \
      -d PA_Project/data_set/NYC_Permitted_Events_Historical_2026-11-12
shasum -a 256 -c SHA256SUMS.txt          # all OK
python3 scripts/prepare_permitted_events.py
python3 scripts/fetch_nyc_map_sources.py
python3 scripts/geocode_nyc_events.py
python3 scripts/verify_and_publish_geocoding.py
```

### Results (actual)
- Event normalization reproduced committed numbers EXACTLY: 184,136 source rows
  → 172,807 valid provisional windows, 43,463 distinct event IDs, 9,110 location
  strings.
- Geocoding reproduced committed numbers: 154,663 records with coordinates,
  87,822 specific-area, 67,192 park-wide, 163,500 associations, 3,087 geometry
  features.
- Previously-missing intermediates now present:
  - `outputs/cbma/geocoding/event_location_matches.csv.gz` — 163,500 rows,
    12-col schema.
  - `outputs/cbma/geocoding/event_area_geometries.geojson` — 3,087 MultiPolygons.
- `verify_and_publish_geocoding.py` → `status: passed` (3,087 representative
  points inside polygons; 163,500 associations; CEMS/borough joins; source
  checksums all verified).

### One real difference vs committed snapshot (documented, not hidden)
- **Road links recovered: 117 (this run) vs 118 (committed).** Cause: geometry
  recovery reads the LIVE `i4gi-tjb9` feed, which changes over time. One link's
  current polyline no longer passes the historical-prefix validation, so it is
  conservatively left `unresolved` (8 unresolved now vs 7 before). This is the
  script's documented `historical_geometry_caveat` behaving correctly, not a bug.
- Consequently 7 committed tracked files under `outputs/cbma/geocoding/` show as
  MODIFIED in the working tree (summary/verification 118→117, the per-link
  recovery CSV, coordinate CSV with refreshed `source_observation_time`, README
  banner, review HTML, recovered geojson). These regenerated files are kept as a
  COHERENT set from a single fresh run; do not mix them with the old committed
  `event_location_matches.csv.gz`. **Not committed.** If the team prefers the
  118-link snapshot, `git checkout -- outputs/cbma/geocoding/` restores it, but
  then the gitignored intermediates must be regenerated from the teammate's
  original `data_set/` to stay consistent.

### LIMITATION — prediction-time availability (must stay documented)
The permitted-events snapshot was collected on 2026-11-12, AFTER the historical
period. It records final schedules but **does NOT contain publication/update
timestamps** for when each event's schedule/category was first posted. Therefore
these retrospective records alone **do not prove** that an event's details were
actually available at the moment a forecast would have been issued. Any
event-conditioned feature must either (a) obtain original permit
publication/update times, or (b) apply an explicit, conservative information-
availability assumption (e.g. only use event metadata known some fixed lead time
before issue) and label results as association under that assumption, not proof
of forecast-time availability. This is unchanged by staging the data and remains
an open blocker for strict leakage-free event features.

### Note on `audit_cbma_inputs.py`
Re-running it still prints `blocked_missing_training_inputs` only because the
TRAFFIC audit CSVs + `raw_data/` were intentionally NOT staged under
`PA_Project/data_set/` this session (task was event inputs; the traffic
`road_time_provisional.csv.gz` is already regenerated and verified from
`../raw_data`). This is a path artifact, not a regression. To make that audit
pass, stage the traffic audit CSVs and `raw_data/` under `data_set/` too.

### Next steps unchanged from below
Spatial matching can now run (event_location_matches + event_area_geometries +
road_links_recovered all present). Proceed with step 2 onward in the
"Exact next steps" section, honoring the publication-time limitation above.

---

## Repository state at start

- Clean working tree, up to date with `origin/main`, single commit
  `4f657c3 Add NYC traffic and event preparation with map-based geocoding`.
- No uncommitted changes, no stashes, no prior HANDOFF.
- All work so far is **data preparation**; no modeling script existed and
  `models_fitted: 0`, `test_metrics: null` everywhere.

### What was already implemented and verified (preparation)
Self-verification JSONs all report `passed`:
- Input audit (`outputs/cbma/input_audit.json`).
- Traffic prep: 12,031,569 raw obs → 4,025,486 15-min road-time bins, 125 roads
  (2,999,713 positive-speed bins). `raw_preparation/verification.json` passed.
- Event normalization: 184,136 permit occurrences → 172,807 provisional windows.
- Map geocoding: 154,663 records with coordinates, 118/125 road polylines.

### Not yet done (modeling pipeline per `input_contract.md`)
spatial matching → splits → forecast examples → CBMA profiles → test predictions
→ metrics. Several `cbma_config.json` hyperparameters are deliberately `null`
(aggregation window, spatial radius, event window, split boundaries, slowdown
threshold, zero-speed policy) — to be chosen on validation only.

## BLOCKER (needs the team)

The event-dependent modeling stages **cannot run in this environment**. These are
absent locally and are gitignored / not in the parent workspace:
- `data_set/NYC_Permitted_Events_Historical_.../*.csv` (the events source)
- cached map JSONs (`permit_area`, `park_property`, `athletic_facility`, `traffic_links`)
- intermediates `outputs/cbma/geocoding/event_location_matches.csv.gz` and
  `event_area_geometries.geojson`

Raw **traffic** data IS available (parent workspace `../raw_data`, 365 files), so
the traffic side is fully reproducible here. `road_links_recovered.geojson`
(118 links) is committed.

**To unblock spatial matching / event-conditioned work:** provide the previous
session's `data_set/` and the geocoding intermediates (or run the geocoding
scripts where those inputs exist). No event data was invented.

## Work completed this session

Built the first modeling-side stage that depends ONLY on traffic road-time
(no events), so it is unblocked and is a prerequisite every downstream model
reuses: **leakage-safe chronological splits + forecast examples + training-only
normal-speed profiles.**

### Commands run
```sh
# regenerate the gitignored provisional road-time with the repo's OWN script,
# pointed at the available raw traffic (reproduced committed totals exactly)
python3 scripts/prepare_raw_traffic.py --input ../raw_data \
        --output outputs/cbma/raw_preparation
# new modeling stage
python3 scripts/build_forecast_examples.py
python3 scripts/verify_forecast_examples.py
```
`prepare_raw_traffic.py` reproduced the committed totals exactly
(12,031,569 rows; 4,025,486 bins; 2,999,713 positive-speed bins; 125 roads),
confirming reproducibility.

### Files added (untracked; nothing existing was overwritten)
- `scripts/build_forecast_examples.py` — builds examples/splits/profiles.
- `scripts/verify_forecast_examples.py` — independent leakage/consistency checks.
- `outputs/cbma/modeling/` (gitignored large CSV.gz + small JSON):
  - `forecast_examples.csv.gz` — road ID + issue_time_utc + horizon → target_time_utc,
    observed_speed, training_normal_speed, deviation, split, event_window_group.
  - `split_assignments.csv.gz`, `normal_speed_profiles.csv.gz`,
    `summary.json`, `verification.json`.

The regenerated `daily_audit.csv` differed from the committed copy only by line
endings (CRLF→LF); it was restored with `git checkout --` so no tracked file is
modified.

### Results (actual, full dataset)
- Roads with positive-speed bins: **110** (the 15 all-zero/quarantined links have
  no positive bins under the `positive_only` policy, as expected).
- Forecast examples: **8,630,205** (train 6,204,383 / validation 1,174,138 /
  test 1,251,684) across horizons 30/60/120 min.
- Split boundaries (UTC): b1 `2026-06-13T15:49:30`, b2 `2026-08-07T09:47:15`,
  purge 120 min each side. Split target-time envelopes are chronologically
  ordered and non-overlapping.
- Normal-speed profile cells: 73,695 (training-only).

### Validation — `verify_forecast_examples.py`: status `passed` (7/7)
- target == issue + horizon and strictly after issue (no leakage into inputs).
- deviation == observed − training_normal (0 mismatches after precision fix).
- no non-finite values; **no example straddles a purge boundary**.
- splits chronologically ordered and non-overlapping.
- counts reconcile with summary; profiles have positive training support.
- Deterministic: two builds gave identical example counts.

Note: initial verify failed on 106,237 deviation mismatches — diagnosed as a
`%.6g` rounding artifact (not a logic error); fixed by storing `%.10g` and
tightening tolerance. Re-verified clean.

## Provisional decisions made (NOT written to cbma_config.json)

These were needed to produce the artifact and are documented in
`outputs/cbma/modeling/summary.json`. They are provisional; per the contract,
final choices must be validated and the config `null`s resolved deliberately:
- aggregation = 15 min; horizons = 30/60/120; history required = 4 bins (1 h).
- split = 70/15/15 chronological; purge = max horizon (120 min).
- quality policy = `positive_only` (zero-speed rows excluded pending sensor review).
- normal speed = training-only mean per (road, ny_weekday, minute_of_day), with a
  road-level training fallback for unseen cells.
- `event_window_group` is currently the chronological day — a **placeholder**.
  It MUST be replaced by connected event-window groups (whole overlapping event
  windows + forecast information intervals kept inside one split) before any
  event-conditioned result is reported.

## Exact next steps

1. **Unblock events:** obtain `data_set/` events CSV + map JSONs + geocoding
   intermediates (see BLOCKER). Then run the geocoding scripts to regenerate
   `event_location_matches.csv.gz` and `event_area_geometries.geojson`.
2. **Spatial matching** (`event_road_matches`): match event polygons to the 118
   recovered road polylines; choose `spatial_matching_radius_meters` on
   validation only; record distance-to-polyline, config, provenance. State that
   proximity = association, not causal impact.
3. **Event-window grouping:** replace the placeholder `event_window_group` with
   connected overlapping event windows + forecast info intervals; re-derive
   `split_assignments` so whole windows stay within a split; re-purge boundaries;
   rebuild `forecast_examples` keyed identically.
4. **CBMA profiles** (`cbma_profiles`): training-only relative-time group means
   with distinct-event support and a documented fallback hierarchy; set
   `minimum_independent_events_per_profile` on validation.
5. **Predictions + metrics** (`test_predictions`, `metrics`): normal-speed baseline
   vs CBMA; MAE/RMSE by model/horizon/cohort with distinct-event counts; event
   macro-averages. Keep test untouched during selection.
6. **Resolve config `null`s** (units mph, timezone, zero-speed policy, radius,
   event window, slowdown threshold, split boundaries) with recorded rationale.

## Guardrails to keep
- Do not commit/push without instruction. Preserve raw data and teammates' files.
- Reuse the forecast identities/targets/splits produced here; never silently
  regenerate a different test split.
- Speed units (mph) and timestamp timezone remain provisional/unconfirmed.
