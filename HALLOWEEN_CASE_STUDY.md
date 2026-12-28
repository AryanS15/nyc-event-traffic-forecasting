# Halloween Parade retrospective case study (Oct 31 – Nov 1, 2026)

Retrospective test of the frozen CBMA baseline on the NYC Halloween Parade using
the newly downloaded `DOT_Traffic_Speeds_20261112.csv`. Reuses the established
cleaning, 15-minute aggregation, DST handling, event-matching, and frozen
training profiles. No new thresholds were invented for this event; nothing was
trained/tuned on the case-study dates. Source files preserved; not committed.

## Headline result

**CBMA could not be meaningfully tested on the parade's roads, because the
monitored sensor network does not cover the parade route.** On the roads that do
have valid data, CBMA was identical to the normal-speed baseline for this event
(no parade road match → zero event adjustment). This is a **coverage limitation,
not a model success or failure.**

## 1. New traffic data — inspection & cleaning (`inspection.json`)

- File `DOT_Traffic_Speeds_20261112.csv`, sha256 recorded. Full Socrata export
  (uppercase cols; extra `ID`, `STATUS`, `ENCODED_POLY_LINE`, `OWNER`,
  `TRANSCOM_ID`) with 12-hour local timestamps.
- **36,960 rows; 125 links; all 5 boroughs.**
- **Date coverage CONFIRMED:** local 2026-10-31 14:57 → 2026-11-01 14:56. Covers
  Oct 31 afternoon/evening AND after-midnight Nov 1 departures. No substitution.
  Rows/date: 2026-10-31 = 13,612; 2026-11-01 = 23,348.
- Units: speed mph, travel_time seconds (unchanged, provisional).
- **0 exact duplicate rows; 1 negative travel_time.**
- **STATUS column (new vs training download):** `0` = valid (23,294 rows);
  `-101` = sensor error/unreliable (13,666 rows, of which 11,547 are the exact
  `(0,0)` no-reading sentinel). Preserved as a quality flag in `status_flags.csv.gz`.
  Confirms the project's existing policy: `(0,0)`/no-reading rows are NOT
  congestion. STATUS was reported, not used to invent a new rule.
- **DST (Nov 1, 2026 fall-back):** local 01:00–01:59 repeats. **2,460 rows** fall
  in that ambiguous hour; the established `prepare_raw_traffic.py` flags them
  `unresolved_dst_timestamp` and **excludes** them (not guessed). Reproduced here.
- Cleaning run with the repo's own `prepare_raw_traffic.py` (15-min,
  positive_only): **36,960 rows → 11,612 bins; 8,090 with positive speed;
  2,460 DST-unresolved; wrong_local_date = 0.** No new thresholds.

## 2. Event & monitored-road coverage (`halloween_match.json`)

- **Parade identified:** `event_id 890485` — "The 52nd Annual New Yorks Village
  Halloween Parade" (Manhattan, type Parade). Route per permit text: **Avenue of
  the Americas (6th Ave), ~Spring St → ~W 18 St**, with associated side-street
  closures (Sullivan, Spring, Broome, W16–18 St).
- **Two blockers for applying the pipeline's matching rule to this parade:**
  1. **Occurrence-date mismatch:** the dataset's parade record is dated
     **2025-10-31**, not 2026. The event snapshot (Oct 2025 – Sep 2026) contains
     **no 2026-10-31 parade occurrence** (0 Parade/street events on that date).
  2. **No geocoded geometry:** the parade's location is street-text
     (`spatial_match_status = unresolved_text_location`); it has **0 matches** in
     `event_location_matches` (the geocoder only resolves park/CEMS/athletic
     polygons, not arbitrary street routes). So there is no pipeline polygon.
- To still assess coverage, the 6th-Ave corridor was reconstructed **manually
  from the permit text** (clearly flagged as manual, not a pipeline geometry) and
  the **established rule** (min distance to road polyline, EPSG:2263 m, radius
  150 m from `finalize_splits.py`) applied:
  - **No monitored road within 150 m** (or even 500 m).
  - Nearest roads: `4616325` (607 m), `4616337` (1,062 m), `4616324` (1,068 m) —
    **all three are dead/quarantined all-zero sensors** (STATUS −101, 0
    positive-speed bins on these dates). Nearest road with valid data is the
    Lincoln Tunnel (`4329507`, ~1,197 m) — not on the route.
- **Verdict:** the monitored DOT network (highways/major arterials: West Side
  Hwy, Lincoln Tunnel, FDR, etc.) **does not cover the Village Parade surface
  streets.** Per instruction, the radius was **not** widened to manufacture a
  match. Closed/route roads near the parade that have no readings are left as
  absent data — **not** interpreted as zero speed.

## 3. Frozen forecasting setup

- Reused frozen, training-only artifacts: `normal_speed_profiles.csv.gz`
  (road × weekday × minute-of-day, 73,695 cells) and `cbma_profiles.csv.gz`
  (training event-category residuals, `min_support = 5`). **No refit needed.**
