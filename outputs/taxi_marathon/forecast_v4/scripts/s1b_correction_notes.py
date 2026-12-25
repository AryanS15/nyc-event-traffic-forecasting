"""Section 1 correction notes: consolidate findings into a correction log."""
import json
from cfg4 import RES

notes = dict(
    corrections=[
        dict(id='C1', area='Lenox Hill 2023 baseline eligibility',
             finding=('v3 report used all 4 October controls (incl. 2023-10-22 with '
                      'n=29 < MIN_TRIPS=30), giving +226.7%.'),
             correction=('Canonical primary uses the 3 eligible (>=30) control days '
                         '(Oct 8/15/29): baseline 4.58 min, marathon 14.88 min, '
                         '+10.30 min, +224.7%. All-days kept as a SEPARATE '
                         'sensitivity (+226.5%).'),
             severity='minor_numeric', pipeline_error=False),
        dict(id='C2', area='-0.27pp interpretation (Oct vs Nov common pairs)',
             finding=('v3 reported common_median_oct=-7.97, common_median_v2=-7.54 '
                      'AND delta=-0.27. The -0.27 is the MEDIAN OF PAIRED per-pair '
                      'differences; the DIFFERENCE OF AGGREGATE MEDIANS is -0.42pp. '
                      'The two were not clearly distinguished.'),
             correction=('Report BOTH explicitly: difference-of-aggregate-medians '
                         '= -0.42pp; median-of-paired-differences = -0.27pp. The '
                         'value itself is correct; only the labeling is clarified.'),
             severity='clarity', pipeline_error=False),
        dict(id='C3', area='small aggregate difference hides large pair changes',
             finding=('The near-zero central tendency masks substantial per-pair '
                      'dispersion between Oct and Nov baselines.'),
             correction=('Paired-change IQR [-5.69, +3.90] pp; |change|>5pp for 48.4% '
                         'of pairs, >10pp for 20.7%; estimated direction flips for '
                         '7.9%. CONCLUSION stands at the aggregate (baseline choice '
                         'barely moves the median), but individual pairs CAN move a '
                         'lot -> relevant for per-pair forecasting.'),
             severity='interpretation', pipeline_error=False),
    ],
    material_pipeline_error_found=False,
    regeneration_needed=False,
    conclusion=('No material pipeline error. v3 headline conclusions stand. The '
                'forecasting experiment should treat per-pair baseline dispersion '
                'as real signal/noise, not assume Oct==Nov for every pair.'),
)
(RES / 's1_correction_log.json').write_text(json.dumps(notes, indent=2))
print(json.dumps(notes, indent=2))


if __name__ == '__main__':
    pass
