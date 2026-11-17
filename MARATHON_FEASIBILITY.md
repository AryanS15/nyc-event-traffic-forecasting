# 2026 NYC Marathon — speed-link coverage feasibility

Feasibility check only. **No models were fit.** Reproducible via
`scripts/marathon_feasibility.py` + `scripts/marathon_map.py`; outputs in
`outputs/cbma/marathon_feasibility/`. Existing files preserved; not committed.

## Route provenance (read first)

- Event: **2026 TCS NYC Marathon**, race day **2026-11-01** (first Sunday of
  November — confirmed a Sunday).
- The route here is a **manually approximated corridor** built from the standard
  published five-borough course landmarks (unchanged since 1976): Fort Wadsworth
  → **Verrazzano-Narrows Bridge** → 4th Ave Brooklyn → **Pulaski Bridge** → LIC
  Queens → **Queensboro Bridge** → 1st Ave Manhattan → **Willis Ave Bridge** →
  Bronx → **Madison Ave Bridge** → 5th Ave → Central Park finish.
- It is **NOT** an official NYRR/DOT GIS route or closure polygon. The official
  course page returned HTTP 403; no older route was substituted. Sources and the
  exact landmark list are in `marathon_sources.json`. Distances are to this
  approximate centerline, so near-threshold classifications are indicative.

## Method

- All **118** recovered DOT speed-link polylines compared to the route in
  **EPSG:2263** (US survey ft → meters). The 7 links with unresolved geometry are
  excluded (cannot be matched).
- Links classified by distance and, crucially, by whether they are **race
  infrastructure** (bridges the race runs on) vs **grade-separated highways** that
  merely run near/under the surface route. Historical valid-speed coverage and
  **Nov-1 race-day** coverage attached per link. Proximity/crossing ≠ impact.

## Findings (`coverage_summary.json`, `candidate_links.csv`)

Relationship buckets (118 links):

| relationship | count |
|---|---:|
| race-infrastructure bridge candidate (≤50 m) | 2 |
| parallel / under grade-separated highway (≤50 m) | 9 |
| nearby ≤150 m | 2 |
| nearby ≤500 m | 8 |
| nearby ≤1000 m | 4 |
| far >1000 m | 93 |

Key points:

1. **Direct race-deck coverage is effectively absent.** The only monitored links
   that sit on race infrastructure are the **2 Verrazzano Bridge links**
   (`4763649`, `4763652`) — and both are **dead all-zero sensors with 0 valid
   bins historically and 0 on Nov 1**. The RFK/Madison link `4616255` is also
   dead. So where the race actually runs on a monitored road, there is **no
   usable data**.
2. **The "0 m on-route" highway hits are NOT the race course.** 9 links at ~0 m
   (Gowanus `GOW`, `BQE`, FDR Drive) are **limited-access highways** that parallel
   or pass under the surface route (4th Ave / 1st Ave). The marathon runs on the
   surface streets, not these expressways; same xy ≠ same road (grade separation).
   They are candidates for a **wider-effects** study, not route/closure measurement.
3. **Usable nearby open-road coverage exists.** 25 links within 1 km, **19
   historically usable (≥50% valid bins)**, **14 with ≥1 positive Nov-1 bin**.

## Candidate links & race-day coverage

Recommended defensible set (`recommended_candidates.json`): 14 links within 1 km
that are historically usable (≥50%), have recovered geometry, and have ≥1
positive Nov-1 reading. Strongest (most Nov-1 positive 15-min bins):

| link_id | boro | dist | relationship | hist valid | Nov-1 pos bins |
|---|---|---:|---|---:|---:|
| 4616318 | Brooklyn | 0 m | parallel GOW (grade-sep) | 1.00 | 56 |
| 4616257 | Brooklyn | 0 m | parallel BQE (grade-sep) | 1.00 | 56 |
| 4616271 | Brooklyn | 0 m | parallel BQE (grade-sep) | 1.00 | 56 |
| 4616329 | Manhattan | 0 m | parallel FDR (grade-sep) | 0.99 | 56 |
| 4616332 | Manhattan | 0 m | parallel FDR (grade-sep) | 0.98 | 56 |
| 4616220 | Brooklyn | 0 m | parallel GOW (grade-sep) | 1.00 | 42 |
| 4616226 | Brooklyn | 0 m | parallel GOW (grade-sep) | 1.00 | 44 |
| 4616229 | Brooklyn | 440 m | nearby ≤500 m | 1.00 | 56 |
| 4616340 | Manhattan | 610 m | nearby ≤1000 m | 0.91 | 56 |
| 4456511 | Manhattan | 127 m | nearby ≤150 m (QMT) | 0.87 | 11 |
| 4456510 | Queens | 144 m | nearby ≤150 m (QMT) | 0.85 | 5 |

Dead/absent (reported, NOT treated as zero speed): Verrazzano `4763649/52/55/57`,
`4763650`, RFK `4616255` — 0 valid bins. Closed race-deck roads with no readings
are **absent data**, not zero traffic.

Nov-1 coverage caveat: the export spans 2026-10-31 → **2026-11-01 ~14:56 local**,
so it covers race morning/midday but **not the full race day/evening**; max 56
15-min bins/link (~14 h), and some links have far fewer positive bins. A
historically usable sensor is **not assumed** to have worked on race day — the
Nov-1 positive-bin counts are the actual evidence.

## DST handling

Nov-1-2026 is the DST fall-back day. The established cleaner flags the ambiguous
local **01:00–01:59** hour as `unresolved_dst` and excludes it (not guessed);
7,000 Nov-1 bins remain. Race hours are daytime, so the ambiguous hour does not
affect the usable candidates.

## Conclusion

- **Direct route/closure coverage: NO** (only Verrazzano is on-route among
  monitored links, and it is a dead sensor; no official closure polygon obtained).
- **Usable nearby OPEN-road coverage for a wider-effects study: YES, limited.**
  ~14 usable links with Nov-1 data sit near the route — but they are mostly
  grade-separated highways (Gowanus/BQE/FDR) running alongside the surface course,
  plus the QMT/BBT tunnel approaches. This supports studying whether nearby OPEN
  highways behave differently on race day, **not** measuring the closed course.
- **This is feasibility only.** Coverage makes a case study **possible**; it does
  **not** establish any marathon traffic effect. These are associations on
  parallel roads; partial coverage does not establish whole-route delay or
  causation. One race day cannot establish a normal pattern or an effect.

### Recommended small case-study set (if pursued)
The 8 full-coverage parallel-highway links (`4616318/257/271/329/332/220/226` +
nearby `4616229`), treated explicitly as **"open roads adjacent to the course"**,
with the Verrazzano/RFK dead links reported as uncovered route infrastructure.

### Data needed to strengthen this
1. Official **2026 NYC DOT marathon street-closure schedule** (segments + times)
   to firmly label each link closed vs open.
2. A **full race-day** DOT speed export (through Nov-1 evening), plus matched
   comparison Sundays, since one partial day cannot establish normal patterns.
3. Working sensors on the actual race surface streets (the DOT feed monitors
   highways/bridges, not 4th/1st/5th Ave) — otherwise only wider-effects on
   parallel roads are observable.

## Run

```sh
python3 scripts/marathon_feasibility.py   # compare geometry + coverage -> tables/json
python3 scripts/marathon_map.py           # overview map
```
Outputs: `coverage_summary.json`, `candidate_links.csv`, `recommended_candidates.json`,
`marathon_sources.json`, `overview_map.png`.
