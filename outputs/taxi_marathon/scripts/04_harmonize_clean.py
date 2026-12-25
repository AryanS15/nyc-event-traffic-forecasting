"""Section 2: harmonize + clean to a common schema, restricted to SUNDAYS.

Rationale for the Sunday restriction: the comparison design (Section 4) matches
Marathon Sunday against other Sundays. Materializing only Sunday trips keeps this
memory-safe and avoids any giant combined file, while retaining everything the
comparison needs. (Full-month audit already done in Section 1.)

Common schema per trip:
  source_year, pickup_dt, dropoff_dt, pu_zone, do_zone,
  duration_min, distance_mi, dur_valid, dst_ambiguous, quality flags.

2009/2010: raw coordinates -> spatial join to supplied taxi-zone polygons
  (EPSG:2263). Unmatched/ambiguous flagged. NOTE: applying the current zone
  boundaries to 2009/2010 trips retrospectively is an ASSUMPTION (zones were
  defined later); documented in the config and output.
2011+: PULocationID/DOLocationID used directly (pre-2016 IDs were themselves
  back-assigned from coordinates by the source — a documented assumption).

Cleaning rules (counts retained, see cleaning_counts.json):
  - duration <=0 or null  -> dur_valid=False (invalid)
  - duration >24h         -> dur_valid=False (implausible)
  - dst_ambiguous (pickup/dropoff in repeated 01:00 hour on fall-back day)
                          -> dur_valid=False for duration use (ambiguous elapsed)
  - distance <0           -> dist invalid; ==0 flagged; >200mi flagged (NOT deleted)
  - long trips kept: a long detour is NOT removed just for being long.
Source files are never modified.
"""
import json, gc
import datetime
import numpy as np
import pandas as pd
import geopandas as gpd
import pyarrow.parquet as pq
from config import (MARATHON_DATE, NOV_YEARS, EXTRA_FILES, nov_file, schema_for,
                    ZONES_ZIP, RES, MAX_DURATION_MIN, MAX_DISTANCE_MI)

BATCH = 1_000_000
FT_PER_M = 3937.0 / 1200.0


def fall_back_date(year):
    d = datetime.date(year, 11, 1)
    while d.weekday() != 6:
        d += datetime.timedelta(days=1)
    return d


_ZONES = None
def zones_gdf():
    global _ZONES
    if _ZONES is None:
        z = gpd.read_file(f'zip://{ZONES_ZIP}!taxi_zones/taxi_zones.shp').to_crs(2263)
        _ZONES = z[['LocationID', 'geometry']].copy()
    return _ZONES


def assign_zone(lon, lat):
    """Spatial join lon/lat (WGS84) -> LocationID using supplied polygons."""
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(lon, lat), crs=4326).to_crs(2263)
    joined = gpd.sjoin(pts, zones_gdf(), how='left', predicate='within')
    # sjoin can duplicate on boundary; keep first
    joined = joined[~joined.index.duplicated(keep='first')]
    return joined['LocationID'].to_numpy()


