"""Opportunistic insider-trade labels (Cohen, Malloy and Pomorski, 2012).

Follows the paper (Section 2) and the authors' build/get_cohen_insider.py:
Thomson Reuters Insider table 1 (non-derivative), open-market purchases (P)
and sales (S), cleanse indicators "S" and "A" dropped. An insider is *routine*
in year t if they traded in the same calendar month in each of years t-1, t-2
and t-3. Every other trade is *opportunistic* (non-routine), including trades
by insiders with too little history to classify. That follows the authors'
input (Cohen's file of routine and non-routine trades), not CMP's stricter
sample, which drops unclassified insiders: against the authors' sample
recovered from the posted ITI(insider) blanks, recall is 92% with this rule and
20% with the strict one (both recorded in the JSON report). Routine traders
need three prior years of TR data, which starts in 2004, so the sample begins
in 2007 (paper: 1993-2012).

The training sample (Section 4.2) pairs each opportunistic trade day with the
stock's previous and next trading day, on stock-days passing the price > $5 /
market cap > $100M screen. Three samples share one calendar:
  in_trade_sample   any opportunistic trade +/- 1 day  (ITI(insider))
  in_buy_sample     opportunistic purchase +/- 1 day   (ITI(insider, buy))
  in_sell_sample    opportunistic sale +/- 1 day       (ITI(insider, sell))

Outputs:
  _data/derived/insider/labels_daily.parquet
      permno, date, opp_trade, opp_buy, opp_sell, routine_trade, in_*_sample,
      in_authors_sample (posted ITI(insider) blank: the authors' sample)
  _output/replication/insider_labels.json   counts and authors-sample overlap

Run: python src/build_insider_labels.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_samples import (WRDS, authors_blank_days, link_cusip, overlap_with_authors,  # noqa: E402
                           stock_days, to_trading_day, window_mask)

from settings import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
OUT = DATA_DIR / "derived" / "insider"
REPORT = ROOT / "_output" / "replication" / "insider_labels.json"
FIRST_YEAR, LAST_YEAR = 2007, 2012   # classifiable start; paper's insider sample ends in 2012
HISTORY_YEARS = 3


def load_trades():
    """Load the insider transaction records used to classify and label trading days."""
    cols = ["personid", "dcn", "seqnum", "cusip6", "cusip2", "trancode", "trandate", "cleanse"]
    parts = []
    for f in sorted((WRDS / "insider_transactions").glob("*.parquet")):
        t = pd.read_parquet(f, columns=cols)
        t = t[t.trancode.isin(["P", "S"]) & ~t.cleanse.isin(["S", "A"])
              & t.personid.notna() & t.trandate.notna()]
        parts.append(t)
    t = pd.concat(parts, ignore_index=True).drop_duplicates(["personid", "dcn", "seqnum"])
    t["personid"] = t.personid.astype("int64")
    t["cusip8"] = (t.cusip6.astype(str) + t.cusip2.astype(str)).str.upper()
    t["buy"] = t.trancode.eq("P")
    t["year"] = t.trandate.dt.year
    t["month"] = t.trandate.dt.month
    return t[["personid", "cusip8", "trandate", "buy", "year", "month"]]


def classify(trades):
    """Insider-years: 'routine', or 'opportunistic' when classifiable (CMP strict) but not routine.

    Insider-years absent from the result are unclassified (fewer than three prior years).
    """
    ym = trades[["personid", "year", "month"]].drop_duplicates()
    years = ym[["personid", "year"]].drop_duplicates()
    # Classified in year t if active in every one of the three prior years.
    hits = pd.concat([years.assign(target=years.year + k) for k in range(1, HISTORY_YEARS + 1)])
    active = hits.groupby(["personid", "target"]).size()
    classified = active[active == HISTORY_YEARS].reset_index()[["personid", "target"]]
    # Routine if some calendar month has a trade in each of the three prior years.
    mhits = pd.concat([ym.assign(target=ym.year + k) for k in range(1, HISTORY_YEARS + 1)])
    months = mhits.groupby(["personid", "target", "month"]).size()
    routine = months[months == HISTORY_YEARS].reset_index()[["personid", "target"]].drop_duplicates()
    c = classified.merge(routine.assign(routine=True), on=["personid", "target"], how="left")
    c["kind"] = np.where(c.routine.eq(True), "routine", "opportunistic")
    return c.rename(columns={"target": "year"})[["personid", "year", "kind"]]


def main():
    """Construct insider labels and write the comparison with the authors’ sample."""
    trades = load_trades()
    kinds = classify(trades)
    t = trades[trades.year.between(FIRST_YEAR, LAST_YEAR)].merge(kinds, on=["personid", "year"], how="left")
    t["strict_opp"] = t.kind.eq("opportunistic")
    t["kind"] = t.kind.fillna("unclassified")
    t = link_cusip(t, "cusip8", "trandate")
    start, end = f"{FIRST_YEAR}-01-01", f"{LAST_YEAR}-12-31"
    days = stock_days(start, end, columns=("eligible",))
    t = to_trading_day(t.rename(columns={"trandate": "date"}), days)
    flags = t.assign(opp_buy=(t.kind != "routine") & t.buy,
                     opp_sell=(t.kind != "routine") & ~t.buy,
                     routine_trade=t.kind == "routine", strict_opp_trade=t.strict_opp)
    keys = ["opp_buy", "opp_sell", "routine_trade", "strict_opp_trade"]
    flags = flags.groupby(["permno", "date"])[keys].any().reset_index()
    d = days.merge(flags, on=["permno", "date"], how="left")
    for c in keys:
        d[c] = d[c].astype("boolean").fillna(False).astype(bool)
    d["opp_trade"] = d.opp_buy | d.opp_sell
    d["in_trade_sample"] = window_mask(d, d.opp_trade)
    d["in_buy_sample"] = window_mask(d, d.opp_buy)
    d["in_sell_sample"] = window_mask(d, d.opp_sell)
    strict = d[d.eligible & window_mask(d, d.strict_opp_trade)]
    d = d[d.eligible & d.in_trade_sample].drop(columns=["eligible", "strict_opp_trade"]).reset_index(drop=True)
    blank, _ = authors_blank_days("ITI(insider)", start, end)
    d = d.merge(blank.assign(in_authors_sample=True), on=["permno", "date"], how="left")
    d["in_authors_sample"] = d.in_authors_sample.astype("boolean").fillna(False).astype(bool)
    for c in ["opp_buy", "opp_sell", "opp_trade", "routine_trade"]:
        d[c] = d[c].astype("int8")
    OUT.mkdir(parents=True, exist_ok=True)
    d.to_parquet(OUT / "labels_daily.parquet", index=False)

    eligible = days[days.eligible][["permno", "date"]]
    insiders = kinds[kinds.year.between(FIRST_YEAR, LAST_YEAR)]
    stats = {
        "period": [start, end],
        "classified_insider_years": int(len(insiders)),
        "opportunistic_share_of_classified": float(insiders.kind.eq("opportunistic").mean()),
        "linked_trades": int(len(t)),
        "trade_kinds": {k: int(v) for k, v in t.kind.value_counts().items()},
        "sample_rows": int(len(d)),
        "trade_day_share": float(d.opp_trade.mean()),
        "buy_days": int(d.opp_buy.sum()), "sell_days": int(d.opp_sell.sum()),
        "buy_sample_rows": int(d.in_buy_sample.sum()), "sell_sample_rows": int(d.in_sell_sample.sum()),
        "paper": {"rows": 779_007, "trade_day_share": 0.44, "buy_days": 95_464, "sell_days": 260_366,
                  "period": ["1993-01-01", "2012-12-31"]},
        "authors_overlap": overlap_with_authors(d, "ITI(insider)", start, end, eligible),
        "authors_overlap_strict_cmp": overlap_with_authors(strict, "ITI(insider)", start, end, eligible),
        "strict_cmp_sample_rows": int(len(strict)),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
