# Running and handing off the build

## Public and research builds

Run `python -m doit` after completing the README setup to build the PDF,
ChartBook site and tests from the committed outputs under `_output/`.

Run `python -m doit research` to check local inputs and rebuild the
Schedule 13D parsing, links, transactions, labels and evaluation, the
preliminary BFKR chart, and the data inventory and build summary.
Acquisition is available through explicit tasks. The original paper files,
licensed source data, replication ZIP and local reference images stay outside
Git. Paths below assume the default `DATA_DIR=_data`.

The research task requires:

| Local input | Required scope |
|---|---|
| `_data/wrds/crsp_daily/YYYY.parquet` and matching `.json` | Every year 2004–2019 |
| `_data/wrds/sec_13d_filings/YYYY.parquet` and matching `.json` | Every year 2005–2019 |
| `_data/wrds/crsp_names`, `crsp_market`, `sec_cusip_links`, `compustat_earnings`, `crsp_compustat_links` | Each `.parquet` and matching `.json` pair |
| `_data/public/iti_original_through_2019/` | Manifest and all partitions for 2004–2019 |
| `_data/public/InformationTradingVolatility_DataFile.csv` | BFKR public source CSV |

Preflight checks validate completed Parquet footers, manifest row counts and
the expected file years. Partial `.part` files do not count.
Set `DATA_DIR` in `.env` to use an absolute path or a path relative to the
repository. The BFKR preview can also run separately with its own inputs:

```bash
python -m doit bfkr_preview
```

## First-time setup / professor handoff

1. Install Python 3.13 and dependencies as described in the README.
2. Supply the required local data in the paths above. A permitted data handoff
   must include each WRDS `.json` sidecar and the ITI preparation manifest, not
   just the Parquet files. Do not redistribute licensed data without permission.
3. Run `python -m doit preflight` to verify the handoff, then `python -m doit research`.
4. Inspect `_output/build_summary.md` and the validation reports; share those
   reports with the code, subject to the applicable data restrictions.

If collecting rather than transferring permitted inputs, explicitly request:

```bash
python -m doit fetch_public
python -m doit prepare_public
# Configure your own WRDS username, libpq credentials and product access first:
python -m doit collect_wrds
python -m doit research
```

`fetch_public` downloads public archives and the BFKR CSV (roughly 1.5 GB total,
skipping valid saved sources). `prepare_public` rebuilds the scoped public
outputs from those archives. These are explicit setup tasks, not automatic
dependencies of the research build. Original archives need not be
included in a data handoff if the required prepared data are already supplied.

`collect_wrds` requests all currently implemented source groups, including some
inputs for analyses not yet implemented. It skips completed WRDS Parquet/JSON
pairs, restarts unfinished years and checks all expected extracts after
collection; a source failure must not appear as a successful acquisition task.
It requires network access and the user's own WRDS product subscriptions.

## Checks without research data

```bash
python -m doit list
python -m doit check
```

The check task runs synthetic unit/build tests; it does not fetch data. If local
filing extracts exist, the existing audit test also evaluates them. CI uses this
path because GitHub Actions has neither licensed inputs nor WRDS credentials.

## Models and exhibits

With complete local inputs, these tasks rebuild the analyses used in the report.
The supplemental TAQ collection uses WRDS and has its own [acquisition guide](ml_model.md).

```bash
python -m doit iti_collect
python -m doit iti_features iti_train iti_score iti_compare
python -m doit iti_figures tables iti_train_groups table3 tables_report
python -m doit figure4 figure4_diagnose insider_labels short_labels iid_features iti_train_reduced table9 replication
python -m doit replication_notebook
python -m doit
```

The last command regenerates the report and site from the rebuilt artifacts.
Use `python -m doit list` to find the task for an individual output.
