"""Validate the local inputs required by the implemented doit pipelines.

No network requests or credentials are used. A missing year must not silently
turn a full-period build into a truncated sample.
"""

import argparse
import importlib.util
import json


def _settings():
    """Import settings lazily so main() can report a missing python-decouple first."""
    import settings

    return settings


def required_extracts(component):
    """List the WRDS extracts required for the selected build component."""
    s = _settings()
    START_DATE, END_DATE, WARMUP_START_DATE = s.START_DATE, s.END_DATE, s.WARMUP_START_DATE
    common = ["crsp_names", "crsp_market", "crsp_compustat_links", "compustat_earnings"]
    thirteen = ["crsp_names", "crsp_market", "sec_cusip_links"]
    thirteen += [f"crsp_daily/{y}" for y in range(WARMUP_START_DATE.year, END_DATE.year + 1)]
    thirteen += [f"sec_13d_filings/{y}" for y in range(START_DATE.year, END_DATE.year + 1)]
    if component == "13d":
        return thirteen
    if component == "bfkr":
        return common
    if component == "research":
        return sorted(set(common + thirteen))
    if component == "wrds":
        result = common + thirteen + ["crsp_delistings", "sdc_ma"]
        for group, years in [("insider_transactions", range(WARMUP_START_DATE.year, END_DATE.year + 1)),
                             ("intraday_indicators", range(WARMUP_START_DATE.year, END_DATE.year + 1)),
                             ("crsp_taq_links", range(WARMUP_START_DATE.year, END_DATE.year + 1)),
                             ("markit_lending", range(2006, 2020)),
                             ("sec_13d_index", range(START_DATE.year, END_DATE.year + 1))]:
            result += [f"{group}/{y}" for y in years]
        return sorted(set(result))
    raise ValueError(f"Unknown component: {component}")


def check_extract(base):
    """A completed WRDS extract needs both a readable Parquet and its manifest."""
    import pyarrow.parquet as pq

    path, meta = base.with_suffix(".parquet"), base.with_suffix(".json")
    if not path.is_file() or not meta.is_file():
        return f"{base}: missing completed Parquet/JSON pair (.part files do not count)"
    try:
        obj = json.loads(meta.read_text())
        actual = pq.read_metadata(path).num_rows
        if actual != obj["rows"] or actual == 0:
            return f"{base}: empty extract or manifest row-count mismatch"
    except Exception as exc:
        return f"{base}: invalid extract ({exc})"
    return None


def check_iti(data_dir, years):
    """Verify that each prepared ITI partition matches its declared row count."""
    import pyarrow.parquet as pq

    folder = data_dir / "public/iti_original_through_2019"
    errors = []
    try:
        manifest = json.loads((folder / "manifest.json").read_text())
        expected = manifest["rows_by_year"]
    except (OSError, ValueError, KeyError) as exc:
        return [f"{folder}: missing or invalid preparation manifest ({exc})"]
    for year in years:
        files = sorted((folder / f"year={year}").glob("*.parquet"))
        try:
            count = sum(pq.read_metadata(p).num_rows for p in files)
            if not files or count == 0 or count != expected.get(str(year)):
                errors.append(f"{folder}/year={year}: missing partitions or row-count mismatch")
        except Exception as exc:
            errors.append(f"{folder}/year={year}: unreadable partition ({exc})")
    return errors


def check_inputs(root=None, component="research"):
    """Check the configured data directory, or the default layout of a test checkout."""
    s = _settings()
    END_DATE, WARMUP_START_DATE = s.END_DATE, s.WARMUP_START_DATE
    data_dir = s.DATA_DIR if root is None or root == s.BASE_DIR else root / "_data"
    errors = [err for name in required_extracts(component)
              if (err := check_extract(data_dir / "wrds" / name))]
    if component != "wrds":
        years = range(2005, 2016) if component == "bfkr" else range(WARMUP_START_DATE.year, END_DATE.year + 1)
        errors += check_iti(data_dir, years)
    if component in ("bfkr", "research"):
        source = data_dir / "public/InformationTradingVolatility_DataFile.csv"
        if not source.is_file():
            errors.append(f"{source}: missing public BFKR source CSV")
    return errors


def main():
    """Check local package and data readiness for the selected task."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--component", choices=["research", "13d", "bfkr", "wrds"], default="research")
    args = ap.parse_args()
    packages = ["pandas", "pyarrow", "decouple"]
    if args.component in ("research", "bfkr"):
        packages += ["matplotlib", "linearmodels"]
    if args.component in ("research", "13d"):
        packages += ["matplotlib", "tabulate"]
    missing_packages = [name for name in packages if importlib.util.find_spec(name) is None]
    if missing_packages:
        raise SystemExit("Missing Python packages: " + ", ".join(missing_packages)
                         + ". Install requirements.txt into the environment running doit.")
    errors = check_inputs(component=args.component)
    if errors:
        message = ["Required local data are missing or invalid:", *[f"  - {e}" for e in errors], "",
                   "Research tasks require local inputs and do not download data automatically.",
                   "Public inputs: python -m doit fetch_public prepare_public",
                   "Licensed inputs: configure your own WRDS access, then python -m doit collect_wrds",
                   "A permitted complete _data transfer can be used instead of recollection.",
                   "See README.md and docs_src/site/project_overview/build.md."]
        raise SystemExit("\n".join(message))
    print(f"Input check passed: {args.component}. Completed files and expected years verified.")


if __name__ == "__main__":
    main()
