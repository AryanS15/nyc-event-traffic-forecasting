# HANDOFF — taxi-marathon exploratory analysis

Separate study under `outputs/taxi_marathon/`. Prior road-speed project results
(CBMA, CatBoost, XGBoost, SVR, historical analogue, final_results_audit) are
untouched. Nothing committed or pushed. No forecasting model trained.

## Inputs (in ~/Downloads; sha256 in results/input_manifest.json)
- `yellow_tripdata_YYYY-11.parquet` 2009–2025, `yellow_tripdata_2025-10.parquet`,
  `taxi_zone_lookup.csv`, `taxi_zones.zip`.
- Course geometry reused read-only:
  `outputs/cbma/marathon_analogue/route_2026_verified.geojson` (official NYRR
  KML, 42.37 km). `yellow_tripdata_2026-08.parquet` deliberately excluded.

## Run order (all memory-efficient; stream row groups; no combined CSV)
```sh
cd outputs/taxi_marathon/scripts
python3 01_dates_provenance.py        # verify marathon dates (first Sunday Nov)
python3 02_inventory_audit.py         # per-file schema/quality audit (~3 min)
python3 03_zone_exposure.py           # zones vs official course
python3 04_harmonize_clean.py         # Sunday extracts, common schema (~3 min)
python3 05_compare.py                 # per-year marathon vs comparison Sundays (~4 min)
python3 06_exposure_and_examples.py   # exposure contrast, placebo, examples (~2 min)
python3 07_plots_maps.py              # map + plots
python3 08_sensitivity.py             # threshold sensitivity + day-clustered CI (~2 min)
python3 09_manifest.py                # input manifest + sha256
```
`config.py` holds shared paths, marathon dates, schema families, windows,
thresholds.

## Outputs (results/ and figures/)
- marathon_dates_provenance.json, input_manifest.json
- inventory_audit.json, inventory_summary.json (schema/quality audit)
- cleaning_counts.json (exclusion reconciliation)
- sundays_YYYY-MM.parquet (harmonized Sunday extracts — intermediate)
- zone_exposure.csv/.json (zone-matching)
- comparison_pairs.csv, per_year_coverage.csv (per-year comparison tables)
- exposure_contrast.csv, placebo_cancelled_years.csv,
  sensitivity_min_support.csv, day_clustered_uncertainty.json
- selected_examples.json
- figures/: zone_exposure_map.png, per_year_duration_diff.png,
  exposure_contrast.png, example_pairs_map.png
- FINDINGS.md (report), HANDOFF_taxi.md (this file)

## Headline (see FINDINGS.md)
Comparable taxi journeys are, net, slightly FASTER on Marathon Sunday with
~unchanged distance and roughly flat trip counts — a citywide first-Sunday-of-
November speedup confirmed by the 2012 placebo. The marathon's real signal is
LOCAL: course-exposed zone pairs are slower far more often (~37% vs ~13%) with
some large localized slowdowns. Consistent across 2009–2025; robust to support
thresholds. Enough to justify modeling COURSE-EXPOSED pairs only, after
obtaining official closure times; not a general all-pairs delay model.

## Key cautions for next session
- Marathon Sunday == DST fall-back day every year; keep excluding the ambiguous
  01:00 hour from durations.
- Completed-trip distance/duration are post-hoc; never leak into an advance
  forecast.
- Zone pairs = endpoints, not routes; 2026 course applied to all years; no
  official closure schedule yet; comparison Sundays not screened for holidays.
- 2020 is a pandemic anomaly, not a usable control.
