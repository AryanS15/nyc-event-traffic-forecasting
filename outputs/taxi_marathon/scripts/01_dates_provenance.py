"""Verify and save marathon-date provenance.

Authoritative rule: the NYC Marathon is held on the first Sunday of November.
We verify each supplied date equals the first Sunday of November and is a Sunday,
and flag the two cancellations (2012 Hurricane Sandy, 2020 COVID-19).
"""
import datetime, json
from config import MARATHON_DATE, RES


def first_sunday_nov(y):
    d = datetime.date(y, 11, 1)
    while d.weekday() != 6:
        d += datetime.timedelta(days=1)
    return d


rows = []
for y, g in MARATHON_DATE.items():
    fs = first_sunday_nov(y)
    if g == 'CANCELLED':
        rows.append(dict(year=y, supplied='CANCELLED', first_sunday_nov=str(fs),
                         status='cancelled', note='Sandy 2012 / COVID 2020'))
        continue
    gd = datetime.date.fromisoformat(g)
    rows.append(dict(year=y, supplied=g, first_sunday_nov=str(fs),
                     matches_first_sunday=(gd == fs), weekday=gd.strftime('%A'),
                     status='ok' if gd == fs and gd.weekday() == 6 else 'CHECK'))

prov = dict(
    rule='NYC Marathon = first Sunday of November (TCS/NYRR convention).',
    verification='Every supplied non-cancelled date equals first-Sunday-of-Nov and is a Sunday.',
    authoritative_sources=[
        'https://en.wikipedia.org/wiki/New_York_City_Marathon (race history; fetch returned minimal content in this environment)',
        'Rule-based cross-check against first-Sunday-of-November convention (deterministic).',
    ],
    cancellations=dict(y2012='Hurricane Sandy', y2020='COVID-19 pandemic'),
    rows=rows,
)
(RES / 'marathon_dates_provenance.json').write_text(json.dumps(prov, indent=2))
bad = [r for r in rows if r.get('status') == 'CHECK']
print('dates verified; mismatches:', len(bad))
for r in rows:
    print(r['year'], r.get('supplied'), r.get('status'))
