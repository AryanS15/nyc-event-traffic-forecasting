# Final Consistency Audit & Definitive Tree-Model Results

Scope: reconcile prior confounded comparisons and regenerate definitive
XGBoost / CatBoost results. No new model families, no retuning, no retraining.
All original artifacts preserved. Results recomputed on identical retained
observations.

Artifacts in `outputs/final_results_audit/results/`; scripts in
`outputs/final_results_audit/scripts/`.

> **ADDENDUM (session 13) — see `ADDENDUM_session13.md`.** Five documentation/
> verification items were resolved after this report was written. Where they
> differ, the addendum takes precedence. Summary of changes:
> (1) **Selection criterion is not uniform:** trees selected by validation
> **RMSE**, the SVR experiment by validation **MAE**; the two criteria give a
> noise-level different nominal top model (near-tie within 0.005 RMSE across the
> top four CatBoost configs). The predeclared choice is CatBoost `no_event`;
> CatBoost v2 is a retrospective variant. SVR is included in the ranking.
> (2) **Units:** the source dictionary states **no unit**; value quantization
> shows integer km/h converted to mph. mph is **supported but unconfirmed** (not
> "verified"); no conversion was applied, so rankings are unaffected.
> (3) **Timestamp arithmetic verified** across the full corpus; only the
> semantic meaning of the source receipt timestamp is uncertain.
> (4) The bootstrap was re-run clustering on **event groups** (overlapping
> windows collapsed), not `eid`; signs unchanged.
> (5) **Interpretation:** "the 120-min flip is noise" is corrected to **"no
> clear improvement was established at 120 min"** — a CI spanning zero is not
> proof of no effect. One marathon does not establish generalization.

---

## 1. Provenance

Saved models reproduce their recorded predictions **exactly** (max |re-predicted
− saved| = 0.0 for CatBoost v1 `no_event` and the others checked), so no
retraining was needed. See `provenance_table.csv`.

| Model | Family | Features | Depth (val-selected) | Role |
|---|---|---|---|---|
| CatBoost v1 `no_event` | CatBoost | common+traffic | 6 | **Primary general-test model**; valid marathon baseline (event-free) |
| CatBoost v1 `event` | CatBoost | +event | 6 | Event test; marathon event **re-inferred this audit** |
| CatBoost v1 `schedule` | CatBoost | common+event | 6 | Schedule-only ablation (≈ normal baseline) |
| CatBoost v2 `no_event` | CatBoost | common+traffic | 6 | v2 baseline — predictions **byte-identical** to v1 `no_event` |
| CatBoost v2 `event` | CatBoost | +event | 6 | v2 event (corrected-2025-route training); **re-inferred this audit** |
| XGBoost `no_event` | XGBoost | common+traffic | 4 | Second general-test model; valid marathon baseline |
| XGBoost `event` | XGBoost | +event | 4 | Event test; marathon event **re-inferred this audit** |
| XGBoost `schedule` | XGBoost | common+event | 4 | Schedule-only ablation |

CatBoost and XGBoost reused the **same** examples, splits, and train/val sample
rows. The general-test sets inner-join to **2,063,819 rows exactly**, so the two
families are compared on identical observations.

v1 and v2 `no_event` are identical because `no_event` never reads the event
columns, and both used the same sampled training rows. Any v1↔v2 difference is
therefore confined to the `event` variant.

---

## 2. Timing audit (UTC: target − issue must equal horizon)

- **General examples** (`examples.parquet`, 8,362,927 rows): stored as true UTC
  timestamps. `time − issue == horizon` holds for **every** row across all
  horizons (0 defects). The training pipeline is timing-clean.
- **Marathon inference** (`marathon_predictions.parquet`, 839 rows): worked in
  naive local HH:MM strings. Converting to correct UTC reveals **8 bad rows** —
  one per road — with `issue=00:45` (EDT) → `target=02:45` (EST),
  labeled `horizon=120` but a true clock gap of **180 minutes**. The 2026
  fall-back is at 02:00 local on **2026-11-01 itself** (verified against the
  tz database), so these 8 examples straddle the repeated hour.
- The 8 were found **independently** (by recomputing UTC gaps from first
  principles), then seen to match the previously flagged set. Removing them
  leaves **831 clean rows** (300 / 284 / 247 at horizon 30 / 60 / 120, all 8
  roads retained). This reconciles the 839 vs 831 counts.
- Excluded rows are logged in `marathon_excluded_examples.csv`.

The timing defect lived only in the marathon case script. It did **not** touch
any trained model or the train/val/test examples.

---

## 3. Feature-construction audit

Ground truth is `outputs/event_forecasting/train.py`:
no-event sentinel `category='none', venue='none', distance=2000, relative=0,
duration=0, event_count=0`; event window = target in `[start−2h, end+2h]`;
`relative=(target−start)` min; `duration=(end−start)` **min**; nearest venue
supplies categoricals.

The marathon case script (`scripts/tree_marathon_case.py`) had three defects,
all now fixed in `marathon_corrected_inference.py`:

