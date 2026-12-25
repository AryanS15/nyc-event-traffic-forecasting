# Audit & corrected findings — taxi journeys around the NYC Marathon

Audit of `outputs/taxi_marathon/` (original study). No models trained. The
original analysis and all prior DOT/CBMA/CatBoost/XGBoost/SVR results are
preserved; every correction lives here in `audit_v2/` and nothing was committed.

Reproduce: see `HANDOFF_audit.md`. Scripts `a1`–`a8`; tables in
`audit_v2/results/`; figures in `audit_v2/figures/`; discrepancies in
`results/discrepancy_log.json`.

---

## 1. Reproduction of the headline numbers

Recomputed from the saved harmonized Sunday observations with ONE canonical
rule set (`a2`/`a4`). Each headline traces to:

- **Years**: 2009–2025 minus 2012/2020; **marathon day** = first Sunday of Nov.
- **Windows**: race-morning 07:00–11:59, race-window 07:00–16:59 (local clock).
- **Exposure**: a directed pair is *course-exposed* if its pickup OR dropoff zone
  is within {on-course, ≤400 m, ≤800 m, ≤1600 m} of the course centerline.
- **Cleaning / support**: `zone_matched` ∧ `dur_valid`; a day-pair cell needs
  ≥30 trips; a pair enters if it has a marathon-day cell AND ≥2 comparison-day
  cells; baseline = **median of comparison-DAY medians** (day-level, so a busy
  control day gets no extra weight).
- **Aggregation**: statistics are over **pair-year observations** (directed zone
  pair × year), not trips and not years.

Reproduced values (race window, default set = Nov Sundays for ≤2024, pre-race
October for 2025):

| group | pooled % slower | equal-year % slower | pooled median dur % | equal-year median dur % |
|---|---|---|---|---|
| all | 32.0 | 32.3 | −7.55 | −7.73 |
| course-exposed | 37.0 | 36.6 | −5.88 | −6.15 |
| non-exposed | 13.8 | 15.1 | −10.83 | −11.35 |

So the reported **“−3–10% overall”**, **“~37% vs ~13%”** and **“little distance
change”** all reproduce. Weighting (pooled vs equal-year) barely moves them
(`weighting_summary.csv`, `figures/weighting_equal_vs_pooled.png`).

### 13% vs 14% reconciled (D1)
Both are the non-exposed race-window %-slower. The two original scripts built
the eligible-pair set slightly differently (join/NA handling of the 2025 October
cells under `comp_days≥2`), giving 2909 vs 2901 pairs → 13.78% vs 13.7%. The
canonical recipe gives **13.75%** over 2887 pairs. Same quantity, ~0.1 pp,
headline unaffected.

### What the percentages summarize (D2)
Pair-year observations. “37%” = 37% of course-exposed directed-pair-years were
slower on marathon day than their comparison baseline. Not 37% of trips, not of
years.

---

## 2. Cancelled years — corrected interpretation (D6)

The original claimed the 2012 placebo “confirms the speedup is not
marathon-driven.” **That claim is removed.**

- **2012** — the race was **cancelled** (Hurricane Sandy, verified below). Sandy
  made landfall six days earlier; the city’s traffic, flooding and fuel
  shortages make 2012 a **disrupted** November, not a clean placebo.
- **2020** — there was **no in-person race**: the open division was a virtual
  event and the wheelchair race was cancelled (COVID-19, verified). Pandemic
  demand collapse (only 8–93 supported pairs) makes it unusable as an ordinary
  control.

Both are reported **separately as disrupted cases**. They neither confirm nor
refute a marathon effect. The citywide first-Sunday speedup is an **observed
association**; attributing it to “less Sunday demand” rather than the marathon
is a hypothesis that these disrupted years cannot settle.

---

## 3. Dates, units, source assumptions (Section 3)

Full record in `discrepancy_log.json → source_verification`.

- **Race dates / cancellations — VERIFIED.** Independent source: Wikipedia
  “List of winners of the New York City Marathon” (fetched) shows a named winner
  for every year 2009–2011, 2013–2019, 2021–2025, and explicitly records **2012
  cancelled (Hurricane Sandy)** and **2020 virtual/wheelchair-cancelled
  (COVID-19)**. The first-Sunday-of-November calculation is a consistency check
  (all 15 match); the winners list is the independent confirmation.
- **Distance unit = miles — SUPPORTED, not re-verified from the PDF.** The TLC
  data dictionary defines `trip_distance` as miles; the PDF/HTML was not
  machine-fetchable in this environment. Empirical implied speed 9–11 mph is
  *consistent* with miles but does not alone establish the unit. Labelled
  supported-by-convention, not independently re-verified here.
