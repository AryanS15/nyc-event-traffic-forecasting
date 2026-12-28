# XGBoost + CatBoost tree models: general test + 2026 marathon case

Separate experiment under `outputs/tree_models_xgb/` (XGBoost, newly trained) and
reusing `outputs/event_forecasting/` (CatBoost, already done). Does NOT modify
frozen CBMA, the prior CatBoost/SVR comparison, or the marathon-analogue outputs.
Reproducible scripts: `xgb_matched.py`, `tree_marathon_case.py`, `tree_plots.py`.
Nothing committed.

## 1. What had already run (verified, reused)

- **CatBoost: already trained and evaluated** (`outputs/event_forecasting/`).
  Three variants — `no_event.cbm`, `event.cbm`, `schedule.cbm` — on 8,362,927
  examples; test = 2,063,819 forecasts, 93 roads, 1,864 primary events; splits
  60/20/20 chronological (cutoffs 2026-05-01 / 2026-07-01, 30 h purge, connected
  event-window components); radius 1.5 km; target y = future speed − training-only
  road/dow/slot normal; features recent/past30/trend + calendar/road/normal (+
  event: category/venue/distance/relative/duration/event_count); no event IDs, no
  subway, no future speeds. **Verified:** reloading the saved `.cbm` models
  reproduces the recorded test MAE exactly (no_event 4.727/5.490/6.376,
  event 4.789/5.505/6.366 at 30/60/120). Reused without retraining.
- **Linear SVR** experiment also exists (`outputs/linear_svr_experiment/`); not
  re-run here.
- **XGBoost: did NOT exist.** No marathon evaluation existed for either model.

## 2. Shared data

Reused the CatBoost experiment's immutable `examples.parquet` (restored from
`.partNNN`), its `split` column, and its exact 250k-train / 100k-val sample rows,
so XGBoost fits the **identical population**. Units/timezone/DST/quality rules are
the CatBoost experiment's documented assumptions (mph; America/New_York;
ambiguous DST dropped; positive speed ≤100). Normal profiles are training-only.
I did **not** revert to the 150 m CBMA-pipeline examples — this experiment is the
1.5 km tree-model lineage, kept internally consistent.

## 3. Newly trained: matched XGBoost (`outputs/tree_models_xgb/`)

Three variants mirroring CatBoost (`no_event`, `event`, `schedule`), same
features/examples/splits/sample-rows/target, comparable budget (depths {4,6},
≤350 trees, 35-round validation early stop, lr 0.08, seed 42, RMSE), selected by
validation RMSE. Unavoidable library difference: XGBoost native categoricals vs
CatBoost's internal encoding (documented).

**General test all-period MAE (mph):**

| horizon | normal | CBMA | XGB no_event | XGB event | Cat no_event | Cat event |
|---|---:|---:|---:|---:|---:|---:|
| 30 | 8.11 | 8.11 | 5.72 | 6.10 | 4.73 | 4.79 |
| 60 | 8.09 | 8.10 | 6.28 | 6.47 | 5.49 | 5.51 |
| 120 | 8.09 | 8.10 | 7.04 | 7.05 | 6.38 | 6.37 |

## 4. General-model findings

- **Recent-traffic trees massively beat normal/CBMA** at all horizons (both
  families). CatBoost is the stronger family; XGBoost is clearly second, same
  ranking.
- **Event features did NOT help** either family. Event-cluster bootstrap (resample
  `eid` clusters, not rows) on event-stratum test MAE, event − no_event:
  - CatBoost: +0.114 [+0.095,+0.133] / +0.071 [+0.050,+0.091] / +0.043
    [+0.019,+0.066] at 30/60/120 — all CIs **exclude 0 → event significantly
    worse**.
  - XGBoost: +0.481 / +0.331 / +0.181, all CIs exclude 0 → event worse.
- Schedule-only trees (~8.0) ≈ normal, confirming recent traffic carries the skill.
- Grouped XGBoost gain: recent-traffic (176k) and historical/calendar/road (158k)
  dominate; event features tiny (15k). CatBoost SHAP agrees. Associations, not
  causation; `normal` is itself a strong historical input, so grouped magnitudes
  are not independent contributions.
