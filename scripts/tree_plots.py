#!/usr/bin/env python3
"""Plots: XGBoost feature gain (grouped), general event-vs-no-event MAE bars, and
the marathon-day model comparison. READ ONLY; writes to tree_models_xgb/results
and tree_models_xgb/marathon. Run: python3 scripts/tree_plots.py
"""
import json
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
XGBD = ROOT / 'outputs/tree_models_xgb/results'
MAR = ROOT / 'outputs/tree_models_xgb/marathon'
EVENT_FEATS = {'category', 'venue', 'distance', 'relative', 'duration', 'event_count'}
TRAFFIC_FEATS = {'recent', 'past30', 'trend'}


def grouped_gain():
    imp = pd.read_csv(XGBD / 'event_importance.csv')
    def grp(f):
        return 'event' if f in EVENT_FEATS else 'recent_traffic' if f in TRAFFIC_FEATS else 'hist/calendar/road'
    imp['group'] = imp.feature.map(grp)
    g = imp.groupby('group').gain.sum().sort_values()
    fig, ax = plt.subplots(figsize=(7, 4))
    g.plot.barh(ax=ax, color='tab:blue')
    ax.set_xlabel('summed gain'); ax.set_title('XGBoost event-aware model — grouped feature gain\n'
                                                '(association, not causal; normal speed dominates)')
    fig.tight_layout(); fig.savefig(XGBD / 'xgb_grouped_gain.png', dpi=140)
    print('wrote xgb_grouped_gain.png', dict(g.round(1)))


def general_bars():
    xm = pd.read_csv(XGBD / 'metrics.csv')
    cm = pd.read_csv(ROOT / 'outputs/event_forecasting/results/metrics.csv')
    fig, ax = plt.subplots(figsize=(9, 5))
    hs = [30, 60, 120]; w = 0.11
    series = [('XGB no_event', xm, 'pred_no_event', 'tab:blue'),
              ('XGB event', xm, 'pred_event', 'tab:cyan'),
              ('Cat no_event', cm, 'pred_no_event', 'tab:red'),
              ('Cat event', cm, 'pred_event', 'tab:orange'),
              ('normal', xm, 'pred_normal', '0.5')]
    for i, (lbl, df, mdl, col) in enumerate(series):
        vals = [df[(df.horizon == h) & (df.stratum == 'all') & (df.model == mdl)]['mae'].iloc[0] for h in hs]
        ax.bar([x + i * w for x in range(len(hs))], vals, w, label=lbl, color=col)
    ax.set_xticks([x + 2 * w for x in range(len(hs))]); ax.set_xticklabels(hs)
    ax.set_xlabel('horizon (min)'); ax.set_ylabel('all-period test MAE (mph)')
    ax.set_title('General test: tree families vs normal (event features do not help)')
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(XGBD / 'general_mae_bars.png', dpi=140)
    print('wrote general_mae_bars.png')


def marathon_bars():
    m = pd.read_csv(MAR / 'marathon_metrics.csv')
    piv = m.pivot_table(index='horizon', columns='model', values='mae')
    order = ['normal', 'analogue_ref', 'analogue', 'xgboost_no_event', 'xgboost_event',
             'catboost_no_event', 'catboost_event']
    order = [o for o in order if o in piv.columns]
    fig, ax = plt.subplots(figsize=(10, 5))
    hs = list(piv.index); w = 0.12
    for i, mdl in enumerate(order):
        ax.bar([x + i * w for x in range(len(hs))], [piv.loc[h, mdl] for h in hs], w, label=mdl)
    ax.set_xticks([x + 3 * w for x in range(len(hs))]); ax.set_xticklabels(hs)
    ax.set_xlabel('horizon (min)'); ax.set_ylabel('marathon-day speed MAE (mph)')
    ax.set_title('2026 marathon case (EXPLORATORY): predicted speed MAE, identical observations')
    ax.legend(fontsize=7, ncol=2)
    fig.tight_layout(); fig.savefig(MAR / 'marathon_mae_bars.png', dpi=140)
    print('wrote marathon_mae_bars.png')


if __name__ == '__main__':
    grouped_gain(); general_bars(); marathon_bars()
