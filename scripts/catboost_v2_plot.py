#!/usr/bin/env python3
"""Plot: corrected v2 vs frozen v1 CatBoost — general test MAE and marathon MAE.
Run: python3 scripts/catboost_v2_plot.py"""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / 'outputs/event_forecasting_v2_corrected/results'
g = pd.read_csv(R / 'general_comparison.csv')
mar = pd.read_csv(R / 'marathon_comparison.csv')

fig, ax = plt.subplots(1, 2, figsize=(14, 5))
# general event-stratum: v1_event, v2_event, v1/v2 no_event (identical)
ge = g[g.stratum == 'event']
hs = [30, 60, 120]; w = 0.2
for i, (col, lbl, c) in enumerate([('v1_no_event_mae', 'no_event (v1=v2)', '0.5'),
                                   ('v1_event_mae', 'v1 event (orig)', 'tab:red'),
                                   ('v2_event_mae', 'v2 event (corrected)', 'tab:green')]):
    ax[0].bar([x + i * w for x in range(3)], [ge[ge.horizon == h][col].iloc[0] for h in hs], w, label=lbl, color=c)
ax[0].set_xticks([x + w for x in range(3)]); ax[0].set_xticklabels(hs)
ax[0].set_xlabel('horizon (min)'); ax[0].set_ylabel('event-stratum test MAE (mph)')
ax[0].set_title('General test (event-associated): corrected vs original'); ax[0].legend(fontsize=8)

piv = mar.pivot_table(index='horizon', columns='model', values='mae')
order = ['normal', 'historical_analogue', 'v1_catboost_no_event', 'v1_catboost_event',
         'v2_catboost_no_event', 'v2_catboost_event']
order = [o for o in order if o in piv.columns]
w2 = 0.13
for i, mdl in enumerate(order):
    ax[1].bar([x + i * w2 for x in range(3)], [piv.loc[h, mdl] for h in hs], w2, label=mdl)
ax[1].set_xticks([x + 2.5 * w2 for x in range(3)]); ax[1].set_xticklabels(hs)
ax[1].set_xlabel('horizon (min)'); ax[1].set_ylabel('marathon-day speed MAE (mph)')
ax[1].set_title('2026 marathon (EXPLORATORY): corrected vs original'); ax[1].legend(fontsize=7)
fig.tight_layout(); fig.savefig(R / 'v2_vs_v1_comparison.png', dpi=140)
print('wrote v2_vs_v1_comparison.png')
