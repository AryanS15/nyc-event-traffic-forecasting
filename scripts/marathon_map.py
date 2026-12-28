#!/usr/bin/env python3
"""Overview map for the marathon feasibility check: approximate route + monitored
links colored by relationship/coverage. READ ONLY; writes the PNG into
outputs/cbma/marathon_feasibility/. Run: python3 scripts/marathon_map.py
"""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
OUT = ROOT / 'outputs/cbma/marathon_feasibility'

# same approximate route as marathon_feasibility.py (lon/lat)
ROUTE = [(-74.04470, 40.60620), (-74.03350, 40.60660), (-74.02270, 40.61520),
         (-74.02040, 40.64010), (-73.98780, 40.68650), (-73.95640, 40.71870),
         (-73.95050, 40.73720), (-73.95410, 40.74600), (-73.95410, 40.75170),
         (-73.95980, 40.75660), (-73.96450, 40.75820), (-73.93360, 40.80310),
         (-73.92780, 40.80870), (-73.93010, 40.81230), (-73.93430, 40.81130),
         (-73.94350, 40.79560), (-73.95880, 40.76910), (-73.97340, 40.76800)]


def main():
    links = {str(f['properties']['link_id']): f['geometry']['coordinates']
             for f in json.loads((GEO / 'road_links_recovered.geojson').read_text())['features']}
    rel = {}
    for r in csv.DictReader((OUT / 'candidate_links.csv').open()):
        rel[r['link_id']] = (r['relationship'], r['coverage_class'], float(r['distance_m']))

    fig, ax = plt.subplots(figsize=(10, 12))
    # all links faint
    for lid, coords in links.items():
        xs = [c[0] for c in coords]; ys = [c[1] for c in coords]
        info = rel.get(lid, ('far_>1000m', '', 9e9))
        relationship, cov, dist = info
        if dist > 1000:
            ax.plot(xs, ys, color='0.82', lw=0.7, zorder=1)
    # candidates within 1km, styled by category/coverage
    style = {
        'race_infrastructure_bridge_candidate': ('red', 3.0),
        'parallel_or_under_highway_grade_separated<=50m': ('tab:orange', 2.2),
        'nearby_<=150m': ('gold', 2.0), 'nearby_<=500m': ('tab:green', 1.6),
        'nearby_<=1000m': ('tab:blue', 1.4),
    }
    labelled = set()
    for lid, coords in links.items():
        relationship, cov, dist = rel.get(lid, ('far_>1000m', '', 9e9))
        if dist > 1000:
            continue
        xs = [c[0] for c in coords]; ys = [c[1] for c in coords]
        col, lw = style.get(relationship, ('0.5', 1.0))
        dead = cov == 'dead_all_zero'
        lbl = None
        tag = relationship + ('|DEAD' if dead else '')
        if tag not in labelled:
            lbl = relationship.replace('_', ' ')[:38] + (' (dead sensor)' if dead else '')
            labelled.add(tag)
        ax.plot(xs, ys, color=col, lw=lw, ls=':' if dead else '-', zorder=4, label=lbl)
    # route
    ax.plot([c[0] for c in ROUTE], [c[1] for c in ROUTE], color='black', lw=2.5,
            zorder=6, label='2026 marathon route (approx, manual)')
    ax.scatter(ROUTE[0][0], ROUTE[0][1], marker='o', s=70, color='lime',
               edgecolor='k', zorder=7, label='start (Staten Island)')
    ax.scatter(ROUTE[-1][0], ROUTE[-1][1], marker='s', s=70, color='magenta',
               edgecolor='k', zorder=7, label='finish (Central Park)')
    ax.set_title('NYC Marathon 2026 feasibility — approximate route vs monitored speed links\n'
                 '(dotted = dead/all-zero sensor; highways are grade-separated, not the race deck)',
                 fontsize=10)
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude'); ax.set_aspect('equal')
    ax.legend(fontsize=7, loc='lower left')
    fig.tight_layout(); fig.savefig(OUT / 'overview_map.png', dpi=140)
    print('wrote', OUT / 'overview_map.png')


if __name__ == '__main__':
    main()
