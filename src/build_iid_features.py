"""Reduced ITI feature panel from CRSP and WRDS Intraday Indicators only.

The full 41-feature contract (iti_features.py, Table IA.3) needs supplemental
TAQ intervals that were collected only around the 13D events, so it cannot
score the whole market. Every stock-day in CRSP and the WRDS Intraday
Indicators (IID) supports the 32 features below. Features shared with the
41-feature set keep their names; `_iid` marks an approximation built from the
IID open/close midquotes instead of the 10:00 and closing midquotes:

  return      ret, prc, ret_ov_iid, ret_in_iid
  liquidity   es, rs, pi, qs, lambda1, lambda2, illiq_iid, depth_dollar_iid,
              depth_imb_iid
  volatility  ret_abs, ret_ov_iid_abs, ret_in_iid_abs, ivol_q, ivol_t,
              var_ratio15s, var_ratio1mn
  volume      svol, trade_n30, trade_n5, ntrades_oc, ntrades_post, noddlot,
              hindex, svol_imb, svol_imb_abs, ntrades_imb, ntrades_imb_abs,
              vwap_imb

Dropped from the 41: ret_am, ret_pm, illiq_in, illiq_ov, rvol_in, rvol,
autocorr_in, ov_last, svol_am, svol_pm (30-minute intervals) and the
supplemental depth definitions (replaced by IID time-weighted best depth).

Standardization follows iti_features.standardize: each feature is scaled by
the mean and SD of the stock's previous 252 observations (at least 200), so no
future information enters. Missing values stay missing (XGBoost handles them).

Outputs: _data/derived/iti_reduced/features/year=YYYY.parquet (2005-2019),
with raw per-year inputs in _data/derived/iti_reduced/raw/.

Run: python src/build_iid_features.py [--years 2005 2006 ...]
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iti_features import link_indicators  # noqa: E402

from settings import DATA_DIR, END_DATE, START_DATE, WARMUP_START_DATE

ROOT = Path(__file__).resolve().parents[1]
WRDS = DATA_DIR / "wrds"
PANEL = DATA_DIR / "derived" / "panel"
BASE = DATA_DIR / "derived" / "iti_reduced"
RAW, FEAT = BASE / "raw", BASE / "features"
YEARS = range(WARMUP_START_DATE.year, END_DATE.year + 1)
SCORE_YEARS = range(START_DATE.year, END_DATE.year + 1)
WINDOW, MIN_PERIODS = 252, 200

GROUPS = {
    "return": ["ret", "prc", "ret_ov_iid", "ret_in_iid"],
    "liquidity": ["es", "rs", "pi", "qs", "lambda1", "lambda2", "illiq_iid", "depth_dollar_iid", "depth_imb_iid"],
    "volatility": ["ret_abs", "ret_ov_iid_abs", "ret_in_iid_abs", "ivol_q", "ivol_t", "var_ratio15s", "var_ratio1mn"],
    "volume": ["svol", "trade_n30", "trade_n5", "ntrades_oc", "ntrades_post", "noddlot", "hindex",
               "svol_imb", "svol_imb_abs", "ntrades_imb", "ntrades_imb_abs", "vwap_imb"],
}
FEATURES = [f for g in GROUPS.values() for f in g]
assert len(FEATURES) == 32 and len(set(FEATURES)) == 32
# Rows enter training only with these standardized (stock history and IID link exist).
CORE = ["ret", "svol", "es", "ivol_t"]

IID = {
    "es": "effectivespread_percent_dw", "rs": "percentrealizedspread_lr_dw",
    "pi": "percentpriceimpact_lr_dw", "qs": "quotedspread_percent_tw",
    "lambda1": "tsignsqrtdvol1", "lambda2": "tsignsqrtdvol2", "ivol_q": "ivol_q", "ivol_t": "ivol_t",
    "var_ratio15s": "var_ratio1", "var_ratio1mn": "var_ratio2", "trade_n30": "n30_pos",
    "trade_n5": "n5_pos", "ntrades_oc": "total_n_trades_m", "ntrades_post": "total_n_trades_a",
    "noddlot": "n_oddlot_trade", "hindex": "hindex",
}
IID_EXTRA = ["buyvol_lr", "sellvol_lr", "buynumtrades_lr", "sellnumtrades_lr", "vwavg_buy_price_lr",
             "vwavg_sell_price_lr", "bestbiddepth_share_tw", "bestofrdepth_share_tw",
             "mid_after_open", "mid_before_close"]


def crsp_year(year):
    """Common-stock days (daily panel keys) with CRSP price and split factor."""
    keys = pd.read_parquet(PANEL / "daily.parquet", columns=["permno", "date"],
                           filters=[("date", ">=", pd.Timestamp(f"{year - 1}-12-01")),
                                    ("date", "<=", pd.Timestamp(f"{year}-12-31"))])
    c = pd.concat([pd.read_parquet(WRDS / "crsp_daily" / f"{y}.parquet",
                                   columns=["permno", "date", "prc", "ret", "vol", "cfacpr"])
                   for y in (year - 1, year) if (WRDS / "crsp_daily" / f"{y}.parquet").exists()])
    c["permno"] = c.permno.astype("int64")
    c = c.merge(keys, on=["permno", "date"]).drop_duplicates(["permno", "date"])
    for col in ["prc", "ret", "vol", "cfacpr"]:
        c[col] = pd.to_numeric(c[col], errors="coerce").astype("float64")
    c = c.sort_values(["permno", "date"]).reset_index(drop=True)
    g = c.groupby("permno", sort=False)
    c["prior_close"] = g.prc.shift().abs() / g.cfacpr.shift() * c.cfacpr
    return c[c.date.dt.year == year].reset_index(drop=True)


def raw_year(year):
    """Build a year of stock-day features from CRSP and Intraday Indicators."""
    c = crsp_year(year)
    cols = ["date", "sym_root", "sym_suffix", *IID.values(), *IID_EXTRA]
    iid = pd.read_parquet(WRDS / "intraday_indicators" / f"{year}.parquet", columns=cols)
    iid["date"] = pd.to_datetime(iid.date)
    link = pd.read_parquet(WRDS / "crsp_taq_links" / f"{year}.parquet", columns=["date", "sym_root", "sym_suffix", "permno"])
    link = link.dropna(subset=["permno"])
    link["date"] = pd.to_datetime(link.date)
    link["permno"] = link.permno.astype("int64")
    x = link_indicators(link, iid)
    for col in [*IID.values(), *IID_EXTRA]:
        x[col] = pd.to_numeric(x[col], errors="coerce").astype("float64")
    d = c.merge(x.drop(columns=["sym_root", "sym_suffix"]), on=["permno", "date"], how="left")
    prc = d.prc.abs()
    out = d[["permno", "date"]].copy()
    out["ret"], out["prc"], out["svol"] = d.ret, prc, d.vol
    out["ret_ov_iid"] = d.mid_after_open / d.prior_close - 1
    out["ret_in_iid"] = d.mid_before_close / d.mid_after_open - 1
    for target, source in IID.items():
        out[target] = d[source]
    dvol = prc * d.vol
    out["illiq_iid"] = np.where(dvol > 0, out.ret_in_iid.abs() / dvol * 1e6, np.nan)
    depth = d.bestbiddepth_share_tw + d.bestofrdepth_share_tw
    out["depth_dollar_iid"] = depth / 2 * prc
    out["depth_imb_iid"] = np.where(depth > 0, (d.bestbiddepth_share_tw - d.bestofrdepth_share_tw) / depth, np.nan)
    for col in ["ret", "ret_ov_iid", "ret_in_iid"]:
        out[col + "_abs"] = out[col].abs()
    out["svol_imb"] = d.buyvol_lr - d.sellvol_lr
    out["svol_imb_abs"] = out.svol_imb.abs()
    out["ntrades_imb"] = d.buynumtrades_lr - d.sellnumtrades_lr
    out["ntrades_imb_abs"] = out.ntrades_imb.abs()
    out["vwap_imb"] = d.vwavg_buy_price_lr - d.vwavg_sell_price_lr
    out = out[["permno", "date", *FEATURES]].replace([np.inf, -np.inf], np.nan)
    return out


def rolling_prev(values, permno, window=WINDOW):
    """Per-stock sums of the previous `window` rows: (sum x, sum x^2, count)."""
    v = np.isfinite(values)
    x = np.where(v, values, 0.0)
    frame = pd.DataFrame({"x": x, "x2": x * x, "n": v.astype("float64")})
    cs = frame.groupby(permno, sort=False).cumsum().to_numpy()
    i = np.arange(len(values))
    starts = pd.Series(i).groupby(permno, sort=False).transform("min").to_numpy()
    hi, lo = i - 1, i - 1 - window
    s_hi = np.where((hi >= starts)[:, None], cs[np.maximum(hi, 0)], 0.0)
    s_lo = np.where((lo >= starts)[:, None], cs[np.maximum(lo, 0)], 0.0)
    s = s_hi - s_lo
    return s[:, 0], s[:, 1], s[:, 2]


def standardize_year(year):
    """Scale the selected year using each stock’s trailing feature history."""
    prev = RAW / f"year={year - 1}.parquet"
    parts = [pd.read_parquet(p) for p in (prev, RAW / f"year={year}.parquet") if p.exists()]
    d = pd.concat(parts, ignore_index=True).sort_values(["permno", "date"]).reset_index(drop=True)
    permno = d.permno.to_numpy()
    out = d[["permno", "date"]].copy()
    for f in FEATURES:
        x = d[f].to_numpy("float64")
        s1, s2, n = rolling_prev(x, permno)
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = s1 / n
            var = (s2 - s1 * s1 / n) / (n - 1)
            sd = np.sqrt(np.where(var > 0, var, np.nan))
            z = (x - mean) / sd
        z[(n < MIN_PERIODS) | ~np.isfinite(z)] = np.nan
        out[f] = z.astype("float32")
    out = out[out.date.dt.year == year].reset_index(drop=True)
    out["permno"] = out.permno.astype("int32")
    return out


def main():
    """Build raw and standardized features for the selected scoring years."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--years", nargs="+", type=int, default=list(SCORE_YEARS))
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    FEAT.mkdir(parents=True, exist_ok=True)
    needed = sorted({y for y in args.years} | {y - 1 for y in args.years if y - 1 in YEARS})
    for y in needed:
        path = RAW / f"year={y}.parquet"
        if not path.exists():
            r = raw_year(y)
            r.to_parquet(path, index=False)
            print(f"raw {y}: {len(r):,} rows; IID linked {r.es.notna().mean():.1%}", flush=True)
    for y in args.years:
        z = standardize_year(y)
        z.to_parquet(FEAT / f"year={y}.parquet", index=False)
        print(f"standardized {y}: {len(z):,} rows; core complete {z[CORE].notna().all(axis=1).mean():.1%}", flush=True)


if __name__ == "__main__":
    main()
