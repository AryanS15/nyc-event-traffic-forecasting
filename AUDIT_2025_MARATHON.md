# Audit: was the 2025 NYC Marathon actually used to train CBMA?

Forensic, read-only audit. No thresholds lowered, no relabeling, no refit, no
2026 tuning. Reproducible via `scripts/audit_2025_marathon.py`; tables in
`outputs/cbma/marathon_feasibility/` (`audit_2025_marathon.json`,
`q1_athletic_race_tour_training_groups.csv`, `q3_nov2_2025_coverage.csv`).

## Direct answer

**No. The 2025 NYC Marathon was NOT used to train the CBMA model.** It exists in
the data (normalized, even geocoded), but it was **excluded at the spatial
road-matching stage**: its text location resolved to a single Brooklyn permit
polygon ~1,577 m from the nearest monitored speed link — far outside the frozen
150 m rule — so it never attached to a road, never formed a training group, and
contributed nothing to the "Athletic Race / Tour" profile.

## Q1 — what formed the four "Athletic Race / Tour" training groups?

All four training groups come from **one event: "Tour de Bronx - 25 Mile Route"
(event_id 884562), 2025-10-05**, matched to four Bronx roads (one occurrence ×
four road matches = four road-scoped groups). **The marathon is not among them.**

| group | link_id | event_id | event | date | train examples |
|---|---|---|---|---|---:|
| G015136 | 4616247 | 884562 | Tour de Bronx - 25 Mile Route | 2025-10-05 | 135 |
| G015137 | 4616250 | 884562 | Tour de Bronx - 25 Mile Route | 2025-10-05 | 48 |
| G015169 | 4616261 | 884562 | Tour de Bronx - 25 Mile Route | 2025-10-05 | 135 |
| G015170 | 4616297 | 884562 | Tour de Bronx - 25 Mile Route | 2025-10-05 | 135 |

(The "Athletic Race / Tour" *type-only* profile cell therefore has 4 distinct
training groups — all one real-world event on one day.)

## Q2 — where is the 2025 NYC Marathon in the pipeline?

The race is distinct from its many associated records. Searching all names/dates:
- **The race:** `event_id 823664` — "2025 TCS NYC Marathon", type **Athletic Race
  / Tour**, 2025-11-02, location text "Verazanno Narrows Bridge … GOWANUS
  EXPRESSWA…". (There is also eid 830994 "2025 TCS NYC Marathon", type *Street
  Event*, a 92nd-St closure record.)
- **Ceremonies / viewing / staging (NOT the race):** ~50 "TCS NYC Marathon"
  records typed *Special Event* / *Production Event* / *Street Event* (Blue Line
  Painting, Opening Ceremony, borough viewing areas, Central Park setup
  2025-10-14→11-11, transportation hubs, pop-up shops). These are correctly not
  the running event.

Pipeline trace for the race (823664):

| stage | result |
|---|---|
| normalized | **YES** — Athletic Race / Tour, 2025-11-02 |
| geocoded | **YES** — but to **1** permit-area polygon (`permit_area:B088-EVENTAREA-8`, Brooklyn), a single staging area, **not** the 26.2-mile route |
| road match (≤150 m) | **NO** — nearest monitored link ~**1,577 m** away |
| training split | **NO** — never attached to a road ⇒ no group |
| learned profile | **NO** — contributes nothing |

**Exclusion point: the spatial road-matching stage (reason R2).** The geocoder
only resolves park/CEMS/permit polygons from text; it cannot turn a marathon's
route text into a route polyline, so the race collapsed to one far-away staging
polygon. (Tour de Bronx matched only because it geocoded to **6** permit polygons,
one near a monitored Bronx road.)

## Q3 — traffic data for November 2, 2025 (the 2025 race day)

Nov 2, 2025 is inside the training traffic year (2025-10-01 → 2026-09-30), so
the road_time bins exist. On the eight 2026 case-study roads, coverage is **full
and usable** (`q3_nov2_2025_coverage.csv`):