1. **in_window year-1900 bug.** `datetime.strptime('HH:MM','%H:%M')` yields a
   year-1900 naive datetime; `.replace(tzinfo=NY)` then compared to the 2026
   event start, so `in_window` was **always False** and the marathon was
   **never encoded**. Every row fell into the sentinel branch.
2. **Wrong sentinel.** Script used `category=''`, `venue=''`, `distance=9e9`
   vs train.py's `'none'`, `'none'`, `2000`.
3. **Duration units.** Script set `duration = 9.0` (hours); train.py stores
   **minutes** (540.0).

The no-event variant uses only `common+traffic`, so it never touched the
corrupted event columns: **the v1/v2/XGB `no_event` marathon predictions were
always valid.** Only the `event` marathon predictions were corrupted, and are
regenerated here. After the fix, **631 of 831** clean rows fall inside the
corrected marathon window; `'Athletic Race / Tour'` is a category the models
saw in training (198 training event-rows).

---

## 4. General-test results (identical 2,063,819 observations)

MAE on `y = speed − normal` (ranks identical to MAE on speed). Full table in
`general_test_metrics.csv`; strata = all / event / ordinary / pre_slowdown_event.

Stratum = all:

| Horizon | CatBoost no_event | CatBoost event | XGBoost no_event | XGBoost event | normal | cbma | schedule |
|---|---|---|---|---|---|---|---|
| 30 | **4.727** | 4.789 | 5.723 | 6.098 | 8.108 | 8.113 | 7.99 / 8.17 |
| 60 | **5.490** | 5.505 | 6.280 | 6.474 | 8.094 | 8.099 | 7.98 / 8.16 |
| 120 | 6.376 | **6.366** | 7.036 | 7.052 | 8.093 | 8.098 | 7.98 / 8.15 |

- **CatBoost `no_event` is the best model** at every horizon; XGBoost `no_event`
  is second. Both cut MAE roughly in half vs the `normal` baseline.
- **`cbma` and `schedule` are no better than `normal`** — ineffective.
- **Event features do not consistently help.** CatBoost: event hurts at 30/60
  (+0.062, +0.015) and helps only trivially at 120 (−0.0095) — the "120-min
  flip." XGBoost: event hurts at all three horizons.

### Validation selection

Depth was tuned by validation RMSE over {4, 6} with horizon as a model feature
(one model per family, not one per horizon). CatBoost picked **depth 6** for all
three variants; XGBoost picked **depth 4**. So the "per-horizon" numbers above
are the single selected model evaluated at each horizon. There is no genuine
per-horizon depth discrepancy; the 120-min CatBoost result is a **metric flip on
the fixed depth-6 model**, not a different model being selected.

### Explaining the 120-min CatBoost flip

Event-cluster bootstrap (clustered on `eid`, 1,864 events, event stratum;
`general_event_bootstrap.csv`):

| Family | Horizon | Δ = MAE(event) − MAE(no_event) | 95% CI | Excludes 0 |
|---|---|---|---|---|
| CatBoost | 30 | +0.111 | [0.096, 0.127] | yes (hurts) |
| CatBoost | 60 | +0.061 | [0.044, 0.078] | yes (hurts) |
| CatBoost | 120 | +0.014 | [−0.007, 0.035] | **no** |
| XGBoost | 30 | +0.403 | [0.366, 0.440] | yes (hurts) |
| XGBoost | 60 | +0.227 | [0.193, 0.259] | yes (hurts) |
| XGBoost | 120 | +0.053 | [0.023, 0.085] | yes (hurts) |

At 120 min the CatBoost event−no_event CI spans zero, so **no clear difference
was established** at that horizon (this is not proof of no effect). At 30 and 60
min every case is positive with a CI excluding zero: event features measurably
**hurt**. The test winner is not chosen by the test — selection was by
validation RMSE, and the test merely confirms `no_event` dominance.
(Addendum session 13 re-ran this bootstrap clustering on **event groups**, which
collapses overlapping event windows; the 83-cluster CIs are slightly wider but
the signs are unchanged. See `ADDENDUM_session13.md` Issue 4.)

---

## 5. Marathon case — corrected (831 clean rows, retrospective, exploratory)

All models predate the event; 2026-11-01 is entirely outside training. Full
table in `marathon_corrected_metrics.csv`. CBMA is **not** reported for the
marathon: CBMA profiles are a general-test construct and were unavailable for
2026-11-01, so inventing one would be unfounded.

MAE (all horizons pooled, 831 rows):

| Model | MAE | RMSE |
|---|---|---|
| CatBoost v1 `event` (corrected inputs) | **5.919** | 8.399 |
| CatBoost `no_event` | 6.195 | 8.431 |
| CatBoost v2 `event` (corrected inputs) | 6.482 | 8.671 |
| XGBoost `no_event` | 6.744 | 9.162 |
| XGBoost `event` (corrected inputs) | 6.915 | 9.385 |
| Historical analogue (2025→2026) | 8.293 | 11.861 |
| Normal baseline | 9.734 | 13.120 |

