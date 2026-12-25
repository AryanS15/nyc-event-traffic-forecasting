# HANDOFF — PA_Project (NYC event-associated traffic forecasting)

Updated by an AI session continuing the teammate's previous work.
Repo: https://github.com/sulabhmittal/PA_Project — branch `main`.

---

## SESSION 13 UPDATE — documentation/verification addendum

New file `outputs/final_results_audit/ADDENDUM_session13.md` (+ script
`scripts/addendum_verification.py`, results `addendum_*.csv`). No training,
retuning, or new model selection. Originals preserved; not committed/pushed.
FINAL_RESULTS.md got an addendum banner + corrected wording (did not rewrite
numbers). Resolved five issues:

1. **Selection criterion is NOT uniform.** Trees (CatBoost v1/v2, XGBoost)
   selected hyperparameters by validation **RMSE** (code: `if rmse<score`);
   the SVR experiment by validation **MAE** (`if converged and mae<score`).
   That is the source of the "MAE vs RMSE" discrepancy. Reproduced rankings on
   the identical 100k validation rows incl. SVR: top four (CatBoost no_event/
   event, v1/v2) within 0.005 RMSE — a near-tie. RMSE-best=catboost_v2/event,
   MAE-best=catboost_v1/no_event. Predeclared choice = CatBoost no_event; v2 is
   retrospective. SVR 3rd, XGBoost 4th, schedule last. No per-horizon selection
   (horizon is a feature).
2. **Units:** `traffic_dictionary.pdf` states NO unit for SPEED. Metadata top
   values are integer km/h ×(1/1.609344) within ±0.016 mph (step 0.6214; 99.41
   max=160 km/h). No conversion applied anywhere in pipeline. Verdict: mph
   **supported but unconfirmed** (earlier "verified" over-read the quantization;
   quantization proves the conversion, not the label). Rankings label-independent.
3. **Timestamps:** local→UTC via tz_localize(ambiguous=NaT,nonexistent=NaT).
   (time−issue)==horizon verified on ALL 8,362,927 examples and all 831 marathon
   rows. Only the meaning of `data_as_of` (receipt time) is uncertain, not the
   arithmetic.
4. **Bootstrap fixed:** session-12 clustered on eid (1,864); re-ran clustering
   on connected-component **event groups** (191 total, 83 in event-test), which
   collapses overlapping windows. Signs unchanged: event hurts at 30/60 (CIs
   above 0); CatBoost 120-min CI spans 0. Also documented overall-Δ vs
   event-stratum-Δ are DIFFERENT populations (overall 120=−0.009 vs event
   +0.014). Residual spatial dependence noted.
5. **Interpretation:** "120-min flip is noise" -> "no clear improvement
   established"; CI spanning 0 is not proof of no effect; one marathon != 
   generalization; kept closure/coverage/retrospective/test-inspection caveats.

NOTE: task referenced outputs/model_comparison/ — does NOT exist; comparison
lives in per-experiment results/ + TREE_MODELS_REPORT.md.

---

## SESSION 12 UPDATE — FINAL consistency audit + definitive tree results

New folder `outputs/final_results_audit/` (scripts + results + FINAL_RESULTS.md).
All originals preserved; nothing deleted; not committed/pushed. No new model
families, no retuning, no retraining — saved models reproduce recorded
predictions exactly (max |diff| = 0.0).

### What was verified / produced
- **Timing (UTC target−issue==horizon):** general corpus 8,362,927 rows, 0
  defects. Marathon inference file had 8 DST-crossing rows (issue 00:45 EDT →
  target 02:45 EST, true gap 180 min, labeled 120). 2026 fall-back is
  02:00 local on 2026-11-01. Found independently; matches the 831-row set.
  Excluded → 831 clean rows (300/284/247). Defect isolated to the marathon
  script; no trained model affected.
