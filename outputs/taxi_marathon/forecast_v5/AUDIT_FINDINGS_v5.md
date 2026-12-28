# Audit & correction of forecast_v4 — forecast_v5

Separate work under `outputs/taxi_marathon/forecast_v5/`. All prior results
(road-link CBMA/CatBoost/XGBoost/SVR; taxi original/audit_v2/october_controls_v3/
forecast_v4) preserved and unmodified. No commit/push. Contract: `CONTRACT_v5.md`
(written before rerunning). Reproduce: `HANDOFF_v5.md`.

## The three concerns — verified from code/artifacts (`results/v4_audit.json`)

1. **v4 "no-event" contained `is_marathon`** — CONFIRMED from
   `forecast_v4/models/feature_lists.json` (`common` includes `is_marathon`).
   v4's "no-event vs event" therefore measured **the added value of course
   geography on top of an existing Marathon flag**, not event-vs-no-event.
2. **Operational-reference leakage** — CONFIRMED and SCOPED. v4 gave every row
   the all-October median, so:
   - **Ordinary-October training/val rows**: reference includes the row's OWN day
     and LATER October Sundays → leakage (60/60 ordinary row-types leak).
   - **November Marathon EVAL targets**: reference uses only October Sundays, all
     of which precede the Saturday issue → **prediction-time safe** (0/15 leak).
   So v4's headline eval metric was not itself leaked, but the training signal
   was contaminated (biasing the learned models and the frozen-vs-operational
   comparison).
3. **"Longer" stratum is retrospective** — CONFIRMED. v4 defined the stratum
   from observed `y_dur`, so "event helps on longer pairs" is a diagnostic, not a
   cohort identifiable at issue time.

## Corrections made (v5)

- **Proper A/B/C decomposition** (`models/feature_lists_v5.json`):
  A = no event info (zones, boroughs, window, calendar month/day/first-Sunday
  flag, reference); B = A + `is_marathon`; C = B + course-exposure features +
  marathon×course interaction. Shared reference has **no** Marathon adjustment;
  the analogue is a separate event-aware baseline.
- **Leakage-safe rolling reference**: each row uses only same-(pair,window,year)
  Sunday cells strictly BEFORE its issue time (target excluded, later Sundays
  excluded); fallback to a training-only frozen reference (16.2% of rows, mostly
  each season's first Sunday). Verified: eval-marathon `ref_roll==y_dur` in only
  0.2% of rows (coincidental). Frozen vs rolling reported separately.
- **Entanglement fix**: added eligible **ordinary November Sundays** as
  non-marathon examples, so `is_marathon` varies within November (v4 had
  October=ordinary, November=marathon — month⇄event confounded).

## Results in minutes (eval years 2021–2025; `results/metrics_overall_v5.csv`)

Headline cohort = **Marathon eval cells** (2,508 cells, 648 pairs, 5 races) —
the same cohort that produced v4's 1.42. (v4's 1.42 was **Marathon-only**, now
stated explicitly.)

CatBoost, rolling (operational) reference, Marathon cohort:

| config | MAE (min) |
|---|---|
| reference baseline | 1.938 |
| Marathon analogue (event-aware) | 1.672 |
| A — no event info | 1.478 |
| B — + Marathon flag | 1.477 |
| **C — + course features** | **1.432** |

Matched contrasts on identical rows (`results/contrasts_ABC.csv`, 5-race
year-cluster bootstrap):

| family | ref | B−A (flag) | 95% CI | C−B (course) | 95% CI | C−A (total) | 95% CI |
|---|---|---|---|---|---|---|---|
| CatBoost | rolling | −0.001 | [−0.012, 0.010] | **−0.045** | **[−0.069, −0.026]** | **−0.046** | **[−0.066, −0.021]** |
| XGBoost | rolling | 0.000 | [0,0] | +0.009 | [0.001, 0.016] | +0.009 | [0.001, 0.016] |
| CatBoost | frozen | +0.007 | [−0.033, 0.051] | −0.062 | [−0.119, 0.005] | −0.054 | [−0.092, −0.010] |
| XGBoost | frozen | 0.000 | [0,0] | +0.091 | [0.053, 0.127] | +0.091 | [0.053, 0.128] |

## Answers to the five questions

1. **Was the v4 reference prediction-time safe for every example?** For the
   **Marathon eval targets, yes** (October precedes the Saturday issue). For
   **ordinary-October training/validation rows, no** — the all-October median
   included each row's own day and later Sundays. v5 fixes this with a strict
   rolling reference.
2. **What did v4's "no-event" comparison actually measure?** The added value of
   **course geography beyond an already-present `is_marathon` flag and a
   historical reference** — not event vs no event. Its "event hurts" result was
   an artifact of that mislabeling plus the leaky training reference.
3. **Does the Marathon flag improve forecasts beyond calendar and historical
   patterns?** **No.** B−A ≈ 0 for both families (CatBoost CI [−0.012, 0.010]).
   The calendar features in A (month, day, first-Sunday-of-November) already let
   the model identify race day, so an explicit flag is redundant. This redundancy
   is expected and documented.
4. **Does course geography add further value?** **Modestly, for CatBoost only.**
   C−B = −0.045 min, CI [−0.069, −0.026] (excludes 0) under the rolling
   reference, ~3% of MAE. XGBoost shows no benefit (+0.009). So the gain is
   small, model-dependent, and not robust across families.
5. **Which findings remain valid; what needs genuinely unseen evaluation?**
   Valid: the dominant signal is historical/current level (rolling reference +
   CatBoost cuts ~24% off the reference baseline); the Marathon flag adds nothing
   over calendar; course geography gives a small CatBoost-only improvement.
   Still needs a genuinely untouched holdout: these 5 eval years were explored
   descriptively, CIs are wide (5 race clusters), course effect is small and
   XGBoost-negative, and exposure is zone-level under the 2026 route
   (approximate pre-2025). A production claim needs closure-time metadata, more
   race replicates, and a pre-registered unseen year.

## Concern-3 handled honestly (`results/strata_retrospective.csv`,
`cohort_issuetime_identifiable.csv`)
- Retrospective "longer" stratum: C beats A by 0.24 min — **diagnostic only**
  (membership uses the target).
- Issue-time-identifiable cohort (a-priori on-course pairs, flaggable 24 h
  ahead): C−A = −0.098 min on 534 on-course cells — a genuinely deployable but
  **small** improvement. It also appears on "far" pairs (−0.085), so it is partly
  general model improvement, not purely a course effect. Stated as a hypothesis;
  not inferred from subgroup error alone.

## Common-with-v4 (`results/common_vs_v4.json`)
Same 2,508 Marathon eval keys: v4 cat-noevent 1.422 vs v5 A 1.478 (the
difference is the reference leakage fix, not feature changes). v5 C 1.432 ≈ v4
"event" improved, because v5's reference is clean and A/B/C are properly matched.

## Demonstration (`results/demo_v5.json`)
Increase (Lenox Hill East→Yorkville East 2025, +1.17 min): A err 0.02, C err 0.19
— here the plain model already nails it. Small/decrease cases: A ≈ or beats C.
Consistent with the small, uneven course effect.
