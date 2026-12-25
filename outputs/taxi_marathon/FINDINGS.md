# Taxi journeys around the NYC Marathon — exploratory findings

Separate, reproducible study. **No forecasting models trained.** Prior project
pipelines (road-speed CBMA / CatBoost / XGBoost / SVR / historical analogue) are
untouched. All outputs live under `outputs/taxi_marathon/`. Nothing committed.

Scripts (run in order) and what they do are listed in `HANDOFF_taxi.md`.

---

## Data verified (Section 1)

- **Row counts match prior statement.** November 2009–2024 total =
  **145,134,465** rows (stated ~145.1 M). See `results/inventory_summary.json`.
- **Three schema families confirmed** (`results/inventory_audit.json`):
  - 2009: `Start_Lon/Lat`, `End_Lon/Lat`, CamelCase datetimes, no zone IDs.
  - 2010: pickup/dropoff lon/lat, lowercase datetimes, no zone IDs.
  - 2011–2025: `PULocationID`/`DOLocationID`, `tpep_*` datetimes.
  - Correction to the brief's hint: **2011–2015 already carry populated zone
    IDs** (1–265). TLC switched the public feed to zone IDs in mid-2016, so
    pre-2016 IDs here were **back-assigned from coordinates by the source** — a
    documented assumption, not raw-metered zones.
- **Lookup**: 265 IDs; shapefile has **263** geographic zones (EPSG:2263); IDs
  264 (Unknown) and 265 (Outside NYC) have no boundary. Confirmed.
