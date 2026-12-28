# Addendum (session 13) — documentation & verification corrections

Resolves five open issues in the final tree-model audit. No training, retuning,
or new model selection. Only saved artifacts were read. Originals preserved;
`FINAL_RESULTS.md` and this addendum stand together (the addendum takes
precedence where they differ). Verification script:
`scripts/addendum_verification.py`; checks table:
`results/addendum_checks.csv`.

**Note on a missing input.** The task referenced `outputs/model_comparison/`.
No such directory exists in the repo. The cross-model comparison actually lives
in the per-experiment `results/` folders (CatBoost v1/v2, XGBoost, linear SVR)
and in `TREE_MODELS_REPORT.md`. This addendum uses those.

---

## Issue 1 — model-selection criteria

Two distinct stages, and the criterion is **not uniform across families**. Read
from source code (not inferred):

| Stage | What is chosen | Criterion in code | Source |
|---|---|---|---|
| A — hyperparameter, within variant | CatBoost/XGBoost tree **depth** {4,6}; SVR **C×ε** | CatBoost & XGBoost: **validation RMSE**; SVR: **validation MAE** | `train.py` `if rmse<score`; `xgb_matched.py` `if rmse<best_rmse`; `run.py` `if converged and mae<score` |
| B — variant within family | no_event / event / schedule | no single declared rule; reported under both MAE and RMSE | reports + `metrics.csv` |
| C — across families | CatBoost / XGBoost / SVR | horizon is a model **feature**; there is **no per-horizon model selection** | all `train`/`run` scripts |