- Impossible-speed diagnostics: a handful of negative predicted speeds (bounded in
  diagnostics; raw kept). No unknown-category crash — unseen categories fall back
  through native handling / zero-deviation for CBMA.

## 5. 2026 marathon case (EXPLORATORY, `outputs/tree_models_xgb/marathon/`)

Provenance: both tree families were trained on data ending **2026-10-01**
(test max target 2026-10-01), so **2026-11-01 is entirely outside training** —
models predate the event.

**Did the models learn from the 2025 marathon?** No. The actual 2025 race
(eid 823664) is **absent** from the tree experiment's `mapped_events`; only its
park "Viewing Area / staging" permits (category **Special Event**) matched some
roads under the 1.5 km rule. The corrected 2025 route geometry was **not** in tree
training. So the trees never learned the marathon race itself — important and not
assumed.

Setup: 8 candidate roads chosen by geography + coverage (the analogue-eligible
Gowanus/BQE/FDR links) **before** inspecting errors; all are 0–5.4 m from the
official 2026 route, so the supplied 2026 marathon (category `Athletic Race /
Tour`, 08:00–17:00) **matches** under the frozen 1.5 km rule — event-aware trees
received genuine marathon event features. Radius/matching unchanged. Targets ≤
14:45 local (export ends ~14:56); recent-traffic inputs stop at each issue time.

**Marathon-day predicted-speed MAE (mph), identical observations:**

| horizon | normal | analogue_ref | analogue (ref+2025 dev) | XGB no_event | XGB event | Cat no_event | Cat event |
|---|---:|---:|---:|---:|---:|---:|---:|
| 30 | 9.50 | 9.06 | 8.29 | 6.10 | 6.59 | **5.28** | 5.56 |
| 60 | 9.72 | 9.26 | 8.39 | 6.66 | 7.03 | **6.11** | 6.33 |
| 120 | 9.79 | 9.40 | 8.22 | 7.50 | 7.57 | **7.29** | 7.57 |

- **Recent-traffic trees win decisively** (CatBoost no_event best), then the
  **2025→2026 analogue beats normal** (it uses no recent traffic, so it's in a
  different information class than the trees and should not be read as competing
  with them). Normal is worst.
- **Event features HURT on the marathon too** (event − no_event: CatBoost
  +0.28/+0.22/+0.28, XGBoost +0.49/+0.38/+0.07) — consistent with the general test.
- Clearly distinguish information classes: tree models use **recent traffic up to
  issue time**; analogue and schedule-only use **no recent traffic**.

## 6. Did event information help?

- **General test: no** (worse at all horizons, both families, CIs exclude 0).
- **Marathon case: no** (event-aware worse than no-event, both families).
- The marathon matched spatially and got real event features (unlike the frozen
  CBMA, which fell back to zero via min_support R3) — yet adding them still did not
  improve accuracy. Recent traffic is what carries marathon-day skill.

## Limits / blockers

- Exploratory & retrospective: the 2026 case was already inspected; **one marathon
  is not generalization** and supports no event-level significance claim.
  Associations, not causal effects; adjacent OPEN highways, not the closed deck;
  closure status unknown; 2026 window is morning–early-afternoon only.
- The trees never trained on the corrected marathon route; rebuilding tree training
  features with that geometry would be a **separate versioned experiment** (rebuild
  event groups/splits/profiles/models consistently) — not done here, not a partial
  patch.
- Library difference (XGBoost vs CatBoost categorical handling) is the only
  non-matched element; everything else is identical.
- Reserve a genuinely untouched later period (e.g. post-Nov-2026 data when
  available) for any final confirmation.

## Files
`outputs/tree_models_xgb/results/` (XGB models .json, predictions.parquet,
metrics.csv, tuning.csv, importance, summary.json, plots) and
`outputs/tree_models_xgb/marathon/` (marathon_predictions.parquet,
marathon_metrics.csv, marathon_metrics_by_road.csv, marathon_summary.json,
marathon_mae_bars.png). CatBoost reused from `outputs/event_forecasting/results/`.
