#!/usr/bin/env python3
"""Stage: finalize leakage-safe splits with real connected event-window groups,
and label forecast examples with event association.

Replaces the provisional per-day `event_window_group` with CONNECTED OVERLAPPING
EVENT WINDOWS on measured roads:
  * An occurrence is attached to a measured road if any of its geocoded
    geometries lies within SELECTED_RADIUS_M of that road polyline.
  * Each attached occurrence spans [start - INFO_BUFFER, end + horizon_max] on
    that road (the forecast information interval: we must be able to see the
    event before issuing, and the longest target reaches end+120 min).
  * On each road, time-overlapping occurrence intervals are unioned into one
    connected event-window group (road-scoped). Groups never span roads.
  * Each group is assigned wholly to the chronological split its time span falls
    in (reusing the existing boundary_1/boundary_2 + purge). A group whose span
    crosses a split boundary (even within purge) is excluded from event cohorts
    (its examples stay in the non-event cohort only if they themselves do not
    straddle a boundary; otherwise they were already purged upstream).

Radius selection: SELECTED_RADIUS_M is chosen from candidate radii by coverage
on TRAIN+VALIDATION only (never test). The choice and the per-split coverage are
recorded; no test statistic is used.

Leakage controls preserved: split boundaries and 120-min purge are identical to
the upstream forecast_examples; event grouping only RELABELS which split-internal
examples are "event-associated"; it never moves an example across a boundary.

Outputs:
  outputs/cbma/modeling/event_road_occurrence_matches.csv.gz
  outputs/cbma/modeling/split_assignments_final.csv.gz   (group -> split)
  outputs/cbma/modeling/forecast_examples_labeled.csv.gz (adds event labels)
  outputs/cbma/modeling/splits_summary.json
Run: python3 scripts/finalize_splits.py
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / 'outputs/cbma/geocoding'
EVP = ROOT / 'outputs/cbma/event_preparation'
MOD = ROOT / 'outputs/cbma/modeling'

HORIZON_MAX_MIN = 120
INFO_BUFFER_MIN = 60          # must observe the event at least this long before issue
CANDIDATE_RADII_M = [150, 200, 300, 500]
BIN_MIN = 15


def parse(ts):
    d = datetime.fromisoformat(ts)
    return d


def load_split_boundaries():
    s = json.loads((MOD / 'summary.json').read_text())
    b = s['split_boundaries']
    return (parse(b['boundary_1_utc']), parse(b['boundary_2_utc']),
            timedelta(minutes=b['purge_minutes']))


def main():
    b1, b2, purge = load_split_boundaries()

    def span_split(lo, hi):
        """Classify a time span into train/validation/test or 'boundary' if it
        crosses a boundary+purge zone."""
        for b in (b1, b2):
            if lo < b + purge and hi > b - purge:
                return 'boundary'
        if hi <= b1:
            return 'train'
        if hi <= b2:
            return 'validation'
        return 'test'

    # ---- measured roads (have forecast examples) ----
    measured = set()
    with gzip.open(MOD / 'forecast_examples.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            measured.add(row['link_id'])

    # ---- geometry_id -> [(link_id, distance_m)] for measured roads ----
    gid_links = defaultdict(list)
    with gzip.open(MOD / 'event_road_distances.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            if row['link_id'] in measured:
                gid_links[row['geometry_id']].append((row['link_id'], float(row['distance_m'])))

    # ---- location_key -> geometry_ids ----
    loc_to_gid = defaultdict(set)
    with gzip.open(GEO / 'event_location_matches.csv.gz', 'rt') as f:
        for row in csv.DictReader(f):
            loc_to_gid[row['location_key']].add(row['geometry_id'])

    # ---- usable occurrences with windows + type ----
    occ = {}
    with gzip.open(EVP / 'event_records_normalized.csv.gz', 'rt') as h:
        for row in csv.DictReader(h):
            oid = row['occurrence_id']
            if oid in occ:
                continue
            if row['time_quality'] != 'valid_provisional' or row['overlaps_traffic_calendar'] != 'True':
                continue
            dur = float(row['duration_hours']) if row['duration_hours'] else None
            if not dur or dur <= 0 or dur > 24 * 7:
                continue
            occ[oid] = {'eid': row['event_id'], 'etype': row['event_type'],
                        'loc': row['location_key'],
                        'start': parse(row['start_time_utc_provisional']),
                        'end': parse(row['end_time_utc_provisional'])}

    # ---- radius selection on TRAIN+VALIDATION coverage only ----
    info_buf = timedelta(minutes=INFO_BUFFER_MIN)
    hmax = timedelta(minutes=HORIZON_MAX_MIN)
    radius_coverage = {}
    for R in CANDIDATE_RADII_M:
        tv_occ = 0
        for o in occ.values():
            lo = o['start'] - info_buf
            hi = o['end'] + hmax
            sp = span_split(lo, hi)
            if sp not in ('train', 'validation'):
                continue
            links = {lid for g in loc_to_gid.get(o['loc'], set())
                     for lid, dm in gid_links.get(g, []) if dm <= R}
            if links:
                tv_occ += 1
        radius_coverage[R] = tv_occ
    # Radius selection on TRAIN+VALIDATION only. Coverage rises monotonically with
    # radius, so a pure-coverage rule would always pick the widest. We instead pick
    # the tightest radius that already yields adequate train+val attached
    # occurrences (>= MIN_ATTACHED_OCC), favoring spatial precision (fewer spurious
    # associations) over maximal coverage. The monitored network is sparse, so even
    # the tightest candidate gives tens of thousands of occurrences. Test is never
    # consulted.
    MIN_ATTACHED_OCC = 30000
    eligible = [R for R in CANDIDATE_RADII_M if radius_coverage[R] >= MIN_ATTACHED_OCC]
    SELECTED_RADIUS_M = min(eligible) if eligible else max(CANDIDATE_RADII_M,
                                                           key=lambda R: radius_coverage[R])
    print(f'radius coverage (train+val occ): {radius_coverage}; '
          f'min_attached={MIN_ATTACHED_OCC}; selected={SELECTED_RADIUS_M}m')

    # ---- attach occurrences to roads at selected radius, build road intervals ----
    road_intervals = defaultdict(list)   # link_id -> [(lo, hi, oid, eid, etype, min_dist)]
    occ_match_rows = []
    attached_occ = set()
    for oid, o in occ.items():
        lo = o['start'] - info_buf
        hi = o['end'] + hmax
        link_dist = {}
        for g in loc_to_gid.get(o['loc'], set()):
            for lid, dm in gid_links.get(g, []):
                if dm <= SELECTED_RADIUS_M and (lid not in link_dist or dm < link_dist[lid]):
                    link_dist[lid] = dm
        for lid, dm in link_dist.items():
            road_intervals[lid].append((lo, hi, oid, o['eid'], o['etype'], dm))
            occ_match_rows.append({'occurrence_id': oid, 'event_id': o['eid'],
                                   'event_type': o['etype'], 'link_id': lid,
                                   'distance_m': f'{dm:.2f}',
                                   'window_start_utc': o['start'].isoformat(),
                                   'window_end_utc': o['end'].isoformat()})
            attached_occ.add(oid)

    # ---- connected overlapping windows per road -> groups ----
    group_of = {}            # (link_id, oid) -> group_id
    group_meta = {}          # group_id -> dict(link_id, lo, hi, split, n_occ, etypes)
    gcounter = 0
    for lid, intervals in road_intervals.items():
        intervals.sort()     # by lo
        cur_lo = cur_hi = None
        members = []
        for lo, hi, oid, eid, etype, dm in intervals:
            if cur_hi is None or lo > cur_hi:
                if members:
                    gcounter += 1
                    gid = f'G{gcounter:06d}'
                    sp = span_split(cur_lo, cur_hi)
                    group_meta[gid] = {'link_id': lid, 'lo': cur_lo, 'hi': cur_hi,
                                       'split': sp, 'n_occ': len(set(m[0] for m in members)),
                                       'etypes': sorted(set(m[1] for m in members))}
                    for m in members:
                        group_of[(lid, m[0])] = gid
                members = [(oid, etype)]
                cur_lo, cur_hi = lo, hi
            else:
                members.append((oid, etype))
                cur_hi = max(cur_hi, hi)
        if members:
            gcounter += 1
            gid = f'G{gcounter:06d}'
            sp = span_split(cur_lo, cur_hi)
            group_meta[gid] = {'link_id': lid, 'lo': cur_lo, 'hi': cur_hi,
                               'split': sp, 'n_occ': len(set(m[0] for m in members)),
                               'etypes': sorted(set(m[1] for m in members))}
            for m in members:
                group_of[(lid, m[0])] = gid

    # build road -> list of (lo, hi, group_id, split) for labeling examples
    road_groups = defaultdict(list)
    for gid, m in group_meta.items():
        road_groups[m['link_id']].append((m['lo'], m['hi'], gid, m['split']))
    for lid in road_groups:
        road_groups[lid].sort()

    # ---- write occurrence-road matches ----
    with gzip.open(MOD / 'event_road_occurrence_matches.csv.gz', 'wt', newline='') as h:
        w = csv.DictWriter(h, fieldnames=['occurrence_id', 'event_id', 'event_type',
                                          'link_id', 'distance_m', 'window_start_utc',
                                          'window_end_utc'])
        w.writeheader(); w.writerows(occ_match_rows)

    # ---- write group -> split assignments ----
    boundary_groups = sum(1 for m in group_meta.values() if m['split'] == 'boundary')
    with gzip.open(MOD / 'split_assignments_final.csv.gz', 'wt', newline='') as h:
        w = csv.DictWriter(h, fieldnames=['event_window_group', 'link_id', 'split',
                                          'window_lo_utc', 'window_hi_utc', 'n_occurrences',
                                          'event_types', 'boundary_excluded'])
        w.writeheader()
        for gid, m in sorted(group_meta.items()):
            w.writerow({'event_window_group': gid, 'link_id': m['link_id'],
                        'split': m['split'], 'window_lo_utc': m['lo'].isoformat(),
                        'window_hi_utc': m['hi'].isoformat(), 'n_occurrences': m['n_occ'],
                        'event_types': '|'.join(m['etypes']),
                        'boundary_excluded': str(m['split'] == 'boundary')})

    # ---- relabel forecast examples with event association ----
    # An example (road, target_time) is "event-associated" if target_time lies in
    # a group window [lo, hi] on that road AND the group's split matches the
    # example's split (no cross-boundary leakage). We also record the dominant
    # event_type for that window for the CBMA baseline.
    out_fields = ['link_id', 'issue_time_utc', 'horizon_minutes', 'target_time_utc',
                  'ny_weekday', 'minute_of_day', 'observed_speed', 'training_normal_speed',
                  'normal_speed_source', 'deviation', 'split',
                  'event_window_group', 'event_associated', 'event_types']
    counts = defaultdict(int)
    with gzip.open(MOD / 'forecast_examples.csv.gz', 'rt') as fin, \
         gzip.open(MOD / 'forecast_examples_labeled.csv.gz', 'wt', newline='') as fout:
        r = csv.DictReader(fin)
        w = csv.DictWriter(fout, fieldnames=out_fields)
        w.writeheader()
        for row in r:
            lid = row['link_id']
            tt = parse(row['target_time_utc'])
            split = row['split']
            grp = ''
            etypes = ''
            assoc = False
            for lo, hi, gid, gsplit in road_groups.get(lid, []):
                if lo <= tt <= hi:
                    # keep event label only if the group is in the same split and
                    # not a boundary group (prevents any cross-split leakage)
                    if gsplit == split and gsplit != 'boundary':
                        grp = gid
                        etypes = '|'.join(group_meta[gid]['etypes'])
                        assoc = True
                    break
            out = {k: row[k] for k in row}
            out['event_window_group'] = grp if grp else row['event_window_group']
            out['event_associated'] = str(assoc)
            out['event_types'] = etypes
            w.writerow(out)
            counts[f'{split}_{"event" if assoc else "ordinary"}'] += 1
            counts['total'] += 1

    summary = {
        'status': 'splits_finalized_with_connected_event_windows',
        'selected_radius_m': SELECTED_RADIUS_M,
        'radius_candidates_m': CANDIDATE_RADII_M,
        'radius_selection': 'tightest radius with >=30000 train+val attached '
                            'occurrences (favor precision; coverage rises monotonically); '
                            'test never used',
        'train_val_occurrence_coverage_by_radius': radius_coverage,
        'info_buffer_minutes': INFO_BUFFER_MIN, 'horizon_max_minutes': HORIZON_MAX_MIN,
        'measured_roads': len(measured),
        'usable_occurrences_considered': len(occ),
        'occurrences_attached_to_measured_road': len(attached_occ),
        'occurrence_road_match_rows': len(occ_match_rows),
        'connected_event_window_groups': len(group_meta),
        'groups_by_split': {s: sum(1 for m in group_meta.values() if m['split'] == s)
                            for s in ('train', 'validation', 'test', 'boundary')},
        'boundary_excluded_groups': boundary_groups,
        'labeled_example_counts': dict(counts),
        'leakage_note': 'split boundaries and 120-min purge identical to upstream; '
                        'event labeling never moves an example across a split boundary; '
                        'boundary-spanning groups are excluded from event cohorts.',
        'availability_assumption': 'retrospective snapshot; event metadata assumed known '
                                   f'>= {INFO_BUFFER_MIN} min before issue, NOT verified.',
        'proximity_caveat': 'association, not confirmed impact.',
    }
    (MOD / 'splits_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in (
        'status', 'selected_radius_m', 'occurrences_attached_to_measured_road',
        'connected_event_window_groups', 'groups_by_split', 'labeled_example_counts')},
        indent=2))


if __name__ == '__main__':
    main()
