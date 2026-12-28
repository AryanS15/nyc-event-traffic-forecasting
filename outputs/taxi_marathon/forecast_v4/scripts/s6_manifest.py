"""Input manifest + saved-artifact index for forecast_v4."""
import hashlib, json
from pathlib import Path
from cfg4 import RES, MODELS, NOV_DIR, OCT_DIR, ZONE_EXPOSURE, LOOKUP, V4


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:16]


inputs = []
for y in list(range(2009, 2026)):
    for base, tag in [(NOV_DIR, f'sundays_{y}-11.parquet'), (OCT_DIR, f'sundays_oct_{y}-10.parquet')]:
        p = base / tag
        if p.exists():
            inputs.append(dict(role=tag, path=str(p), sha256_16=sha(p)))
for role, p in [('zone_exposure', ZONE_EXPOSURE), ('taxi_zone_lookup', LOOKUP)]:
    if Path(p).exists():
        inputs.append(dict(role=role, path=str(p), sha256_16=sha(p)))

artifacts = dict(
    models=[f.name for f in sorted(MODELS.glob('*')) ],
    predictions=[f.name for f in sorted(RES.glob('predictions_*.parquet'))],
    metrics=[f.name for f in sorted(RES.glob('metrics_*.csv'))],
)
man = dict(experiment='forecast_v4 zone-to-zone Marathon duration (leakage-safe)',
           inputs=inputs, saved_artifacts=artifacts,
           note='Harmonized Sunday extracts reused read-only; raw TLC files untouched.')
(RES / 'input_manifest.json').write_text(json.dumps(man, indent=2, default=str))
print('inputs:', len(inputs), '| models:', len(artifacts['models']))


if __name__ == '__main__':
    pass
