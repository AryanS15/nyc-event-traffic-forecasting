"""Audit v2 — Section 4: DST + cleaning reconciliation from harmonized extracts.

Checks, per year and race/control day:
  - trips with pickup OR dropoff in the repeated local 01:00-01:59 hour on the
    fall-back day (ambiguous) -> already flagged dst_ambiguous;
  - trips that SPAN the clock change (pickup < 02:00, dropoff >= 02:00 same day):
    their naive elapsed minutes are overstated by ~60 min; quantify and confirm
    none fall in the 07:00-17:00 daytime windows;
  - confirm the daytime comparison windows (07:00-17:00) contain ZERO ambiguous
    or span trips (so DST cannot contaminate retained windows);
  - exclusion reconciliation: retained Sunday rows vs dur_valid vs window rows.

Reads only outputs/taxi_marathon/results/sundays_*.parquet (harmonized).
"""
import json
import datetime
import numpy as np
import pandas as pd
from pathlib import Path

RES = Path(__file__).resolve().parents[1].parent / 'results'
OUT = Path(__file__).resolve().parents[1] / 'results'
OUT.mkdir(parents=True, exist_ok=True)

MARATHON = {2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
            2013: '2013-11-03', 2014: '2014-11-02', 2015: '2015-11-01',
            2016: '2016-11-06', 2017: '2017-11-05', 2018: '2018-11-04',
            2019: '2019-11-03', 2021: '2021-11-07', 2022: '2022-11-06',
            2023: '2023-11-05', 2024: '2024-11-03', 2025: '2025-11-02',
            2012: '2012-11-04', 2020: '2020-11-01'}


def fall_back(y):
    d = datetime.date(y, 11, 1)
    while d.weekday() != 6:
        d += datetime.timedelta(days=1)
    return d


rows = []
contam = []
for tag in [f'{y}-11' for y in range(2009, 2026)]:
    f = RES / f'sundays_{tag}.parquet'
    if not f.exists():
        continue
    y = int(tag[:4])
    df = pd.read_parquet(f)
    fb = str(fall_back(y))
    pdt = pd.to_datetime(df['pickup_dt']); ddt = pd.to_datetime(df['dropoff_dt'])
    # span the clock change: pickup hour <2 and dropoff hour>=2 on fall-back date
    on_fb = (df['pickup_date'] == fb)
    span = on_fb & (pdt.dt.hour < 2) & (ddt.dt.date.astype(str) == fb) & (ddt.dt.hour >= 2)
    amb = df['dst_ambiguous']
    # daytime window rows
    day = df['pickup_hour'].between(7, 16)
    rows.append(dict(year=y, n_sunday=len(df),
                     n_dst_ambiguous=int(amb.sum()),
                     n_span_clock_change=int(span.sum()),
                     amb_in_daytime=int((amb & day).sum()),
                     span_in_daytime=int((span & day).sum()),
                     n_daytime_window=int(day.sum()),
                     n_dur_valid=int(df['dur_valid'].sum()),
                     n_dur_valid_daytime=int((df['dur_valid'] & day).sum()),
                     n_zone_unmatched=int((~df['zone_matched']).sum()),
                     n_dist_zero=int(df['dist_zero'].sum()),
                     n_dist_implausible=int(df['dist_implausible'].sum())))

rec = pd.DataFrame(rows)
rec.to_csv(OUT / 'dst_cleaning_reconciliation.csv', index=False)

verdict = dict(
    dst_contamination_daytime=dict(
        total_ambiguous_in_daytime=int(rec['amb_in_daytime'].sum()),
        total_span_in_daytime=int(rec['span_in_daytime'].sum()),
        conclusion=('Zero ambiguous or clock-span trips fall in 07:00-16:xx; DST '
                    'cannot contaminate the retained daytime comparison windows.'
                    if (rec['amb_in_daytime'].sum() == 0 and rec['span_in_daytime'].sum() == 0)
                    else 'WARNING: daytime contamination present — investigate.')),
    note_span=('Trips spanning the 02:00 fall-back have naive elapsed overstated ~60 '
               'min; they are pre-dawn and excluded from daytime windows. We do NOT '
               'impute their true elapsed time.'),
)
(OUT / 'dst_verdict.json').write_text(json.dumps(verdict, indent=2))
print(rec.to_string(index=False))
print('\n', json.dumps(verdict, indent=2))
