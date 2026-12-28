> **FINALIZED (session 12).** This audit correctly diagnosed the in_window
> bug and the inference-vs-training confound. Its conclusions are carried
> forward and confirmed in `outputs/final_results_audit/FINAL_RESULTS.md`,
> which adds corrected `event` predictions on the 831 timing-clean rows.

# Controlled CatBoost v1-vs-v2 marathon audit

Disentangles whether the earlier "v2 improvement" on the 2026 marathon came from
**corrected training geometry** or **repaired prediction-time inputs**. EXPLORATORY
and retrospective (the 2026 marathon was already inspected). No model refit; no
tuning on test/marathon; original v1/v2 artifacts preserved. Script:
`scripts/controlled_marathon_audit.py`; outputs in
`outputs/controlled_marathon_audit/results/`.

## Headline

**The earlier v1-vs-v2 marathon comparison was confounded.** Almost all of the
apparent v2 gain was **repaired inference inputs**, not corrected training. When
inference inputs are held identical and correct, **corrected training (v2) does
NOT improve — it is slightly worse than v1** on the marathon. Event features still
do not clearly beat no-event.

## 1. What actually changed between v1 and v2

| Component | v1 (original) | v2 (corrected) |
|---|---|---|
| 2025 training-event geometry | marathon race omitted (multi-CEMS → no single permit area); only its Special-Event staging permits present | marathon race added on 17 roads (2,320 train rows) via corrected route, 1.5 km |
| Train/val samples, tuning, seed | 250k/100k, depths{4,6}, 350 trees, seed 42 | **same** (reused `model_training_rows.csv`/`model_validation_rows.csv`) |
| no-event model | trained | **functionally identical** (predictions max\|diff\|=0; only `.cbm` metadata/hash differs) |
| 2026 event window at inference | **BUG: always False** (see root cause) | recomputed on target time, ±2h padding |
| 2026 event features | invalid: every row got sentinel `category=''`, `distance=9e9`, `relative=0` | `category='Athletic Race / Tour'`, real distance/relative where matched; else `none`/2000 |
| no-event sentinel used at inference | `''` / `9e9` (NOT train.py's `none`/2000) | `none` / 2000 (train.py-consistent) |

So the original v1-vs-v2 marathon numbers changed **training and inference at the
same time** — confounded.

## 2. Root cause of the `in_window` bug

In `scripts/tree_marathon_case.py`, the target time was built with
`datetime.strptime('HH:MM', '%H:%M')`, which yields a **year-1900** naive
datetime. `tt.replace(tzinfo=NY)` then produced `1900-01-01 HH:MM−05:00`, compared
against `EVT_START = 2026-11-01 08:00`. Because 1900 ≪ 2026, the window test
`EVT_START−2h ≤ tt ≤ EVT_END+2h` was **always False**, so:
- the saved `in_window` column was entirely False, and
- `relative = (tt − EVT_START)` was a ~−66,000,000-minute garbage value.

Hence the original marathon event-aware predictions were made on **invalid event
inputs** (no row in-window; nonsensical relative). Verified by reproduction. The
"newly padded window" is not assumed correct because it produces matches — it is
validated against the frozen `train.py` semantics: event window = **target** time
in `[start−2h, end+2h]`; `relative = (target − start)` minutes; `duration =
(end − start)` minutes; no-event sentinel `category='none', distance=2000`.

## 3. Split-validity audit (v2 patched features onto existing examples)

- The corrected marathon rows are all on **2025-11-02** (±2h → early 11-03 UTC),
  **entirely in the train split** (23,051 Nov-2 example rows, all `train`); far
  from `train_end` 2026-05-01 and the 30 h embargo.
- Those rows **already** carried Special-Event viewing-permit exposure (14 eids on
  that day), i.e. the region was already an event window in train. The marathon
  label sits inside it via the **nearest-venue rule** (race at 0–5.4 m supersedes
  the farther park staging; superseded permit kept in `correction_provenance.csv`),
  so no NEW overlapping-event component is connected and **no boundary is crossed**.
- **Conclusion: existing splits remain valid; no rebuild required.** (2026 marathon
  is after the data end 2026-09-30 → cannot be in train/val/test.)

## 4. Controlled 2×2 (speed MAE, identical observations, 839 rows / 8 roads; 631 event-matched)

| horizon | normal | no_event | v1_event · orig-inputs | v1_event · fixed-inputs | v2_event · orig-inputs | v2_event · fixed-inputs |
|---|---:|---:|---:|---:|---:|---:|
| 30 | 9.504 | 5.284 | 5.560 | **5.170** | 5.545 | 5.358 |
| 60 | 9.716 | 6.112 | 6.327 | **5.746** | 6.361 | 6.129 |
| 120 | 9.789 | 7.288 | 7.568 | **6.938** | 7.495 | 7.251 |

### Attribution (hold one factor fixed)

| horizon | inference repair (v1: fixed−orig) | inference repair (v2: fixed−orig) | training effect (fixed inputs: v2−v1) | training effect (orig inputs: v2−v1) | v2_event(fixed) − no_event |
|---|---:|---:|---:|---:|---:|
| 30 | **−0.390** | −0.186 | **+0.188** | −0.015 | +0.075 |
| 60 | **−0.581** | −0.232 | **+0.382** | +0.033 | +0.017 |
| 120 | **−0.630** | −0.244 | **+0.313** | −0.073 | −0.037 |

Reading (MAE, mph; negative = better):
- **Repairing inference inputs is the large effect** (−0.19 to −0.63 mph), for
  both models. The original v1 marathon error was inflated mainly by the broken
  window/sentinels.
- **Corrected training, with inference held fixed, is slightly WORSE** (v2−v1 =
  +0.19/+0.38/+0.31 mph at fixed inputs). So corrected training geometry did
  **not** improve marathon forecasts; the earlier apparent v2 gain was the
  inference repair, which happened to be applied only to v2 in the confounded
  comparison.
- **Event vs no-event** (corrected training + fixed inputs): +0.08/+0.02/−0.04 —
  essentially a wash; event features do not clearly help.
- Best single cell at every horizon is **v1_event with fixed inputs** (5.170/
  5.746/6.938), i.e. the original model fed correct inputs.

No impossible (negative) predicted speeds in any cell.

## Per-road actual vs predicted deviation (window, h30; separate from forecast error)

| road | bins | route dist (m) | mean actual | mean normal | actual dev | v1 fixed pred dev | v2 fixed pred dev |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4616226 | 10 | 2.6 | 18.59 | 50.28 | −31.70 | −22.58 | −23.82 |
| 4616319 | 7 | 0.0 | 38.15 | 51.32 | −13.17 | −7.71 | −8.10 |
| 4616329 | 36 | 0.0 | 25.30 | 30.88 | −5.58 | −3.69 | −1.63 |
| 4616220 | 15 | 5.4 | 49.26 | 48.89 | +0.37 | −0.14 | −2.18 |
| 4616332 | 36 | 0.0 | 43.78 | 39.64 | +4.14 | +2.88 | +1.38 |
| 4616257 | 36 | 0.0 | 39.04 | 32.25 | +6.79 | +4.06 | +3.30 |
| 4616318 | 36 | 0.0 | 49.90 | 39.51 | +10.39 | +7.25 | +6.66 |
| 4616271 | 36 | 0.0 | 38.66 | 27.81 | +10.85 | +7.47 | +6.92 |

Mixed directions (3 roads slower, 5 faster than normal); both models under-shoot
the extremes, and v2 is not systematically closer to actual than v1. Deviations
are associations on adjacent OPEN highways near the course (not the closed deck);
closure status unknown; not attributed to the marathon.

## General test (unconfounded — used examples' own correct features)

Already reported in the v2 experiment on identical common test observations:
`v2_no_event == v1_no_event` exactly; `v2_event ≈ v1_event` (≤0.01 mph; the 2025
marathon is a tiny slice of 5.2 M train rows). The general test was **not**
affected by the inference bug (it reads features from `examples.parquet`, not the
marathon script). No settings were tuned on general-test or marathon outcomes.

## Answers / limitations

- **Event-window bug root cause:** `strptime('HH:MM')` year-1900 datetime compared
  to a 2026 event start → window always False, `relative` garbage; original
  marathon event inputs were invalid (diagnostic only).
- **Does corrected training require split reconstruction?** No — corrected rows are
  train-only on 2025-11-02, inside an already-eventful window, crossing no
  boundary. Splits remain valid.
- **Which comparisons were confounded?** The original v1-vs-v2 marathon comparison:
  v1 was evaluated with invalid event inputs (and a different no-event sentinel)
  while v2 used corrected inputs — training and inference changed together.
- **Does corrected training geometry help when inference is held identical?** No —
  it is slightly worse on the marathon (+0.19/+0.38/+0.31 mph MAE) and ~neutral on
  the general test.
- **Does repaired inference alone explain the improvement?** Yes — the gain is from
  fixing the window/sentinel inputs (−0.19 to −0.63 mph), applied to either model.
- **Remaining limitations:** one marathon, retrospective/already-inspected → no
  significance or generalization; adjacent open highways, not the closed deck;
  closure status unknown; mph/timezone are inherited assumptions; 2026 window is
  morning–early-afternoon (export ends ~14:56); event-wide scheduled hours used
  (no invented local passage/closure times); the 2025 Bronx route splice is a
  ~0.5 km manual reconstruction.

## Files (`outputs/controlled_marathon_audit/results/`)
`controlled_metrics.csv` (2×2 + no_event + normal), `attribution.csv`,
`per_road_deviation.csv`, `controlled_predictions.parquet`, `audit_summary.json`.