- **Pre-2016 zone IDs — UNRESOLVED provenance (D-note).** 2011–2015 files already
  carry `PULocationID`/`DOLocationID` (1–265). TLC moved the public feed to zone
  IDs ~mid-2016, so these were derived from coordinates at some point, but the
  **exact conversion/provenance is not documented** in the available files. We
  label the origin **unresolved** rather than asserting how it was done.

---

## 4. Cleaning & DST (Section 4) — verified clean

`a1`, `dst_cleaning_reconciliation.csv`, `dst_verdict.json`.

- Elapsed duration = naive local (dropoff − pickup). Timestamps are
  tz-naive local wall-clock.
- **DST cannot contaminate the retained windows:** across all years, **0**
  DST-ambiguous trips and **0** clock-spanning trips fall in the 07:00–16:xx
  comparison windows. (Ambiguous = pickup/dropoff in the repeated 01:00–01:59
  hour on the fall-back day; span = pickup <02:00, dropoff ≥02:00.)
- Clock-spanning trips (1.3k–8.8k/yr, all pre-dawn) have naive elapsed overstated
  by ~60 min; they are excluded from daytime windows and we do **not** impute a
  true elapsed time for them.
- Invalid/zero handled: duration ≤0 or >24 h → invalid; distance <0 invalid,
  =0 and >200 mi flagged (**long trips kept**). Zone-unmatched (2009/2010 only,
  ~3%) flagged. Reconciliation raw→Sunday→valid→window in the CSV.
- Duplicate diagnostics: the original counts per-batch exact duplicates (a
  **lower bound**; cross-batch dupes uncounted) and does not delete them — a
  documented limitation retained.

---

## 5. Comparison-day design (Section 5)

`control_day_inventory.csv`, `comparison_2025_threeway.csv`.

- **Every control Sunday is listed** with earlier/later position. **Key design
  fact:** because the marathon is always the *first* Sunday of November, **all
  same-month comparison Sundays are AFTER the race** for every year. Only **2025**
  has genuine pre-race controls (October Sundays). So for 2009–2024 the baseline
  is unavoidably post-race — fine for retrospective diagnosis, **invalid as an
  operational pre-race baseline**.
- **Thanksgiving confounder flagged:** 12 of 53 control Sundays fall within 3
  days of Thanksgiving (the last November Sunday each year); these are
  holiday-affected and now marked.
- **2025 three ways** (race window, course-exposed median duration diff):
  pre-race October **−9.8%**, post-race November **−5.4%**, combined **−7.3%**.
  The control set moves the estimate by ~4 pp but the sign is stable. Post-race
  days are **not** used as a forecasting baseline.
- Baselines use **day-level medians**, so a busy control day does not get extra
  weight through raw trip pooling.
- Shorter durations are **not** called “reduced congestion”; selection effects
  (who still takes a cab) and within-zone endpoint variation are possible.

---

## 6. Geographic exposure audit (Section 6)

`a3`, `exposure_two_routes.csv`, `exposure_stability_summary.json`.

- Exposure recomputed under **both** available geometries: the 2026 official KML
  and the reconstructed **2025 course** (`route_2025.geojson` = 2026 KML with
  2025 Bronx permit routing). No year-specific historical routes exist before
  2025; applying 2025/2026 geometry to earlier years is **approximate**.
- **Stability checked, not assumed:** 87 zones are course-exposed under each
  route; **0 zones flip the binary course-exposed flag**; only **2 Bronx zones**
  shift one distance bucket (West Concourse on-course→≤400 m; Melrose South
  ≤400 m→≤800 m). So the **Bronx reroute is nearly immaterial at zone
  resolution — now verified rather than asserted (D8)**.
- **Definition (explicit):** course-exposed = pickup OR dropoff zone within the
  buffers above. Endpoints only. A zone pair being exposed does **not** mean the
  taxi crossed the course, hit a closure, or drove any particular street.

---

## 7. Effects & uncertainty (Section 7)

- **Per-year** (`per_year_corrected.csv`): exposed pairs are slower more often
  than non-exposed in **every one of the 15 years** (exposed 30–41% vs
  non-exposed 10–22%) — not driven by a few years or a few pairs
  (`figures/exposed_contrast_by_year.png`).
- **Duration**: net median is a small **speedup** every year (−3% to −11%);
  course-exposed pairs speed up *less*. Distance differences ~0–2% (miles); no
  broad detour signal. Trip counts roughly flat on net.
