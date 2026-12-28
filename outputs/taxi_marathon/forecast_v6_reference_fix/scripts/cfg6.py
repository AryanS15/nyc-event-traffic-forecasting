"""Config for forecast_v6_reference_fix. Reuses v5 settings; only the reference
construction changes. Reads v5 dataset + audited Sunday extracts read-only.
Writes ONLY under forecast_v6_reference_fix/. Preserves all prior results.
"""
from pathlib import Path

V5 = Path(__file__).resolve().parents[2] / 'forecast_v5'
V6 = Path(__file__).resolve().parents[1]
RES = V6 / 'results'; MODELS = V6 / 'models'
for p in (RES, MODELS):
    p.mkdir(parents=True, exist_ok=True)

V5_DATASET = V5 / 'results/dataset_v5.parquet'
V5_PRED_ROLLING = V5 / 'results/pred_rolling.parquet'
V5_SELECTION = V5 / 'models/selection_rolling.json'
V5_FEATURES = V5 / 'models/feature_lists_v5.json'

# Inherited unchanged from v5.
TRAIN_YEARS = {2009, 2010, 2011, 2013, 2014, 2015, 2016, 2017}
VAL_YEARS = {2018, 2019}
EVAL_YEARS = {2021, 2022, 2023, 2024, 2025}
MARATHON_DATE = {2009: '2009-11-01', 2010: '2010-11-07', 2011: '2011-11-06',
                 2013: '2013-11-03', 2014: '2014-11-02', 2015: '2015-11-01',
                 2016: '2016-11-06', 2017: '2017-11-05', 2018: '2018-11-04',
                 2019: '2019-11-03', 2021: '2021-11-07', 2022: '2022-11-06',
                 2023: '2023-11-05', 2024: '2024-11-03', 2025: '2025-11-02'}
SEED = 42
