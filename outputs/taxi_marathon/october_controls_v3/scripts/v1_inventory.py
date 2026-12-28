"""Section 1: inventory + manifest for the October files (2009-2025) + zones.

Records sha256, schema family, row count, pickup-date coverage and out-of-month
rows for each October file; flags missing years; keeps 2012/2020 separate.
Memory-safe: reads only row-group metadata + one datetime column in batches.
"""
import hashlib, json
import pandas as pd
import pyarrow.parquet as pq
from cfg import (ALL_YEARS, oct_file, nov_file, schema_for, LOOKUP, ZONES_ZIP,
                 RES, DISRUPTED)

BATCH = 2_000_000


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def coverage(path, year, pu_col):
    pf = pq.ParquetFile(path)
    lo = hi = None; oom = 0; total = 0; sundays = {}
    for batch in pf.iter_batches(batch_size=BATCH, columns=[pu_col]):
        s = pd.to_datetime(batch.column(0).to_pandas(), errors='coerce').dropna()
        total += len(s)
        inmonth = s[(s.dt.year == year) & (s.dt.month == 10)]
        oom += int((len(s) - len(inmonth)))
        if len(inmonth):
            lo = inmonth.min() if lo is None else min(lo, inmonth.min())
            hi = inmonth.max() if hi is None else max(hi, inmonth.max())
            sun = inmonth[inmonth.dt.weekday == 6]
            for k, v in sun.dt.strftime('%Y-%m-%d').value_counts().items():
                sundays[k] = sundays.get(k, 0) + int(v)
    return dict(rows=pf.metadata.num_rows, parsed=total,
                min_pickup=str(lo), max_pickup=str(hi), out_of_month=oom,
                october_sundays=dict(sorted(sundays.items())))


def main():
    files = []
    for y in ALL_YEARS:
        f = oct_file(y)
        rec = dict(year=y, month=10, file=f.name, present=f.exists())
        if f.exists():
            sch = schema_for(y)
            rec.update(bytes=f.stat().st_size, sha256=sha(f),
                       schema_family=sch['family'])
            rec.update(coverage(f, y, sch['pu']))
            if y in DISRUPTED:
                rec['note'] = DISRUPTED[y]
        files.append(rec)
        (RES / 'october_inventory.json').write_text(json.dumps(files, indent=2, default=str))
        print(y, 'rows=', rec.get('rows'), 'fam=', rec.get('schema_family'),
              'oct_sundays=', list(rec.get('october_sundays', {}).keys()))

    # zone inputs hash
    aux = {}
    for name, p in [('taxi_zone_lookup', LOOKUP), ('taxi_zones_zip', ZONES_ZIP)]:
        if p.exists():
            aux[name] = dict(bytes=p.stat().st_size, sha256=sha(p))
    manifest = dict(october_files=files, zone_inputs=aux,
                    missing_years=[y for y in ALL_YEARS if not oct_file(y).exists()],
                    note='October files are PRE-RACE; no DST fall-back in October.')
    (RES / 'input_manifest.json').write_text(json.dumps(manifest, indent=2, default=str))
    print('\nmissing October years:', manifest['missing_years'])


if __name__ == '__main__':
    main()