### Event − no_event, per family (`marathon_event_vs_noevent.csv`)

| Horizon | CatBoost v1 | CatBoost v2 | XGBoost |
|---|---|---|---|
| 30 | −0.113 | +0.318 | +0.305 |
| 60 | −0.365 | +0.269 | +0.207 |
| 120 | −0.371 | +0.267 | −0.034 |

- With the marathon **actually encoded**, CatBoost **v1** `event` now modestly
  **beats** its `no_event` baseline at all three horizons (−0.11 / −0.37 / −0.37
  mph). This reverses the pre-fix marathon picture, which was driven by the
  marathon never being present in the inputs.
- CatBoost **v2** (the corrected-2025-route *training*) is **worse** than v1 at
  every horizon (v2−v1 event = +0.43 / +0.63 / +0.64) and its event variant
  **hurts** vs no_event (+0.27 to +0.32). Adding the corrected 2025 race to
  training did not help; it slightly hurt.
- XGBoost `event` is mixed-to-worse.

### v1 vs v2 under identical corrected inputs (`marathon_v1_vs_v2_controlled.csv`)

Holding inference fixed, v2 event MAE exceeds v1 event MAE by +0.43 / +0.63 /
+0.64. This isolates the **training-geometry effect** as slightly harmful,
consistent with the earlier controlled 2×2 finding that the apparent v2 gains
were an **inference repair**, not a training improvement.

### Cluster bootstrap caveat (`marathon_event_bootstrap.csv`)

Bootstrap on the only available clusters (8 roads, a single marathon day).
CatBoost v1 event−no_event CI excludes zero only at 60-min ([−0.64, −0.02]); the
30- and 120-min CIs span zero. With one event-day and 8 road clusters, this is
**weak** evidence. No significance or generalization is claimed from one
marathon.

---

## 6. The five direct answers

1. **Is timing consistent (target − issue = horizon in UTC)?**
   Yes for the entire training/validation/test corpus (8,362,927 rows, 0
   defects). No for the marathon inference file: 8 of 839 rows crossed the
   2026-11-01 DST fall-back (true gap 180 min, labeled 120) and were excluded,
   leaving 831 clean rows. The defect was isolated to the marathon case script
   and touched no trained model.

2. **Which models does validation selection pick?**
   Hyperparameters: CatBoost depth 6, XGBoost depth 4 (by validation RMSE); SVR
   C=0.01/ε=0 (by validation MAE). Horizon is a model feature, so each family
   yields one model across horizons. The predeclared general-test choice is
   **CatBoost `no_event`**. Note (addendum session 13): the trees declared
   validation **RMSE** and the SVR experiment declared validation **MAE**; the
   two criteria give a noise-level different nominal top model (the top four
   CatBoost configs sit within 0.005 RMSE). SVR ranks third, XGBoost fourth,
   schedule/cbma last. See `ADDENDUM_session13.md` Issue 1.

3. **Do event features consistently help on the general test / pre-slowdown?**
   No. The event-group-clustered bootstrap shows event features **increase** MAE
   at 30 and 60 min (CIs above zero, both families); at 120 min **no clear
   difference was established** (CI spans zero — not proof of no effect). In the
   pre-slowdown-event stratum the point estimates still favor no_event at every
   horizon. No event-feature benefit was demonstrated on the general test.

4. **What do the corrected marathon comparisons show?**
   Once the marathon is correctly encoded, CatBoost **v1** `event` modestly beats
   its baseline on this one day (−0.11 to −0.37 mph), but CatBoost **no_event**
   remains a strong, valid baseline and the corrected-2025-route **v2 training
   made things worse** (v2 event > v1 event by +0.43 to +0.64). The earlier
   v2-beats-v1 result was confounded: it reflected **inference repair**, not
   improved training. XGBoost event is mixed-to-worse. Best marathon model
   overall: CatBoost v1 `event` (5.92 MAE), narrowly ahead of CatBoost
   `no_event` (6.20), both far ahead of the historical analogue (8.29) and
   normal (9.73).

5. **What remains provisional?**
   Marathon conclusions rest on a **single event-day** — not enough for
   significance or generalization — with unknown road-closure status, partial-
   day coverage (targets ≤ 14:45; 631/831 rows in-window), retrospectively
   assumed event availability, and prior test inspection. **Speed units are
   supported but unconfirmed:** the source dictionary states no unit, while
   value quantization shows integer km/h converted to mph; no conversion was
   applied, so rankings are label-independent (addendum Issue 2). Timestamp
   **arithmetic** is verified across the full corpus; only the semantic meaning
   of the source receipt timestamp (`data_as_of`) is uncertain (addendum Issue
   3). The marathon event definition (08:00–17:00 local, `'Athletic Race /
   Tour'`, `venue='MARATHON_2026'` unseen in training) is a documented
   assumption; proximity to the route is association, not measured causation.
   Residual dependence: the bootstrap clusters on event groups (temporal
   overlap) but not on spatial correlation across roads.
