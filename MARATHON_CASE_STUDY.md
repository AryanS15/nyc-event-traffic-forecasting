> **SUPERSEDED (final audit, session 12).** The marathon `event`-variant
> numbers in this file were produced with three defects in
> `scripts/tree_marathon_case.py`: the in_window year-1900 datetime bug (the
> marathon was never encoded), a wrong no-event sentinel (`''`/`9e9` vs
> train.py `'none'`/`2000`), and duration in hours instead of minutes; plus 8
> DST-crossing rows (839 vs 831). `no_event`, `normal`, and analogue numbers
> here remain valid. For definitive, corrected results see
> `outputs/final_results_audit/FINAL_RESULTS.md`.

# 2026 NYC Marathon — corrected feasibility + retrospective case study

> **v3 UPDATE (current).** Replaced the manual 36.4 km route with the OFFICIAL
> NYRR course geometry (42.37 km), corrected road-status labels (no "confirmed
> open"), supplied the marathon as a prediction-time event, and audited frozen
> CBMA compatibility. v1/v2 outputs preserved; nothing re-fit or committed.
> See the "v3" section at the end for the authoritative result; earlier sections
> are retained for history.

## v3 answer (read first)

- **Did the model use marathon information?** YES — the supplied 2026 marathon
  event was mapped to the documented category `Athletic Race / Tour` and, using
  the OFFICIAL route under the FROZEN 150 m rule, **spatially matched 20 monitored
  links** (a real match, unlike the Halloween parade). The frozen pipeline then
  looked up a learned adjustment for each matched road.
- **Which roads received adjustments?** **None (0).** Every matched road hit the
  frozen fallback to **0** for reason **R3 (no supported learned adjustment)**:
  the `Athletic Race / Tour` category has only **4 distinct training event groups
  (< min_support 5)**, and no `(road, category)` cell is supported either. The
  radius was NOT widened and min_support was NOT lowered.
- **Did adjustments improve predictions?** No change — because the adjustment is
  0, **CBMA == normal-speed** on all 8 evaluated roads (overall MAE 9.17 /
  RMSE 11.94 mph over 831 forecasts). This is a *genuine event-aware forecast
  that fell back to zero via R3*, which is distinct from "no event record" (R1)
  or "no spatial match" (R2).

## Route — OFFICIAL geometry (v3, supersedes the 36.4 km manual route)

- v1/v2 used a manual corridor; v1 was **36.4 km vs 42.195 km official** — that
  gap meant the manual line cut corners, so "validated / no shortcuts" was NOT
  justified by max-segment length alone. **Corrected.**
- Obtained downloadable official geometry: the NYRR course page embeds a Google
  My Maps (mid `1pHIR8TGIl2liF3A2oR52Z1RPPi_una0`); its KML `Course (BLUE)`
  LineString is the full course — **42.372 km, 210 vertices** (within 0.42% of
  42.195 km). Saved as `marathon_route_official.geojson` (version `official_v3`).
- Validation (`route_validation_v3.json`) beyond max-segment: total length within
  2% of official; median vertex spacing 34.6 m; the 11 segments >1 km are the
  **bridges** (Verrazzano ~4.7 km span, Queensboro, Pulaski), i.e. legitimate
  straight river crossings, not shortcuts; lon/lat envelope covers all five
  boroughs. Residual uncertainty: the KML is the public My-Maps rendering, not a
  surveyed lane centerline, so bridge-lane alignment may differ by a few meters.
- Includes the documented 2026 Bronx change implicitly (official geometry).

## Road-status labels — corrected (v3)

No link is called "confirmed open." Valid speed readings do NOT prove a link
stayed open all window. Without an official NYC DOT closure schedule, status is:
- `race_infrastructure` (on the course, Verrazzano) — inferred closed; all 5 are
  **dead all-zero sensors** (0 data).
- `adjacent_highway_status_UNKNOWN` (14 grade-separated highways ≤40 m: Gowanus,
  BQE, FDR, TBB) — closure UNKNOWN; grade separation does NOT imply open.
- `nearby_<=150/500/1000m` — closure UNKNOWN.
`closure_confidence = unknown_no_official_schedule` for everything except the
race deck (`candidate_links_v3.csv`).

## CBMA compatibility audit (v3, `cbma_compatibility_audit.json`)

Trace of how a supplied event becomes a learned adjustment, and the three
distinct no-adjustment reasons:
- **R1 no_historical_event_record** — category label never seen in training.
  NOT our case: `Athletic Race / Tour` exists in the frozen profiles.
- **R2 no_spatial_road_match** — event not within 150 m of a monitored link.
  NOT our case: 20 links matched within 150 m on the official route.
- **R3 no_supported_learned_adjustment** — a cell exists but fails min_support
  (≥5 distinct training event groups) → frozen fallback 0. **THIS is our case**
  for every matched road (`Athletic Race / Tour` type cell has 4 groups).
- Window support: the established feature uses event-window MEMBERSHIP only (a
  target bin inside `[start-60min, end+120min]`); it does NOT encode scheduled
  duration or separate setup/arrival windows. We used runner-on-course hours
  (08:00–17:00) and did NOT invent setup/closure sub-windows to change results.
- Training was not touched; the event record is prediction-time only
  (`marathon_event_record.json`), not appended to training data.

## Evaluation (v3, `marathon_case_study_v3.json`, `marathon_metrics_v3.csv`)

- Roads selected by verified geography + coverage BEFORE seeing errors: within
  150 m of the official route, historically usable (≥50%), recovered geometry,
  ≥20 valid Nov-1 bins → **8 links** (Gowanus/BQE/FDR, Brooklyn + Manhattan).
- Window restricted to targets ≤ 2026-11-01 14:45 local (data ends ~14:56). DST
  ambiguous 01:00–01:59 excluded upstream. Missing period for a full study:
  **2026-11-01 15:00 → 2026-11-02 00:00 local**.
- 831 forecasts, identical observations for both models. All rows labeled
  `event_aware_zero_fallback(R3)`.

| horizon | model | MAE | RMSE | n |
|---|---|---:|---:|---:|
| 30 | normal = cbma | 8.93 | 11.79 | 300 |
| 60 | normal = cbma | 9.13 | 11.98 | 284 |
| 120 | normal = cbma | 9.50 | 12.05 | 247 |
| all | normal = cbma | 9.17 | 11.94 | 831 |

Per-road MAE 2.94 (`4616220`) to 17.40 (`4616226`). Plots:
`overview_map_v3.png`, `marathon_road_forecasts_v3.png` (lines broken across
missing bins). Some Gowanus/BQE links show large deviations during race hours
(both directions), but with one event, no race-day baseline, UNKNOWN closure
status, and these being adjacent OPEN highways (not the deck), deviations are
**not** attributed to the marathon.

## v3 blocker classification

Not geometry (now official), not spatial matching (20 links matched), not
traffic coverage (8 usable links, morning window). The binding limit is
**missing learned event support (R3)**: the marathon category lacks enough
training event groups for the frozen model to apply a nonzero adjustment. A
nonzero marathon adjustment would require either more training events of this
category or a model change — neither permitted here.

---

## (History) v1/v2 feasibility — retained below

Supersedes the v1 feasibility (`MARATHON_FEASIBILITY.md`). v1 outputs are
preserved unchanged; v2/corrected artifacts are added alongside. No models were
re-fit; the frozen CBMA/normal-speed settings were reused; nothing committed.

## What changed from the original analysis

| Item | v1 (original) | v2 (corrected) |
|---|---|---|
| Route claim | "unchanged since 1976" (WRONG) | **2026 Bronx change** incorporated (first change in 15 years) |
| Source | landmark memory, official page 403 | NYRR course page (fetched) + official course-map PDF URL recorded |
| Route validation | none | length/shortcut/vertex checks (`route_validation`) |
| Closure status | inferred loosely | explicit per-link status with "uncertain / not assumed open" |
| Case study | not run | run on covered window; go/no-go documented |

Authoritative source: https://prod.nyrr.org/tcsnycmarathon/the-course
Official course map (PDF, not machine-parsed here):
https://cms.prod.nyrr.org/api/document-files/file/TCSNYCM26_Map_Course_090226_RD3.pdf

**2026 Bronx change (verbatim from NYRR):** after the Willis Avenue Bridge,
left on E 135th St → right on Alexander Ave (straight) → left on E 141st St →
left on Third Ave → right on E 138th St → Madison Avenue Bridge. The rest of the
five-borough course is as before.

## 1. Corrected route + validation

The route is a **manual approximation** from the NYRR turn-by-turn text plus the
official PDF (not an official GIS file or closure polygon; distances are to an
approximate centerline). Validation (`coverage_summary_v2.json`):
- Total length **36.4 km** (expected ~42.2 km). Shorter because a sparse manual
  polyline cuts corners; **no straight-line shortcuts** (max segment 3.2 km, no
  >4 km leaps), 33 vertices, length plausible. Finish placed at Central Park West
  (~67th St) near Tavern on the Green; start at Fort Wadsworth. The whole route
  (all five boroughs) was reconstructed and checked, not just the Bronx.
- Limitation: because the centerline is approximate, near-threshold distance
  classifications are indicative, not exact.

## 2. Roads & closures under the corrected route

Recomputed in EPSG:2263 (`candidate_links_v2.csv`). Relationship buckets (118
links): 2 race-infrastructure bridge, 9 parallel/under grade-separated highway
(≤50 m), 2 nearby ≤150 m, 8 nearby ≤500 m, 3 nearby ≤1000 m, 94 far.

- **Race-deck infrastructure:** only the 2 **Verrazzano (VNB)** links are on the
  actual race roadway — both are **dead all-zero sensors** (0 valid data). The
  RFK/Madison link `4616255` is also dead.
- **The ≤50 m "on-route" highways are NOT the race course:** Gowanus (`GOW`),
  `BQE`, `FDR` are limited-access highways parallel to / under the surface route.
  Marked `adjacent_highway_status_uncertain_not_assumed_open` — grade separation
  is **not** taken as proof they are open. No official closure polygon was
  obtained, so closed-vs-open is an inference, flagged as uncertain.
- The corrected Bronx reroute is local and does not change which monitored
  highways are near the route; the candidate set is essentially the same as v1,
  with minor distance shifts (e.g. `4616340` moved 610 m → 1207 m, now >1 km;
  QMT links 127/144 m → 92/108 m).

## 3. Useful coverage (Nov 1, 2026)

Race-day data comes from the DOT export spanning 2026-10-31 → **2026-11-01
~14:56 local**. Coverage of candidates (`candidate_links_v2.csv`, verified):
- The 6 strong Brooklyn/Manhattan highway links have **56/56 valid 15-min bins,
  00:00–14:45** (full available window). `4616220`/`4616226`/`4616319` have
  42–44.
- QMT (`4456511`, `4456510`) are sparse (5–11 valid bins; `4456511` stops 07:45)
  → **excluded** (below the documented minimum of ≥20 Nov-1 valid bins).
- **Window limit:** data ends ~14:56, so only target intervals ≤ 14:45 are
  evaluable — race **morning through early afternoon**. The afternoon/evening
  (slower finishers, course reopening) is **UNCOVERED**. Exact missing period to
  obtain: **2026-11-01 15:00 → 2026-11-02 00:00 local**.
- DST: the ambiguous 01:00–01:59 local hour is excluded upstream
  (`unresolved_dst`), not guessed. Race hours are daytime, unaffected.

## 4. Go / No-Go

**GO — restricted.** A defensible retrospective test is possible on **nearby
monitored OPEN highways** during the **covered morning–early-afternoon window**.
It is **NOT** a test of the closed race deck (that is unmonitored / dead sensors)
and **NOT** a full race-day study.

Candidate selection used **geography + coverage quality only** (not forecast
results): within 1 km of the corrected route, historically usable (≥50% valid
bins), recovered geometry, ≥20 Nov-1 valid bins → **9 links**: `4616220, 4616226,
4616229, 4616257, 4616271, 4616318, 4616319, 4616329, 4616332` (Gowanus/BQE/FDR,
Brooklyn + Manhattan).

## 5. Case study results (`marathon_case_study.json`, `marathon_predictions.csv.gz`)

- Frozen model eligibility verified: training boundary **2026-06-13**, strictly
  before Nov 1; profiles reused, no refit/tune on Nov 1.
- **Event match: NONE.** The frozen event data has no 2026-11-01 marathon with
  geometry (only 2025 text-only TCS records). Under the unchanged 150 m rule the
  marathon matches no monitored road → **CBMA event adjustment = 0 → CBMA ==
  normal-speed on every candidate.** The radius was not changed and no adjustment
  was introduced to improve results.
- 964 forecasts (30/60/120 min), identical valid observations for both models.

| horizon | model | MAE | RMSE | n |
|---|---|---:|---:|---:|
| 30 | normal = cbma | 10.07 | 13.49 | 347 |
| 60 | normal = cbma | 10.34 | 13.75 | 329 |
| 120 | normal = cbma | 10.93 | 14.10 | 288 |
| all | normal = cbma | 10.42 | 13.76 | 964 |

Per-road MAE (all horizons) ranges **2.94** (`4616220`) to **18.25**
(`4616229`); error grows with horizon. Plots: `marathon_road_forecasts.png`
(actual vs normal vs CBMA, race window shaded) and `overview_map_v2.png`.

Observation (not a causal claim): on some Brooklyn/Manhattan highways
(e.g. `4616318`, `4616229`) actual speeds during race-active hours fall well
below the weekday/time-of-day normal — a large negative deviation coinciding with
the race. This is **suggestive only**: it could reflect the marathon, ordinary
Sunday variation, weather, or other events. One partial day with no race-day
baseline cannot separate these, and these are parallel open highways, not the
course.

## Conclusions / caveats

- **Direct route/closure coverage: none usable** (Verrazzano dead; no closure
  polygon). **Nearby open-highway coverage: yes, limited** (9 links, covered
  window only).
- **CBMA adds nothing for this event** (no match → equals normal). Do not credit
  or blame CBMA here.
- Associations, not causation; missing readings are absent data, not zero speed;
  no full-route delay is claimed.
- To strengthen: official 2026 DOT marathon closure schedule; a full race-day +
  evening DOT export; matched comparison Sundays; and sensors on the actual
  surface race streets (the feed monitors highways/bridges, not 4th/1st/5th Ave).

## Run

```sh
python3 scripts/marathon_feasibility_v2.py   # corrected route + coverage
python3 scripts/marathon_case_study.py       # frozen forecasts + metrics (restricted window)
python3 scripts/marathon_plots.py            # corrected map + per-road plots
```
Outputs in `outputs/cbma/marathon_feasibility/` (v2 files alongside preserved v1).