| link | bins | positive | before (<08) | during (08–17) | after (>17) |
|---|---:|---:|---:|---:|---:|
| 4616257 | 92 | 92 | 28 | 36 | 28 |
| 4616271 | 92 | 92 | 28 | 36 | 28 |
| 4616318 | 92 | 92 | 28 | 36 | 28 |
| 4616329 | 92 | 92 | 28 | 36 | 28 |
| 4616332 | 92 | 92 | 28 | 36 | 28 |
| 4616226 | 92 | 78 | 28 | 22 | 28 |
| 4616319 | 92 | 78 | 28 | 22 | 28 |
| 4616220 | 92 | 64 | 25 | 11 | 28 |

- **92/96 bins per road**, spanning 00:00–23:45 local — full before/during/after
  the race window. The 4 missing bins per road are the **DST fall-back 01:00–01:59
  ambiguous hour**, excluded upstream (`unresolved_dst`). The day was **not**
  discarded for the ambiguous hour.
- Geometry recovered for all eight roads (consistent polylines).
- So: **historical traffic for the 2025 race day EXISTS and is usable** on these
  roads. (These are adjacent/parallel monitored highways, not the closed deck.)

## Q4 — what does min_support = 5 actually count?

In plain language: for a candidate adjustment cell, `min_support` is the number
of **distinct `event_window_group` IDs in the TRAINING split** whose examples
carry the exact `event_types` label — ≥5 required to use the learned mean.

- An `event_window_group` is **road-scoped**: a set of time-overlapping event
  occurrences on **one link** (a connected window). It is NOT a distinct event,
  NOT a city-wide group.
- Fallback order: `(link_id, label)` → `(label)` → `0`. A cell is used only if it
  has ≥5 distinct such groups.
- **Why the marathon adjustment is zero:** the marathon never reached a road
  match (Q2/R2), so it added **0** groups to any cell. The "Athletic Race / Tour"
  type cell has just **4** distinct groups — all from the single Tour de Bronx
  event — so **4 < 5** and the fallback yields 0 even for a would-be category
  match. Zero is the frozen rule operating as designed, not a tuning artifact.

## Four-way distinction (what is / isn't the blocker)

| category | status for the 2025 marathon |
|---|---|
| Missing historical traffic | **NO** — Nov-2-2025 traffic exists, full coverage |
| Missing / unresolved event geometry | **PARTIAL** — geocoded, but only to one staging polygon, not the route (the real failure) |
| Excluded from the training split | **YES, consequence** — never attached to a road ⇒ never in any split |
| Observations rejected by the support threshold | **NO** — there were no marathon-attached observations to reject; separately, the Tour-de-Bronx-only category (4 groups) is below 5 |

## Proposed historical-analogue experiment — feasible?

**Yes, data-feasible** (traffic exists), with clear limits. Outline:

1. **2025 route/schedule:** 2025 ran the pre-change course (no Bronx 2026
   adjustment); the 2026 route differs only in the small Bronx reroute. Use the
   documented 2025 course; note the Bronx difference explicitly when transferring.
2. **2025 deviations:** on the eight roads (or those geographically near the 2025
   route), compute observed − a **training-only** normal-speed reference
   (the existing road×weekday×time-of-day profile, which is independent of Nov-1
   2026) for the 2025-11-02 before/during/after windows.
3. **Transfer to 2026:** add those per-road 2025 deviations to the 2026
   pre-event normal-speed forecast as a one-event analogue adjustment.
4. **Independence:** every learned quantity (normal profile, 2025 deviations)
   must be computed without any 2026-11-01 observation. Evaluate on 2026 only.
5. **Labeling:** this is a **one-event historical analogue**, explicitly NOT the
   unchanged frozen CBMA model and NOT evidence of generalization.

Limits to state: these roads are adjacent/parallel monitored highways, not the
closed race deck; closure status is unknown; deviations are associations, not
causal marathon effects; 2026 traffic currently ends ~14:56 local, so a 2026
evaluation is restricted to the morning–early-afternoon window.

**This analogue is a NEW, clearly-labeled experiment — it must not be presented
as the CBMA model, which did not and does not use the 2025 marathon.**
