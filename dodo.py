"""Build the public submission from a clean clone and expose licensed research tasks."""

import sys
from shutil import move
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from settings import (DATA_DIR, END_DATE, START_DATE, THIRTEEN_D_DIR, UPDATE_END_DATE,
                      UPDATE_WARMUP_START_DATE, WARMUP_START_DATE)

DOIT_CONFIG = {
    "backend": "sqlite3",
    "dep_file": ".doit-db.sqlite",
    "default_tasks": ["submission"],
}


def task_config():
    """Create local data and output directories."""
    output_dir = Path("_output")

    def create_directories():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)

    return {
        "actions": [create_directories],
        "targets": [DATA_DIR, output_dir],
        "file_dep": ["src/settings.py"],
    }


# Research tasks require licensed local WRDS extracts. CI uses `doit check`.
# Explicit inputs prevent missing years from disappearing from glob dependencies.
THIRTEEN_D = THIRTEEN_D_DIR
WRDS = DATA_DIR / "wrds"
SEC_13D_TEXT = [WRDS / "sec_13d_filings" / f"{year}.parquet" for year in range(START_DATE.year, END_DATE.year + 1)]
RESEARCH_YEARS = range(WARMUP_START_DATE.year, END_DATE.year + 1)
CRSP_DAILY = [WRDS / "crsp_daily" / f"{year}.parquet" for year in RESEARCH_YEARS]
INTRADAY_INDICATORS = [WRDS / "intraday_indicators" / f"{year}.parquet" for year in RESEARCH_YEARS]
CRSP_TAQ_LINKS = [WRDS / "crsp_taq_links" / f"{year}.parquet" for year in RESEARCH_YEARS]
FF4 = DATA_DIR / "public/ff4_daily_2004_2019.parquet"
ITI = DATA_DIR / "public/iti_original_through_2019"
ITI_PARTS = sorted(str(p) for p in ITI.glob("year=*/*.parquet"))
SETTINGS_DEPS = ["src/settings.py"]


def python_action(script, *args):
    """Use the same interpreter as doit, including virtualenv/Windows paths."""
    return [sys.executable, script, *args]


def task_preflight():
    """Check completed input years; fail with acquisition instructions if missing."""
    return {"actions": [python_action("src/build_checks.py")],
            "task_dep": ["config"], "uptodate": [False]}


def task_13d_inputs():
    """Require complete 2004-2019 CRSP, 2005-2019 filings and original ITI."""
    return {"actions": [python_action("src/build_checks.py", "--component", "13d")],
            "task_dep": ["config"], "uptodate": [False]}


def task_bfkr_inputs():
    """Check local news, earnings, historical links and 2005-2015 original ITI."""
    return {"actions": [python_action("src/build_checks.py", "--component", "bfkr")],
            "task_dep": ["config"], "uptodate": [False]}


def task_tests():
    """Run project tests without requiring licensed data."""
    return {"actions": [[sys.executable, "-m", "pytest", "-q"]], "uptodate": [False]}


def task_check():
    """Credential-free code checks; suitable for a new clone or CI."""
    return {"actions": None, "task_dep": ["tests"]}


def task_data_status():
    """Refresh the local completed-data inventory."""
    return {"actions": [python_action("src/data_status.py")],
            "task_dep": ["config"], "uptodate": [False],
            "targets": ["_output/data_acquisition_status.md"]}


def task_research():
    """Build and validate the 13D labels and preliminary BFKR analysis from raw inputs."""
    return {"actions": None,
            "task_dep": ["preflight", "tests", "13d_validation", "13d_extraction_eval",
                         "bfkr_preview", "data_status", "build_summary"]}


def task_fetch_public():
    """Explicit network task: download public archives and BFKR CSV (about 1.5 GB)."""
    return {"actions": [python_action("src/download_public_data.py")],
            "file_dep": ["src/download_public_data.py"], "task_dep": ["config"],
            # No producer targets: research builds must never pull this network
            # task implicitly through a raw-data file dependency.
            "uptodate": [False]}


def task_prepare_public():
    """Prepare local public archives; fetch_public must be requested separately."""
    from download_public_data import SOURCES

    optional_zip = Path("Replication Code-20220087.zip")
    return {"actions": [python_action("src/prepare_public_data.py", "--force")],
            "task_dep": ["config"],
            "file_dep": ["src/prepare_public_data.py",
                         *[(DATA_DIR / "public") / name for name in SOURCES if name.endswith(".zip")],
                         *([optional_zip] if optional_zip.exists() else [])],
            # Explicit preparation only; a data-only handoff need not include
            # the original multi-GB archives to rebuild research outputs.
            "uptodate": [False]}


