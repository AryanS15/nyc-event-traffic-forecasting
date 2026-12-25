"""Section 3: define pre-race control Sundays from October files.

Rule (fixed, documented): the N=4 most recent eligible Sundays strictly BEFORE
race day, drawn from the October file. All October Sundays precede the
first-Sunday-of-November marathon, so every October Sunday is eligible; we take
the 4 closest to race day. If a year has fewer than 4 October Sundays we report
that rather than changing the rule (none do: each year has 4-5).

Holiday/disruption screening: Thanksgiving is in November, so October controls
are never Thanksgiving-adjacent. US October holidays (Columbus/Indigenous
Peoples' Day) fall on a MONDAY, not Sunday, so no control Sunday is a holiday.
2012/2020 kept separate (no in-person race). No control chosen to maximise any
Marathon difference.

Output: control_date_inventory.csv (every candidate + retained flag + counts).
"""
import json
import datetime
import pandas as pd
from cfg import ALL_YEARS, MARATHON_DATE, RES, N_CONTROLS, DISRUPTED


def load_oct(y):
    f = RES / f'sundays_oct_{y}-10.parquet'
    return pd.read_parquet(f, columns=['pickup_date', 'pickup_hour', 'dur_valid',
                                       'zone_matched']) if f.exists() else None


def main():
    rows = []
    for y in ALL_YEARS:
        df = load_oct(y)
        if df is None:
            continue
        md = MARATHON_DATE[y]
        race_day = None if md == 'CANCELLED' else datetime.date.fromisoformat(md)
        # candidate October Sundays with trip volume in the race window
        daytime = df[df.pickup_hour.between(7, 16)]
        vol = daytime.groupby('pickup_date').size()
        valid_vol = daytime[daytime.dur_valid & daytime.zone_matched].groupby('pickup_date').size()
        cand = sorted(df.pickup_date.unique())
        # eligibility: strictly before race day (for cancelled years, before the
        # would-be first Sunday of Nov, for symmetry) and is in October
        if race_day is None:
            ref = datetime.date(y, 11, 1)
            while ref.weekday() != 6:
                ref += datetime.timedelta(days=1)
        else:
            ref = race_day
        elig = [c for c in cand if datetime.date.fromisoformat(c) < ref]
        retained = sorted(elig)[-N_CONTROLS:]  # 4 most recent (closest to race)
        for c in cand:
            cd = datetime.date.fromisoformat(c)
            rows.append(dict(year=y, candidate_sunday=c, weekday=cd.strftime('%A'),
                             days_before_race=(ref - cd).days,
                             eligible_pre_race=bool(c in elig),
                             retained_control=bool(c in retained),
                             daytime_trips=int(vol.get(c, 0)),
                             daytime_valid_matched_trips=int(valid_vol.get(c, 0)),
                             disrupted_year=(y in DISRUPTED),
                             note=(DISRUPTED.get(y, ''))))
    inv = pd.DataFrame(rows)
    inv.to_csv(RES / 'control_date_inventory.csv', index=False)
    summ = inv[inv.retained_control].groupby('year').agg(
        n_controls=('candidate_sunday', 'size'),
        control_dates=('candidate_sunday', lambda s: ','.join(sorted(s)))).reset_index()
    summ.to_csv(RES / 'retained_controls_by_year.csv', index=False)
    print('=== retained pre-race October controls per year ===')
    print(summ.to_string(index=False))
    short = summ[summ.n_controls < N_CONTROLS]
    print('\nyears with <%d controls:' % N_CONTROLS, short.year.tolist() if len(short) else 'none')


if __name__ == '__main__':
    main()
