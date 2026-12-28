# Taxi–Marathon analysis with PRE-RACE (October) controls — v3

Separate experiment under `outputs/taxi_marathon/october_controls_v3/`. No models
trained. The original study, `audit_v2/`, and all prior DOT/CBMA/CatBoost/
XGBoost/SVR results are preserved. Nothing committed or pushed.

**Why**: audit_v2 showed that for every year except 2025 the comparison Sundays
were *post-race* (the marathon is always the first Sunday of November, so all
same-month Sundays follow it). The October files now let us build **pre-race**
references that could have existed before each race.

Reproduce: see `HANDOFF_october.md`. Scripts `v1`–`v7`; tables in `results/`;
figures in `figures/`.

---

## 1. Inputs verified
All **17 October files 2009–2025 present** (`input_manifest.json`,
`october_inventory.json`), sha256 recorded, **no missing years**. Schema
families confirmed: 2009 `coords2009`, 2010 `coords2010`, 2011–2025 `zoneid`
(fixing the original harmonizer, which forced zone-ID schema for non-November
and would have mis-read 2009-10/2010-10). Each year has 4–5 October Sundays.
October has **no DST fall-back**, so no ambiguous-hour handling is needed.
**2012 (Sandy) and 2020 (COVID, virtual) kept separate** — no in-person race.

## 2. Cleaning reused
Audited rules applied unchanged (`october_cleaning_counts.json`): duration in
minutes, distance in miles; duration ≤0/>24 h invalid; distance <0 invalid, =0
and >200 mi flagged (long trips kept); 2009/2010 endpoints spatially joined to
zones (EPSG:2263), ~2–3% unmatched, flagged. Pre-2016 zone-ID provenance remains
**unresolved** (IDs present but the coordinate→zone conversion origin is
undocumented). Row-group streaming; raw inputs untouched.

## 3. Pre-race control rule (fixed, documented)
The **4 most recent October Sundays strictly before race day**
(`control_date_inventory.csv`, `retained_controls_by_year.csv`). Every year
yields exactly 4 — none fell short, so the rule was never changed. October
Sundays cannot be Thanksgiving-adjacent (Thanksgiving is in November) and US
October holidays fall on Mondays, so no control Sunday is a holiday. No control
day or threshold was chosen to maximise any Marathon difference.

## 4. Matching
Audited directed-pair (pickup→dropoff) × departure-window design; identical
`MIN_TRIPS=30` applied to race and control cells; baseline = **median across
control-day medians**, so a high-volume October Sunday gets **no extra weight**.
Full eligible sample and the common-with-audit_v2 sample both reported.

## 5. Exposure
Reused audited 2026-route zone exposure (course-exposed = pickup **or** dropoff
zone within {on-course, ≤400/800/1600 m}). The 2025-vs-2026 route check
establishes stability **between those two versions only** — it does **not**
validate pre-2025 historical routes, which remain approximate. Taxi endpoints
do not establish the road route, a closure crossing, or a detour.

---

## 6–7. Results (race window 07:00–17:00)

### The audit_v2 findings SURVIVE under pre-race October controls

| metric | audit_v2 (Nov controls) | v3 (Oct pre-race) |
|---|---|---|
| overall median duration diff (pooled) | −7.55% | **−8.00%** |
| overall median duration diff (equal-year) | −7.73% | **−8.27%** |
| course-exposed % longer | 37.0% | **36.0%** |
| non-exposed % longer | 13.8% | **12.6%** |
| course-exposed median dur diff | −5.88% | −6.51% |
| non-exposed median dur diff | −10.83% | −10.85% |
| median distance diff | ~0% | **~0%** (0.0–1.7%/yr) |

- **Generally SHORTER marathon-day durations** — confirmed, every year (−3% to
  −12%). "Shorter," not "faster": we have no speed measure, and within-zone
  endpoint/selection effects can contribute.
- **Course-exposed pairs show duration INCREASES more often** — confirmed (36%
  vs 13%), in **every year** (`figures/exposed_by_year_october.png`), robust to
  `MIN_TRIPS` 30/50/100 (`october_sensitivity.csv`).
- **Localized large increases** — confirmed (Section 8).
- **Limited aggregate distance change** — confirmed (median 0–1.7%/yr, miles).