def task_collect_wrds():
    """Explicit network task: resume licensed WRDS collection with your own access."""
    return {"actions": [python_action("src/collect_wrds.py", "core", "indicators", "lending", "links",
                                      "--start-year", "2004", "--end-year", "2019"),
                        python_action("src/collect_wrds.py", "sec", "--start-year", "2005", "--end-year", "2019"),
                        python_action("src/build_checks.py", "--component", "wrds")],
            "task_dep": ["config"], "uptodate": [False]}


def task_build_summary():
    """Write a summary of built outputs and unimplemented screenshot targets."""
    return {"actions": [python_action("src/build_summary.py")],
            "task_dep": ["13d_validation", "13d_extraction_eval", "bfkr_preview", "data_status"],
            "file_dep": ["src/build_summary.py", "_output/13d_label_validation.md",
                         "_output/13d_extraction_eval_audit.md", "_output/13d_extraction_eval_holdout.md",
                         "_output/figure_04c_preview.json", "_output/data_acquisition_status.md"],
            "targets": ["_output/build_summary.md"]}


def task_13d_filings():
    """Parse header, cover-page CUSIP and Item 5 location for every original SC 13D."""
    return {
        "actions": [python_action('src/parse_13d_filings.py')],
        "file_dep": ["src/parse_13d_filings.py", "src/schema_13d.py", *SEC_13D_TEXT, *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [THIRTEEN_D / "filings.parquet"],
    }


def task_13d_links():
    """Link filings to CRSP PERMNOs (CUSIP first, then CIK), with a name check."""
    return {
        "actions": [python_action('src/link_13d_crsp.py')],
        "file_dep": ["src/link_13d_crsp.py", THIRTEEN_D / "filings.parquet",
                     WRDS / "crsp_names.parquet", WRDS / "sec_cusip_links.parquet", *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [THIRTEEN_D / "filing_links.parquet"],
    }


def task_13d_transactions():
    """Extract disclosed transactions from Item 5(c), schedules and exhibits."""
    return {
        "actions": [python_action('src/extract_13d_transactions.py')],
        "file_dep": ["src/extract_13d_transactions.py", "src/parse_13d_filings.py", "src/schema_13d.py",
                     *SEC_13D_TEXT, *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [THIRTEEN_D / "transactions.parquet", THIRTEEN_D / "extraction_log.parquet"],
    }


def task_13d_extraction_eval():
    """Score the extractor on the hand-audited tuning and holdout samples."""
    return {
        "actions": [python_action('src/evaluate_13d_extraction.py'),
                    python_action('src/evaluate_13d_extraction.py', '--holdout')],
        "file_dep": ["src/evaluate_13d_extraction.py", "src/extract_13d_transactions.py",
                     "data_manual/13d_audit/audit_transactions.csv",
                     "data_manual/13d_audit/holdout_transactions.csv",
                     "data_manual/13d_audit/audit_filings.csv", "data_manual/13d_audit/holdout_filings.csv",
                     "src/parse_13d_filings.py", "src/schema_13d.py", *SEC_13D_TEXT, *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [Path("_output/13d_extraction_eval_audit.md"),
                    Path("_output/13d_extraction_eval_holdout.md"),
                    Path("_output/13d_extraction_eval_audit_by_filing.csv"),
                    Path("_output/13d_extraction_eval_holdout_by_filing.csv")],
    }


def task_13d_authors_windows():
    """Recover the authors' 13D training windows from blanks in the posted ITI file."""
    return {
        "actions": [python_action('src/authors_13d_windows.py')],
        "file_dep": ["src/authors_13d_windows.py",
                     ITI / "manifest.json", *ITI_PARTS, *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [THIRTEEN_D / "authors_windows.parquet"],
    }


def task_13d_labels():
    """Apply event screens and build daily trade-day labels (authors' layout)."""
    return {
        "actions": [python_action('src/build_13d_labels.py')],
        "file_dep": ["src/build_13d_labels.py", "src/screen_13d.py", "src/schema_13d.py",
                     THIRTEEN_D / "filings.parquet", THIRTEEN_D / "filing_links.parquet",
                     THIRTEEN_D / "transactions.parquet", THIRTEEN_D / "authors_windows.parquet",
                     *CRSP_DAILY, "src/link_13d_crsp.py", WRDS / "crsp_names.parquet", *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [THIRTEEN_D / "events.parquet", THIRTEEN_D / "labels_daily.parquet"],
    }


def task_13d_validation():
    """Compare rebuilt labels with the paper's published statistics."""
    return {
        "actions": [python_action('src/validate_13d_labels.py')],
        "file_dep": ["src/validate_13d_labels.py", THIRTEEN_D / "events.parquet",
                     THIRTEEN_D / "labels_daily.parquet", THIRTEEN_D / "authors_windows.parquet",
                     "src/screen_13d.py", WRDS / "crsp_market.parquet", *CRSP_DAILY,
                     ITI / "manifest.json", *ITI_PARTS, *SETTINGS_DEPS],
        "task_dep": ["13d_inputs"],
        "targets": [Path("_output/13d_label_validation.md"), Path("_output/13d_filing_car.png")],
    }


def task_bfkr_news():
    """Link the public BFKR news CSV and prepare raw-date earnings diagnostics."""
    return {
        "actions": [python_action('src/prepare_bfkr_news.py')],
        "file_dep": ["src/prepare_bfkr_news.py",
                     DATA_DIR / "public/InformationTradingVolatility_DataFile.csv",
                     WRDS / "crsp_names.parquet", WRDS / "compustat_earnings.parquet",
                     WRDS / "crsp_compustat_links.parquet"],
        "task_dep": ["bfkr_inputs"],
        "targets": [DATA_DIR / "derived/bfkr/news_daily.parquet",
                    DATA_DIR / "derived/bfkr/news_link_audit.parquet",
                    DATA_DIR / "derived/bfkr/earnings_unadjusted.parquet",
                    DATA_DIR / "derived/bfkr/manifest.json", "_output/bfkr_preparation.md"],
    }


def task_bfkr_preview():
    """Preliminary Figure 4(c), with raw earnings dates and incomplete sample screens."""
    return {
        "actions": [python_action('src/analyze_bfkr_news.py', '--preview')],
        "file_dep": ["src/analyze_bfkr_news.py", DATA_DIR / "derived/bfkr/news_daily.parquet",
                     DATA_DIR / "derived/bfkr/earnings_unadjusted.parquet", WRDS / "crsp_market.parquet",
                     ITI / "manifest.json", *ITI_PARTS],
        "task_dep": ["bfkr_inputs"],
        "targets": ["_output/figure_04c_preview.png", "_output/figure_04c_preview.csv",
                    "_output/figure_04c_preview.md", "_output/figure_04c_preview.json",
                    DATA_DIR / "derived/bfkr/figure_04c_preview_sample.parquet"],
    }


## Replication exhibits from the posted ITI file. Not default tasks (need local WRDS data).
PANEL = DATA_DIR / "derived/panel"
REPLICATION = Path("_output/replication")


def task_panel():
    """Build the daily and weekly stock panels (CRSP, TAQ indicators, posted ITI, annual PIN)."""
    return {
        "actions": [python_action("src/build_panel.py")],
        "file_dep": ["src/build_panel.py", "src/paper_values.py", *SETTINGS_DEPS,
                     *CRSP_DAILY, WRDS / "crsp_names.parquet", WRDS / "crsp_delistings.parquet",
                     *INTRADAY_INDICATORS, *CRSP_TAQ_LINKS, ITI / "manifest.json", *ITI_PARTS,
                     DATA_DIR / "public/pin_brown_annual_2004_2010.parquet", FF4],
        "targets": [PANEL / "daily.parquet", PANEL / "weekly.parquet"],
    }


def task_replication():
    """Replicate Tables 5, 10 (both panels), 11 and Figure IA.5."""
    return {
        "actions": [python_action("src/replicate_exhibits.py")],
        "file_dep": ["src/replicate_exhibits.py", "src/regress.py", "src/paper_values.py",
                     PANEL / "daily.parquet", PANEL / "weekly.parquet", REDUCED / "scores_manifest.json",
                     FF4, WRDS / "sdc_ma.parquet", *SETTINGS_DEPS],
        "targets": [REPLICATION / f for f in ["table10.csv", "table10b.csv", "table11.csv", "table5.csv",
                                              "figureIA5.csv", "figureIA5.png"]],
    }


# Post-publication update (2020-2024). Not default tasks: needs CRSP daily for
# the update years in DATA_DIR and the public archives from fetch_public.
UPDATE_YEARS = range(UPDATE_WARMUP_START_DATE.year, UPDATE_END_DATE.year + 1)
UPDATE_PANEL = DATA_DIR / "derived/panel_update"
UPDATE_ITI = DATA_DIR / "public/iti_extended_update"
UPDATE_FF4 = DATA_DIR / "public/ff4_daily_update.parquet"
UPDATE_OUT = Path("_output/update")
UPDATE_OUTPUTS = [UPDATE_OUT / f for f in ["table11.csv", "table11_comparison.csv", "hl_by_year.csv",
                                           "hl_by_year.png", "summary.json"]]


def task_update_public():
    """Prepare the authors' extended ITI vintage and factors through the update end date."""
    return {
        "actions": [python_action("src/prepare_public_data.py", "--update", "--force")],
        "file_dep": ["src/prepare_public_data.py", *SETTINGS_DEPS,
                     DATA_DIR / "public/ITIs_extended_1993_2024.zip",
                     DATA_DIR / "public/F-F_Research_Data_Factors_daily_CSV.zip",
                     DATA_DIR / "public/F-F_Momentum_Factor_daily_CSV.zip"],
        "targets": [UPDATE_ITI / "manifest.json", UPDATE_FF4],
    }


def task_update_panel():
    """Build the 2019-2024 daily and weekly panels from CRSP and the extended ITI vintage."""
    return {
        "actions": [python_action("src/build_panel.py", "--update")],
        "file_dep": ["src/build_panel.py", "src/paper_values.py", *SETTINGS_DEPS,
                     *[WRDS / "crsp_daily" / f"{y}.parquet" for y in UPDATE_YEARS],
                     WRDS / "crsp_names.parquet", WRDS / "crsp_delistings.parquet",
                     UPDATE_ITI / "manifest.json", UPDATE_FF4],
        "targets": [UPDATE_PANEL / "daily.parquet", UPDATE_PANEL / "weekly.parquet"],
    }


def task_update():
    """Rerun Table 11 on 2020-2024 and compare it with the paper and the replication."""
    return {
        "actions": [python_action("src/update_exhibits.py")],
        "file_dep": ["src/update_exhibits.py", "src/replicate_exhibits.py", "src/regress.py",
                     "src/paper_values.py", *SETTINGS_DEPS, UPDATE_PANEL / "weekly.parquet", UPDATE_FF4],
        "targets": UPDATE_OUTPUTS,
    }


# Insider and short-sale training samples, reduced-feature ITIs, Table 9.
DERIVED = DATA_DIR / "derived"
REDUCED = DERIVED / "iti_reduced"
LABEL_DEPS = ["src/label_samples.py", PANEL / "daily.parquet", *ITI_PARTS]
REDUCED_MODELS = ["13D", "patient", "impatient", "insider", "insider_buy", "insider_sell", "short"]


def task_insider_labels():
    """Opportunistic (non-routine) insider trade days +/- 1 day, 2007-2012."""
    return {
        "actions": [python_action("src/build_insider_labels.py")],
        "file_dep": ["src/build_insider_labels.py", *LABEL_DEPS,
                     *[WRDS / "insider_transactions" / f"{y}.parquet" for y in range(2004, 2013)]],
        "targets": [DERIVED / "insider" / "labels_daily.parquet", REPLICATION / "insider_labels.json"],
    }


def task_short_labels():
    """Markit short-interest spike days +/- 1 day, 6/2006-12/2010."""
    return {
        "actions": [python_action("src/build_short_labels.py")],
        "file_dep": ["src/build_short_labels.py", *LABEL_DEPS,
                     *[WRDS / "markit_lending" / f"{y}.parquet" for y in range(2006, 2020)]],
        "targets": [DERIVED / "short" / "labels_daily.parquet", REPLICATION / "short_labels.json"],
    }


def task_iid_features():
    """32 CRSP + Intraday Indicator features for every stock-day, 2005-2019."""
    return {
        "actions": [python_action("src/build_iid_features.py")],
        "file_dep": ["src/build_iid_features.py", "src/iti_features.py", PANEL / "daily.parquet", *CRSP_DAILY,
                     *INTRADAY_INDICATORS, *CRSP_TAQ_LINKS, *SETTINGS_DEPS],
        "targets": [REDUCED / "features" / f"year={y}.parquet" for y in range(START_DATE.year, END_DATE.year + 1)],
    }


def task_iti_train_reduced():
    """Train the seven reduced-feature ITIs, score all stock-days, compare with posted ITIs."""
    return {
        "actions": [python_action("src/train_iti_reduced.py", "train", "score", "calibrate")],
        "file_dep": ["src/train_iti_reduced.py", "src/train_iti.py", "src/build_iid_features.py",
                     THIRTEEN_D / "labels_daily.parquet", DERIVED / "insider" / "labels_daily.parquet",
                     DERIVED / "short" / "labels_daily.parquet",
                     *[REDUCED / "features" / f"year={y}.parquet" for y in range(START_DATE.year, END_DATE.year + 1)]],
        "targets": [*[REDUCED / "oof" / f"{m}.parquet" for m in REDUCED_MODELS],
                    REDUCED / "scores_manifest.json", Path("_output/iti_reduced/models.json"),
                    Path("_output/iti_reduced/calibration.csv")],
    }


def task_table9():
    """Table 9: ITI measures against PIN, APIN, GPIN and OWR (NYSE, 2005-2012)."""
    return {
        "actions": [python_action("src/replicate_table9.py")],
        "file_dep": ["src/replicate_table9.py", "src/regress.py", "src/build_panel.py", PANEL / "daily.parquet",
                     THIRTEEN_D / "labels_daily.parquet", DERIVED / "insider" / "labels_daily.parquet",
                     DERIVED / "short" / "labels_daily.parquet", REDUCED / "scores_manifest.json",
                     *[REDUCED / "oof" / f"{m}.parquet" for m in ["patient", "impatient", "insider", "short"]]],
        "targets": [REPLICATION / "table9.csv"],
    }


FIGURE4 = DATA_DIR / "derived/figure4"
FIGURE4_COMMON = ["src/replicate_figure4.py", "src/replicate_exhibits.py", "src/regress.py", "src/paper_values.py",
                  "src/build_panel.py", PANEL / "daily.parquet", WRDS / "compustat_earnings.parquet",
                  WRDS / "crsp_compustat_links.parquet"]


def task_figure4_ab():
    """Figure 4(a)-(b): ITI(13D) around earnings announcements."""
    return {
        "actions": [python_action("src/replicate_figure4.py", "ab")],
        "file_dep": FIGURE4_COMMON,
        "targets": [REPLICATION / "figure4a.csv", REPLICATION / "figure4b.csv",
                    FIGURE4 / "earnings_adjusted.parquet", FIGURE4 / "figure4_counts_ab.json"],
    }


def task_figure4_c():
    """Figure 4(c): ITI(impatient) around BFKR news days, excluding earnings windows."""
    return {
        "actions": [python_action("src/replicate_figure4.py", "c")],
        "file_dep": [*FIGURE4_COMMON, "src/analyze_bfkr_news.py", DATA_DIR / "derived/bfkr/news_daily.parquet",
                     WRDS / "crsp_market.parquet", FIGURE4 / "earnings_adjusted.parquet"],
        "task_dep": ["bfkr_inputs"],
        "targets": [REPLICATION / "figure4c.csv", FIGURE4 / "figure4c_sample.parquet",
                    FIGURE4 / "figure4_counts_c.json"],
    }


def task_figure4():
    """Figure 4 plots, comparison report and manifest from the three panel tables."""
    return {
        "actions": [python_action("src/replicate_figure4.py", "report")],
        "file_dep": ["src/replicate_figure4.py", "src/paper_values.py",
                     *[REPLICATION / f"figure4{k}.csv" for k in "abc"],
                     FIGURE4 / "figure4_counts_ab.json", FIGURE4 / "figure4_counts_c.json"],
        "targets": [REPLICATION / f for f in ["figure4.png", "figure4a.png", "figure4b.png", "figure4c.png",
                                              "figure4_comparison.md", "figure4_manifest.json"]],
    }


def task_figure4_diagnose():
    """Figure 4(a)-(b) diagnostics: day 0 by specification step and by subperiod (13 regressions)."""
    return {
        "actions": [python_action("src/replicate_figure4.py", "diagnose")],
        "file_dep": FIGURE4_COMMON,
        "targets": [REPLICATION / f for f in ["figure4_diagnosis.csv", "figure4_diagnosis.md",
                                              "figure4_subperiods.csv"]],
    }


def task_replication_notebook():
    """Execute the replication notebook and export it to HTML in _output/."""
    py = Path("src/01_iti_replication.ipynb.py")
    nb = py.with_suffix("")
    published_nb = Path("_output") / nb.name

    def publish_notebook():
        move(nb, published_nb)

    return {
        "actions": [
            f"jupytext --to notebook --output {nb} {py}",
            f"jupyter nbconvert --execute --to notebook --ClearMetadataPreprocessor.enabled=True --inplace {nb}",
            f"jupyter nbconvert --to html --output-dir=_output {nb}",
            publish_notebook,
        ],
        "file_dep": [py, *[REPLICATION / f for f in ["table10.csv", "table11.csv", "table5.csv"]],
                     THIRTEEN_D / "labels_daily.parquet", *UPDATE_OUTPUTS],
        # No clean: the committed notebook and HTML back the public site and
        # cannot be rebuilt without licensed data.
        "targets": [published_nb, Path("_output/01_iti_replication.html")],
    }


# Report exhibits read only committed _output/ files, so they rebuild from a
# clean clone without WRDS access.
REPORT_DIR = Path("_output/report")
REPLICATION_CSVS = [REPLICATION / f for f in [
    "table5.csv", "table9.csv", "table10.csv", "table10b.csv", "table11.csv", "figure1.csv", "figure2.csv",
    "figure4a.csv", "figure4b.csv", "figure4c.csv", "figureIA5.csv"]]
VALIDATION_INPUTS = [Path("_output/13d_label_validation.md"), *[Path("_output/ml_model") / f for f in [
    "pilot_volume_reconciliation.csv", "available_input_attrition.csv",
    "comparison_coverage.csv", "agreement_by_year.csv"]]]


REPORT_FIGURES = [Path("_output") / f for f in [
    "replication/figure1.png", "replication/figure2.png", "replication/figure3.png",
    "replication/figure4a.png", "replication/figure4b.png", "replication/figureIA5.png",
    "replication/figure4c.png", "13d_filing_car.png", "replication/figure4.png",
    "figure_04c_preview.png", "ml_model/score_agreement.png", "ml_model/score_distributions.png",
    "ml_model/annual_comparison.png", "ml_model/model_performance.png",
    "ml_model/heldout_diagnostics.png", "ml_model/earnings_comparison.png", "update/hl_by_year.png"]]
REPORT_TABULAR_INPUTS = [REPLICATION / filename for filename in [
    "table1_comparison.csv", "table2.csv", "table3.csv", "table4.csv", "tables_comparison.csv",
    "table3_model_performance.csv", "table2_turnover_diagnostics.csv", "table2_turnover_sensitivity.csv",
    "figure4_diagnosis.csv",
    "figure4_subperiods.csv"]]
REPORT_TABULAR_INPUTS.append(Path("data_manual/13d_audit/holdout_eval_frozen.md"))
REPORT_TABULAR_INPUTS += [Path("_output/update") / f for f in ["table11_comparison.csv", "hl_by_year.csv",
                                                               "summary.json"]]
REPORT_TABLES = [REPORT_DIR / name for name in [
    "table1.tex", "table2.tex", "table3.tex", "table4.tex", "table5.tex",
    "table9.tex", "table10.tex", "table10b.tex", "table11.tex",
    "table11_update.tex", "diagnostic_tables.tex", "stats.tex"]]


def committed_outputs_unchanged(paths):
    """Rerun when committed outputs change, without making them file_dep.

    These files are targets of data-dependent tasks (replication, iti_figures,
    bfkr_preview, 13d_validation); listing them as file_dep would make doit try
    to rebuild them from WRDS data. The hash is computed when the task is
    checked, not when dodo.py loads, so a producer that rewrites a file earlier
    in the same run makes the consumer rerun.
    """
    import json
    from hashlib import md5

    def check(task, values):
        hashes = {str(p): md5(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None
                  for p in paths}
        digest = md5(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
        task.value_savers.append(lambda: {"outputs_digest": digest})
        return values.get("outputs_digest") == digest
    return check


def task_scorecard():
    """Score every replicated number against the paper with the fixed tolerance."""
    return {
        "actions": [python_action("src/replication_scorecard.py")],
        "file_dep": ["src/replication_scorecard.py", "src/paper_values.py"],
        "uptodate": [committed_outputs_unchanged([*REPLICATION_CSVS,
                                                  "_output/ml_model/model_performance.csv"])],
        "targets": [REPORT_DIR / f for f in ["scorecard.csv", "scorecard.tex", "scorecard.png", "scorecard.json"]],
    }


def task_validation_exhibits():
    """Data-validation table and coverage figure from committed validation outputs."""
    return {
        "actions": [python_action("src/validation_exhibits.py")],
        "file_dep": ["src/validation_exhibits.py", "src/settings.py"],
        "uptodate": [committed_outputs_unchanged(VALIDATION_INPUTS)],
        "targets": [REPORT_DIR / f for f in ["validation_table.tex", "validation_coverage.png",
                                             "validation_summary.json"]],
    }


def task_report_tables():
    """Ours-vs-paper LaTeX tables and the number macros quoted in the report."""
    return {
        "actions": [python_action("src/report_latex_tables.py")],
        "file_dep": ["src/report_latex_tables.py", "src/paper_values.py", "src/settings.py",
                     "src/replicate_table9.py",
                     "src/iti_features.py", "src/build_iid_features.py",
                     REPORT_DIR / "scorecard.csv", REPORT_DIR / "scorecard.json", REPORT_DIR / "validation_summary.json"],
        "uptodate": [committed_outputs_unchanged([*REPLICATION_CSVS, *REPORT_TABULAR_INPUTS,
                                                  "_output/ml_model/model_performance.csv",
                                                  "_output/ml_model/agreement_overall.csv",
                                                  REPLICATION / "insider_labels.json", REPLICATION / "short_labels.json",
                                                  "_output/iti_reduced/models.json",
                                                  "_output/iti_reduced/calibration.csv"])],
        "targets": REPORT_TABLES,
    }


def task_report():
    """Compile the project report (requires latexmk and a LaTeX distribution)."""
    return {
        "actions": ["latexmk -pdf -halt-on-error -cd reports/report.tex"],
        "file_dep": ["reports/report.tex", "reports/bibliography.bib", ".latexmkrc",
                     REPORT_DIR / "scorecard.tex", REPORT_DIR / "scorecard.png",
                     REPORT_DIR / "validation_table.tex", REPORT_DIR / "validation_coverage.png",
                     *REPORT_TABLES],
        # Figures included directly from _output/ (produced by data tasks).
        "uptodate": [committed_outputs_unchanged(REPORT_FIGURES)],
        "targets": ["reports/report.pdf"],
        "clean": True,
    }


def task_publish():
    """Clean-clone build: scorecard, validation exhibits, tests and report; no data needed."""
    return {"actions": None, "task_dep": ["report", "tests"]}


def task_submission():
    """Build the report, ChartBook site and credential-free tests from a clean clone."""
    return {"actions": None, "task_dep": ["publish", "build_chartbook_site"]}


def task_build_chartbook_site():
    """Build the public project site into docs/ from committed outputs; no data needed."""
    from style_chartbook import IMAGE_FIGURES

    def exhibits_unchanged(task, values):
        manifest = tomllib.loads(Path("chartbook.toml").read_text(encoding="utf-8"))
        exhibits = [
            Path(entry["path"])
            for section in ("charts", "dataframes", "notebooks")
            for entry in manifest[section].values()
        ] + [Path(figure[-1]) for figure in IMAGE_FIGURES]
        return committed_outputs_unchanged(exhibits)(task, values)

    return {
        "actions": ["chartbook docs build -f", python_action("src/style_chartbook.py")],
        "file_dep": [
            "README.md",
            "chartbook.toml",
            "src/style_chartbook.py",
            "docs_src/site/_static/iti.css",
            REPORT_DIR / "scorecard.png",
            REPORT_DIR / "validation_coverage.png",
            *sorted(Path("docs_src").rglob("*.md")),
        ],
        "uptodate": [exhibits_unchanged],
        "targets": ["docs/index.html", "docs/cb/charts.html", "docs/_static/iti.css"],
        "clean": True,
    }


# Explicit ML tasks operate on previously acquired supplemental inputs.
ML_DATA = DATA_DIR / "derived/ml_model"
ML_OUT = Path("_output/ml_model")


def task_iti_taq_pilot():
    """Network: measure supplemental TAQ extraction on early/late pilot days."""
    return {"actions": [python_action("src/collect_iti_taq.py", "--pilot")], "uptodate": [False]}


def task_iti_collect():
    """Network: resume training-history and ten-stock scoring TAQ acquisition."""
    return {"actions": [python_action("src/collect_iti_taq.py")], "uptodate": [False]}


def task_iti_features():
    """Build all 41 features from existing supplemental aggregates; no download."""
    return {"actions": [python_action("src/build_iti_features.py")],
            "file_dep": ["src/build_iti_features.py", "src/iti_features.py"],
            "targets": [ML_DATA / "features.parquet", ML_DATA / "features_manifest.json"],
            "uptodate": [False]}


def task_iti_train():
    """Explicit nested XGBoost training; requires a complete feature build."""
    return {"actions": [python_action("src/train_iti.py")],
            "file_dep": ["src/train_iti.py", "src/iti_features.py", ML_DATA / "features.parquet",
                         ML_DATA / "features_manifest.json", THIRTEEN_D / "labels_daily.parquet"],
            "targets": [ML_DATA / "iti_13d.json", ML_DATA / "oof_predictions.parquet",
                        ML_DATA / "model_manifest.json"], "uptodate": [False]}


def task_iti_score():
    """Score eligible acquired stock-days using the fitted ITI(13D) model."""
    return {"actions": [python_action("src/score_iti.py")],
            "file_dep": ["src/score_iti.py", ML_DATA / "model_manifest.json", ML_DATA / "iti_13d.json",
                         ML_DATA / "features.parquet", THIRTEEN_D / "labels_daily.parquet"],
            "targets": [ML_DATA / "scores.parquet"]}


def task_iti_compare():
    """Compare new project scores with original author ITI and published metrics."""
    return {"actions": [python_action("src/compare_iti.py")],
            "file_dep": ["src/compare_iti.py", "src/replicate_exhibits.py", "src/regress.py",
                         ML_DATA / "scores.parquet", ML_DATA / "oof_predictions.parquet"],
            "targets": [ML_OUT / "comparison.md", ML_OUT / "score_agreement.png",
                        ML_OUT / "model_performance.png", ML_OUT / "annual_comparison.png"]}


def task_iti_figures():
    """Build Figures 1–3 from a completed ML run and local WRDS extracts."""
    return {
        "actions": [python_action("src/replicate_iti_figures.py")],
        "file_dep": ["src/replicate_iti_figures.py", "src/iti_features.py", "src/build_iti_features.py",
                     *[f"data_manual/iti_figure_benchmarks/figure{n}.csv" for n in (1, 2, 3)],
                     "data_manual/iti_figure_benchmarks/provenance.json"],
        # The script checks saved input paths. Listing the model artifacts as
        # file_dep would make doit invoke their producers and retrain XGBoost.
        "uptodate": [False],
        "targets": [*[REPLICATION / f"figure{number}.{extension}"
                      for number in (1, 2, 3) for extension in ("csv", "png")],
                    REPLICATION / "figure3.pdf", REPLICATION / "figures1_3_comparison.md",
                    REPLICATION / "figures1_3_manifest.json"],
    }


def task_tables():
    """Build Tables 1, 2 and 4 from the saved ML run, 13D labels and daily panel."""
    return {
        "actions": [python_action("src/replicate_tables.py", "table1", "table2", "table4")],
        "file_dep": ["src/replicate_tables.py", "src/regress.py", "src/paper_values.py",
                     "src/replicate_iti_figures.py"],
        # Like iti_figures: model artifacts are checked by the script, not listed
        # as file_dep, so doit never retrains XGBoost to rebuild a table.
        "uptodate": [False],
        "targets": [*[REPLICATION / f"table{n}.csv" for n in (1, 2, 4)],
                    REPLICATION / "table1_coverage.json", REPLICATION / "table2_turnover_diagnostics.csv",
                    REPLICATION / "table2_turnover_sensitivity.csv"],
    }


def task_iti_train_groups():
    """Explicit: train the four feature-group ITIs for Table 3 (four extra model fits)."""
    return {"actions": [python_action("src/train_iti_groups.py")],
            "file_dep": ["src/train_iti_groups.py", "src/train_iti.py", "src/iti_features.py"],
            "targets": [ML_DATA / "group_oof_predictions.parquet", ML_DATA / "group_models.json"],
            "uptodate": [False]}


def task_table3():
    """Build Table 3 from the saved group ITIs; run `doit iti_train_groups` first."""
    return {"actions": [python_action("src/replicate_tables.py", "table3")],
            "file_dep": ["src/replicate_tables.py", "src/regress.py"],
            "uptodate": [False],
            "targets": [REPLICATION / "table3.csv"]}


def task_tables_report():
    """Validate completed Tables 1–4 and summarize published comparisons."""
    return {"actions": [python_action("src/report_tables.py")],
            "file_dep": ["src/report_tables.py", "src/paper_values.py"],
            "uptodate": [False],
            "targets": [REPLICATION / "tables_comparison.md", REPLICATION / "tables_comparison.csv",
                        REPLICATION / "table1_comparison.csv", REPLICATION / "table3_model_performance.csv",
                        REPLICATION / "tables_manifest.json"]}
