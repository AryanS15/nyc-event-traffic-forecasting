"""forecast_v5 evaluation: A/B/C in minutes, matched contrasts, cohorts,
uncertainty, and common-with-v4 comparison.

Headline cohort = MARATHON eval cells. Ordinary-period cells reported separately.
Contrasts B-A (flag value), C-B (course value), C-A (total) on identical rows,
with 5-race year-cluster bootstrap CIs. Also recompute v4's 1.42 cohort label.
"""
import json
import numpy as np
import pandas as pd
from cfg5 import RES, SEED

FAMS = ['cat', 'xgb']
CONF = ['A_noevent', 'B_flag', 'C_flag_course']


def mae(p, y): return float(np.mean(np.abs(p - y)))
def rmse(p, y): return float(np.sqrt(np.mean((p - y) ** 2)))


def load(ref): return pd.read_parquet(RES / f'pred_{ref}.parquet')


def cohort_metrics(df, cohort):
    rows = []
    preds = ['pred_ref', 'pred_analogue'] + [f'pred_{f}_{c}' for f in FAMS for c in CONF]
    for m in preds:
        rows.append(dict(cohort=cohort, model=m, n=len(df),
                         n_pairs=df.groupby(['pu_zone', 'do_zone']).ngroups,
                         n_years=df.year.nunique(),
                         mae_min=round(mae(df[m].values, df.y_dur.values), 3),
                         rmse_min=round(rmse(df[m].values, df.y_dur.values), 3)))
    return pd.DataFrame(rows)


def equal_year(df, m):
    per = df.groupby('year').apply(lambda g: mae(g[m].values, g.y_dur.values), include_groups=False)
    return round(float(per.mean()), 3), {int(k): round(float(v), 3) for k, v in per.items()}


def contrasts(df, ref, cohort):
    rng = np.random.default_rng(SEED)
    years = sorted(df.year.unique())
    by = {y: df[df.year == y] for y in years}
    out = []
    for fam in FAMS:
        pA, pB, pC = f'pred_{fam}_A_noevent', f'pred_{fam}_B_flag', f'pred_{fam}_C_flag_course'
        y = df.y_dur.values
        aeA, aeB, aeC = np.abs(df[pA]-y), np.abs(df[pB]-y), np.abs(df[pC]-y)
        def boot(d1, d2):
            vals = []
            for _ in range(2000):
                pick = rng.choice(years, size=len(years), replace=True)
                b = pd.concat([by[yy] for yy in pick]); yy = b.y_dur.values
                vals.append(np.abs(b[d1]-yy).mean() - np.abs(b[d2]-yy).mean())
            return [round(float(np.percentile(vals, 2.5)), 4), round(float(np.percentile(vals, 97.5)), 4)]
        out.append(dict(reference=ref, cohort=cohort, family=fam,
                        mae_A=round(float(aeA.mean()), 4), mae_B=round(float(aeB.mean()), 4),
                        mae_C=round(float(aeC.mean()), 4),
                        B_minus_A=round(float(aeB.mean()-aeA.mean()), 4), B_minus_A_ci=boot(pB, pA),
                        C_minus_B=round(float(aeC.mean()-aeB.mean()), 4), C_minus_B_ci=boot(pC, pB),
                        C_minus_A=round(float(aeC.mean()-aeA.mean()), 4), C_minus_A_ci=boot(pC, pA)))
    return out


def main():
    overall = []; contrast_rows = []; eq_rows = []; strata = []
    for ref in ('frozen', 'rolling'):
        df = load(ref)
        mar = df[df.is_marathon == 1].copy()
        ordy = df[df.is_marathon == 0].copy()
        for cohort, g in [('marathon', mar), ('ordinary', ordy)]:
            cm = cohort_metrics(g, cohort); cm['reference'] = ref
            overall.append(cm)
        contrast_rows += contrasts(mar, ref, 'marathon')
        # equal-year for key models (marathon cohort)
        for m in ['pred_ref', 'pred_analogue', 'pred_cat_A_noevent', 'pred_cat_B_flag', 'pred_cat_C_flag_course']:
            ey, per = equal_year(mar, m)
            eq_rows.append(dict(reference=ref, cohort='marathon', model=m, equal_year_mae=ey, per_year=per))
        # course-exposed strata (marathon cohort, CatBoost A/B/C)
        for m in ['pred_cat_A_noevent', 'pred_cat_B_flag', 'pred_cat_C_flag_course']:
            for lab, gg in [('course_exposed', mar[mar.course_pair == 1]), ('non_exposed', mar[mar.course_pair == 0])]:
                strata.append(dict(reference=ref, model=m, stratum=lab, n=len(gg),
                                   mae_min=round(mae(gg[m].values, gg.y_dur.values), 3)))

    pd.concat(overall).to_csv(RES / 'metrics_overall_v5.csv', index=False)
    pd.DataFrame(contrast_rows).to_csv(RES / 'contrasts_ABC.csv', index=False)
    pd.DataFrame(eq_rows).to_json(RES / 'equal_year_v5.json', orient='records', indent=2)
    pd.DataFrame(strata).to_csv(RES / 'strata_course_v5.csv', index=False)

    # common-with-v4 comparison (rolling ref, marathon cohort) on identical keys
    v4 = pd.read_parquet(RES.parent.parent / 'forecast_v4/results/predictions_operational.parquet')
    v5 = load('rolling'); v5m = v5[v5.is_marathon == 1]
    common = v4.merge(v5m[['key', 'pred_cat_A_noevent', 'pred_cat_C_flag_course', 'y_dur']],
                      on='key', suffixes=('_v4', '_v5'))
    comp = dict(n_common=int(len(common)),
                v4_cat_noevent_mae=round(mae(common.pred_cat_noevent.values, common.y_dur_v4.values), 3),
                v4_cat_event_mae=round(mae(common.pred_cat_event.values, common.y_dur_v4.values), 3),
                v5_A_noevent_mae=round(mae(common.pred_cat_A_noevent.values, common.y_dur_v5.values), 3),
                v5_C_flag_course_mae=round(mae(common.pred_cat_C_flag_course.values, common.y_dur_v5.values), 3),
                note=('v4 ref=operational(all-October, leaky for ordinary rows but safe for '
                      'marathon eval); v5 ref=rolling(strict prior). Same marathon eval keys.'))
    (RES / 'common_vs_v4.json').write_text(json.dumps(comp, indent=2, default=str))

    print('=== OVERALL (minutes) ===')
    o = pd.concat(overall)
    print(o[o.cohort == 'marathon'].to_string(index=False))
    print('\n=== A/B/C contrasts (marathon cohort) ===')
    print(pd.DataFrame(contrast_rows).to_string(index=False))
    print('\n=== common vs v4 ===')
    print(json.dumps(comp, indent=2, default=str))


if __name__ == '__main__':
    main()