- **Feature audit:** confirmed the in_window year-1900 bug + wrong sentinel
  (''/9e9 vs 'none'/2000) + duration-in-hours (9.0 vs 540 min). `no_event`
  variants never read event cols, so their marathon preds were always valid;
  only `event` preds were corrupted. Regenerated event preds with corrected
  inputs (631/831 rows fall in the real window).
- **General test (identical 2,063,819 rows):** CatBoost `no_event` best at all
  horizons (MAE 4.73/5.49/6.38), XGBoost `no_event` second; cbma/schedule ≈
  normal. Validation picked CatBoost depth 6, XGBoost depth 4 (one model each,
  horizon is a feature). Event features do NOT help: event-cluster bootstrap
  (clustered on eid) gives positive event−no_event deltas with CIs excluding 0
  in 5/6 cells; CatBoost 120-min flip (−0.0095) spans 0 → noise.
- **Marathon corrected (831 rows, one day, exploratory):** CatBoost v1 `event`
  now modestly beats no_event (−0.11/−0.37/−0.37); v2 (corrected-route
  training) is WORSE than v1 (v2−v1 event +0.43/+0.63/+0.64) and hurts vs
  no_event. Confirms earlier finding: v2 gains were inference repair, not
  training. No CBMA for marathon (unavailable 2026-11-01). Single-day 8-road
  cluster bootstrap is weak; no significance/generalization claimed.
- Supersede banners added (not deletions) to MARATHON_MODEL_RESULTS.md,
  event_forecasting_v2_corrected/REPORT.md, MARATHON_CASE_STUDY.md; cross-ref
  banner on CONTROLLED_MARATHON_COMPARISON.md.

Artifacts: provenance_table.csv, general_test_metrics.csv,
general_event_vs_noevent.csv, general_event_bootstrap.csv,
validation_selection.csv, marathon_corrected_predictions.parquet,
marathon_corrected_metrics.csv, marathon_event_vs_noevent.csv,
marathon_event_bootstrap.csv, marathon_v1_vs_v2_controlled.csv,
marathon_corrected_provenance.json, marathon_excluded_examples.csv.

---

## SESSION 11 UPDATE — controlled audit of the v1-vs-v2 marathon comparison

New folder `outputs/controlled_marathon_audit/`. Originals (v1, v2, CBMA, data)
preserved. EXPLORATORY/retrospective. Not committed. Report:
outputs/controlled_marathon_audit/CONTROLLED_MARATHON_COMPARISON.md.
Script: scripts/controlled_marathon_audit.py.

### Root cause of the in_window bug (CONFIRMED)
tree_marathon_case.py built the target time via datetime.strptime('HH:MM') -> a
YEAR-1900 naive datetime, then compared .replace(tzinfo=NY) to 2026 EVT_START.
1900 << 2026 => window always False; `relative` was ~-66,000,000 min garbage. So
the saved marathon 'in_window' was entirely False and v1's marathon EVENT inputs
were INVALID (every row got sentinel category='', distance=9e9). Also v1 used
sentinel ''/9e9 while train.py/v2 use 'none'/2000 -> a second inference mismatch.

### The original v1-vs-v2 marathon comparison was CONFOUNDED
v1 was scored with invalid event inputs while v2 used corrected inputs -> training
and inference changed together. Controlled 2x2 fixes this.

### Controlled 2x2 (speed MAE, identical obs, 631/839 event-matched)
cell                         h30    h60    h120
v1_event orig-inputs        5.560  6.327  7.568
v1_event fixed-inputs       5.170  5.746  6.938   <- best cell
v2_event orig-inputs        5.545  6.361  7.495
v2_event fixed-inputs       5.358  6.129  7.251
no_event                    5.284  6.112  7.288
normal                      9.504  9.716  9.789

Attribution (MAE mph; neg=better):
- Inference repair (fixed-orig), model fixed: v1 -0.39/-0.58/-0.63; v2 -0.19/-0.23/-0.24  <= LARGE effect
- Training effect (v2-v1), inputs FIXED: +0.19/+0.38/+0.31  <= corrected training slightly WORSE
- Training effect (v2-v1), inputs orig: -0.02/+0.03/-0.07   (~neutral)
- v2_event(fixed) - no_event: +0.08/+0.02/-0.04  (event ~ no benefit)

