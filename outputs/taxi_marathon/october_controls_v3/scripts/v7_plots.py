"""Plots for october_controls_v3."""
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from cfg import RES, FIG

py = pd.read_csv(RES / 'october_per_year_bygroup.csv')


def exposed_by_year():
    ex = py[py.group == 'exposed'].set_index('year')
    ne = py[py.group == 'non_exposed'].set_index('year')
    years = sorted(set(ex.index) & set(ne.index))
    x = np.arange(len(years)); w = 0.4
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.bar(x - w/2, [ne.loc[y, 'pct_longer'] for y in years], w, label='non-exposed', color='tab:blue')
    ax.bar(x + w/2, [ex.loc[y, 'pct_longer'] for y in years], w, label='course-exposed', color='tab:red')
    ax.set_xticks(x); ax.set_xticklabels(years, rotation=45)
    ax.set_ylabel('% of pairs LONGER on marathon day')
    ax.set_title('PRE-RACE October controls: course-exposed pairs longer more often, every year\n'
                 '(race window 07:00-17:00; pair-year observations)')
    ax.legend(); fig.tight_layout(); fig.savefig(FIG / 'exposed_by_year_october.png', dpi=130); plt.close(fig)


def oct_vs_nov_common():
    m = pd.read_parquet(RES / 'common_sample_oct_vs_v2.parquet')
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    ax.scatter(m.dur_diff_pct_v2, m.dur_diff_pct_oct, s=4, alpha=0.2, color='tab:purple')
    lim = [-60, 60]
    ax.plot(lim, lim, 'k--', lw=1, label='y=x')
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel('duration diff % — November (audit_v2) controls')
    ax.set_ylabel('duration diff % — October (pre-race) controls')
    ax.set_title('Common pairs: pre-race vs post-race baseline give near-identical results\n'
                 f'median delta (oct-nov) = -0.27 pp; n={len(m)} common pairs')
    ax.legend(); fig.tight_layout(); fig.savefig(FIG / 'common_oct_vs_nov.png', dpi=130); plt.close(fig)


def per_year_duration():
    allg = py[py.group == 'all'].set_index('year')
    years = sorted(allg.index)
    vals = [allg.loc[y, 'median_dur_diff_pct'] for y in years]
    fig, ax = plt.subplots(figsize=(12, 4.5))
    ax.bar([str(y) for y in years], vals, color=['tab:red' if v > 0 else 'tab:blue' for v in vals])
    ax.axhline(0, color='k', lw=0.8)
    ax.set_ylabel('median duration diff (%)')
    ax.set_title('Marathon-Sunday median journey-duration difference by year — PRE-RACE October controls\n'
                 'negative = shorter (faster). 2012/2020 excluded (no in-person race).')
    fig.tight_layout(); fig.savefig(FIG / 'per_year_duration_october.png', dpi=130); plt.close(fig)


if __name__ == '__main__':
    exposed_by_year(); print('exposed_by_year_october.png')
    oct_vs_nov_common(); print('common_oct_vs_nov.png')
    per_year_duration(); print('per_year_duration_october.png')
