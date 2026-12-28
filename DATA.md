# Data & large-artifact manifest

The git repo holds code, configs, fitted models, small metrics/plots, and reports.
Large or third-party data is kept OUT of git on purpose. This file records what
is excluded, where to get it, and how to regenerate it.

## Not in git — and why

### Raw inputs (do NOT redistribute; re-fetch from source)
- `data_set/` — ~247 MB of NYC Open Data: daily traffic-speed CSVs
  (resource `i4gi-tjb9`), the permitted-events CSV, and map-reference sources
  (`c5vm-g2dk`, `enfh-gkve`, `qnem-b8re`). These are third-party public data.
  Re-download with the documented scripts/URLs (see README.md, HANDOFF.md,
  and `outputs/cbma/geocoding/summary.json`). Do not publish as our own dataset.

### Derived intermediates (reproducible by the committed scripts)
Large outputs the scripts regenerate; packaged in
`dist/pa_project_derived_artifacts.zip` for convenience (see below), NOT tracked
in git:
- `outputs/cbma/modeling/` forecast examples + predictions (`*.csv.gz`, ~215 MB)
- `outputs/cbma/raw_preparation/road_time_provisional.csv.gz` (~42 MB)
- `outputs/cbma/halloween/`, `outputs/cbma/marathon_analogue/`,
  `outputs/cbma/marathon_feasibility/` intermediates
- `outputs/tree_models_xgb/results/predictions.parquet` (~36 MB)
- `outputs/event_forecasting/results/examples.parquet` (~121 MB) — already
  restorable from tracked `.partNNN` via `python3 outputs/restore_experiment_parts.py`

## Convenience bundle

- `dist/pa_project_derived_artifacts.zip` — 274 MB, 98 derived files, **excludes
  raw `data_set/`**. sha256: `928dc3a4160c128b219ec4fe0281bbddd7a642777b0236e2ae19686d729e4ebe`.
- Too large for a normal git file (GitHub 100 MB limit). Host it as a
  **GitHub Release asset** (≤2 GB), NYU Google Drive/OneDrive, or Zenodo (DOI),
  then record the link here.
- **Hosted as a GitHub Release asset:**
  https://github.com/sulabhmittal/PA_Project/releases/tag/derived-artifacts-v1
  (tag `derived-artifacts-v1`, asset `pa_project_derived_artifacts.zip`,
  287,823,938 bytes). Download + verify:
  ```sh
  gh release download derived-artifacts-v1 --repo sulabhmittal/PA_Project
  shasum -a 256 pa_project_derived_artifacts.zip   # expect 928dc3a4...e9e4ebe
  unzip pa_project_derived_artifacts.zip           # restores outputs/... derived files
  ```

## Will things run without these?

Yes. Cloning the repo gives scripts, configs, fitted models
(`event_forecasting/results/*.cbm`, `tree_models_xgb/results/*.json`), metrics,
plots, and reports. To predict with existing models you need only the models.
To rebuild features/examples from scratch you additionally fetch raw `data_set/`
(documented) and run the pipeline scripts. Nothing is broken by the exclusions —
the project is reproducible-by-script by design.