### Split validity after adding 2025 marathon
PASS, no rebuild: corrected rows are 2025-11-02 (+/-2h), ALL in train, far from
train_end 2026-05-01/embargo; region was already an event window (14 Special-Event
eids); nearest-venue rule applied (race supersedes farther staging; provenance
kept). 2026 marathon is after data end -> never in train/val/test.

### no_event model check
v1 and v2 no_event .cbm differ only in embedded metadata (hash differs) but give
IDENTICAL predictions (max|diff|=0) -> correction touches only event features. Good.

### ANSWERS
- Does corrected TRAINING geometry help when inference held identical? NO -
  slightly worse on marathon (+0.19..+0.38 mph), ~neutral on general test.
- Does repaired INFERENCE alone explain the improvement? YES - the gain is from
  fixing the window/sentinel inputs (-0.19..-0.63 mph), applied to either model.
- Confounded comparison? The original session-10 v1-vs-v2 marathon table.
- Event vs no-event (clean): ~wash; event features don't clearly help.
- Split reconstruction needed? No (train-only, no boundary crossing).

### Correction to session-10 conclusion
Session 10 reported v2 event beat v1 event on the marathon; that was the
inference-repair effect, not corrected training. Under a fair held-inference
comparison, corrected training does not help the marathon. No impossible speeds.

### Artifacts
outputs/controlled_marathon_audit/results/{controlled_metrics.csv, attribution.csv,
per_road_deviation.csv, controlled_predictions.parquet, audit_summary.json} +
CONTROLLED_MARATHON_COMPARISON.md.

---

## SESSION 10 UPDATE — CatBoost v2: corrected 2025-marathon route in training

New versioned experiment `outputs/event_forecasting_v2_corrected/`. Original
`event_forecasting/` (frozen v1), CBMA, analogue, raw data all UNCHANGED (verified
git-clean). EXPLORATORY (test + 2026 marathon already inspected). Not committed.
Report: outputs/event_forecasting_v2_corrected/REPORT.md.

### Scripts
catboost_v2_corrected.py (build+train), catboost_v2_evaluate.py, catboost_v2_plot.py.

### Commands
```sh
python3 scripts/catboost_v2_corrected.py
python3 scripts/catboost_v2_evaluate.py
python3 scripts/catboost_v2_plot.py
```