- **Distance unit = miles** (TLC data dictionary: "elapsed trip distance in miles
  reported by the taximeter"), corroborated empirically: median implied speed
  9–11 mph (miles) vs an implausible 5–7 mph if km.
- **Timestamps** are naive local wall-clock (`America/New_York`), no tz in the
  data. Out-of-month rows are negligible (0 pre-2017; tens–hundreds after).
- **DST**: the marathon Sunday **is the DST fall-back day every year** (both are
  the first Sunday of November). The repeated local 01:00–01:59 hour is
  ambiguous; trips with pickup or dropoff in that hour (3.5k–57k/yr) are
  **flagged `dst_ambiguous` and excluded from duration** (kept in the data). The
  race windows are daytime, so this does not touch the analysis windows.
- Dates verified: every non-cancelled date = first Sunday of November and is a
  Sunday (`results/marathon_dates_provenance.json`). **2012 (Sandy) and 2020
  (COVID) cancelled**, handled as placebos only.

## Cleaning (Section 2)

Harmonized schema restricted to **November Sundays** (+ Oct-2025 Sundays), the
unit the comparison needs; avoids any 145 M-row combined file. Per-year
exclusion counts in `results/cleaning_counts.json`. Rules: duration ≤0 /
>24 h / DST-ambiguous → `dur_valid=False`; distance <0 invalid, =0 and >200 mi
flagged (**long trips kept, not deleted**). 2009/2010 endpoints spatially joined
to zones (EPSG:2263); ~3% unmatched, flagged; applying current boundaries to
2009/2010 is noted as an assumption.

## Geographic exposure (Section 3)

Only one machine-readable course exists in the project: the **official 2026 NYRR
KML** (42.37 km). Applied to all years as an approximation (five-borough course
stable except a minor 2026 Bronx reroute); **zone-level association only — a zone
pair does not imply the taxi used the course.** `results/zone_exposure.csv`:
**26 on-course zones** across all five boroughs (Fort Wadsworth, Bay Ridge, Park
Slope, Williamsburg, LIC, Mott Haven, Harlem, Central Park, Lenox Hill). Map:
`figures/zone_exposure_map.png`.

## Comparison design (Sections 4–5)

Pre-registered before inspecting effects: unit = directed zone pair × departure
window; Marathon Sunday vs other same-November Sundays (+ Oct-2025 for 2025);
MIN_TRIPS=30 (sensitivity 20/50); duration from `dur_valid` trips; **uncertainty
clustered on days**, not trips. Years analyzed separately (`results/
per_year_coverage.csv`, `results/comparison_pairs.csv`).

---

## Measured patterns (event-associated, NOT causal)

### Duration — mostly a small *speedup*, not a slowdown
Across all 15 non-cancelled years, the **median supported zone pair is ~3–10%
FASTER** in the race window on Marathon Sunday, and only **24–38% of pairs are
slower**. This is consistent with lower overall Sunday-morning traffic/demand,
not marathon congestion. The **placebo check confirms this**: 2012 (cancelled,
Sandy) shows the *same* ~−12% speedup, so the citywide speedup is not
marathon-driven. 2020 is anomalous (pandemic, 8–93 pairs) and is not a clean
control.

### Course-exposed pairs are relatively slower
Pairs touching the course are **slower far more often** than non-exposed pairs,
robustly across thresholds (`results/exposure_contrast.csv`,
`results/sensitivity_min_support.csv`):

| threshold | non-exposed % slower | course-exposed % slower |
|---|---|---|
| ≥20 trips | 16.1% | 37.7% |
| ≥30 trips | 13.7% | 37.1% |
| ≥50 trips | 11.3% | 36.4% |

So the marathon **removes the citywide speedup near the course** and pushes a
sizable minority of course pairs into real slowdowns. But even course-exposed
pairs have a net **median of −5.8%** (still slightly faster); day-clustered 95%
interval [−7.3%, −4.2%] (15 marathon-day clusters, `results/
day_clustered_uncertainty.json`).

### Distance — essentially unchanged
Median trip-distance differences are ~0–2% in every year. There is **no broad
evidence of longer distances (detours)** at zone-pair resolution. Endpoint
variation within large zones can move both distance and duration, so small
distance shifts are not interpretable as route detours.

### Trip counts — roughly flat on net
Median trip-count change per pair is small (−12% to +4% across years), no
consistent collapse. A change in completed taxi trips cannot tell us how many
travelers cancelled or switched to transit.

### Interpreting duration+distance together
Where course pairs slow with ~unchanged distance, that is consistent with
**slower movement** near closures. We see little systematic distance increase,
so detour-lengthening is not broadly supported here.

## Honest examples (Section 6, `results/selected_examples.json`, `figures/example_pairs_map.png`)

Rule: well-supported (marathon_n≥100, comp_days≥3), 2023–2025, race window,
course-exposed; one speedup, one slowdown, one near-zero — **not** picked for the
biggest delay.

- **Slowdown:** Lenox Hill West → Lenox Hill East (2025, both on-course):
  marathon 14.9 min vs comparison 4.7 min (range 3.8–4.8) — **+219%**, distance
  +139%, beyond the comparison-day range. A short crosstown trip blocked by the
  1st-Ave course.
- **Speedup:** Penn Station/Madison Sq West → Times Sq (2024): 8.4 vs 14.6 min
  (−43%), distance ~flat — faster, away from the course.
- **Little/no change:** Upper East Side North → East Harlem South (2025):
  4.9 vs 4.9 min (0%), distance +2%, though trip count +260%.

---

## The five required answers

1. **Which years and zone pairs are usable?** 15 marathon years (2009–2011,
   2013–2019, 2021–2025); 2012 and 2020 only as placebos. Usable directed pairs
   per year range from ~1,300 (2009–2015) down to ~280–430 (2021–2025) at ≥30
   trips (demand fell sharply after 2019). Best-supported pairs are dense
   Manhattan intrazone/short crosstown trips and course-adjacent zones.
2. **Longer durations / distances / fewer trips?** Net across comparable
   journeys, **no** — median journeys are slightly *faster*, distances are
   ~unchanged, trip counts roughly flat. **Course-exposed pairs** are the
   exception: slower far more often (≈37% vs ≈13%), with some large localized
   slowdowns. No broad distance (detour) signal.
3. **Consistent across years?** Yes, strikingly: the small-speedup +
   course-relative-slowdown pattern holds every year 2009–2025 and survives
   MIN_TRIPS 20/30/50. 2020 (pandemic) is the only anomaly.
4. **What more is needed?** Official year-specific course geometry and **DOT
   street-closure schedules with times** (to label closed vs open and to set
   real exposure windows); finer-than-zone origin/destination; screening of
   comparison Sundays for holidays/weather; and a non-Sunday / multi-week
   baseline to separate "marathon" from "first Sunday of November."
5. **Enough to proceed to a zone-to-zone delay forecasting model?** **Partially.**
   There is a reproducible, consistent *localized* course-area signal worth
   modeling, but the dominant effect is a citywide Sunday speedup that a model
   must not mistake for a marathon effect. Recommend modeling only
   **course-exposed directed pairs** with proper day-level validation and an
   explicit "first-Sunday-of-November" control, after obtaining closure times.
   Do **not** proceed to a general all-pairs delay model on this evidence.

### Leakage note for future modeling
**Completed-trip distance and duration are only known after the trip ends.**
They are fine for this retrospective diagnosis but must **never** be inputs to a
forecast issued before the race. An advance model may use only pre-issue-time
information (zone pair, time, calendar, known closures, historical norms).

## Limitations
Zone pairs give endpoints, not routes driven; large zones hide within-zone
endpoint variation; the 2026 course is applied to all years; no official closure
times; comparison Sundays not yet screened for holidays/weather; one marathon
per year means day-level (not trip-level) evidence; 2009/2010 zone assignment is
a retrospective boundary assumption.
