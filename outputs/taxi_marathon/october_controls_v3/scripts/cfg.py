"""Config for october_controls_v3: pre-race (October) control Sundays.

Separate experiment. Reuses the audited cleaning/matching rules. Writes ONLY
under outputs/taxi_marathon/october_controls_v3/. Preserves all prior results.
"""
import os
from pathlib import Path

DOWNLOADS = Path(os.path.expanduser('~/Downloads'))
ROOT = Path(__file__).resolve().parents[4]
TAXI = ROOT / 'outputs/taxi_marathon'
V3 = TAXI / 'october_controls_v3'
RES = V3 / 'results'
FIG = V3 / 'figures'
for d in (RES, FIG):
    d.mkdir(parents=True, exist_ok=True)

LOOKUP = DOWNLOADS / 'taxi_zone_lookup.csv'
ZONES_ZIP = DOWNLOADS / 'taxi_zones.zip'
ROUTE_2026 = ROOT / 'outputs/cbma/marathon_analogue/route_2026_verified.geojson'
ROUTE_2025 = ROOT / 'outputs/cbma/marathon_analogue/route_2025.geojson'

# Audited harmonized November extracts (reused read-only for race-day cells).
AUDIT_SUNDAYS = TAXI / 'results'          # sundays_YYYY-11.parquet live here
# audit_v2 zone exposure (2026 route) for cross-checks
AUDIT_V2_RES = TAXI / 'audit_v2/results'

# Verified marathon dates (audit_v2); cancellations kept separate.
MARATHON_DATE = {
    2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
    2012: 'CANCELLED', 2013: '2013-11-03', 2014: '2014-11-02',
    2015: '2015-11-01', 2016: '2016-11-06', 2017: '2017-11-05',
    2018: '2018-11-04', 2019: '2019-11-03', 2020: 'CANCELLED',
    2021: '2021-11-07', 2022: '2022-11-06', 2023: '2023-11-05',
    2024: '2024-11-03', 2025: '2025-11-02',
}
HELD_YEARS = [y for y, d in MARATHON_DATE.items() if d != 'CANCELLED']
DISRUPTED = {2012: 'Hurricane Sandy (race cancelled)',
             2020: 'COVID-19 (virtual; no in-person race)'}
ALL_YEARS = list(range(2009, 2026))


def oct_file(y):
    return DOWNLOADS / f'yellow_tripdata_{y}-10.parquet'


def nov_file(y):
    return DOWNLOADS / f'yellow_tripdata_{y}-11.parquet'


# Schema families (verified).
SCHEMA = {
    2009: dict(family='coords2009', pu='Trip_Pickup_DateTime', do='Trip_Dropoff_DateTime',
               dist='Trip_Distance', slon='Start_Lon', slat='Start_Lat',
               elon='End_Lon', elat='End_Lat'),
    2010: dict(family='coords2010', pu='pickup_datetime', do='dropoff_datetime',
               dist='trip_distance', slon='pickup_longitude', slat='pickup_latitude',
               elon='dropoff_longitude', elat='dropoff_latitude'),
}
ZONE_SCHEMA = dict(family='zoneid', pu='tpep_pickup_datetime', do='tpep_dropoff_datetime',
                   dist='trip_distance', pul='PULocationID', dol='DOLocationID')


def schema_for(year):
    return SCHEMA.get(year, ZONE_SCHEMA)


# Audited thresholds (unchanged).
MAX_DURATION_MIN = 24 * 60
MAX_DISTANCE_MI = 200.0
MIN_TRIPS = 30
WINDOWS = {'race_morning_0700_1200': (7, 11), 'race_window_0700_1700': (7, 16)}
# Pre-race control rule: the N most recent eligible Sundays BEFORE race day,
# drawn from the October file (strictly before the race).
N_CONTROLS = 4
# Thanksgiving is in November, so October controls are never Thanksgiving-
# adjacent; we still flag any US holiday Sundays if present (none in October).