- **Uncertainty — corrected (D7).** The original “day-clustered” CI resampled
  **years only** and reused each year’s pairs wholesale (it did not resample
  control days). Replaced with a **two-stage bootstrap**: resample years, then
  resample **control days within each year**, rebuilding every pair’s baseline
  from the resampled days (`controlday_bootstrap.json`). Course-exposed
  equal-year median duration diff = **−5.9%**, 95% CI **[−7.7%, −4.3%]** (vs the
  original narrower [−7.3, −4.2]). It captures between-year variation and
  control-day choice; it **cannot** capture that there is only one marathon day
  per year, weather/holiday confounders, or full zone-sharing dependence. We do
  not treat thousands of pair observations as thousands of independent
  marathons.
- The exposed/non-exposed gap is a **descriptive contrast**, not a causal
  estimate.

---

## 8. Individual examples (Section 8)

- **Lenox Hill — verified, with corrections.** The original +219% example is
  **2023** (the FINDINGS text mislabeled it “2025” — **D3**), direction **Lenox
  Hill West→East**, race window. Verified directly: marathon day median **14.88
  min** (n=113) vs comparison **4.66 min** over **3 post-race Sundays** (Nov 12,
  19, 26), **+219%**; distance 1.70 vs 0.71 mi. The effect is real and
  well-supported, but (a) all 3 controls are **post-race (D4)**, (b) it was
  chosen as the **maximum-% course-exposed slowdown** — an outcome-dependent
  pick (**D5**), and (c) the joint duration+distance jump is consistent with
  either detours *or* different within-zone endpoints on race day
  (`lenox_hill_deepdive.json`, `lenox_hill_sensitivity.json`).
- **Re-selected, outcome-blind-ish set** (`examples_reselected.json`): 2025,
  race window, pre-race October controls, `marathon_n≥100`, `comp_days≥3`,
  baseline ≥2 min; ranked by `dur_diff_pct`, take the **p90 / p50 / p10** pairs:
  - slowdown (p90): Lenox Hill West intrazone **+18%** (3.9 vs 3.3 min);
  - small change (p50): Upper West Side South intrazone **≈0%**;
  - speedup (p10): Murray Hill → Upper East Side South (course-exposed).
  These modest, well-supported examples are far more representative than the
  +219% tail.

---

## The five required answers

1. **Which original findings reproduce?** The three headlines do: net small
   duration **speedup** (−3% to −11%/yr), course-exposed pairs slower **more
   often** (~37% vs ~14%, robust to weighting and to MIN_TRIPS 20/30/50), and
   **little distance change**. The exposed/non-exposed contrast holds in every
   year. The Lenox Hill effect reproduces (as a 2023 example).
2. **Which claims were overstated/unsupported?** (a) “2012 placebo confirms the
   speedup is not marathon-driven” — **removed** (2012 is Sandy-disrupted). (b)
   The “day-clustered CI” under-propagated uncertainty (no control-day
   resampling) — **replaced**, CI widened. (c) The Lenox Hill example was
   **mislabeled 2025** and **selected on the outcome**; baselines are post-race.
   (d) “Confirms reduced congestion” over-reads shorter durations (selection +
   endpoint effects). (e) Distance-unit and pre-2016-zone-ID provenance were
   stated more firmly than the evidence supports.
3. **Do localized duration increases remain credible?** Yes, **descriptively**.
   Course-exposed pairs are reliably slower-more-often than non-exposed in every
   year, and specific course pairs show large, beyond-normal-range increases.
   This is a credible *association*, not a measured causal delay.
4. **Which years / pairs for future modeling?** Years 2009–2011, 2013–2019,
   2021–2025 (exclude 2012 Sandy, 2020 COVID). Focus on **course-exposed directed
   pairs** with ≥30 marathon-day trips and ≥3 control days; prefer 2025 (has
   pre-race controls). Non-exposed pairs are the within-city control.
5. **What is still missing before a leakage-safe advance-delay forecast?**
   Official **year-specific course geometry** and **DOT closure schedules with
   times**; genuine **pre-race** baselines for pre-2025 years (or an accepted
   same-calendar control); Thanksgiving/weather screening of control Sundays;
   finer-than-zone endpoints; and a hierarchical model that resamples
   race-years + control-days. **Completed-trip distance and duration are only
   known post-trip and must never be advance-forecast inputs.**

## Preserved vs changed
Original `outputs/taxi_marathon/FINDINGS.md`, scripts and tables are **unchanged**.
This audit adds `audit_v2/` only. Where the audit and the original differ, the
audit governs: 2012/2020 are disrupted (not placebos), the uncertainty interval
is wider, and the Lenox Hill example is 2023 (post-race controls, outcome-selected).
