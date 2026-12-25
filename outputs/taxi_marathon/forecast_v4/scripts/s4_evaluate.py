"""Section 6: evaluate forecasts in MINUTES, all breakdowns + uncertainty.

For each reference setting (frozen / operational):
  - overall MAE/RMSE per model; sample counts, pairs, race years;
  - per-year and equal-year MAE;
  - course-exposed vs other pairs;
  - by departure window;
  - by observed-change sign (longer / shorter / small vs the declared reference);
  - event-aware minus no-event error on IDENTICAL rows (paired);
  - improvement over each baseline;
  - deviation forecasts: predicted vs observed (y - ref) minutes;
  - year-cluster bootstrap CI on event-minus-noevent MAE (5 eval races).
Aggregation weighting (trip/cell/year) stated explicitly.
"""
import json
import numpy as np
import pandas as pd
from cfg4 import RES, EVAL_YEARS, SEED

MODELS = ['pred_ref', 'pred_analogue', 'pred_cat_noevent', 'pred_cat_event',
          'pred_xgb_noevent', 'pred_xgb_event']


def mae(p, y):
    return float(np.mean(np.abs(p - y)))


def rmse(p, y):
    return float(np.sqrt(np.mean((p - y)**2)))


def eval_ref(ref_name):
    df = pd.read_parquet(RES / f'predictions_{ref_name}.parquet')
    y = df.y_dur.values
    # overall (cell-weighted: each prediction cell counts once)
    overall = []
    for m in MODELS:
        overall.append(dict(reference=ref_name, model=m, weighting='cell(=pair-year-window)',
                            mae_min=round(mae(df[m].values, y), 3),
                            rmse_min=round(rmse(df[m].values, y), 3),
                            n_cells=len(df), n_pairs=df.groupby(['pu_zone', 'do_zone']).ngroups,
                            n_years=df.year.nunique()))
    ov = pd.DataFrame(overall)

    # per-year + equal-year
    rows = []
    for m in MODELS:
        per = df.groupby('year', group_keys=False).apply(
            lambda g: mae(g[m].values, g.y_dur.values), include_groups=False)
        for yr, v in per.items():
            rows.append(dict(reference=ref_name, model=m, year=int(yr), mae_min=round(float(v), 3)))
        rows.append(dict(reference=ref_name, model=m, year='EQUAL_YEAR',
                         mae_min=round(float(per.mean()), 3)))
        rows.append(dict(reference=ref_name, model=m, year='POOLED',
                         mae_min=round(mae(df[m].values, y), 3)))
    peryear = pd.DataFrame(rows)

    # strata: course vs non-course, window, observed-change sign
    strata = []
    df = df.assign(dev_obs=df.y_dur - df.ref,
                   change_sign=np.where(df.y_dur - df.ref > 1, 'longer',
                                np.where(df.y_dur - df.ref < -1, 'shorter', 'small')))
    for m in MODELS:
        for col, val, g in (
            [('course', 'course_exposed', df[df.course_pair == 1]),
             ('course', 'non_exposed', df[df.course_pair == 0])] +
            [('window', w, df[df.window == w]) for w in df.window.unique()] +
            [('change_sign', s, df[df.change_sign == s]) for s in ['longer', 'shorter', 'small']]):
            if len(g):
                strata.append(dict(reference=ref_name, model=m, stratum_type=col,
                                   stratum=val, n=len(g),
                                   mae_min=round(mae(g[m].values, g.y_dur.values), 3)))
    strat = pd.DataFrame(strata)

    # event minus no-event on identical rows (paired), CatBoost & XGBoost
    paired = []
    for fam, ne, ev in [('catboost', 'pred_cat_noevent', 'pred_cat_event'),
                        ('xgboost', 'pred_xgb_noevent', 'pred_xgb_event')]:
        ae_ne = np.abs(df[ne].values - y); ae_ev = np.abs(df[ev].values - y)
        paired.append(dict(reference=ref_name, family=fam,
                           mae_noevent=round(float(ae_ne.mean()), 4),
                           mae_event=round(float(ae_ev.mean()), 4),
                           event_minus_noevent_mae=round(float(ae_ev.mean() - ae_ne.mean()), 4),
                           event_helps=bool(ae_ev.mean() < ae_ne.mean())))
    pr = pd.DataFrame(paired)

    # year-cluster bootstrap on event-minus-noevent MAE (CatBoost)
    rng = np.random.default_rng(SEED)
    years = sorted(df.year.unique())
    by = {yr: df[df.year == yr] for yr in years}
    boot = {'catboost': [], 'xgboost': []}
    for _ in range(2000):
        pick = rng.choice(years, size=len(years), replace=True)
        b = pd.concat([by[yr] for yr in pick])
        for fam, ne, ev in [('catboost', 'pred_cat_noevent', 'pred_cat_event'),
                            ('xgboost', 'pred_xgb_noevent', 'pred_xgb_event')]:
            boot[fam].append(np.abs(b[ev]-b.y_dur).mean() - np.abs(b[ne]-b.y_dur).mean())
    ci = {fam: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
          for fam, v in boot.items()}

    return ov, peryear, strat, pr, ci


def main():
    allov = []; allpy = []; allst = []; allpr = []; allci = {}
    for ref in ('frozen', 'operational'):
        ov, py, st, pr, ci = eval_ref(ref)
        allov.append(ov); allpy.append(py); allst.append(st); allpr.append(pr); allci[ref] = ci
    pd.concat(allov).to_csv(RES / 'metrics_overall.csv', index=False)
    pd.concat(allpy).to_csv(RES / 'metrics_per_year.csv', index=False)
    pd.concat(allst).to_csv(RES / 'metrics_strata.csv', index=False)
    pr_all = pd.concat(allpr)
    pr_all.to_csv(RES / 'event_minus_noevent.csv', index=False)
    # attach bootstrap CI
    for ref in allci:
        for fam in allci[ref]:
            m = (pr_all.reference == ref) & (pr_all.family == fam)
            pr_all.loc[m, 'ci95_lo'] = allci[ref][fam][0]
            pr_all.loc[m, 'ci95_hi'] = allci[ref][fam][1]
    pr_all.to_csv(RES / 'event_minus_noevent.csv', index=False)
    (RES / 'bootstrap_ci.json').write_text(json.dumps(allci, indent=2))

    print('=== OVERALL (minutes) ===')
    print(pd.concat(allov).to_string(index=False))
    print('\n=== EVENT - NO-EVENT (minutes, paired identical rows) + 5-race year-cluster CI ===')
    print(pr_all.to_string(index=False))
    print('\n=== EQUAL-YEAR MAE ===')
    py_all = pd.concat(allpy)
    print(py_all[py_all.year == 'EQUAL_YEAR'].to_string(index=False))


if __name__ == '__main__':
    main()
