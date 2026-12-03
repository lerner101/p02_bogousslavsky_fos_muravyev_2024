"""Shared helpers for the insider and short-sale training samples.

Both samples follow the paper (Section 4.2): each event day is paired with the
stock's previous and next trading day as comparisons. Helpers here link 8-digit
CUSIPs to PERMNOs on the event date, map calendar dates onto a stock's own
trading days, expand events into that three-day sample, and score a sample
against the authors' sample recovered from blanks in the posted ITI file.

The posted original-vintage file leaves a measure blank on the stock-days the
authors trained it on: ITI(insider) is blank on about 5-6% of eligible days in
2004-2012 and never after, ITI(short) only from mid-2006 to 2010. A stock-day
with that measure blank while ITI(13D) is present is therefore (approximately)
in the authors' training sample for that measure.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from settings import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
WRDS = DATA_DIR / "wrds"
PANEL = DATA_DIR / "derived" / "panel"
PUBLIC = DATA_DIR / "public"


def cusip_links():
    """Dated 8-digit CUSIP -> PERMNO links for common stocks (share code 10/11)."""
    n = pd.read_parquet(WRDS / "crsp_names.parquet", columns=["permno", "ncusip", "namedt", "nameendt", "shrcd"])
    n = n[pd.to_numeric(n.shrcd).isin([10, 11]) & n.ncusip.notna()].copy()
    n["permno"] = n.permno.astype("int64")
    n["ncusip"] = n.ncusip.astype(str).str[:8]
    for c in ("namedt", "nameendt"):
        n[c] = pd.to_datetime(n[c])
    return n[["permno", "ncusip", "namedt", "nameendt"]].drop_duplicates()


def link_cusip(df, cusip_col, date_col):
    """Add `permno` where the 8-digit CUSIP is a dated CRSP name; drop ambiguous rows."""
    links = cusip_links()
    src = df.reset_index(drop=True).rename_axis("_row").reset_index()
    m = src.merge(links, left_on=cusip_col, right_on="ncusip", how="inner")
    m = m[(m[date_col] >= m.namedt) & (m[date_col] <= m.nameendt)]
    m = m.drop(columns=["ncusip", "namedt", "nameendt"]).drop_duplicates(["_row", "permno"])
    # One source row must map to exactly one PERMNO.
    m = m[~m.duplicated("_row", keep=False)]
    return m.drop(columns="_row").reset_index(drop=True)


def stock_days(start, end, columns=("eligible",)):
    """Stock trading days from the daily panel, sorted by PERMNO and date."""
    d = pd.read_parquet(PANEL / "daily.parquet", columns=["permno", "date", *columns])
    d = d[(d.date >= start) & (d.date <= end)]
    return d.sort_values(["permno", "date"]).reset_index(drop=True)


def to_trading_day(events, days, date_col="date", max_days=4):
    """Move each event date forward to the stock's next trading day (same day if trading)."""
    e = events.sort_values(date_col).copy()
    cal = days[["permno", "date"]].rename(columns={"date": "tday"}).sort_values("tday")
    out = pd.merge_asof(e, cal, left_on=date_col, right_on="tday", by="permno",
                        direction="forward", tolerance=pd.Timedelta(days=max_days))
    out = out.dropna(subset=["tday"])
    return out.drop(columns=[date_col]).rename(columns={"tday": "date"})


def window_mask(days, event):
    """True on event days and on the same stock's previous and next trading day."""
    event = np.asarray(event, dtype=bool)
    p = days.permno.to_numpy()
    same_prev = np.r_[False, p[1:] == p[:-1]]   # row i and i-1 are the same stock
    keep = event.copy()
    keep[:-1] |= event[1:] & same_prev[1:]      # day before an event
    keep[1:] |= event[:-1] & same_prev[1:]      # day after an event
    return keep


def three_day_sample(days, event_flags):
    """Event days plus each stock's previous and next trading day.

    days: PERMNO/date frame sorted by PERMNO and date (the stock's calendar).
    event_flags: DataFrame aligned with `days`, one boolean column per label.
    Returns the rows of `days` in the sample, with the label columns as int8.
    """
    keep = window_mask(days, event_flags.any(axis=1).to_numpy())
    out = days[keep].copy()
    for c in event_flags.columns:
        out[c] = event_flags.loc[keep, c].astype("int8").to_numpy()
    return out.reset_index(drop=True)


def authors_blank_days(measure, start, end):
    """Stock-days where the posted `measure` is blank but ITI(13D) is present."""
    parts = []
    for y in range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1):
        p = PUBLIC / "iti_original_through_2019" / f"year={y}"
        if p.exists():
            parts.append(pd.read_parquet(p, columns=["permno", "date", "ITI(13D)", measure]))
    iti = pd.concat(parts, ignore_index=True)
    iti["date"] = pd.to_datetime(iti.date)
    iti["permno"] = iti.permno.astype("int64")
    iti = iti[(iti.date >= start) & (iti.date <= end)]
    blank = iti[iti[measure].isna() & iti["ITI(13D)"].notna()]
    return blank[["permno", "date"]].drop_duplicates(), iti[["permno", "date"]].drop_duplicates()


def overlap_with_authors(sample, measure, start, end, eligible_days):
    """Recall/precision of `sample` against the authors' blank-recovered sample.

    Both are restricted to eligible stock-days the posted file covers, so
    differences in universe coverage do not count against the labels.
    """
    blank, covered = authors_blank_days(measure, start, end)
    universe = eligible_days.merge(covered, on=["permno", "date"])
    ours = sample[["permno", "date"]].merge(universe, on=["permno", "date"])
    theirs = blank.merge(universe, on=["permno", "date"])
    both = ours.merge(theirs, on=["permno", "date"])
    return {
        "authors_sample_days": int(len(theirs)),
        "our_sample_days": int(len(ours)),
        "overlap_days": int(len(both)),
        "recall": float(len(both) / len(theirs)) if len(theirs) else np.nan,
        "precision": float(len(both) / len(ours)) if len(ours) else np.nan,
        "blank_rate_outside_our_sample": float((len(theirs) - len(both)) / max(len(universe) - len(ours), 1)),
    }
