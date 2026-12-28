"""Section 1: per-file inventory + schema/quality audit (memory-efficient).

Streams each parquet in row-group batches; never loads all years at once and
never writes a combined CSV. Reports per file:
  schema family, row count, date coverage, out-of-month rows, timestamp dtypes,
  missing/invalid locations/coords/distance/duration, duplicate diagnostics,
  race-day vs November-Sunday trip counts, DST-ambiguous-hour counts.

Duration derived from pickup/dropoff timestamps (naive wall-clock, local). DST
handling: Nov DST fall-back repeats local 01:00-01:59; trips whose pickup OR
dropoff falls in that repeated hour on the fall-back day have ambiguous local
time, so their elapsed duration is flagged `dst_ambiguous` and NOT asserted
exact. Policy (documented): keep the row, flag it, exclude from duration-based
comparisons.
"""
import json, gc
import datetime
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from config import (MARATHON_DATE, NOV_YEARS, EXTRA_FILES, nov_file, schema_for,
                    RES, MAX_DURATION_MIN, MIN_DURATION_MIN)

BATCH = 1_000_000


def fall_back_date(year):
    """US DST ends first Sunday of November -> clocks fall back at 02:00 local.
    The ambiguous repeated hour is local 01:00-01:59 on that date."""
    d = datetime.date(year, 11, 1)
    while d.weekday() != 6:
        d += datetime.timedelta(days=1)
    return d


