# Marathon demo — one road-link example (retrospective, illustrative)

**Source:** `outputs/final_results_audit/results/marathon_corrected_predictions.parquet`
(CatBoost v1, repaired event inputs — the final audited marathon predictions).
Extraction script: `scripts/marathon_demo_example.py`. No retraining or tuning.

> This is **one retrospective, illustrative covered-road section**, not
> representative evidence of overall performance. It does **not** override the
> project's broader finding that event-schedule features do **not** consistently
> improve forecasts. Being close on speed here is not proof the model "predicted
> the event effect."

---

## The example

| Field | Value |
|---|---|
| Link id | 4616271 |
| Named section | **BQE southbound, Leonard Street → Atlantic Avenue** (Brooklyn) |
| Section length | ~**4.24 mi** (geometry-derived, EPSG:2263; approximate) |
| Issue → target (local) | 05:45 → **06:45**, 2026-11-01 |
| Issue → target (UTC) | 10:45 → 11:45 (gap = 60 min = horizon ✓) |
| Horizon | 60 min |
| Marathon features supplied | category `Athletic Race / Tour`, venue `MARATHON_2026`, distance 0 m (on route), duration 540 min, event_count 1 |
| Relative to race start | **−75 min** (inside the documented 2-hour pre-event window; see caveat) |

### Speeds (mph — unit supported but unconfirmed)

| Quantity | Speed |
|---|---|
| Normal historical reference | 44.4 |
| Predicted, **no-event** | 36.3 |
| Predicted, **event-aware** | 36.8 |
| **Actual observed** | 36.9 |

- No-event absolute error: **0.60 mph**
- Event-aware absolute error: **0.10 mph**  → event-aware was closer by 0.50 mph.

Both models correctly anticipated a modest slowdown (~7.5 mph below normal);
the event-aware version landed almost exactly on the observed speed.

### Traversal time across the ~4.24-mi section (conditional estimates)

`time_minutes = length_miles / speed_mph × 60`. These are **conditional on the
mph assumption and the geometry-derived length**, not recorded vehicle journeys.

| Basis | Traversal (min) |
|---|---|
| No-event prediction | 7.01 |
| Event-aware prediction | 6.92 |
| Observed-speed-derived | 6.90 |
| Normal reference | 5.72 |

Reported differences (do **not** read A as a causal event delay):
- **A. event − no-event (predicted):** −0.10 min
- **B. event − normal (predicted):** +1.19 min
- **C. observed-derived − normal:** +1.17 min

So the section ran about **1.2 minutes slower** than a normal Sunday for a
vehicle traversing it at the observed average speed, and the event-aware
prediction reproduced that almost exactly. The event-vs-no-event predicted
difference (A) is tiny.

---

## Why this example is defensible

- **Genuine marathon inputs**, not sentinels (distance 0 m: the link lies on the
  route).
- **Timing verified** in UTC: target − issue = 60 min exactly.
- **Not an isolated noisy reading:** among the ±2 neighboring 15-min target bins
  on this link, all share the below-normal slowdown and the local speed series
  is stable (coefficient of variation ≈ 0.08 — the lowest of any eligible
  candidate). See `demo_selected_timeseries.csv` / `demo_timeseries.png`.
- Chosen transparently from a candidate table (`demo_candidate_table.csv`) by a
  disclosed rule: event-closer **and** genuine slowdown **and** neighbor-
  supported **and** lowest local volatility.

## Limitations (keep explicit)

- **Pre-race timing.** 06:45 is 75 min *before* the 08:00 gun; it sits in the
  documented 2-hour pre-event padding (staging/setup), so this is an early-window
  slowdown, not peak-race congestion. A during-race contrast exists but on a
  noisier link (FDR N 25th–63rd St, 09:00, +60 min: actual 28.2 vs normal 32.6,
  event closer by 1.7 mph, but local CV ≈ 0.40).
- **Unit unconfirmed.** The source dictionary states no unit for SPEED; value
  quantization shows integer km/h converted to mph. If the feed is actually
  km/h, every speed and traversal figure above is in km/h and km-based.
- **Length approximate.** No authoritative link-length field exists; 4.24 mi is
  derived from the encoded polyline in a projected CRS.
- **No measured travel_time cross-check.** The source `travel_time` field was
  not retained in the local aggregates, so traversal times rest on
  speed × length only.
- **Unknown road-closure status.** Whether/when this BQE section was physically
  closed on 2026-11-01 is not known from our data.
- **Covered-road section, not a route ETA.** This is one ~4.2-mi link, not a
  door-to-door journey.
- **Retrospective.** 2026-11-01 is entirely outside training; the schedule was
  treated as known in advance.

## How often did event-aware beat no-event here? (disclosure)

Across the **631** eligible in-window comparisons on marathon day, event-aware
CatBoost was closer to actual than no-event in **64.3%** of cases
(by horizon: 30 min 57.6%, 60 min 68.4%, 120 min 67.2%;
`demo_selection_rates.json`). That is a single-day, retrospective rate on one
event; it is consistent with the marathon-case MAE improvement but does **not**
generalize — on the general test, event features do not consistently help.
