"""Config for forecast_v5 (corrected leakage-safe forecasting)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TAXI = ROOT / 'outputs/taxi_marathon'
NOV_DIR = TAXI / 'results'                       # sundays_YYYY-11.parquet
OCT_DIR = TAXI / 'october_controls_v3/results'   # sundays_oct_YYYY-10.parquet
ZONE_EXPOSURE = TAXI / 'results/zone_exposure.csv'
LOOKUP = Path(os.path.expanduser('~/Downloads/taxi_zone_lookup.csv'))
V5 = TAXI / 'forecast_v5'
RES = V5 / 'results'; FIG = V5 / 'figures'; MODELS = V5 / 'models'
for d in (RES, FIG, MODELS):
    d.mkdir(parents=True, exist_ok=True)

MARATHON_DATE = {2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
                 2013: '2013-11-03', 2014: '2014-11-02', 2015: '2015-11-01',
                 2016: '2016-11-06', 2017: '2017-11-05', 2018: '2018-11-04',
                 2019: '2019-11-03', 2021: '2021-11-07', 2022: '2022-11-06',
                 2023: '2023-11-05', 2024: '2024-11-03', 2025: '2025-11-02'}
HELD_YEARS = list(MARATHON_DATE)
MIN_TRIPS = 30
WINDOWS = {'race_morning_0700_1200': (7, 11), 'race_window_0700_1700': (7, 16)}
EXPOSED_CLASSES = {'on_course', 'within_400m', 'within_800m', 'within_1600m'}
TRAIN_YEARS = [2009, 2010, 2011, 2013, 2014, 2015, 2016, 2017]
VAL_YEARS = [2018, 2019]
EVAL_YEARS = [2021, 2022, 2023, 2024, 2025]
SEED = 42
