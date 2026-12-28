# HANDOFF — october_controls_v3 (pre-race controls)

Separate experiment under `outputs/taxi_marathon/october_controls_v3/`. Reuses
the audited cleaning/matching from the original study + audit_v2. Original study,
audit_v2, and all prior DOT/CBMA/CatBoost/XGBoost/SVR results UNTOUCHED. No models
trained; nothing committed or pushed.

## Inputs (read-only)
- October files: `~/Downloads/yellow_tripdata_YYYY-10.parquet`, 2009–2025 (all 17).
- Race-day cells reuse audited November extracts:
  `outputs/taxi_marathon/results/sundays_YYYY-11.parquet`.
- Exposure: `outputs/taxi_marathon/results/zone_exposure.csv` (audited 2026 route).
- Courses: `outputs/cbma/marathon_analogue/route_2026_verified.geojson`,
  `route_2025.geojson`. Zones: `~/Downloads/taxi_zones.zip`, lookup csv.

## Reproduce (in order)
```sh
cd outputs/taxi_marathon/october_controls_v3/scripts
python3 v1_inventory.py             # hashes, schemas, dates, row counts (~2 min, hashing)
python3 v2_harmonize_october.py     # clean October Sundays -> sundays_oct_YYYY-10.parquet (~3 min)
python3 v3_controls.py              # 4 most-recent pre-race Oct Sundays per year
python3 v4_compare.py               # race vs Oct-control pair table (~1 min)
python3 v5_effects_compare_audit.py # exposure contrast, equal-year/pooled, common-sample vs v2, boot (~2 min)
python3 v6_examples.py              # Lenox Hill (Oct controls) + balanced re-selection
python3 v7_plots.py                 # plots
```
`cfg.py` holds paths, verified marathon dates, schema families, windows,
thresholds, N_CONTROLS=4.

## Outputs (results/)
- input_manifest.json, october_inventory.json
- october_cleaning_counts.json
- control_date_inventory.csv, retained_controls_by_year.csv
- october_pairs.parquet, october_pairs_disrupted.parquet (2012/2020 separate)
- october_per_year_coverage.csv, october_per_year_bygroup.csv, october_summary.csv
- october_exposure_contrast.csv, october_sensitivity.csv
- common_sample_oct_vs_v2.parquet, common_sample_summary.json
- october_hierarchical_uncertainty.json
- lenox_hill_october.json, examples_october_reselected.json
figures/: exposed_by_year_october.png, common_oct_vs_nov.png, per_year_duration_october.png
Report: FINDINGS_october_controls.md

## Headline
All 15 held years now have 4 PRE-RACE October controls. All audit_v2 findings
survive: shorter marathon-day durations (−8% pooled), course-exposed longer more
often (36% vs 13%, every year), Lenox Hill 2023 +227% with Oct controls, ~flat
distance. Baseline choice (pre vs post-race) moves the COMMON-pair median only
-0.27 pp (Jaccard 0.94), so results are not an artifact of post-race baselines.
Course-exposed equal-year duration diff -7.1%, 95% CI [-9.05, -5.24] (resample
years -> control days).

## Cautions for next session
- "Shorter," not "faster" (no speed measure; endpoint/selection effects possible).
- Exposure is approximate for pre-2025 years (only 2025/2026 geometry verified).
- 2012/2020 are disrupted (no in-person race), reported separately, never pooled.
- Prediction-time boundary: completed-trip duration & driven distance are
  post-trip; never advance-forecast inputs. Do not tune on a proposed held-out
  year during exploration.
```
