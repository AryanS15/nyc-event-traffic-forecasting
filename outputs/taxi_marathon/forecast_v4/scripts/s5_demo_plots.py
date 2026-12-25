"""Section 7: honest demonstration examples + plots.

Demo selection rule (documented, outcome-blind-ish): operational reference,
race window, eval years, n_trips>=100, reference duration >=2 min; rank eval
cells by observed deviation (y - ref); take an INCREASE (p90), a SMALL (p50),
and a DECREASE (p10). Show named zones, predictions w/ & w/o event features,
predicted vs observed added/reduced minutes, sample sizes, absolute errors.
"""
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from cfg4 import RES, FIG, LOOKUP, MARATHON_DATE

lk = pd.read_csv(LOOKUP).set_index('LocationID')
def zn(z): return lk.Zone.get(z, '?')


def demos():
    df = pd.read_parquet(RES / 'predictions_operational.parquet')
    df = df[(df.window == 'race_window_0700_1700') & (df.n_trips >= 100) & (df.ref >= 2)].copy()
    df['dev_obs'] = df.y_dur - df.ref
    df = df.sort_values('dev_obs').reset_index(drop=True)
    picks = {'decrease_p10': .10, 'small_p50': .50, 'increase_p90': .90}
    ex = []
    for lab, q in picks.items():
        r = df.iloc[int(round(q * (len(df) - 1)))]
        ex.append(dict(selection=lab,
                       race_date=MARATHON_DATE[int(r.year)], year=int(r.year),
                       departure_window='07:00-17:00', issue_time='24h before (Saturday)',
                       pu=int(r.pu_zone), pu_name=zn(r.pu_zone),
                       do=int(r.do_zone), do_name=zn(r.do_zone),
                       course_pair=bool(r.course_pair), n_trips=int(r.n_trips),
                       reference_dur_min=round(float(r.ref), 2),
                       observed_dur_min=round(float(r.y_dur), 2),
                       observed_added_min=round(float(r.dev_obs), 2),
                       pred_noevent_min=round(float(r.pred_cat_noevent), 2),
                       pred_event_min=round(float(r.pred_cat_event), 2),
                       pred_noevent_added_min=round(float(r.pred_cat_noevent - r.ref), 2),
                       pred_event_added_min=round(float(r.pred_cat_event - r.ref), 2),
                       abs_err_noevent=round(abs(float(r.pred_cat_noevent - r.y_dur)), 2),
                       abs_err_event=round(abs(float(r.pred_cat_event - r.y_dur)), 2)))
    (RES / 'demo_examples.json').write_text(json.dumps(dict(
        rule=('operational ref, race window, eval years, n_trips>=100, ref>=2 min; '
              'rank by observed deviation (y-ref); p10 decrease / p50 small / p90 increase. '
              'Illustrative; the increase example is outcome-ranked.'),
        examples=ex), indent=2, default=str))
    return ex


def plot_overall():
    ov = pd.read_csv(RES / 'metrics_overall.csv')
    for ref in ['frozen', 'operational']:
        sub = ov[ov.reference == ref].sort_values('mae_min')
        fig, ax = plt.subplots(figsize=(8, 4))
        colors = ['tab:gray' if 'ref' in m or 'analogue' in m else
                  ('tab:red' if 'event' in m else 'tab:blue') for m in sub.model]
        ax.barh(sub.model, sub.mae_min, color=colors)
        for i, v in enumerate(sub.mae_min):
            ax.text(v + 0.01, i, f'{v:.2f}', va='center', fontsize=8)
        ax.set_xlabel('MAE (minutes)'); ax.set_title(f'Forecast MAE in minutes — {ref} reference\n(eval years 2021-2025; lower=better)')
        ax.invert_yaxis(); fig.tight_layout(); fig.savefig(FIG / f'mae_{ref}.png', dpi=130); plt.close(fig)


def plot_event_by_changesign():
    s = pd.read_csv(RES / 'metrics_strata.csv')
    sub = s[(s.reference == 'operational') & (s.stratum_type == 'change_sign') &
            (s.model.isin(['pred_cat_noevent', 'pred_cat_event']))]
    piv = sub.pivot(index='stratum', columns='model', values='mae_min').reindex(['longer', 'small', 'shorter'])
    fig, ax = plt.subplots(figsize=(7, 4))
    piv.plot.bar(ax=ax, color=['tab:blue', 'tab:red'])
    ax.set_ylabel('MAE (minutes)')
    ax.set_title('Event features help only where durations INCREASED\n(operational ref, CatBoost, eval years)')
    ax.set_xticklabels(piv.index, rotation=0)
    fig.tight_layout(); fig.savefig(FIG / 'event_by_changesign.png', dpi=130); plt.close(fig)


if __name__ == '__main__':
    ex = demos(); print('demo examples:', json.dumps(ex, indent=2, default=str))
    plot_overall(); plot_event_by_changesign()
    print('plots saved')