### Why v1 omitted the 2025 marathon (verified)
train.py admits an event only if cemsid -> exactly ONE permit-area polygon
(len(areas[x])==1). Race eid 823664 has a MULTI-area cemsid ('3566, 0, 4990,...'
along the route) -> matched no single area -> dropped. Its single-venue 'Viewing
Area'/staging permits (Special Event) matched (11/47) and are what v1 saw.
mapped_events/examples/splits/*.cbm were never rebuilt with the corrected route.

### Correction (geometry-only, 1.5 km rule per config.json)
Reused frozen examples.parquet; for 2025-marathon-window rows (08:00-18:00 ET
+/-2h) on roads <=1.5 km of the corrected route_2025.geojson, set event exposure
to the race where it is the NEAREST venue (0-5.4 m for core roads), provenance of
superseded permit kept. 3,155 window rows -> 2,320 set to race across 17 roads,
all in TRAIN. 2026 marathon stays outside train/val (after 2026-09-30).
Retrained matched no_event+event, same seed/features/sample-rows/budget.

### Results (EXPLORATORY)
- General test: v2_no_event == v1_no_event EXACTLY (max diff 0.0; correction only
  touches event model). v2_event ~ v1_event (<=0.01 mph; 2025 marathon is a tiny
  slice of 5.2M train rows). Event still ~>= no_event.
- Marathon 2026 (631/839 event-matched, speed MAE): v2_event beat v1_event at all
  horizons (30: 5.335 vs 5.560; 60: 6.086 vs 6.327; 120: 7.207 vs 7.568) and now
  matches/slightly beats no_event at 60/120. Correction removed most of the
  event-feature penalty on the marathon; small, not decisive. Recent-traffic
  models still dominate normal(9.5-9.8)/analogue(8.2-8.4).
- Per-road: most monitored highways FASTER than normal in window; v2 predicted
  deviations move toward actual vs v1 but under-shoot. Associations, not causal.

### ANSWERS
- Absent because of single-CEMS-area matching rule vs the race's multi-area cems.
- Now included: 2,320 train examples, 17 roads (Bklyn/Man GOW/BQE/FDR + approaches).
- Corrected event info: general ~no change; marathon slightly improved (event
  penalty removed, marginal gain at 60/120). Did NOT force a favorable result.
- Uncertain: one event (no generalization); 0.5km Bronx manual splice; closure
  status unknown; mph/tz inherited; 2026 window morning-only; event-wide (not
  local-passage) timing.

### Untouched-evaluation proposal
Propose a later, not-yet-examined period (e.g. Nov-2027 marathon, or post-
2026-09-30 traffic once collected), fully held out from train/tune/inspection.
NOT validated here — only proposed.

### Artifacts
outputs/event_forecasting_v2_corrected/{config.json, REPORT.md,
results/*.cbm, tuning.csv, predictions.parquet, *_importance.csv,
correction_provenance.csv, general_comparison.csv, marathon_comparison.csv,
marathon_road_deviations.csv, marathon_predictions_v2.parquet,
v2_vs_v1_comparison.png}.

---

## SESSION 9 UPDATE — XGBoost (new) + CatBoost (reused) + marathon case

Separate experiment `outputs/tree_models_xgb/`; reuses `outputs/event_forecasting/`
(CatBoost). Does NOT touch frozen CBMA / prior comparison / analogue. Full report:
`TREE_MODELS_REPORT.md`. Nothing committed. Installed catboost 1.2.10, xgboost
2.1.4 (+ brew libomp for OpenMP).

### Scripts
xgb_matched.py, tree_marathon_case.py, tree_plots.py.

### Commands
```sh
python3 outputs/restore_experiment_parts.py     # reassemble examples.parquet
python3 scripts/xgb_matched.py
python3 scripts/tree_marathon_case.py
python3 scripts/tree_plots.py
```

### Already run / reused
- CatBoost DONE (event_forecasting): no_event/event/schedule, 8.36M examples,
  test 2.06M on 93 roads/1864 events, 1.5km radius, May/Jul splits. VERIFIED:
  saved .cbm reload reproduces recorded MAE exactly (no_event 4.73/5.49/6.38,
  event 4.79/5.51/6.37). Not retrained.
- XGBoost did NOT exist; linear SVR exists (not re-run). No prior marathon eval.

### Newly trained
- Matched XGBoost (no_event/event/schedule) on IDENTICAL examples/splits/sample
  rows/features/budget as CatBoost. All-period MAE: no_event 5.72/6.28/7.04,
  event 6.10/6.47/7.05 (30/60/120); both >> normal/CBMA (~8.1). depth 4 selected.

### Did event info help? NO (both)
- General test event-cluster bootstrap (resample eid), event-noevent MAE: CatBoost
  +0.11/+0.07/+0.04, XGBoost +0.48/+0.33/+0.18 — all CIs EXCLUDE 0 => event worse.
- SHAP/gain: recent-traffic + historical dominate; event tiny.

### Marathon case (EXPLORATORY)
- Trees trained thru 2026-10-01 => predate 2026-11-01. Trees did NOT learn the
  2025 race (eid 823664 absent from mapped_events; only its Special-Event viewing
  permits matched; corrected route NOT in tree training).
- 8 geography/coverage-selected roads, all 0-5.4m from official 2026 route =>
  marathon MATCHES under frozen 1.5km; event-aware trees got real event features
  (radius unchanged). Targets <=14:45.
- Marathon-day speed MAE: Cat no_event 5.28/6.11/7.29 (BEST) < Cat event < XGB
  no_event < XGB event; analogue(ref+2025dev) 8.29/8.39/8.22 beats normal
  9.50/9.72/9.79. Event features HURT here too. Recent traffic carries the skill;
  analogue/schedule use NO recent traffic (different info class).

### FINAL ANSWERS
- Already run/reused: CatBoost (3 variants, verified). Newly trained: XGBoost
  (3 variants). 
- Used marathon info? Both event-aware variants DID receive marathon features
  (matched at 1.5km) — unlike frozen CBMA which fell back to zero.
- Best under predeclared validation MAE by horizon: CatBoost no_event (lowest val
  RMSE/test MAE every horizon); XGBoost second.
- Marathon adjustments (event features): HURT, not helped, both families.
- Blockers: trees not trained on corrected marathon geometry (separate versioned
  rebuild needed, not a patch); 2026 window morning-only; one event != generalization.

### Artifacts
outputs/tree_models_xgb/results/ (xgb models, predictions, metrics, importance,
plots, summary) + outputs/tree_models_xgb/marathon/ (predictions, metrics, plot).

---

## SESSION 8 UPDATE — 2025->2026 marathon historical-analogue experiment

A SEPARATE, EXPLORATORY experiment in `outputs/cbma/marathon_analogue/`. Does NOT
touch frozen CBMA or CatBoost/SVR models/reports. Full writeup:
`MARATHON_ANALOGUE_2025_TO_2026.md`. Nothing committed.

### New scripts (untracked)
analogue_route_2025.py, analogue_candidates.py, analogue_forecast.py,
analogue_plots.py.

### Commands
```sh
python3 scripts/analogue_route_2025.py
python3 scripts/analogue_candidates.py
python3 scripts/analogue_forecast.py
python3 scripts/analogue_plots.py
```

### 1. Corrected 2025 geometry
- Verified: 2025 race (eid 823664) DOES carry a full permit street-text route;
  geocoder had collapsed it to one staging polygon (preserved on disk).
- 2026 KML re-fetched byte-identical (42.37 km). 2025 route built from the verified
  2026 line with ONLY the Bronx splice replaced by 2025 permit routing (old Bronx:
  E135->Alexander->E138->Madison Ave Bridge; NO 2026 E141/Third detour). 2025
  route = 42.36 km, shared sections identical to official, validated beyond length.

### 2. Comparable roads
- Both routes matched at frozen 150 m. Exposure changed between years: 0 links
  (Bronx reroute touches no monitored road). 8 eligible candidates (Brooklyn/
  Manhattan GOW/BQE/FDR), comparable both years + >=20 pos bins both race days.
  No link labeled open/closed. Coverage: 2025-11-02 64-92 bins; 2026-11-01 42-56
  (export ends ~14:56). DST fall-back hour excluded, not the whole day.

### 3-4. Analogue forecast + eval (A=reference, B=reference+2025 deviation)
- 2025 normal = pre-event 2025 Sundays (ONLY 4: Oct 5/12/19/26 -> LIMITED).
  2026 normal = ~50 pre-event Sundays excluding 2025-11-02. Clock-time alignment.
  Fallback to 0 where no 2025 support (20/839 slots). No 2026-accuracy tuning.
- Horizons identical per target (no recent-traffic feature) -> not independent.
- RESULTS (839 forecasts, targets <=14:45): A MAE 9.23/RMSE 12.23;
  B MAE 8.30/RMSE 11.88. All 8 roads got nonzero adjustments. MIXED per-road:
  4 improved (4616318 -6.61, 4616271 -4.18, 4616226, 4616319), 4 worsened
  (4616220 +4.05, 4616329, 4616332, 4616257). Overall win driven by 2 Gowanus/BQE
  links where 2025 afternoon slowdown recurred.

### Distinctions / limits
EXPLORATORY + retrospective (2026 already inspected); one marathon/year => no
generalization or significance; deviations ASSOCIATED with marathon day, not
causal; adjacent OPEN highways not the closed deck; 2025 reference <=4 Sundays.
DISTINCT from frozen CBMA (which never used the 2025 marathon, R3 zero) and from
CatBoost/SVR comparisons.

### Artifacts (outputs/cbma/marathon_analogue/)
route_2025.geojson, route_2026_verified.geojson, route_correction_v1.json,
cross_year_candidates.csv, cross_year_summary.json, normal_ref_profiles.csv,
deviations_2025.csv, predictions.csv.gz, metrics.json, metrics_by_road.csv,
analogue_road_forecasts.png, routes_2025_2026_map.png.

### Next steps
More pre-event same-weekday history would strengthen the 2025 reference; obtain
official DOT closure schedule; a full 2026 race-day+evening export for the
afternoon/evening window. Still do NOT merge this into frozen CBMA.

---

## SESSION 7 UPDATE — forensic audit: was the 2025 marathon used to train CBMA?

Read-only audit (no threshold change, no relabel, no refit, no 2026 tuning).
Full report: `AUDIT_2025_MARATHON.md`. Script: `scripts/audit_2025_marathon.py`.

### ANSWER: NO — the 2025 NYC Marathon was NOT used to train CBMA.
- **Q1:** the 4 "Athletic Race / Tour" training groups (G015136/137/169/170) are
  ALL one event — **Tour de Bronx - 25 Mile Route (eid 884562), 2025-10-05**, on
  4 Bronx roads. The marathon is not among them.
- **Q2:** the 2025 TCS NYC Marathon (eid **823664**, Athletic Race / Tour,
  2025-11-02) was normalized and geocoded, but geocoded to ONE Brooklyn permit
  staging polygon ~**1,577 m** from the nearest monitored link => **excluded at
  road-matching (R2, >150 m)** => never in any training group/profile. (Distinct
  from ~50 ceremony/viewing/staging records typed Special/Street/Production.)
- **Q3:** Nov-2-2025 traffic EXISTS and is fully usable on the 8 case-study roads:
  92/96 bins each (4 missing = DST fall-back 01:00-01:59, excluded, not the whole
  day), full before/during/after coverage, geometry recovered.
- **Q4:** min_support=5 counts distinct TRAINING `event_window_group` IDs
  (ROAD-SCOPED connected windows) carrying the exact event_types label. Marathon
  added 0 groups (never matched); the type cell has only 4 (all Tour de Bronx) < 5.

### Four-way blocker classification
- Missing historical traffic: NO (Nov-2-2025 present).
- Missing/unresolved event geometry: PARTIAL — geocoded only to a staging polygon,
  not the route (the actual failure).
- Excluded from training split: YES (consequence of no road match).
- Observations rejected by support threshold: NO marathon obs existed to reject;
  separately the Tour-de-Bronx-only category (4 groups) is < 5.

### Historical-analogue experiment: data-FEASIBLE (not yet run)
2025-11-02 traffic exists on the 8 roads => could compute 2025 deviations from the
training-only normal reference and transfer to a 2026 pre-event forecast. Must be
labeled a one-event analogue, kept independent of 2026-11-01, and NOT presented as
the frozen CBMA model (which does not use the 2025 marathon). Not executed this
session (audit only).

### Artifacts (outputs/cbma/marathon_feasibility/)
audit_2025_marathon.json, q1_athletic_race_tour_training_groups.csv,
q3_nov2_2025_coverage.csv; AUDIT_2025_MARATHON.md.

---

## SESSION 6 UPDATE — official marathon route + event-as-input + CBMA compat audit

Fixed the route properly, supplied the marathon as a prediction-time event, and
audited whether the frozen CBMA model applies an adjustment. v1/v2 preserved;
nothing committed. Details in `MARATHON_CASE_STUDY.md` (v3 section).

### New scripts (untracked)
- `scripts/marathon_route_official.py` — extract+validate OFFICIAL route from KML.
- `scripts/marathon_feasibility_v3.py` — recompute distances + corrected statuses.
- `scripts/marathon_event_input.py` — prediction-time event record + CBMA compat audit.
- `scripts/marathon_case_study_v3.py` — event-aware forecasts + metrics.
- `scripts/marathon_plots_v3.py` — official map + broken-line per-road plots.

### Commands run
```sh
curl -A Mozilla/5.0 -o /tmp/marathon.kml \
  "https://www.google.com/maps/d/kml?mid=1pHIR8TGIl2liF3A2oR52Z1RPPi_una0&forcekml=1"
python3 scripts/marathon_route_official.py
python3 scripts/marathon_feasibility_v3.py
python3 scripts/marathon_event_input.py
python3 scripts/marathon_case_study_v3.py
python3 scripts/marathon_plots_v3.py
```

### 1. Route repair (DONE properly)
- v1 route was 36.4 km (vs 42.195 km) => it cut corners; "no shortcuts" was NOT
  justified. Replaced with the OFFICIAL NYRR My-Maps KML `Course (BLUE)`:
  **42.372 km, 210 vertices** (0.42% of official). Saved
  `marathon_route_official.geojson`. Validated beyond max-segment (length within
  2%, median spacing 34.6 m, the 11 long segments are bridges, 5-borough envelope).

### 2. Road-status labels corrected
- No link called "confirmed open". Race deck = inferred closed (Verrazzano, all
  dead). 14 adjacent highways (GOW/BQE/FDR/TBB) = `status_UNKNOWN`. No official
  closure schedule obtained -> closure UNKNOWN for all non-deck links.

### 3. Event supplied as prediction-time input (NOT training)
- `marathon_event_record.json`: event_type `Athletic Race / Tour` (documented NYC
  permitted-events category, not chosen by accuracy); runner-on-course hours
  08:00-17:00 kept distinct from segment closure times; official geometry source.

### 4. Frozen CBMA compatibility (KEY RESULT)
- Event maps to the schema and **spatially matches 20 links within the FROZEN
  150 m rule** (real match). Category exists in training profiles BUT its type
  cell has only **4 distinct event groups < min_support 5** => every matched road
  falls back to **adjustment 0, reason R3 (no supported learned adjustment)**.
  Distinguished from R1 (no record) and R2 (no match). Radius NOT widened,
  min_support NOT lowered, training untouched. Window feature = membership only
  (no setup/duration sub-windows invented).

### 5. Evaluation (restricted window)
- 8 roads by geography+coverage; 831 forecasts; targets <= Nov-1 14:45 local.
- All rows `event_aware_zero_fallback(R3)` => CBMA == normal: overall MAE 9.17 /
  RMSE 11.94; by horizon 8.93 / 9.13 / 9.50 MAE. Per-road MAE 2.94..17.40.
- Plots break lines across missing bins. Deviations NOT attributed to marathon.

### FINAL ANSWER
Did the model use marathon info? YES (matched 20 links). Which roads got
adjustments? NONE (all R3 zero). Did adjustments improve predictions? No change
(CBMA==normal); the frozen model has no supported learned adjustment for the
marathon category. Blocker = missing learned event support (R3), not geometry /
coverage / spatial matching.

### Artifacts (outputs/cbma/marathon_feasibility/, v3 alongside v1/v2)
marathon_route_official.geojson, route_validation_v3.json, candidate_links_v3.csv,
coverage_summary_v3.json, marathon_event_record.json, cbma_compatibility_audit.json,
marathon_case_study_v3.json, marathon_predictions_v3.csv.gz, marathon_metrics_v3.csv,
overview_map_v3.png, marathon_road_forecasts_v3.png.

### Exact next steps
1. To get a nonzero marathon adjustment WITHOUT breaking the frozen experiment:
   needs more training events of category `Athletic Race / Tour` near monitored
   roads (raise its distinct-group support >=5), or a documented model revision.
2. Obtain official 2026 DOT closure schedule to replace UNKNOWN statuses.
3. Full race-day + evening DOT export (through Nov-2 00:00) + matched Sundays
   before any effect claim.

---

## SESSION 5 UPDATE — marathon route CORRECTED + retrospective case study

Corrected the v1 marathon feasibility (which wrongly claimed the course was
unchanged since 1976) and ran a restricted retrospective CBMA case study.
Full writeup: `MARATHON_CASE_STUDY.md`. v1 outputs preserved; not committed.

### Correction
- Authoritative source fetched: https://prod.nyrr.org/tcsnycmarathon/the-course.
  The 2026 course has a **Bronx change** (first change in 15 years): after Willis
  Ave Bridge -> L E135 St -> R Alexander Ave -> L E141 St -> L Third Ave ->
  R E138 St -> Madison Ave Bridge. Official PDF map URL recorded. Route rebuilt
  as a denser MANUAL approximation (33 vertices), VALIDATED: 36.4 km, no
  straight-line shortcuts (max seg 3.2 km), start/finish placed correctly.
  Whole route re-checked, not just the Bronx.

### New scripts (untracked)
- `scripts/marathon_feasibility_v2.py` — corrected route + coverage reassessment.
- `scripts/marathon_case_study.py` — frozen normal/CBMA forecasts, restricted window.
- `scripts/marathon_plots.py` — corrected map + per-road actual/normal/CBMA plots.

### Commands run
```sh
python3 scripts/marathon_feasibility_v2.py
python3 scripts/marathon_case_study.py
python3 scripts/marathon_plots.py
```

### Coverage recheck (actual)
- Race-deck monitored links = 2 Verrazzano (VNB), both DEAD all-zero (0 valid).
- The ≤50 m "on-route" links are grade-separated highways (GOW/BQE/FDR), marked
  status-uncertain (grade separation NOT assumed open; no official closure polygon).
- Nov-1 data ends ~14:56 local => only targets <=14:45 evaluable (morning-early
  afternoon). Missing period to obtain: 2026-11-01 15:00 -> 2026-11-02 00:00 local.
- 9 candidates pass geography+coverage (>=20 Nov-1 valid bins, usable>=50%,
  recovered geometry): Gowanus/BQE/FDR Brooklyn+Manhattan. QMT excluded (sparse).

### Case study (actual)
- Frozen model predates Nov 1 (train boundary 2026-06-13); reused, not refit.
- **Event match NONE** (no 2026-11-01 marathon geometry in frozen event data;
  150 m rule unchanged) -> CBMA adjustment 0 -> **CBMA == normal**. Reported, not
  hidden; radius not changed, no adjustment invented.
- 964 forecasts (30/60/120 min). Overall MAE 10.42 / RMSE 13.76 mph (normal=cbma).
  By horizon: 30->10.07, 60->10.34, 120->10.93 MAE. Per-road MAE 2.94..18.25.
- Suggestive (NOT causal): some Brooklyn/Manhattan highways show large negative
  deviations during race hours; cannot be attributed to the marathon with one
  partial day and no race-day baseline. Nearby OPEN highways, not the race deck.

### GO/NO-GO
GO (restricted): nearby OPEN-highway speeds, covered morning-early-afternoon only.
NOT a closed-route/closure test (deck unmonitored) and NOT a full-day study.

### Artifacts (outputs/cbma/marathon_feasibility/, v2 alongside preserved v1)
coverage_summary_v2.json, candidate_links_v2.csv, marathon_sources.json (updated
in v1 dir), marathon_case_study.json, marathon_predictions.csv.gz,
marathon_metrics_by_road_horizon.csv, overview_map_v2.png, marathon_road_forecasts.png.

### Exact next steps
1. Obtain official 2026 NYC DOT marathon closure schedule (segments+times) to
   firmly classify closed vs open links.
2. Obtain full race-day + evening DOT export (through Nov-2 00:00 local) and
   matched comparison Sundays before any effect claim.
3. Marathon is not in the frozen event data; to CBMA-adjust it, it must be added
   as an event with geometry on/near a monitored road (none currently qualify).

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
