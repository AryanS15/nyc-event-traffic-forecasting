"""Shared config for the taxi-marathon analysis (separate from road-speed work).

Preserves all prior project pipelines; writes ONLY under outputs/taxi_marathon/.
"""
import os
from pathlib import Path

DOWNLOADS = Path(os.path.expanduser('~/Downloads'))
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/taxi_marathon'
RES = OUT / 'results'
FIG = OUT / 'figures'
for d in (RES, FIG):
    d.mkdir(parents=True, exist_ok=True)

LOOKUP = DOWNLOADS / 'taxi_zone_lookup.csv'
ZONES_ZIP = DOWNLOADS / 'taxi_zones.zip'
OFFICIAL_ROUTE = ROOT / 'outputs/cbma/marathon_analogue/route_2026_verified.geojson'

# Marathon Sunday per year. Verified: every non-cancelled date equals the first
# Sunday of November and is a Sunday (see results/marathon_dates_provenance.json).
MARATHON_DATE = {
    2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
    2012: 'CANCELLED',  2013: '2013-11-03', 2014: '2014-11-02',
    2015: '2015-11-01', 2016: '2016-11-06', 2017: '2017-11-05',
    2018: '2018-11-04', 2019: '2019-11-03', 2020: 'CANCELLED',
    2021: '2021-11-07', 2022: '2022-11-06', 2023: '2023-11-05',
    2024: '2024-11-03', 2025: '2025-11-02',
}
CANCELLED_YEARS = {2012, 2020}

# Files and their schema family.
NOV_YEARS = list(range(2009, 2026))
EXTRA_FILES = {'2025-10': DOWNLOADS / 'yellow_tripdata_2025-10.parquet'}


def nov_file(year):
    return DOWNLOADS / f'yellow_tripdata_{year}-11.parquet'


# Schema families (verified from parquet headers).
# 2009: Start_Lon/Lat, End_Lon/Lat, CamelCase datetimes, no zone IDs.
# 2010: pickup/dropoff lon/lat, lowercase datetimes, no zone IDs.
# 2011+: PULocationID/DOLocationID, tpep_* datetimes (zone IDs back-assigned
#        pre-2016 from coordinates by the source; documented as an assumption).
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


# Fixed local-clock departure windows (no official closure times claimed).
# Race morning/midday vs an all-day frame; both reported.
RACE_WINDOW_LOCAL = ('07:00', '17:00')   # runners-on-course frame (documented ~08-17)
MORNING_WINDOW = ('07:00', '12:00')      # peak race-impact morning
TZ = 'America/New_York'

# Quality thresholds (documented; invalid vs plausible-long distinguished).
MIN_DURATION_MIN = 0.0       # <=0 invalid
MAX_DURATION_MIN = 24 * 60   # >24h implausible for a single yellow-cab trip
MIN_DISTANCE_MI = 0.0        # <0 invalid; 0 allowed but flagged
MAX_DISTANCE_MI = 200.0      # > NYC-area plausible ceiling; flag not delete
NYC_LON = (-74.3, -73.6)     # bounding box for 2009/2010 coordinate validity
NYC_LAT = (40.4, 41.0)
