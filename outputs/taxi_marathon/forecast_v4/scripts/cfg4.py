"""Config for forecast_v4 (leakage-safe zone-to-zone duration forecasting).

Separate experiment. Reuses audited harmonized Sunday extracts read-only.
Writes ONLY under outputs/taxi_marathon/forecast_v4/. Preserves all prior work
(road-link CBMA/CatBoost/XGBoost/SVR, taxi original/audit_v2/october_controls_v3).
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TAXI = ROOT / 'outputs/taxi_marathon'
V3 = TAXI / 'october_controls_v3'
V4 = TAXI / 'forecast_v4'
RES = V4 / 'results'; FIG = V4 / 'figures'; MODELS = V4 / 'models'
for d in (RES, FIG, MODELS):
    d.mkdir(parents=True, exist_ok=True)

# Harmonized Sunday extracts (read-only).
NOV_DIR = TAXI / 'results'              # sundays_YYYY-11.parquet
OCT_DIR = V3 / 'results'                # sundays_oct_YYYY-10.parquet
ZONE_EXPOSURE = TAXI / 'results' / 'zone_exposure.csv'   # audited 2026-route exposure
LOOKUP = Path(os.path.expanduser('~/Downloads/taxi_zone_lookup.csv'))
RETAINED_CONTROLS = V3 / 'results' / 'retained_controls_by_year.csv'

MARATHON_DATE = {
    2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
    2012: 'CANCELLED', 2013: '2013-11-03', 2014: '2014-11-02',
    2015: '2015-11-01', 2016: '2016-11-06', 2017: '2017-11-05',
    2018: '2018-11-04', 2019: '2019-11-03', 2020: 'CANCELLED',
    2021: '2021-11-07', 2022: '2022-11-06', 2023: '2023-11-05',
    2024: '2024-11-03', 2025: '2025-11-02',
}
HELD_YEARS = [y for y, d in MARATHON_DATE.items() if d != 'CANCELLED']   # 15 years
DISRUPTED = {2012, 2020}

# Canonical analysis settings (inherited from audit_v2/v3).
MIN_TRIPS = 30
WINDOWS = {'race_morning_0700_1200': (7, 11), 'race_window_0700_1700': (7, 16)}
EXPOSED_CLASSES = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}

# Chronological split (fixed, declared BEFORE modeling):
#   train on earliest held races, validate on a middle race, evaluate on the
#   latest races. Each marathon year carries its own control Sundays.
TRAIN_YEARS = [2009, 2010, 2011, 2013, 2014, 2015, 2016, 2017]   # 8 races
VAL_YEARS = [2018, 2019]                                          # 2 races (tuning/early stop)
EVAL_YEARS = [2021, 2022, 2023, 2024, 2025]                       # 5 races (withheld from fitting)
SEED = 42