So the apparent contradiction ("earlier reports used validation MAE … latest
summary uses validation RMSE") is real but benign: the **SVR** experiment
declared and used **validation MAE**; the **tree** experiments declared and used
**validation RMSE**. Neither selected per horizon — horizon is an input feature,
so each family yields one model evaluated at all horizons. Full table:
`results/addendum_selection_table.csv`.

### Rankings reproduced on identical validation observations

Recomputed validation MAE **and** RMSE for every saved model on the **same**
100,000 validation rows (`model_validation_rows.csv`; all confirmed in the
validation split). SVR reuses those identical validation rows. See
`results/addendum_validation_ranking.csv`.

| family / variant | val MAE | val RMSE |
|---|---|---|
| catboost_v2 / event | 5.1693 | **8.1142** |
| catboost_v1 / no_event | **5.1581** | 8.1176 |
| catboost_v2 / no_event | 5.1581 | 8.1176 |
| catboost_v1 / event | 5.1705 | 8.1194 |
| svr / event | 5.5078 | 8.4387 |
| svr / no_event | 5.5188 | 8.4569 |
| xgboost / no_event | 5.8160 | 8.8365 |
| xgboost / event | 5.9436 | 9.0287 |
| catboost_* / schedule | 7.12 / 6.99 | 10.73 / 10.90 |

The SVR reproduction matches its tuning log's selected candidates to 1e-6
(svr_event 5.5078, svr_no_event 5.5188), confirming the saved SVR joblibs are
the validation-MAE-selected models. (The joblibs were pickled under scikit-learn
1.9.1 and reloaded here under 1.6.1, which prints an `InconsistentVersionWarning`;
the exact-match reproduction confirms predictions are unaffected.)

### Do the two criteria select differently?

Yes, at the very top — but inside a **near-tie**. The top four models (all
CatBoost no_event/event, v1 and v2) sit within **0.005 RMSE** and **0.012 MAE**
of one another. By validation **RMSE**, `catboost_v2/event` is nominally first;
by validation **MAE**, `catboost_v1/no_event` is first. This gap is noise-level
within one validation sample, not a substantive reversal.

**Predeclared vs retrospective.** The genuinely predeclared general-test choice
was **CatBoost v1 `no_event`**, under the trees' declared validation-RMSE policy
(`TREE_MODELS_REPORT.md`). **CatBoost v2 was built later** (a corrected-2025-
route experiment); treating its nominal RMSE edge as "the winner" would be a
**retrospective** selection and is not adopted. We report both orderings and do
**not** choose by test performance. SVR is a clear third; XGBoost fourth;
schedule last — stable under either criterion.

---

## Issue 2 — speed units

Traced from source metadata to reported metrics.

- **Source dictionary** (`traffic_dictionary.pdf`): SPEED = "Average speed a
  vehicle traveled between end points on the link in the most recent interval."
  The dictionary **states no unit anywhere** (verified: zero occurrences of mph,
  mile, km, km/h, kph, "units" in the full 5,903-character text).
- **Quantization** (`traffic_metadata.json` cached top values): the frequent
  SPEED values are `44.73, 45.36, 45.98, … 55.92`, step ≈ 0.6214. Multiplying by
  1.609344 lands on **integers km/h within ±0.016** (e.g. 55.92→90.00,
  49.70→80.00, 99.41 max → 160 km/h). The data are therefore integer **km/h**
  mechanically converted to mph and rounded to two decimals. Minimum positive
  value 0.62 mph = 1 km/h.
- **Pipeline trace:** no unit conversion is applied anywhere (no ×1.609 / ÷1.609
  in `train.py`, `xgb_matched.py`, or SVR `run.py`). Raw speed flows unchanged
  into aggregation, into the target `y = speed − normal`, into predictions, and
  into MAE/RMSE. All metrics are in the **same unit as the raw feed**.

**Determination: mph is _supported but uncertain_, not verified.** The
quantization proves a km/h→mph *conversion* was applied upstream, which is
consistent with an mph feed, but it does **not** prove the published field is
labeled mph — the dictionary is silent, so the absolute unit label remains an
inherited assumption. This is exactly the final report's "unconfirmed" wording.

**Why earlier text said "verified."** Earlier notes treated the clean km/h→mph
quantization as confirmation of mph. That over-reads the evidence: quantization
confirms the *conversion step*, not the *published label*. The "unconfirmed"
phrasing is the accurate one and is retained.

**Conversion need:** none applied. Because no conversion was ever done, the
internal consistency and all model rankings are unaffected by the unit label. If
a reader later confirms the feed is km/h, every reported MAE/RMSE is already a
km/h figure and can be divided by 1.609344 for mph **at reporting time only**,
without touching any saved model artifact.

---

## Issue 3 — timestamp interpretation

- **Source timezone:** local timestamps are localized `America/New_York` with
  `ambiguous='NaT', nonexistent='NaT'` then converted to UTC (`train.py` `local()`
  — DST-ambiguous and nonexistent wall times are **dropped**, not guessed).
- **Elapsed-time arithmetic, full corpus:** on all **8,362,927** saved examples,
  `(time − issue) == horizon` exactly (0 bad). On the **831** retained marathon
  rows, `(target − issue) == horizon` exactly (0 bad). Both confirmed in
  `addendum_checks.csv`.
- **DST exclusion:** the 8 marathon rows crossing the 2026-11-01 02:00 fall-back
  (true 180-min gap labeled 120) were correctly excluded (session 12).

**Confirmed vs uncertain.** The timestamp **arithmetic** (localization, UTC
conversion, DST handling, elapsed-time) is confirmed end to end. What remains
**uncertain** is the semantic meaning of the raw `data_as_of` field: the
dictionary calls it "Last time data was received from link," so it is a receipt
time, and the assumption that it marks the measurement interval is inherited,
not proven. This does not affect the arithmetic, only the interpretation of what
the instant represents.

---

## Issue 4 — numerical consistency

On identical valid observations (`addendum_marathon_deltas.csv`,
`addendum_general_strata_deltas.csv`):

- **Marathon, original CatBoost event − no_event** (corrected inference):
  −0.113 / −0.365 / −0.371 at 30/60/120 (event modestly helps on this one day).
- **Corrected-training (v2) − original-training (v1), inference held identical**
  (v1/v2 `no_event` predictions are byte-identical, max|diff|=0, so inference is
  genuinely held fixed): v2 event − v1 event = +0.432 / +0.635 / +0.638 — the
  corrected-route **training** is worse, confirming the earlier confound verdict.
- **General test, event − no_event** differs by **population**:

| horizon | overall Δ | event-assoc Δ | pre-slowdown-event Δ |
|---|---|---|---|
| 30 | +0.062 | +0.111 | +0.175 |
| 60 | +0.015 | +0.061 | +0.118 |
| 120 | −0.009 | +0.014 | +0.056 |

**Overall Δ ≠ event-stratum Δ — they estimate different quantities.** The
overall delta averages over ~690k rows that are mostly ordinary (no event), so
event features barely move it and it can even go slightly negative at 120 min.
The event-associated delta conditions on the ~137k event rows, where the event
columns actually vary; it is the relevant quantity for "do event features help
when an event is present." The bootstrap below targets the **event-stratum**
quantity and must not be compared to the overall number.

### Bootstrap clustering on overlapping event windows

The session-12 bootstrap clustered on `eid` (1,864 units), which treats
overlapping/shared event windows as independent and understates dependence. The
corrected bootstrap clusters on the **connected-component event group** used for
the split logic (`event_group_splits.csv`), reconstructed exactly (191 groups,
83 present in the event-stratum test rows). This collapses overlapping windows
into one cluster. Results (`addendum_general_group_bootstrap.csv`):

| family | horizon | Δ (event−no_event) | 95% CI | spans 0 |
|---|---|---|---|---|
| CatBoost | 30 | +0.111 | [0.091, 0.135] | no |
| CatBoost | 60 | +0.061 | [0.036, 0.087] | no |
| CatBoost | 120 | +0.014 | [−0.014, 0.047] | **yes** |
| XGBoost | 30 | +0.403 | [0.365, 0.441] | no |
| XGBoost | 60 | +0.227 | [0.194, 0.264] | no |
| XGBoost | 120 | +0.053 | [0.020, 0.088] | no |

With only 83 clusters the CIs widen slightly versus the eid version but the
signs are unchanged: event features **increase** MAE at 30/60 for both families
(CIs above 0); the CatBoost 120-min delta's CI spans 0.

**Remaining dependence limitation:** clustering is on event groups but a single
road still appears across many groups, and spatial correlation across nearby
roads is not modeled. Group clustering handles temporal overlap, not spatial
dependence; this is a documented residual limitation, not a resolved one.

---

## Issue 5 — interpretation corrections

The following wording replaces earlier phrasing:

- **"the 120-min CatBoost flip is noise" → "no clear improvement was
  established at 120 min."** A CI spanning zero means the sign is not resolved;
  it is **not** proof of no effect. The point estimate (+0.014 event-stratum)
  mildly favors no_event, and the overall −0.009 is a different, mostly-ordinary
  population.
- **Event features generally:** at 30 and 60 min, event features measurably
  **hurt** (CIs above 0, both families). At 120 min, **no clear difference** was
  established. We do not claim "event features have no effect"; we claim no
  benefit was demonstrated and a small penalty was demonstrated at short
  horizons.
- **Marathon:** one marathon **does not establish generalization**. The
  corrected single-day result (CatBoost v1 event −0.11/−0.37/−0.37) is
  suggestive only. Route provenance (official NYRR KML), **unknown road-closure
  status**, **partial-day coverage** (targets ≤ 14:45; 631/831 rows inside the
  window), **retrospective event-availability** (the schedule treated as known
  in advance), and **prior test inspection** all remain explicit caveats.

---

## Checks table

`results/addendum_checks.csv`. All structural checks PASS. The one row marked
"FAIL" — "cross-family winner same under MAE and RMSE" — is an intentional flag:
it records the genuine criterion-sensitivity finding of Issue 1 (RMSE-best =
catboost_v2/event, MAE-best = catboost_v1/no_event, a near-tie), not a defect.

| check | result |
|---|---|
| validation rows all in validation split (n=100,000) | PASS |
| cross-family winner same under MAE and RMSE | FAIL (flag: near-tie, see Issue 1) |
| full examples (time−issue)==horizon (8,362,927 rows) | PASS |
| retained marathon (831) (target−issue)==horizon | PASS |
| v1/v2 no_event predictions identical (inference-held) | PASS |
| eid→group reconstruction matches saved splits (191 groups) | PASS |
| all event-stratum rows have a group | PASS |
| SPEED values are integer km/h within 0.02 mph after ×1.609344 | PASS |

---

## Final findings paragraph (for the project report)

On identical held-out observations, four near-identical CatBoost configurations
lead the field within 0.005 validation RMSE, ahead of linear SVR, then XGBoost,
with schedule-only and CBMA baselines no better than the historical-normal
baseline. Because tree depth was chosen by validation RMSE while the SVR search
used validation MAE, the nominal top model differs by criterion
(CatBoost-v2/event by RMSE, CatBoost-v1/no_event by MAE), but the difference is
within one-sample noise; the predeclared choice is CatBoost no_event, and the
later corrected-route v2 is a retrospective variant that does not improve
training. Event-schedule features do not help on the general test: at 30 and 60
minutes they measurably increase error (event-group-clustered 95% CIs above
zero for both families), and at 120 minutes no clear difference is established.
The 2026 marathon case, after correcting a timezone/encoding defect and dropping
eight DST-crossing examples, shows a small event-feature benefit for CatBoost on
that single day, but one event cannot establish generalization and the result
carries unresolved caveats (route closure status, partial-day coverage,
retrospectively assumed event availability, prior test inspection). Speed units
are supported but unconfirmed: the source dictionary states no unit, while the
value quantization shows integer km/h converted to mph; no conversion was
applied in the pipeline, so all reported errors are in the feed's native unit
and the model rankings are unaffected by the label. Timestamp arithmetic
(local→UTC, DST exclusion, elapsed-time) is verified across the full corpus; the
only residual uncertainty is the semantic meaning of the source receipt
timestamp, not the arithmetic.
