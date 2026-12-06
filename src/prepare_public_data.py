"""Convert downloaded public archives to compact, year-partitioned Parquet.

Keep original and extended ITI vintages separate. Preserve source headers and
units, except French factor percentages, which are converted to decimal returns.
Includes 2004 warm-up history; the intended analysis is 2005–2019.
Writes separate scoped outputs, preserving previously prepared wider files.
"""

import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from settings import (DATA_DIR, END_DATE, UPDATE_END_DATE, UPDATE_WARMUP_START_DATE,
                      WARMUP_START_DATE)

ROOT = Path(__file__).resolve().parents[1]
DATA = DATA_DIR / "public"


def partition(archive, member, name, date_format, force=False, start=WARMUP_START_DATE, end=END_DATE,
              suffix="_through_2019"):
    """Convert a CSV inside a public archive to annual partitions between start and end."""
    target = DATA / (name + suffix)
    target.mkdir(exist_ok=True)
    if (target / "manifest.json").exists() and not force:
        print("Already prepared:", name, flush=True)
        return
    (target / "manifest.json").unlink(missing_ok=True)
    for p in target.glob("year=*/part-*.parquet"):
        p.unlink()
    counts, ranges = {}, {}
    with ZipFile(DATA / archive) as z, z.open(member) as source:
        for i, chunk in enumerate(pd.read_csv(source, chunksize=250000)):
            chunk["date"] = pd.to_datetime(chunk["date"].astype(str), format=date_format)
            chunk = chunk[chunk.date.between(start, end)]
            for year, df in chunk.groupby(chunk.date.dt.year):
                folder = target / f"year={year}"
                folder.mkdir(exist_ok=True)
                df.to_parquet(folder / f"part-{i:05d}.parquet", index=False, compression="zstd")
                counts[int(year)] = counts.get(int(year), 0) + len(df)
                lo, hi = str(df.date.min().date()), str(df.date.max().date())
                prev = ranges.get(int(year), [lo, hi])
                ranges[int(year)] = [min(prev[0], lo), max(prev[1], hi)]
    (target / "manifest.json").write_text(json.dumps({"archive": archive,
        "member": member, "rows_by_year": counts, "dates_by_year": ranges,
        "units": "unchanged from source"}, indent=2))
    print("Prepared:", name, sum(counts.values()), "rows", flush=True)


def ff4_daily(start, end):
    """Daily Fama-French three factors plus momentum, as decimal returns, between start and end."""
    factors = []
    for filename, cols in [
        ("F-F_Research_Data_Factors_daily_CSV.zip", ["date", "mkt_rf", "smb", "hml", "rf"]),
        ("F-F_Momentum_Factor_daily_CSV.zip", ["date", "mom"]),
    ]:
        with ZipFile(DATA / filename) as z:
            text = z.read(z.namelist()[0]).decode("utf-8-sig")
        lines = [s for s in text.splitlines() if len(s.split(",")[0].strip()) == 8
                 and s.split(",")[0].strip().isdigit()]
        df = pd.read_csv(io.StringIO("\n".join(lines)), names=cols)
        df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
        df = df[df.date.between(start, end)]
        for col in cols[1:]:
            df[col] = df[col].replace({-99.99: float("nan"), -999: float("nan")}) / 100
        factors.append(df)
    return factors[0].merge(factors[1], on="date", validate="one_to_one")


def prepare_update(force=False):
    """Factors and the authors' extended ITI vintage for the 2020-2024 post-publication update."""
    ff = ff4_daily(UPDATE_WARMUP_START_DATE, UPDATE_END_DATE)
    if ff.date.max() < UPDATE_END_DATE - pd.Timedelta(days=7):
        raise SystemExit(f"French factors end {ff.date.max().date()}, before the update end {UPDATE_END_DATE.date()}")
    ff.to_parquet(DATA / "ff4_daily_update.parquet", index=False)
    partition("ITIs_extended_1993_2024.zip", "ITIs_extended_1993_2024.csv", "iti_extended", "%Y-%m-%d", force,
              start=UPDATE_WARMUP_START_DATE, end=UPDATE_END_DATE, suffix="_update")


def main():
    """Prepare the downloaded author, benchmark and factor data for local analysis."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Rebuild scoped partitions from local archives")
    parser.add_argument("--update", action="store_true",
                        help="Prepare only the 2020-2024 update inputs (extended ITI vintage, factors)")
    args = parser.parse_args()
    if args.update:
        prepare_update(args.force)
        return
    ff4_daily(WARMUP_START_DATE, END_DATE).to_parquet(DATA / "ff4_daily_2004_2019.parquet", index=False)
    with ZipFile(DATA / "ITIs_extended_1993_2024.zip") as z:
        (DATA / "ITI_readme.txt").write_bytes(z.read("readme.txt"))
    partition("ITIs_extended_1993_2024.zip", "ITIs_original_1993_2019.csv", "iti_original", "%Y-%m-%d", args.force)
    partition("ITIs_extended_1993_2024.zip", "ITIs_extended_1993_2024.csv", "iti_extended", "%Y-%m-%d", args.force)
    partition("cpie_data.zip", "cpie_daily.csv", "pin_legacy_daily", "%Y%m%d", args.force)
    supplied_zip = ROOT / "Replication Code-20220087.zip"
    if supplied_zip.exists():
        with ZipFile(supplied_zip) as z, z.open(
            "Replication Code-20220087/return_predictability/pin_brown_annual.dta"
        ) as source:
            annual_pin = pd.read_stata(source)
        annual_pin = annual_pin[annual_pin.yearpin.between(2004, 2019)]
        annual_pin.to_parquet(DATA / "pin_brown_annual_2004_2010.parquet", index=False)


if __name__ == "__main__":
    main()
