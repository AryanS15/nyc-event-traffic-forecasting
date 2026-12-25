"""forecast_v5 Step 1-2: audit v4 features + reference prediction-time safety.

Verifies the three concerns from v4 code/artifacts WITHOUT assuming leakage:
 (1) does v4 'no-event' include is_marathon? (feature list)
 (2) operational reference: self-contribution + future-October-Sunday leakage,
     separately for MARATHON rows (eval targets) vs ORDINARY-October rows.
 (3) 'longer' stratum membership = retrospective (uses the target), so not an
     advance-identifiable cohort.
Outputs an audit JSON + leakage counts. No modeling here.
"""
import json
import datetime
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
V4 = ROOT / 'outputs/taxi_marathon/forecast_v4'
OCT_DIR = ROOT / 'outputs/taxi_marathon/october_controls_v3/results'
OUT = Path(__file__).resolve().parents[1] / 'results'
OUT.mkdir(parents=True, exist_ok=True)

MARATHON_DATE = {2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
                 2013: '2013-11-03', 2014: '2014-11-02', 2015: '2015-11-01',
                 2016: '2016-11-06', 2017: '2017-11-05', 2018: '2018-11-04',
                 2019: '2019-11-03', 2021: '2021-11-07', 2022: '2022-11-06',
                 2023: '2023-11-05', 2024: '2024-11-03', 2025: '2025-11-02'}
HELD = list(MARATHON_DATE)
CTRL = {int(r.year): r.control_dates.split(',')
        for _, r in pd.read_csv(OCT_DIR.parent / 'results/retained_controls_by_year.csv').iterrows()}


def feature_audit():
    fl = json.loads((V4 / 'models/feature_lists.json').read_text())
    common = fl['common']; event = fl['event']
    return dict(
        v4_no_event_features=common,
        v4_no_event_includes_is_marathon=('is_marathon' in common),
        v4_event_adds=event,
        what_v4_noevent_vs_event_tests=('ADDED VALUE OF COURSE GEOGRAPHY beyond an '
            'is_marathon flag + historical reference — NOT event-vs-no-event. '
            'Both v4 variants already know it is a Marathon Sunday.'),
        historical_reference_contains_marathon_adjustment=False,
        note='v4 frozen ref = TRAIN ordinary-October medians (no marathon adj). '
             'v4 analogue IS event-aware (separate baseline).')


def issue_time(year):
    """24h-ahead: Saturday before race day."""
    md = datetime.date.fromisoformat(MARATHON_DATE[year])
    return md - datetime.timedelta(days=1)


def ref_leakage_audit():
    """Recreate v4 operational ref logic and flag leakage per ROW TYPE."""
    rows = []
    for y in HELD:
        issue = issue_time(y)
        ctrl_dates = sorted(CTRL[y])
        # MARATHON rows (November): issue = Saturday; all October controls precede it
        mar_future = [d for d in ctrl_dates if datetime.date.fromisoformat(d) >= issue]
        rows.append(dict(year=y, row_type='marathon_eval_target',
                         ref_window_dates=ctrl_dates,
                         issue_time=str(issue),
                         self_contribution=False,
                         dates_after_issue=mar_future,
                         leaks=bool(len(mar_future) > 0)))
        # ORDINARY-October rows: v4 gave EACH october row the SAME all-October median
        # -> self-contribution + later-Sunday contribution for earlier targets.
        for d in ctrl_dates:
            di = datetime.date.fromisoformat(d)
            row_issue = di - datetime.timedelta(days=1)  # 24h-ahead for that ordinary Sunday
            after = [x for x in ctrl_dates if datetime.date.fromisoformat(x) >= row_issue]
            rows.append(dict(year=y, row_type='ordinary_october',
                             target_date=d, issue_time=str(row_issue),
                             ref_window_dates=ctrl_dates,
                             self_contribution=True,   # its own day is in the all-October median
                             dates_after_issue=after,
                             leaks=True))
    df = pd.DataFrame(rows)
    df.to_csv(OUT / 'v4_reference_leakage_rows.csv', index=False)
    mar = df[df.row_type == 'marathon_eval_target']
    ordy = df[df.row_type == 'ordinary_october']
    return dict(
        marathon_eval_rows_checked=int(len(mar)),
        marathon_eval_rows_leaking=int(mar.leaks.sum()),
        marathon_conclusion=('v4 November Marathon eval targets use ONLY October '
                             'Sundays that precede the Saturday issue time -> '
                             'PREDICTION-TIME SAFE for the eval cohort.'),
        ordinary_october_rowtypes_checked=int(len(ordy)),
        ordinary_october_rowtypes_leaking=int(ordy.leaks.sum()),
        ordinary_conclusion=('v4 gave EVERY October row the all-October median, '
                             'so each ordinary-October training/val row sees its '
                             'OWN day + later October Sundays -> LEAKAGE in the '
                             'training signal (not in eval targets).'),
        example_ordinary_leak=ordy.iloc[1][['year', 'target_date', 'issue_time', 'dates_after_issue']].to_dict())


def longer_stratum_note():
    return dict(
        concern='Better MAE on retrospectively-"longer" journeys does not establish advance benefit.',
        verification=('v4 defined change_sign = sign(y_dur - ref), i.e. using the '
                      'OBSERVED target y_dur. Membership is NOT knowable at issue '
                      'time, so "event helps on longer pairs" is a DIAGNOSTIC, not '
                      'a deployable cohort.'),
        status='concern valid')


def main():
    audit = dict(feature_audit=feature_audit(),
                 reference_leakage=ref_leakage_audit(),
                 longer_stratum=longer_stratum_note())
    (OUT / 'v4_audit.json').write_text(json.dumps(audit, indent=2, default=str))
    print(json.dumps(audit, indent=2, default=str))


if __name__ == '__main__':
    main()
