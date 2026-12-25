"""Audit v2 — assemble the discrepancy log + source-verification record."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'results'

log = [
    dict(id='D1', area='exposure contrast 13.78 vs 13.7',
         finding='Two original scripts (06_exposure_and_examples, 08_sensitivity) '
                 'report non-exposed race-window %-slower as 13.78 vs 13.7.',
         cause='Different eligible-pair construction (join/NA handling of the 2025 '
               'October comparison cells under comp_days>=2); 2909 vs 2901 pairs.',
         resolution='Canonical recipe (a2/a4) gives 13.75% over 2887 pairs. Same '
                    'quantity; ~0.1pp. Headline "~13% vs ~37%" unaffected.',
         severity='cosmetic'),
    dict(id='D2', area='what the % summarizes',
         finding='FINDINGS presents "37% vs 13%" without stating the unit.',
         cause='Pooled over all PAIR-YEAR observations (directed zone pair x year).',
         resolution='Documented: these are pair-year observations, not trips/years. '
                    'Equal-year summary (a4) gives 36.6% vs 15.1% — same conclusion.',
         severity='clarity'),
    dict(id='D3', area='Lenox Hill example year mislabeled',
         finding='FINDINGS text says the Lenox Hill +219% example is "2025".',
         cause='Documentation error; selected_examples.json shows year=2023.',
         resolution='Verified the example is 2023 (marathon 14.88 min, n=113; comp '
                    '4.66 min over 3 post-race Sundays; +219%). Corrected to 2023.',
         severity='factual_label'),
    dict(id='D4', area='Lenox Hill controls are post-race',
         finding='The +219% baseline uses Nov 12/19/26 2023 — all AFTER the race.',
         cause='For every year the marathon is the FIRST Sunday, so all same-month '
               'controls are later; only 2025 has pre-race (Oct) controls.',
         resolution='Flagged: fine for retrospective diagnosis, invalid as an '
                    'operational pre-race baseline.',
         severity='design'),
    dict(id='D5', area='example selection effect',
         finding='Original "honest" examples still picked the MAX-% course pair.',
         cause='sorted(dur_diff_pct) then took iloc[-1] = most extreme slowdown.',
         resolution='Re-selected by p90/p50/p10 percentile with a >=2-min baseline '
                    'floor (a6) -> modest, representative examples.',
         severity='selection_bias'),
    dict(id='D6', area='2012 placebo overclaim',
         finding='FINDINGS: "placebo check confirms ... speedup is not marathon-driven".',
         cause='2012 (Hurricane Sandy) is a DISRUPTED year, not a clean placebo; '
               '2020 (COVID) is not a clean ordinary control.',
         resolution='Removed the confirmatory claim. 2012/2020 reported separately '
                    'as disrupted cases; they neither confirm nor refute the pattern.',
         severity='interpretation'),
    dict(id='D7', area='day-clustered CI design',
         finding='Original "day-clustered" CI resampled YEARS only, then took the '
                 'median over pooled pair rows; it did not resample control days '
                 'and reused each year block wholesale.',
         cause='Bootstrap drew years with replacement but not control days; pair-'
               'level medians still pair-weighted.',
         resolution='Added a true two-stage bootstrap (a5): resample years, then '
                    'resample CONTROL DAYS within year, rebuild baselines. Equal-year '
                    'point -5.89%, CI [-7.69, -4.30] (vs original [-7.31, -4.23]).',
         severity='method'),
    dict(id='D8', area='exposure = 2026 course on all years',
         finding='2026 course applied to 2009-2025 as if historical geometry.',
         cause='Only 2025/2026 machine-readable geometry exists.',
         resolution='Tested stability vs the reconstructed 2025 route (a3): 0 zones '
                    'flip the binary course flag; only 2 Bronx zones shift one '
                    'distance bucket. Exposure labelled approximate but stable.',
         severity='design'),
]

sources = dict(
    race_dates=dict(
        status='VERIFIED (cancellations) + CONSISTENCY-CHECKED (dates)',
        method=('(1) Deterministic consistency check vs first-Sunday-of-November rule: '
                'all 15 supplied dates match and are Sundays. (2) Independent source: '
                'Wikipedia "List of winners of the New York City Marathon" (fetched) '
                'confirms a held race with a named winner for every year 2009-2011, '
                '2013-2019, 2021-2025.'),
        cancellations_verified=dict(
            y2012='CONFIRMED canceled due to Hurricane Sandy (Wikipedia winners list + '
                  'The Independent, 2012-11-03).',
            y2020='REFINED: the in-person race did NOT occur; the open division was a '
                  'VIRTUAL event and the wheelchair division was cancelled, due to '
                  'COVID-19 (Wikipedia winners list + USA Today, 2020-10-29). So 2020 '
                  'has no in-person NYC marathon traffic effect to detect.'),
        residual=('Exact calendar DAY of each held race not line-item verified against '
                  'NYRR per-year pages; first-Sunday rule + winners list make the '
                  'supplied dates highly reliable. Treated as verified for cancellations, '
                  'strongly supported for exact dates.')),
    distance_unit=dict(
        status='SUPPORTED, DOC NOT FETCHED',
        method=('TLC Yellow data dictionary defines trip_distance as miles; the PDF '
                'was not machine-fetchable here. Empirical implied speed 9-11 mph is '
                'CONSISTENT with miles but does not by itself prove the unit.'),
        conclusion='miles = supported by documentation convention + plausibility; not '
                   'independently re-verified from the PDF in this environment.'),
    prezone_ids=dict(
        status='UNRESOLVED PROVENANCE',
        finding='2011-2015 files already carry PULocationID/DOLocationID (1-265).',
        note=('TLC switched the public feed to zone IDs ~mid-2016; pre-2016 IDs here '
              'were therefore derived from coordinates at some point, but the EXACT '
              'conversion method/provenance is NOT documented in available files. '
              'Labelled origin UNRESOLVED rather than asserting how it was done.')),
)

(OUT / 'discrepancy_log.json').write_text(json.dumps(
    dict(discrepancies=log, source_verification=sources), indent=2))
print('discrepancies logged:', len(log))
for d in log:
    print(f"  {d['id']} [{d['severity']}] {d['area']}")
print('\nsource verification:')
for k, v in sources.items():
    print(f"  {k}: {v['status']}")
