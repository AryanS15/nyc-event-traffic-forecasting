"""Audit v2 — updated plots where results change."""
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path

RES = Path(__file__).resolve().parents[1] / 'results'
FIG = Path(__file__).resolve().parents[1] / 'figures'
FIG.mkdir(parents=True, exist_ok=True)

py = pd.read_csv(RES / 'per_year_corrected.csv')


def plot_per_year_exposed_contrast():
    ex = py[py.group == 'exposed'].set_index('year')
    ne = py[py.group == 'non_exposed'].set_index('year')
    years = sorted(set(ex.index) & set(ne.index))
    x = np.arange(len(years)); w = 0.4
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.bar(x - w/2, [ne.loc[y, 'pct_slower'] for y in years], w, label='non-exposed', color='tab:blue')
    ax.bar(x + w/2, [ex.loc[y, 'pct_slower'] for y in years], w, label='course-exposed', color='tab:red')
    ax.set_xticks(x); ax.set_xticklabels(years, rotation=45)
    ax.set_ylabel('% of pairs slower on marathon day')
    ax.set_title('Course-exposed pairs are slower more often than non-exposed — every year\n'
                 '(race window 07:00-17:00; pair-year observations; 2025 uses pre-race Oct controls)')
    ax.legend()
    fig.tight_layout(); fig.savefig(FIG / 'exposed_contrast_by_year.png', dpi=130); plt.close(fig)


def plot_per_year_duration():
    allg = py[py.group == 'all'].set_index('year')
    years = sorted(allg.index)
    vals = [allg.loc[y, 'median_dur_diff_pct'] for y in years]
    fig, ax = plt.subplots(figsize=(12, 4.5))
    colors = ['tab:red' if v > 0 else 'tab:blue' for v in vals]
    ax.bar([str(y) for y in years], vals, color=colors)
    ax.axhline(0, color='k', lw=0.8)
    ax.set_ylabel('median duration diff (%)')
    ax.set_title('Marathon-Sunday median journey-duration difference by year (all supported pairs)\n'
                 'negative = faster. 2012/2020 EXCLUDED (disrupted). 2025 uses pre-race Oct controls.')
    fig.tight_layout(); fig.savefig(FIG / 'per_year_duration_corrected.png', dpi=130); plt.close(fig)


def plot_equal_vs_pooled():
    w = pd.read_csv(RES / 'weighting_summary.csv')
    fig, ax = plt.subplots(figsize=(7, 4.5))
    groups = w.group.tolist(); x = np.arange(len(groups)); bw = 0.35
    ax.bar(x - bw/2, w.equal_year_pct_slower, bw, label='equal-year', color='tab:green')
    ax.bar(x + bw/2, w.pooled_pct_slower, bw, label='pooled (pair-weighted)', color='tab:gray')
    ax.set_xticks(x); ax.set_xticklabels(groups)
    ax.set_ylabel('% of pairs slower')
    ax.set_title('Weighting barely matters: equal-year vs pooled % slower')
    ax.legend(); fig.tight_layout(); fig.savefig(FIG / 'weighting_equal_vs_pooled.png', dpi=130); plt.close(fig)


if __name__ == '__main__':
    plot_per_year_exposed_contrast(); print('exposed_contrast_by_year.png')
    plot_per_year_duration(); print('per_year_duration_corrected.png')
    plot_equal_vs_pooled(); print('weighting_equal_vs_pooled.png')
