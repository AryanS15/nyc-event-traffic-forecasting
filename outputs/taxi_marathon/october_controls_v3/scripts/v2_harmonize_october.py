"""Section 2: harmonize + clean OCTOBER Sundays, reusing the audited rules.

Identical cleaning to outputs/taxi_marathon/scripts/04_harmonize_clean.py, with
the one fix that October 2009/2010 use the COORDINATE schema (the original forced
zoneid for month!=11, which only ever touched 2025-10). October has NO DST
fall-back, so dst_ambiguous is always False here (documented).

Output: sundays_oct_YYYY-10.parquet with the SAME common schema as audit_v2.
Memory-safe row-group streaming; raw inputs untouched.
"""
import json, gc
import numpy as np
import pandas as pd
import geopandas as gpd
import pyarrow.parquet as pq
from cfg import (ALL_YEARS, oct_file, schema_for, ZONES_ZIP, RES,
                 MAX_DURATION_MIN, MAX_DISTANCE_MI)

BATCH = 1_000_000
_Z = None


def zones():
    global _Z
    if _Z is None:
        _Z = gpd.read_file(f'zip://{ZONES_ZIP}!taxi_zones/taxi_zones.shp').to_crs(2263)[['LocationID', 'geometry']]
    return _Z


def assign_zone(lon, lat):
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(lon, lat), crs=4326).to_crs(2263)
    j = gpd.sjoin(pts, zones(), how='left', predicate='within')
    j = j[~j.index.duplicated(keep='first')]
    return j['LocationID'].to_numpy()


def process(path, year):
    sch = schema_for(year)
    fam = sch['family']
    pf = pq.ParquetFile(path)
    names = pf.schema_arrow.names
    if fam == 'zoneid':
        cols = [sch['pu'], sch['do'], sch['dist'], sch['pul'], sch['dol']]
    else:
        cols = [sch['pu'], sch['do'], sch['dist'], sch['slon'], sch['slat'], sch['elon'], sch['elat']]
    cols = [c for c in cols if c in names]
    counts = dict(read=0, sunday=0, dur_null=0, dur_nonpos=0, dur_gt24h=0,
                  dist_null=0, dist_neg=0, dist_zero=0, dist_gt200=0,
                  zone_unmatched=0, kept=0)
    parts = []
    for batch in pf.iter_batches(batch_size=BATCH, columns=cols):
        df = batch.to_pandas(); counts['read'] += len(df)
        p = pd.to_datetime(df[sch['pu']], errors='coerce')
        d = pd.to_datetime(df[sch['do']], errors='coerce')
        keep = ((p.dt.year == year) & (p.dt.month == 10) & (p.dt.weekday == 6)).fillna(False)
        if not keep.any():
            del df; gc.collect(); continue
        df = df[keep].copy(); p = p[keep]; d = d[keep]
        counts['sunday'] += len(df)
        dur = (d - p).dt.total_seconds() / 60.0
        dd = pd.to_numeric(df[sch['dist']], errors='coerce')
        counts['dur_null'] += int(dur.isna().sum())
        counts['dur_nonpos'] += int((dur <= 0).sum())
        counts['dur_gt24h'] += int((dur > MAX_DURATION_MIN).sum())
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
        dur_valid = (~dur.isna()) & (dur > 0) & (dur <= MAX_DURATION_MIN)  # no DST in Oct
        out = pd.DataFrame({
            'source_year': year, 'pickup_dt': p.values, 'dropoff_dt': d.values,
            'pu_zone': pu_zone.astype('Int64').values, 'do_zone': do_zone.astype('Int64').values,
            'duration_min': dur.round(3).values, 'distance_mi': dd.round(3).values,
            'dur_valid': dur_valid.values, 'dst_ambiguous': False,
            'dist_zero': (dd == 0).values, 'dist_implausible': (dd > MAX_DISTANCE_MI).values,
            'zone_matched': (~(pu_zone.isna() | do_zone.isna())).values,
            'pickup_date': p.dt.strftime('%Y-%m-%d').values,
            'pickup_hour': p.dt.hour.astype('Int64').values})
        counts['kept'] += len(out); parts.append(out)
        del df, p, d, dur, dd; gc.collect()
    res = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    res.to_parquet(RES / f'sundays_oct_{year}-10.parquet', index=False)
    counts['output_rows'] = len(res)
    return counts


def main():
    allc = {}
    for y in ALL_YEARS:
        f = oct_file(y)
        if not f.exists():
            allc[y] = {'status': 'MISSING'}; continue
        print('harmonize', f.name, flush=True)
        allc[y] = process(f, y)
        (RES / 'october_cleaning_counts.json').write_text(json.dumps(allc, indent=2, default=str))
    print(json.dumps(allc, indent=2, default=str))


if __name__ == '__main__':
    main()