def audit_file(path, year, month, is_nov):
    pf = pq.ParquetFile(path)
    sch = schema_for(year) if is_nov else {
        'family': 'zoneid', 'pu': 'tpep_pickup_datetime', 'do': 'tpep_dropoff_datetime',
        'dist': 'trip_distance', 'pul': 'PULocationID', 'dol': 'DOLocationID'}
    names = pf.schema_arrow.names
    fam = sch['family']
    pu, do, dist = sch['pu'], sch['do'], sch['dist']

    cols = [pu, do, dist]
    if fam == 'zoneid':
        cols += [sch['pul'], sch['dol']]
    else:
        cols += [sch['slon'], sch['slat'], sch['elon'], sch['elat']]
    cols = [c for c in cols if c in names]

    fb = fall_back_date(year) if (month == 11) else None
    mdate = MARATHON_DATE.get(year)
    marathon_day = (mdate if (mdate and mdate != 'CANCELLED' and month == 11) else None)

    agg = dict(
        rows=0, pu_null=0, do_null=0, dist_null=0,
        dist_neg=0, dist_zero=0, dist_gt200=0,
        dur_null=0, dur_nonpos=0, dur_gt24h=0, dur_ambiguous_dst=0,
        loc_null=0, loc_oob=0,            # zoneid family
        coord_null=0, coord_oob=0,        # coords family
        out_of_month=0,
        min_pu=None, max_pu=None,
    )
    sunday_counts = {}       # 'YYYY-MM-DD' -> count (Sundays only)
    dup_exact = 0            # extra rows beyond first occurrence (per-batch, lower bound)
    marathon_day_count = 0

    for batch in pf.iter_batches(batch_size=BATCH, columns=cols):
        df = batch.to_pandas()
        n = len(df); agg['rows'] += n
        p = pd.to_datetime(df[pu], errors='coerce')
        d = pd.to_datetime(df[do], errors='coerce')
        agg['pu_null'] += int(p.isna().sum())
        agg['do_null'] += int(d.isna().sum())

        # date coverage
        valid_pu = p.dropna()
        if len(valid_pu):
            lo, hi = valid_pu.min(), valid_pu.max()
            agg['min_pu'] = lo if agg['min_pu'] is None else min(agg['min_pu'], lo)
            agg['max_pu'] = hi if agg['max_pu'] is None else max(agg['max_pu'], hi)
            agg['out_of_month'] += int(((valid_pu.dt.year != year) | (valid_pu.dt.month != month)).sum())

        # duration (naive wall clock, minutes)
        dur = (d - p).dt.total_seconds() / 60.0
        agg['dur_null'] += int(dur.isna().sum())
        agg['dur_nonpos'] += int((dur <= MIN_DURATION_MIN).sum())
        agg['dur_gt24h'] += int((dur > MAX_DURATION_MIN).sum())

        # DST ambiguous: pickup or dropoff in repeated 01:00-01:59 on fall-back date
        if fb is not None:
            def in_ambig(ts):
                return ((ts.dt.date == fb) & (ts.dt.hour == 1))
            amb = (in_ambig(p).fillna(False) | in_ambig(d).fillna(False))
            agg['dur_ambiguous_dst'] += int(amb.sum())

        # distance
        dd = pd.to_numeric(df[dist], errors='coerce')
        agg['dist_null'] += int(dd.isna().sum())
        agg['dist_neg'] += int((dd < 0).sum())
        agg['dist_zero'] += int((dd == 0).sum())
        agg['dist_gt200'] += int((dd > 200).sum())

        # locations / coordinates
        if fam == 'zoneid':
            pul = pd.to_numeric(df[sch['pul']], errors='coerce')
            dol = pd.to_numeric(df[sch['dol']], errors='coerce')
            agg['loc_null'] += int((pul.isna() | dol.isna()).sum())
            oob = (~pul.between(1, 265) | ~dol.between(1, 265))
            agg['loc_oob'] += int(oob.sum())
        else:
            slon = pd.to_numeric(df[sch['slon']], errors='coerce')
            slat = pd.to_numeric(df[sch['slat']], errors='coerce')
            elon = pd.to_numeric(df[sch['elon']], errors='coerce')
            elat = pd.to_numeric(df[sch['elat']], errors='coerce')
            cn = (slon.isna() | slat.isna() | elon.isna() | elat.isna())
            agg['coord_null'] += int(cn.sum())
            oob = (~slon.between(-74.3, -73.6) | ~slat.between(40.4, 41.0) |
                   ~elon.between(-74.3, -73.6) | ~elat.between(40.4, 41.0))
            agg['coord_oob'] += int((oob & ~cn).sum())

        # Sunday trip counts (for comparison-day selection)
        if len(valid_pu):
            sdf = valid_pu[(valid_pu.dt.year == year) & (valid_pu.dt.month == month)]
            sun = sdf[sdf.dt.weekday == 6]
            if len(sun):
                vc = sun.dt.strftime('%Y-%m-%d').value_counts()
                for k, v in vc.items():
                    sunday_counts[k] = sunday_counts.get(k, 0) + int(v)
            if marathon_day is not None:
                marathon_day_count += int((sdf.dt.strftime('%Y-%m-%d') == marathon_day).sum())

        # duplicate diagnostic (exact tuple of all read cols) — report only, do
        # NOT delete. Per-batch: extra rows beyond the first occurrence. This is
        # a lower bound on whole-file dupes (cross-batch dupes not counted), which
        # is enough to flag whether exact duplication is material.
        dup_exact += int(df.duplicated(keep='first').sum())
        del df, p, d, dur, dd
        gc.collect()

    agg['min_pu'] = str(agg['min_pu']) if agg['min_pu'] is not None else None
    agg['max_pu'] = str(agg['max_pu']) if agg['max_pu'] is not None else None
    return dict(file=path.name, year=year, month=month, schema_family=fam,
                columns=names, n_columns=len(names),
                marathon_day=marathon_day, marathon_day_trip_count=marathon_day_count,
                dst_fall_back_date=str(fb) if fb else None,
                sunday_trip_counts=dict(sorted(sunday_counts.items())),
                exact_duplicate_rows_per_batch_lowerbound=int(dup_exact),
                duplicate_note=('per-batch exact dupes on all read cols (lower bound); '
                                'reported NOT removed; identical-looking trips can be legitimate'),
                **agg)


def main():
    out = []
    for y in NOV_YEARS:
        f = nov_file(y)
        if not f.exists():
            out.append(dict(file=f.name, year=y, status='MISSING')); continue
        print('auditing', f.name, flush=True)
        out.append(audit_file(f, y, 11, True))
        (RES / 'inventory_audit.json').write_text(json.dumps(out, indent=2, default=str))
    for tag, f in EXTRA_FILES.items():
        yy, mm = int(tag[:4]), int(tag[5:7])
        if f.exists():
            print('auditing', f.name, flush=True)
            out.append(audit_file(f, yy, mm, False))
            (RES / 'inventory_audit.json').write_text(json.dumps(out, indent=2, default=str))
    # combined row-count check
    total = sum(r.get('rows', 0) for r in out if r.get('month') == 11 and 2009 <= r.get('year', 0) <= 2024)
    summary = dict(total_rows_nov_2009_2024=total,
                   previously_stated_approx=145_100_000,
                   files_audited=len(out))
    (RES / 'inventory_summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
