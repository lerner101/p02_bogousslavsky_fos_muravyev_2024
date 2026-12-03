"""Table 9: ITI measures against PIN-type measures of informed trading.

Specification (paper p. 53): in each training sample, the informed-trade
indicator is regressed on ITI measures, the daily conditional probabilities of
informed trading from the PIN, APIN (Duarte-Young, `cpie_dy`), GPIN and OWR
models (Edwin Hu's release, as in the paper), controls, and fixed effects:

  (1) 13D patient trade    first 40 days of the 60-day window, filing FE
  (2) 13D impatient trade  last 20 days of the window, filing FE
  (3) insider trade        opportunistic insider sample, stock FE
  (4) short spike          short-interest spike sample, stock FE

Controls (winsorized at 0.05%/99.95% within each sample): effective spread,
price impact, lambda, depth, realized volatility, turnover, order imbalance,
absolute order imbalance, return, and the Duarte et al. (2020) indicator for an
above-average number of trades (`cpie_mech`; equal to trades > stock-year
mean). Sample: NYSE stocks (CRSP exchcd 1), price > $5 and market cap > $100M
at the previous month end, through 2012. Standard errors are clustered by
filing in (1)-(2) and by stock in (3)-(4).

Which ITI scores. The posted file blanks each ITI on the authors' own training
days, which are exactly these four samples, so the posted ITI(patient),
ITI(impatient), ITI(insider) and ITI(short) cannot be the trained-on measure
here. We use our reduced-feature out-of-fold scores (train_iti_reduced.py):
ITI_r(patient) and ITI_r(impatient) in (1)-(2); ITI_r(insider) in (3) and
ITI_r(short) in (4), next to the posted ITI(patient)/ITI(impatient), which are
not blanked on insider and short days. Two sensitivities are also written:
"all reduced" (every ITI from our models) and, for (3)-(4), "posted, outside
authors' sample" (posted ITI(insider)/ITI(short) on our sample days the
authors did not train on). The BCL measure is not publicly available and is
omitted.

Our samples start in 2005 (2007 for insiders: CMP classification needs three
prior years of TR data, which begins in 2004). Paper: 1994-2012.

Output: _output/replication/table9.csv  (spec, column, variable, coef, t)

Run: python src/replicate_table9.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_panel import winsorize  # noqa: E402
from regress import adjusted_within_r2, fe_ols  # noqa: E402

from settings import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
DERIVED = DATA_DIR / "derived"
PUBLIC = DATA_DIR / "public"
OUT = ROOT / "_output" / "replication"
START, END = "2005-01-01", "2012-12-31"
PINS = {"cpie_pin": "PIN", "cpie_dy": "APIN", "cpie_gpin": "GPIN", "cpie_owr": "OWR"}
CONTROLS = ["es", "pi", "lambda", "depth", "rvol", "turn", "oi", "absoi", "ret", "mech"]
POSTED = ["ITI(patient)", "ITI(impatient)", "ITI(insider)", "ITI(short)"]
REDUCED = {"patient": "ITI_r(patient)", "impatient": "ITI_r(impatient)",
           "insider": "ITI_r(insider)", "short": "ITI_r(short)"}


def daily():
    cols = ["permno", "date", "eligible", "exchcd", "es", "pi", "lambda", "depth", "rvol",
            "turn", "oi", "absoi", "ret", *POSTED]
    d = pd.read_parquet(DERIVED / "panel" / "daily.parquet", columns=cols,
                        filters=[("date", ">=", pd.Timestamp(START)), ("date", "<=", pd.Timestamp(END))])
    d = d[d.eligible & d.exchcd.eq(1)].drop(columns=["eligible", "exchcd"])
    pin = pd.concat([pd.read_parquet(PUBLIC / "pin_legacy_daily_through_2019" / f"year={y}",
                                     columns=["permno", "date", *PINS, "cpie_mech"])
                     for y in range(2005, 2013)], ignore_index=True)
    pin["permno"] = pin.permno.astype("int64")
    pin["date"] = pd.to_datetime(pin.date)
    pin = pin.rename(columns={**PINS, "cpie_mech": "mech"}).drop_duplicates(["permno", "date"])
    d = d.merge(pin, on=["permno", "date"], how="inner")
    oof = {}
    for key, name in REDUCED.items():
        o = pd.read_parquet(DERIVED / "iti_reduced" / "oof" / f"{key}.parquet", columns=["permno", "date", "oof"])
        oof[name] = o.groupby(["permno", "date"]).oof.mean()
    scores = pd.concat([pd.read_parquet(DERIVED / "iti_reduced" / "scores" / f"year={y}.parquet",
                                        columns=["permno", "date", *REDUCED.values()])
                        for y in range(2005, 2013)], ignore_index=True)
    d = d.merge(scores, on=["permno", "date"], how="left")
    return d, oof


def samples(d):
    """Assemble the four informed-trading samples for the Table 9 regressions."""
    lab = pd.read_parquet(DERIVED / "13d" / "labels_daily.parquet",
                          columns=["filing", "permno", "date", "itrade", "patient"])
    lab["permno"] = lab.permno.astype("int64")
    lab = lab.merge(d, on=["permno", "date"])
    ins = pd.read_parquet(DERIVED / "insider" / "labels_daily.parquet",
                          columns=["permno", "date", "opp_trade", "in_trade_sample", "in_authors_sample"])
    ins = ins[ins.in_trade_sample].merge(d, on=["permno", "date"])
    sho = pd.read_parquet(DERIVED / "short" / "labels_daily.parquet",
                          columns=["permno", "date", "spike", "in_authors_sample"])
    sho = sho.merge(d, on=["permno", "date"])
    return {
        1: (lab[lab.patient.eq(True)], "itrade", "filing"),
        2: (lab[lab.patient.eq(False)], "itrade", "filing"),
        3: (ins, "opp_trade", "permno"),
        4: (sho, "spike", "permno"),
    }


def regressors(col, spec):
    """ITI columns for one Table 9 column, and the trained-on measure for Adj. R2 ITI(x)."""
    own = {1: "patient", 2: "impatient", 3: "insider", 4: "short"}[col]
    if spec == "all reduced":
        xs = [REDUCED["patient"], REDUCED["impatient"]]
        if col == 3:
            xs.append(REDUCED["insider"])
        if col == 4:
            xs.append(REDUCED["short"])
    elif col in (1, 2):
        xs = [REDUCED["patient"], REDUCED["impatient"]]
    else:
        trained = REDUCED[own] if spec == "primary" else f"ITI({own})"
        xs = ["ITI(patient)", "ITI(impatient)", trained]
    return xs, next(x for x in xs if own in x)


def label(var):
    """Paper row name for a regressor (ITI_r(x) and ITI(x) both report as ITI(x))."""
    return var.replace("ITI_r(", "ITI(")


def run(col, spec, frame, y, fe, oof):
    """Estimate the Table 9 specifications and collect the coefficients and fit statistics."""
    xs, own = regressors(col, spec)
    s = frame.copy()
    # Out-of-fold scores on the model's own sample replace the full-panel scores.
    for name in REDUCED.values():
        held = oof[name].reindex(pd.MultiIndex.from_frame(s[["permno", "date"]])).to_numpy()
        s[name] = np.where(np.isfinite(held), held, s[name])
    if spec == "posted, outside authors' sample":
        s = s[~s.in_authors_sample]
    pins = list(PINS.values())
    s = s.dropna(subset=[y, *xs, *pins, *CONTROLS, fe])
    for c in CONTROLS:
        if c != "mech":
            s[c] = winsorize(s[c])
    full_x = [*xs, *pins, *CONTROLS]
    tab, st = fe_ols(s, y, full_x, fe=fe, cluster=(fe,))
    _, st_own = fe_ols(s, y, [own], fe=fe, cluster=(fe,))
    rows = [{"spec": spec, "column": col, "variable": label(v), "coef": tab.loc[v, "coef"], "t": tab.loc[v, "t"]}
            for v in [*xs, *pins]]
    rows += [{"spec": spec, "column": col, "variable": "Adj. R2", "coef": adjusted_within_r2(st, len(full_x)), "t": np.nan},
             {"spec": spec, "column": col, "variable": "Adj. R2 ITI(x)", "coef": adjusted_within_r2(st_own, 1), "t": np.nan},
             {"spec": spec, "column": col, "variable": "Obs.", "coef": st["nobs"], "t": np.nan},
             {"spec": spec, "column": col, "variable": "Positive share", "coef": s[y].mean(), "t": np.nan}]
    return rows


def main():
    """Write the Table 9 estimates for the primary and comparison specifications."""
    d, oof = daily()
    sm = samples(d)
    rows = []
    for spec in ["primary", "all reduced", "posted, outside authors' sample"]:
        for col, (frame, y, fe) in sm.items():
            if spec == "posted, outside authors' sample" and col in (1, 2):
                continue
            rows += run(col, spec, frame, y, fe, oof)
    out = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT / "table9.csv", index=False)
    print(out[out.spec == "primary"].pivot_table(index="variable", columns="column", values="coef",
                                                  sort=False).round(4).to_string())


if __name__ == "__main__":
    main()
