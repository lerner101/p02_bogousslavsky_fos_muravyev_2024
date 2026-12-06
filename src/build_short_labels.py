"""Short-interest spike labels from Markit securities lending (paper Section 4.2).

Short interest is Markit quantity on loan divided by CRSP shares outstanding.
Markit dates are settlement dates, so each record is moved back to the trade
date: three trading days, two for trades from 2017-09-05 (T+2). A *spike* is a
day whose change in short interest exceeds the 90th percentile of all daily
changes in the full sample (July 2006 - July 2019). As in the paper, 100,000
spike days in June 2006 - December 2010 are drawn at random (fixed seed) and
paired with the stock's previous and next trading day; all stock-days must
pass the price > $5 / market cap > $100M screen.

A missing quantity on loan for a security Markit covers that day is treated as
zero loans. Changes are taken only between consecutive trading days that both
have a Markit record. Duplicate CUSIP-dates keep the largest quantity on loan.

Outputs:
  _data/derived/short/labels_daily.parquet
      permno, date, spike, dsi, in_authors_sample (posted ITI(short) blank)
  _output/replication/short_labels.json   counts and authors-sample overlap

Run: python src/build_short_labels.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_samples import (WRDS, authors_blank_days, link_cusip, overlap_with_authors,  # noqa: E402
                           stock_days, window_mask)

from settings import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
OUT = DATA_DIR / "derived" / "short"
REPORT = ROOT / "_output" / "replication" / "short_labels.json"
FULL_START, FULL_END = "2006-07-01", "2019-07-31"
SAMPLE_START, SAMPLE_END = "2006-06-01", "2010-12-31"
N_SPIKES, SEED, PCTL = 100_000, 20240201, 0.90
T2_START = pd.Timestamp("2017-09-05")


def load_markit(calendar):
    """Linked Markit loans by trade date, one year at a time to bound memory."""
    parts = []
    for y in range(2006, 2020):
        m = pd.read_parquet(WRDS / "markit_lending" / f"{y}.parquet",
                            columns=["datadate", "cusip", "quantityonloan"])
        m = m[m.cusip.notna() & m.datadate.isin(calendar)]
        m["quantityonloan"] = m.quantityonloan.fillna(0.0)
        m["cusip8"] = m.cusip.astype(str).str[:8].str.upper()
        m = m.groupby(["cusip8", "datadate"], as_index=False).quantityonloan.max()
        m = link_cusip(m, "cusip8", "datadate")
        m["date"] = settlement_to_trade(m.datadate, calendar)
        parts.append(m[["permno", "date", "quantityonloan"]])
        print("Markit", y, len(m), flush=True)
    m = pd.concat(parts, ignore_index=True)
    return m.drop_duplicates(["permno", "date"], keep=False)


def settlement_to_trade(dates, calendar):
    """Shift settlement dates back 3 trading days (2 from the T+2 switch)."""
    cal = np.sort(pd.DatetimeIndex(calendar).to_numpy(dtype="datetime64[ns]"))
    pos = np.searchsorted(cal, dates.to_numpy(dtype="datetime64[ns]"))
    t3 = cal[np.clip(pos - 3, 0, None)]
    t2 = cal[np.clip(pos - 2, 0, None)]
    return pd.Series(np.where(t2 >= T2_START.to_datetime64(), t2, t3), index=dates.index)


def main():
    """Construct and summarize the Markit short-interest spike labels."""
    days = stock_days("2006-01-01", "2019-12-31", columns=("eligible", "shrout"))
    calendar = pd.DatetimeIndex(days.date.unique())
    m = load_markit(calendar)
    d = days.merge(m, on=["permno", "date"], how="left")
    d["si"] = d.quantityonloan / (d.shrout * 1000)
    prev = d.groupby("permno").si.shift()
    d["dsi"] = (d.si - prev).astype("float64")
    full = d[(d.date >= FULL_START) & (d.date <= FULL_END) & d.eligible & d.dsi.notna()]
    cut = float(full.dsi.quantile(PCTL))
    d["spike"] = (d.dsi > cut) & d.eligible
    window = d[(d.date >= SAMPLE_START) & (d.date <= SAMPLE_END)].reset_index(drop=True)
    spikes = np.flatnonzero(window.spike.to_numpy())
    rng = np.random.default_rng(SEED)
    pick = rng.choice(spikes, size=min(N_SPIKES, len(spikes)), replace=False)
    chosen = np.zeros(len(window), dtype=bool)
    chosen[pick] = True
    keep = window_mask(window, chosen) & window.eligible.to_numpy() & window.dsi.notna().to_numpy()
    s = window[keep][["permno", "date", "dsi", "spike"]].reset_index(drop=True)
    s["spike"] = s.spike.astype("int8")
    blank, _ = authors_blank_days("ITI(short)", SAMPLE_START, SAMPLE_END)
    s = s.merge(blank.assign(in_authors_sample=True), on=["permno", "date"], how="left")
    s["in_authors_sample"] = s.in_authors_sample.astype("boolean").fillna(False).astype(bool)
    OUT.mkdir(parents=True, exist_ok=True)
    s.to_parquet(OUT / "labels_daily.parquet", index=False)

    eligible = window[window.eligible][["permno", "date"]]
    # The draw is random, so overlap with the authors' own random draw is ~25% even with
    # identical spike definitions; coverage by all spikes +/- 1 day tests the definition.
    every = window_mask(window, window.spike.to_numpy()) & window.eligible.to_numpy()
    all_spikes = window[every][["permno", "date"]]
    stats = {
        "full_period": [FULL_START, FULL_END], "sample_period": [SAMPLE_START, SAMPLE_END],
        "dsi_p90": cut, "markit_linked_rows": int(len(m)),
        "full_sample_spike_rate": float((full.dsi > cut).mean()),
        "spikes_in_sample_period": int(len(spikes)), "spikes_drawn": int(len(pick)),
        "sample_rows": int(len(s)), "spike_share": float(s.spike.mean()),
        "paper": {"spikes_drawn": 100_000, "rows": 216_979},
        "authors_overlap": overlap_with_authors(s, "ITI(short)", SAMPLE_START, SAMPLE_END, eligible),
        "authors_overlap_all_spikes": overlap_with_authors(all_spikes, "ITI(short)", SAMPLE_START, SAMPLE_END,
                                                           eligible),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
