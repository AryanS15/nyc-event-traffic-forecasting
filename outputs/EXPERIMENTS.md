# Forecasting experiment folders

- `cbma/`: pre-existing repository materials; unchanged.
- `event_forecasting/`: CatBoost/boosted-tree scripts, source metadata,
  preparation audits, immutable split examples, models, predictions and results.
- `linear_svr_experiment/`: separate linear SVR scripts, pipelines, validation
  trials, predictions, coefficients and matched baseline comparison results.

Original local experiment directories were copied, not moved or overwritten.
Each experiment's README explains findings, assumptions and limitations.
The copied tree run includes its simple CBMA baseline; that baseline was not
validated as identical to this repository's pre-existing `cbma/` workflow.

Two artifacts exceed GitHub's individual-file size limit. Restore their exact
bytes after cloning:

```sh
python3 outputs/restore_experiment_parts.py
```

The script checks SHA-256 and sizes recorded in `experiment_parts.json`.
Restored files are ignored by Git; tracked `.partNNN` files remain available.
All other artifacts are below the limit. Python environments and caches are
excluded. No raw 3.7 GB traffic dataset is included.

Create an environment and install the corresponding requirements. To rerun
SVR using the saved tree examples, run from this repository's root:

```sh
python outputs/restore_experiment_parts.py
python outputs/linear_svr_experiment/run.py
python outputs/linear_svr_experiment/diagnostics.py
```

`python outputs/event_forecasting/train.py --cached` retrains tree models using
the restored examples. Full preparation additionally expects original daily
traffic CSVs in `outputs/raw_data/` and the event CSV directly in `outputs/`;
these input datasets are not distributed in these output folders. The original
READMEs retain their original local `PA_2026` commands; use the paths above for
this repository layout.
