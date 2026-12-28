"""Plots + maps for the taxi-marathon analysis."""
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from config import ZONES_ZIP, OFFICIAL_ROUTE, LOOKUP, RES, FIG


def map_exposure():
    zones = gpd.read_file(f'zip://{ZONES_ZIP}!taxi_zones/taxi_zones.shp').to_crs(2263)
    zexp = pd.read_csv(RES / 'zone_exposure.csv')
    z = zones.merge(zexp, on='LocationID', how='left')
    route = gpd.read_file(OFFICIAL_ROUTE).to_crs(2263)
    order = {'on_course': 3, 'within_400m': 2, 'within_800m': 1, 'within_1600m': 0.5, 'far': 0}
    z['score'] = z['exposure'].map(order).fillna(0)
    fig, ax = plt.subplots(figsize=(8, 9))
    z.plot(column='score', cmap='OrRd', linewidth=0.2, edgecolor='gray', ax=ax, legend=False)
    route.plot(ax=ax, color='blue', linewidth=1.8, label='2026 official course')
    ax.set_title('Taxi zones by proximity to the NYC Marathon course (2026 geometry)\n'
                 'darker = closer; blue = course. Zone-level association only.')
    ax.legend(loc='upper left'); ax.set_axis_off()
    fig.tight_layout(); fig.savefig(FIG / 'zone_exposure_map.png', dpi=130); plt.close(fig)


def per_year_bars():
    cov = pd.read_csv(RES / 'per_year_coverage.csv')
    rw = cov[cov.window == 'race_window_0700_1700'].dropna(subset=['median_dur_diff_pct'])
    fig, ax = plt.subplots(figsize=(11, 4.5))
    colors = ['tab:red' if v > 0 else 'tab:blue' for v in rw.median_dur_diff_pct]
    ax.bar(rw.year.astype(str), rw.median_dur_diff_pct, color=colors)
    ax.axhline(0, color='k', lw=0.8)
    ax.set_ylabel('median duration diff (%)\nmarathon vs comparison Sundays')
    ax.set_title('Marathon-Sunday median journey-duration difference by year '
                 '(race window 07:00-17:00)\nnegative = faster; pooled across supported zone pairs')
    fig.tight_layout(); fig.savefig(FIG / 'per_year_duration_diff.png', dpi=130); plt.close(fig)


def exposure_contrast_bar():
    e = pd.read_csv(RES / 'exposure_contrast.csv')
    rw = e[e.window == 'race_window_0700_1700']
    fig, ax = plt.subplots(figsize=(7, 4.5))
    labels = ['non-exposed\npairs', 'course-exposed\npairs']
    ax.bar(labels, rw.sort_values('course_pair').pct_slower, color=['tab:blue', 'tab:red'])
    ax.set_ylabel('% of pairs SLOWER on marathon day')
    for i, v in enumerate(rw.sort_values('course_pair').pct_slower):
        ax.text(i, v + 1, f'{v:.0f}%', ha='center')
    ax.set_title('Course-exposed pairs are slower more often than non-exposed pairs\n'
                 '(pooled real marathon years, race window)')
    fig.tight_layout(); fig.savefig(FIG / 'exposure_contrast.png', dpi=130); plt.close(fig)


def example_map():
    ex = json.loads((RES / 'selected_examples.json').read_text())['examples']
    if not ex:
        return
    zones = gpd.read_file(f'zip://{ZONES_ZIP}!taxi_zones/taxi_zones.shp').to_crs(2263)
    route = gpd.read_file(OFFICIAL_ROUTE).to_crs(2263)
    fig, ax = plt.subplots(figsize=(8, 9))
    zones.plot(ax=ax, color='#f3f3f3', edgecolor='lightgray', linewidth=0.2)
    route.plot(ax=ax, color='blue', linewidth=1.5)
    cmap = {'clear_slowdown': 'red', 'clear_speedup': 'green', 'little_or_no_change': 'orange'}
    for e in ex:
        pu = zones[zones.LocationID == e['pu_zone']].geometry.representative_point().iloc[0]
        do = zones[zones.LocationID == e['do_zone']].geometry.representative_point().iloc[0]
        c = cmap.get(e['selection'], 'black')
        ax.annotate('', xy=(do.x, do.y), xytext=(pu.x, pu.y),
                    arrowprops=dict(arrowstyle='->', color=c, lw=2))
        ax.plot(pu.x, pu.y, 'o', color=c, ms=6)
        ax.text(pu.x, pu.y, f"  {e['pu_name']}->{e['do_name']} ({e['dur_diff_pct']:+.0f}%)",
                fontsize=7, color=c)
    ax.set_title('Selected example zone pairs (arrows pickup->dropoff)\n'
                 'green=faster, red=slower, orange=~no change; blue=course')
    ax.set_axis_off(); fig.tight_layout(); fig.savefig(FIG / 'example_pairs_map.png', dpi=130); plt.close(fig)


if __name__ == '__main__':
    map_exposure(); print('zone_exposure_map.png')
    per_year_bars(); print('per_year_duration_diff.png')
    exposure_contrast_bar(); print('exposure_contrast.png')
    example_map(); print('example_pairs_map.png')
