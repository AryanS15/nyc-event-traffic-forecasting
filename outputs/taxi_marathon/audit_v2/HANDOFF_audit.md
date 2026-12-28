# HANDOFF — taxi-marathon audit v2

Audit/correction of the original `outputs/taxi_marathon/` study. Original files,
scripts, tables and all prior DOT/CBMA/CatBoost/XGBoost/SVR results are
UNTOUCHED. Everything here is additive under `audit_v2/`. No models trained;
nothing committed or pushed.

## Inputs (read-only)
- Harmonized Sunday extracts from the original study:
  `outputs/taxi_marathon/results/sundays_*.parquet` (2009–2025 Nov + 2025-10).
- `outputs/taxi_marathon/results/zone_exposure.csv` (2026-route exposure).
- Course geometries: `outputs/cbma/marathon_analogue/route_2026_verified.geojson`
  (official KML) and `route_2025.geojson` (2025 reconstruction).
- `~/Downloads/taxi_zones.zip`, `~/Downloads/taxi_zone_lookup.csv`.

## Reproduce (run in order)
```sh
cd outputs/taxi_marathon/audit_v2/scripts
python3 a1_dst_and_cleaning_audit.py     # DST + cleaning reconciliation
python3 a2_canonical_compare.py          # canonical per-pair comparison (~2 min)
python3 a3_exposure_stability.py         # exposure under 2025 vs 2026 routes
python3 a4_effects_uncertainty.py        # per-year, equal-year vs pooled, 2-stage boot, 13-vs-14 reconcile
python3 a5_controlday_and_2025.py        # control-day inventory, 2025 3-way, control-day bootstrap (~2 min)
python3 a6_examples.py                   # Lenox Hill deep-dive + re-selected examples
python3 a7_discrepancy_log.py            # discrepancy log + source verification
python3 a8_plots.py                      # updated plots
```

## Outputs (audit_v2/results/)
- dst_cleaning_reconciliation.csv, dst_verdict.json
- canonical_pairs.parquet (one row per pair×year×window×comp_set)
- exposure_two_routes.csv, exposure_stability_summary.json
- per_year_corrected.csv, weighting_summary.csv
- discrepancy_reconciliation.json, hierarchical_uncertainty.json
- control_day_inventory.csv, comparison_2025_threeway.csv, controlday_bootstrap.json
- lenox_hill_deepdive.json, lenox_hill_sensitivity.json, examples_reselected.json
- discrepancy_log.json  (8 discrepancies D1–D8 + source verification)
audit_v2/figures/: exposed_contrast_by_year.png, per_year_duration_corrected.png,
weighting_equal_vs_pooled.png
Report: audit_v2/AUDIT_AND_CORRECTED_FINDINGS.md

## Headline corrections
- Original headlines REPRODUCE (−3–10% net speedup; exposed ~37% vs ~14% slower;
  ~flat distance; exposed>non-exposed every year; Lenox Hill effect real).
- 2012/2020 are DISRUPTED cases, not placebos — removed the "confirms not
  marathon-driven" claim.
- Day-clustered CI replaced with a 2-stage (years→control-days) bootstrap:
  course-exposed equal-year −5.9%, 95% CI [−7.7, −4.3] (wider than original).
- 13% vs 14% = pair-set eligibility handling (~0.1 pp); canonical 13.75%.
  Percentages summarize PAIR-YEAR observations.
- Lenox Hill +219% example is 2023 (text mislabeled 2025); controls are
  post-race; it was outcome-selected. Added percentile-based balanced examples.
- Dates/cancellations VERIFIED via Wikipedia winners list (2012 Sandy; 2020
  virtual/COVID). Distance=miles supported but PDF not fetched. Pre-2016 zone-ID
  provenance UNRESOLVED.
- Exposure stability: 0 zones flip course flag between 2025/2026 routes (2 Bronx
  zones shift one bucket) — Bronx reroute immaterial at zone level, now verified.

## Still missing (for a leakage-safe advance forecast)
Year-specific course geometry + DOT closure times; genuine pre-race baselines for
pre-2025 years; Thanksgiving/weather screening; finer-than-zone endpoints.
Completed-trip distance/duration must NOT be advance-forecast inputs.
```