- Training targets end at `boundary_1 = 2026-06-13`; the case study is
  2026-10-31/11-01, **strictly later** — training predates the case and was never
  used for any selection here.
- **Retrospective assumption (stated, not claimed as real):** the parade schedule
  and route are assumed known at prediction time. We did NOT issue these
  forecasts before the parade; this is a backtest.

## 4. Recreated forecasts (`forecast_predictions.csv.gz`)

- Window: **2026-10-31 15:00 → 2026-11-01 02:00 America/New_York.**
- Horizons 30/60/120 min; issue allowed only when the 4 preceding 15-min bins are
  observed; target must be an observed bin (no interpolation). Inputs strictly ≤
  issue time; event-relative timing uses the known schedule, never future traffic.
- Per row: issue time, target time, road, normal pred, CBMA adjustment, CBMA pred,
  actual speed, event phase, match flag.
- **92 roads, 9,000 forecast rows.** 0 roads carry a parade adjustment →
  `cbma_adjustment = 0` everywhere → **CBMA == normal** for this event.

## 5. Evaluation (`metrics.json`, `metrics_by_horizon_phase.csv`, `metrics_by_road.csv`)

Identical observations for both models. MAE/RMSE in mph.

| cohort | model | MAE | RMSE | n |
|---|---|---|---|---|
| overall | normal = cbma | 8.47 | 13.63 | 9,000 |
| 30 min | normal = cbma | 8.49 | 13.54 | 3,238 |
| 60 min | normal = cbma | 8.46 | 13.59 | 3,058 |
| 120 min | normal = cbma | 8.47 | 13.76 | 2,704 |
| before (pre-19:00) | normal = cbma | 8.98 | 13.36 | 2,492 |
| during (19–23:00) | normal = cbma | 8.13 | 13.61 | 4,643 |
| after (post-23:00) | normal = cbma | 8.66 | 14.02 | 1,865 |

- **CBMA shows no change vs normal-speed** here (by construction — no event
  match). We cannot credit or blame CBMA for the parade.
- Wide per-road spread: best MAE 0.91 mph (`4616299`), worst 47.9 mph
  (`4616250`). Many highway links forecast well; a few are far off.
- **Model failure flagged honestly:** 7 of 92 roads have |case-study mean − frozen
  training-profile mean| > 20 mph. Example `4616250`: training normal ≈ 16 mph but
  Oct-31 actual ≈ 64 mph (~48 mph regime shift). The frozen seasonal profile
  (training ended June 2026) is stale/incorrect for these links in late October —
  a genuine limitation of applying a fixed weekday/time-of-day profile months later.
- See `halloween_road_forecasts.png` (actual vs normal vs CBMA per road, parade
  window shaded; parade-corridor sensor shown as dead/no-data).

## Optional travel-time delay

Not computed. A defensible per-link additional-travel-time estimate needs a
reliable reference speed and link length on the covered roads; more importantly,
**none of the covered roads are on the parade route**, so any delay number would
not describe parade impact. Not reported to avoid a misleading figure.

## Limitations

1. **Coverage, not model, is the binding constraint.** The monitored network does
   not cover the Village Parade; the parade-specific CBMA test is **not possible**
   with this data. Nearest sensors are dead.
2. **Occurrence-date mismatch:** the parade record is 2025, the traffic is 2026;
   there is no 2026 parade occurrence or geometry in the snapshot.
3. **Retrospective availability** assumed, not verified (no permit publication
   times).
4. **Stale frozen profiles** for ~7 roads (>20 mph drift) → large errors unrelated
   to the event.
5. **Single case study**; not evidence of performance on unseen events. Other
   Halloween activity, weather, and incidents also affect NYC traffic.
6. Speeds mph and timestamps NYC-local remain provisional/unconfirmed assumptions.

## Run instructions

```sh
# from PA_Project/ ; expects ../DOT_Traffic_Speeds_20261112.csv and the frozen
# modeling artifacts in outputs/cbma/modeling/
python3 scripts/halloween_prepare.py        # inspect + convert new export
python3 scripts/prepare_raw_traffic.py \
        --input outputs/cbma/halloween/raw_daily \
        --output outputs/cbma/halloween/prepared   # ESTABLISHED cleaning
python3 scripts/halloween_match.py           # parade id + event-road coverage
python3 scripts/halloween_forecast.py        # frozen normal + CBMA forecasts + metrics
python3 scripts/halloween_plots.py           # per-road plots
```

## Deliverables

- Scripts: `halloween_prepare.py`, `halloween_match.py`, `halloween_forecast.py`,
  `halloween_plots.py` (+ reused `prepare_raw_traffic.py`).
- Data: `outputs/cbma/halloween/raw_daily/`, `prepared/road_time_provisional.csv.gz`,
  `status_flags.csv.gz`, `forecast_predictions.csv.gz`.
- Reports/metrics: `inspection.json`, `halloween_match.json`, `metrics.json`,
  `metrics_by_horizon_phase.csv`, `metrics_by_road.csv`,
  `halloween_road_forecasts.png`.
