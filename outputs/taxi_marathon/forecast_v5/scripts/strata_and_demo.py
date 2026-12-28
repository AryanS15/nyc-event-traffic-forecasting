"""forecast_v5 Section 7: retrospective strata as DIAGNOSTICS only + an
issue-time-identifiable cohort test + honest demo examples.

- Retrospective strata (observed longer/shorter/small) reported as diagnostics,
  NOT a deployable benefit (membership uses the target).
- Issue-time-identifiable test: can we flag 'likely-longer' pairs in ADVANCE?
  Use ONLY issue-time features (course_pair, min_course_rank) to define an
  a-priori 'high-exposure' cohort, then measure C-A error there. This is the
  honest deployable analogue.
- Demo: documented rule, increase + small + decrease, outcome-ranked flagged.
"""
import json
import numpy as np
import pandas as pd
from cfg5 import RES, FIG, LOOKUP, MARATHON_DATE

lk = pd.read_csv(LOOKUP).set_index('LocationID'); zn = lambda z: lk.Zone.get(z, '?')


def mae(p, y): return float(np.mean(np.abs(p - y)))


def main():
    df = pd.read_parquet(RES / 'pred_rolling.parquet')
    ds = pd.read_parquet(RES / 'dataset_v5.parquet', columns=['key', 'min_course_rank'])
    df = df.merge(ds, on='key', how='left')
    mar = df[df.is_marathon == 1].copy()
    mar['dev_obs'] = mar.y_dur - mar.ref_dur
    mar['change'] = np.where(mar.dev_obs > 1, 'longer', np.where(mar.dev_obs < -1, 'shorter', 'small'))

    # (i) retrospective strata (DIAGNOSTIC)
    diag = []
    for m in ['pred_cat_A_noevent', 'pred_cat_C_flag_course']:
        for s in ['longer', 'small', 'shorter']:
            g = mar[mar.change == s]
            diag.append(dict(kind='retrospective_diagnostic', model=m, stratum=s, n=len(g),
                             mae_min=round(mae(g[m].values, g.y_dur.values), 3)))
    # (ii) issue-time-identifiable cohort: a-priori high-exposure (on-course) pairs
    aprio = []
    for lab, g in [('apriori_on_course', mar[mar.min_course_rank == 0]),
                   ('apriori_near_<=800m', mar[mar.min_course_rank.isin([0, 1, 2])]),
                   ('apriori_far', mar[mar.min_course_rank >= 3])]:
        if len(g):
            aprio.append(dict(kind='issue_time_identifiable', cohort=lab, n=len(g),
                              mae_A=round(mae(g.pred_cat_A_noevent.values, g.y_dur.values), 3),
                              mae_C=round(mae(g.pred_cat_C_flag_course.values, g.y_dur.values), 3),
                              C_minus_A=round(mae(g.pred_cat_C_flag_course.values, g.y_dur.values)
                                              - mae(g.pred_cat_A_noevent.values, g.y_dur.values), 3)))
    pd.DataFrame(diag).to_csv(RES / 'strata_retrospective.csv', index=False)
    pd.DataFrame(aprio).to_csv(RES / 'cohort_issuetime_identifiable.csv', index=False)

    # (iii) demo examples (documented rule)
    dd = mar[(mar.window == 'race_window_0700_1700') & (mar.n_trips >= 100) & (mar.ref_dur >= 2)].copy()
    dd = dd.sort_values('dev_obs').reset_index(drop=True)
    ex = []
    for lab, q in [('decrease_p10', .10), ('small_p50', .50), ('increase_p90', .90)]:
        r = dd.iloc[int(round(q * (len(dd) - 1)))]
        ex.append(dict(selection=lab, year=int(r.year), race_date=MARATHON_DATE[int(r.year)],
                       window='07:00-17:00', issue='24h before (Sat)',
                       pu=int(r.pu_zone), pu_name=zn(r.pu_zone), do=int(r.do_zone), do_name=zn(r.do_zone),
                       course_pair=bool(r.course_pair), n_trips=int(r.n_trips),
                       reference_min=round(float(r.ref_dur), 2), observed_min=round(float(r.y_dur), 2),
                       observed_dev_min=round(float(r.dev_obs), 2),
                       predA_min=round(float(r.pred_cat_A_noevent), 2),
                       predC_min=round(float(r.pred_cat_C_flag_course), 2),
                       predA_dev=round(float(r.pred_cat_A_noevent - r.ref_dur), 2),
                       predC_dev=round(float(r.pred_cat_C_flag_course - r.ref_dur), 2),
                       errA=round(abs(float(r.pred_cat_A_noevent - r.y_dur)), 2),
                       errC=round(abs(float(r.pred_cat_C_flag_course - r.y_dur)), 2)))
    (RES / 'demo_v5.json').write_text(json.dumps(dict(
        rule='rolling ref, race window, n>=100, ref>=2 min; rank by observed dev; p10/p50/p90. Increase is outcome-ranked -> illustrative.',
        examples=ex), indent=2, default=str))

    # plot: A/B/C marathon MAE (rolling)
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    o = pd.read_csv(RES / 'metrics_overall_v5.csv')
    sub = o[(o.reference == 'rolling') & (o.cohort == 'marathon') & (o.model.str.contains('cat_'))]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar([m.replace('pred_cat_', '') for m in sub.model], sub.mae_min,
           color=['tab:blue', 'tab:orange', 'tab:red'])
    for i, v in enumerate(sub.mae_min): ax.text(i, v + 0.005, f'{v:.3f}', ha='center', fontsize=9)
    ax.set_ylabel('MAE (min)'); ax.set_ylim(1.4, 1.5)
    ax.set_title('CatBoost A/B/C, Marathon eval, rolling ref\nA=no event, B=+flag, C=+course')
    fig.tight_layout(); fig.savefig(FIG / 'abc_catboost_rolling.png', dpi=130); plt.close(fig)

    print('=== retrospective strata (diagnostic) ===')
    print(pd.DataFrame(diag).to_string(index=False))
    print('\n=== issue-time-identifiable cohorts (deployable) ===')
    print(pd.DataFrame(aprio).to_string(index=False))
    print('\n=== demo ===')
    print(json.dumps(ex, indent=2, default=str))


if __name__ == '__main__':
    main()