def process(path, year, month):
    sch = schema_for(year) if month == 11 else {
        'family': 'zoneid', 'pu': 'tpep_pickup_datetime', 'do': 'tpep_dropoff_datetime',
        'dist': 'trip_distance', 'pul': 'PULocationID', 'dol': 'DOLocationID'}
    fam = sch['family']
    pf = pq.ParquetFile(path)
    names = pf.schema_arrow.names
    fb = fall_back_date(year) if month == 11 else None

    if fam == 'zoneid':
        cols = [sch['pu'], sch['do'], sch['dist'], sch['pul'], sch['dol']]
    else:
        cols = [sch['pu'], sch['do'], sch['dist'], sch['slon'], sch['slat'], sch['elon'], sch['elat']]
    cols = [c for c in cols if c in names]

    counts = dict(read=0, sunday=0, dur_null=0, dur_nonpos=0, dur_gt24h=0,
                  dst_ambiguous=0, dist_null=0, dist_neg=0, dist_zero=0, dist_gt200=0,
                  zone_unmatched=0, kept=0)
    parts = []
    for batch in pf.iter_batches(batch_size=BATCH, columns=cols):
        df = batch.to_pandas()
        counts['read'] += len(df)
        p = pd.to_datetime(df[sch['pu']], errors='coerce')
        d = pd.to_datetime(df[sch['do']], errors='coerce')
        # keep in-month Sundays only
        keep = (p.dt.year == year) & (p.dt.month == month) & (p.dt.weekday == 6)
        keep = keep.fillna(False)
        if not keep.any():
            del df; gc.collect(); continue
        df = df[keep].copy(); p = p[keep]; d = d[keep]
        counts['sunday'] += len(df)

        dur = (d - p).dt.total_seconds() / 60.0
        dd = pd.to_numeric(df[sch['dist']], errors='coerce')

        dst_amb = pd.Series(False, index=df.index)
        if fb is not None:
            dst_amb = (((p.dt.date == fb) & (p.dt.hour == 1)) |
                       ((d.dt.date == fb) & (d.dt.hour == 1))).fillna(False)

        counts['dur_null'] += int(dur.isna().sum())
        counts['dur_nonpos'] += int((dur <= 0).sum())
        counts['dur_gt24h'] += int((dur > MAX_DURATION_MIN).sum())
        counts['dst_ambiguous'] += int(dst_amb.sum())
        counts['dist_null'] += int(dd.isna().sum())
        counts['dist_neg'] += int((dd < 0).sum())
        counts['dist_zero'] += int((dd == 0).sum())
        counts['dist_gt200'] += int((dd > MAX_DISTANCE_MI).sum())

        if fam == 'zoneid':
            pu_zone = pd.to_numeric(df[sch['pul']], errors='coerce')
            do_zone = pd.to_numeric(df[sch['dol']], errors='coerce')
        else:
            pu_zone = pd.Series(assign_zone(df[sch['slon']].to_numpy(), df[sch['slat']].to_numpy()), index=df.index)
            do_zone = pd.Series(assign_zone(df[sch['elon']].to_numpy(), df[sch['elat']].to_numpy()), index=df.index)
        counts['zone_unmatched'] += int((pu_zone.isna() | do_zone.isna()).sum())

        dur_valid = (~dur.isna()) & (dur > 0) & (dur <= MAX_DURATION_MIN) & (~dst_amb)

        out = pd.DataFrame({
            'source_year': year,
            'pickup_dt': p.values, 'dropoff_dt': d.values,
            'pu_zone': pu_zone.astype('Int64').values,
            'do_zone': do_zone.astype('Int64').values,
            'duration_min': dur.round(3).values,
            'distance_mi': dd.round(3).values,
            'dur_valid': dur_valid.values,
            'dst_ambiguous': dst_amb.values,
            'dist_zero': (dd == 0).values,
            'dist_implausible': (dd > MAX_DISTANCE_MI).values,
            'zone_matched': (~(pu_zone.isna() | do_zone.isna())).values,
            'pickup_date': p.dt.strftime('%Y-%m-%d').values,
            'pickup_hour': p.dt.hour.astype('Int64').values,
        })
        counts['kept'] += len(out)
        parts.append(out)
        del df, p, d, dur, dd; gc.collect()

    res = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    tag = f'{year}-{month:02d}'
    res.to_parquet(RES / f'sundays_{tag}.parquet', index=False)
    counts['output_rows'] = len(res)
    return tag, counts


def main():
    all_counts = {}
    for y in NOV_YEARS:
        f = nov_file(y)
        if not f.exists():
            all_counts[f'{y}-11'] = {'status': 'MISSING'}; continue
        print('cleaning', f.name, flush=True)
        tag, c = process(f, y, 11)
        all_counts[tag] = c
        (RES / 'cleaning_counts.json').write_text(json.dumps(all_counts, indent=2, default=str))
    for tg, f in EXTRA_FILES.items():
        if f.exists():
            yy, mm = int(tg[:4]), int(tg[5:7])
            print('cleaning', f.name, flush=True)
            tag, c = process(f, yy, mm)
            all_counts[tag] = c
            (RES / 'cleaning_counts.json').write_text(json.dumps(all_counts, indent=2, default=str))
    print(json.dumps(all_counts, indent=2, default=str))


if __name__ == '__main__':
    main()