### Baseline choice vs sample change (the key question)
On the **13,083 pairs common to both versions** (Jaccard 0.94 — the eligible
samples are nearly identical), October-vs-November baselines differ by only
**−0.27 pp** median duration diff (−7.97% vs −7.54%;
`common_sample_summary.json`, `figures/common_oct_vs_nov.png`). So the
difference between v2 and v3 is **almost entirely baseline choice, and that
effect is tiny**; the eligible sample barely changed (October adds a few pairs,
609 net). The conclusions are **not** an artifact of post-race baselines.

### Pre-race vs post-race references, side by side
Pre-race October and post-race November give the same picture; post-race
references are labelled **retrospective diagnostics** (they could not have been
built before the race). For 2025 both exist and agree within ~3 pp.

### Uncertainty (resample years → control days within year)
Course-exposed equal-year duration diff = **−7.1%**, 95% CI **[−9.05, −5.24]**
(`october_hierarchical_uncertainty.json`). Estimand: the typical course-exposed
directed-pair median duration difference on a marathon Sunday vs its pre-race
October baseline, averaged equally across years. It captures between-year and
control-day sampling; it **cannot** capture that there is only one marathon day
per year, weather/other day-level confounders, or full zone-sharing dependence.
We do **not** treat individual trips or zone pairs as independent marathons.

---

## 8. Examples

### Lenox Hill West→East, 2023, with October controls (`lenox_hill_october.json`)
- Marathon day 2023-11-05: median **14.88 min** (n=113), **1.70 mi**.
- 4 pre-race October controls (Oct 8/15/22/29): median **4.55 min** (range
  4.30–4.92), **0.73 mi**.
- **+10.33 min, +226.7%**; marathon duration far beyond the control-day range;
  distance +1.0 mi. Robust to using pre-race controls (post-race gave +219%).
- The audit_v2 **post-race** result is kept **separate** and flagged as
  outcome-selected (it was the max-% course-exposed pair). The joint
  duration+distance rise is consistent with detours **or** different within-zone
  endpoints on race day — endpoints alone cannot distinguish these.

### Balanced re-selection (October controls, `examples_october_reselected.json`)
Rule: 2025, race window, October controls, marathon_n≥100, ctrl_days≥3, baseline
≥2 min; p90 / p50 / p10 by % diff.
- increase (p90): Lenox Hill West intrazone **+18%** (3.9 vs 3.3 min);
- small change (p50): Upper West Side South intrazone **−0.6%**;
- decrease (p10): Murray Hill → Upper East Side South **−13.5%** (course-exposed).

---

## The five required answers

1. **Which years now have adequate pre-race references?** **All 15 held years**
   (2009–2011, 2013–2019, 2021–2025) now have 4 pre-race October control
   Sundays each — a major improvement over audit_v2, where only 2025 had
   pre-race controls. 2012/2020 have October data but no in-person race, so they
   stay as disrupted/separate cases.
2. **Which previous findings survive?** All four: generally shorter marathon-day
   durations; course-exposed pairs longer more often (36% vs 13%, every year);
   localized large increases (Lenox Hill +227%); limited aggregate distance
   change. Numbers shift by <1 pp.
3. **Baseline choice vs sample change?** Baseline choice (pre- vs post-race) moves
   the common-pair median by only **−0.27 pp**; the eligible sample is 94%
   identical. Nearly all of the small v2→v3 difference is baseline, and it is
   negligible. The finding does not depend on post-race baselines.
4. **Which zone pairs are supported enough for forecasting research?**
   Course-exposed directed pairs with marathon_n≥100 and ≥3 pre-race control
   days — ~3,120 pair-years at the strictest threshold, concentrated in
   Manhattan course-adjacent zones (Lenox Hill, Upper East/West Side, Harlem,
   Midtown) and the Brooklyn/Queens course corridor. Non-exposed pairs are the
   within-city control.
5. **What remains necessary before training an advance delay model?**
   Year-specific course geometry + DOT closure schedules with times; genuine
   intra-day timing (not just zone endpoints); weather covariates; a hierarchical
   design (race-years × control-days); and an explicit held-out **year** chosen
   only at training time. **Prediction-time boundary**: completed-trip duration
   and actual driven distance are only known after the trip and must never be
   advance-forecast inputs — they are retrospective diagnostics only.

## Preserved vs added
Original study, `audit_v2/`, and prior pipelines unchanged. This adds
`october_controls_v3/` only. Where v3 and audit_v2 differ, v3 uses leakage-safe
pre-race controls; the two agree to <1 pp, so audit_v2's conclusions stand.
