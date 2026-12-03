"""Train and score reduced-feature ITIs on the 13D, insider and short samples.

Every model uses the 32 CRSP + Intraday Indicator features of
build_iid_features.py, so it can score the whole market (the 41-feature model
needs supplemental TAQ that exists only around 13D events). Models:

  ITI_r(13D)            13D windows, label: day with a 13D trade
  ITI_r(patient)        first 40 days of the 60-day window (days_to_filing > 20)
  ITI_r(impatient)      last 20 days of the window
  ITI_r(insider)        opportunistic insider trade days +/- 1 day
  ITI_r(insider, buy)   opportunistic purchase days +/- 1 day
  ITI_r(insider, sell)  opportunistic sale days +/- 1 day
  ITI_r(short)          short-interest spike days +/- 1 day

Estimation mirrors train_iti.py: five outer calendar folds give out-of-fold
(OOF) scores on the training sample, and hyperparameters are chosen inside each
outer-training set by five inner calendar folds (log loss), from a smaller grid
(GRID) to keep seven models affordable. 13D samples use train_iti.calendar_folds
(filing blocks that never split overlapping windows). Insider and short samples
use contiguous calendar blocks of events: an event cluster is a run of
consecutive sample days of one stock, so a trade day and its comparison days
always share a fold. A final model on the full sample scores all stock-days;
on a model's own training days the OOF score replaces it, so no exhibit uses
an in-sample score (the authors instead blank those days).

Outputs (_data/derived/iti_reduced/):
  oof/<name>.parquet, models/<name>.json, scores/year=YYYY.parquet
and _output/iti_reduced/models.json (sample sizes, selected parameters, OOF
metrics) and calibration.csv (agreement with the posted ITIs).

Run: python src/train_iti_reduced.py [train [names...]] [score] [calibrate]
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import ParameterGrid
from sklearn.metrics import log_loss

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_iid_features import CORE, FEAT, FEATURES, SCORE_YEARS  # noqa: E402
from train_iti import calendar_folds, classifier, metrics  # noqa: E402

from settings import DATA_DIR, START_DATE, config

ROOT = Path(__file__).resolve().parents[1]
DERIVED = DATA_DIR / "derived"
BASE = DERIVED / "iti_reduced"
OUT = ROOT / "_output" / "iti_reduced"
JOBS = 8
N_FOLDS = 5
GRID = {"max_depth": [3, 5], "learning_rate": [0.1], "n_estimators": [300], "min_child_weight": [10]}
NAMES = {
    "13D": "ITI_r(13D)", "patient": "ITI_r(patient)", "impatient": "ITI_r(impatient)",
    "insider": "ITI_r(insider)", "insider_buy": "ITI_r(insider, buy)",
    "insider_sell": "ITI_r(insider, sell)", "short": "ITI_r(short)",
}
POSTED = {"13D": "ITI(13D)", "patient": "ITI(patient)", "impatient": "ITI(impatient)",
          "insider": "ITI(insider)", "short": "ITI(short)"}
INSIDER = {"insider": ("in_trade_sample", "opp_trade"), "insider_buy": ("in_buy_sample", "opp_buy"),
           "insider_sell": ("in_sell_sample", "opp_sell")}


def thirteen_d_labels():
    lab = pd.read_parquet(DERIVED / "13d" / "labels_daily.parquet",
                          columns=["filing", "permno", "date", "filing_date", "itrade", "patient"])
    lab = lab[lab.filing_date.dt.year.between(START_DATE.year, config("PAPER_13D_LAST_YEAR")) & lab.date.ge(START_DATE)].copy()
    lab["permno"] = lab.permno.astype("int64")
    return lab.reset_index(drop=True)


def load_target(name):
    """Universe rows for one model: permno, date, y, fold, train (bool).

    The model trains on rows with `train`; each outer-fold model also scores
    the universe rows of its held-out fold. For the 13D family the universe is
    every 13D window day, so ITI_r(patient) has OOF scores on impatient days
    and vice versa. For the insider family it is the full insider sample, with
    folds shared by the trade, buy and sell models.
    """
    if name in ("13D", "patient", "impatient"):
        lab = thirteen_d_labels()
        lab["fold"] = calendar_folds(lab).to_numpy()
        lab["train"] = True if name == "13D" else lab.patient.eq(name == "patient")
        return lab.rename(columns={"itrade": "y"}).drop(columns="patient")
    if name in INSIDER:
        sample, label = INSIDER[name]
        d = pd.read_parquet(DERIVED / "insider" / "labels_daily.parquet",
                            columns=["permno", "date", sample, label])
        d = d.rename(columns={label: "y", sample: "train"})
    else:
        d = pd.read_parquet(DERIVED / "short" / "labels_daily.parquet", columns=["permno", "date", "spike"])
        d = d.rename(columns={"spike": "y"})
        d["train"] = True
    d = d.sort_values(["permno", "date"]).reset_index(drop=True)
    d["permno"] = d.permno.astype("int64")
    # A cluster is a run of one stock's sample days with no gap over 5 calendar days.
    new = d.permno.ne(d.permno.shift()) | d.date.diff().dt.days.gt(5)
    d["cluster"] = new.cumsum()
    d["fold"] = block_folds(d)
    return d


def block_folds(d, n=N_FOLDS):
    """Contiguous calendar blocks of event clusters with about equal cluster counts."""
    start = d.groupby("cluster").date.min().sort_values(kind="stable")
    fold = pd.Series(np.arange(len(start)) * n // len(start), index=start.index)
    return d.cluster.map(fold).astype(int).to_numpy()


def inner_folds(rows):
    if "filing" in rows:
        f = pd.Series(calendar_folds(rows).to_numpy(), index=rows.filing.to_numpy())
        return rows.filing.map(f.groupby(level=0).first()).to_numpy()
    return block_folds(rows)


def attach_features(d):
    parts = []
    for y in sorted(d.date.dt.year.unique()):
        f = pd.read_parquet(FEAT / f"year={y}.parquet")
        f["permno"] = f.permno.astype("int64")
        parts.append(d[d.date.dt.year == y].merge(f, on=["permno", "date"], how="left", validate="many_to_one"))
    out = pd.concat(parts, ignore_index=True)
    return out[out[CORE].notna().all(axis=1)].reset_index(drop=True)


def select(train, name):
    folds = inner_folds(train)
    best, rows = None, []
    for params in ParameterGrid(GRID):
        losses = []
        for k in range(N_FOLDS):
            a, b = train[folds != k], train[folds == k]
            if b.empty or a.y.nunique() < 2:
                continue
            m = classifier(params, JOBS).fit(a[FEATURES], a.y)
            losses.append(log_loss(b.y, m.predict_proba(b[FEATURES])[:, 1], labels=[0, 1]))
        rows.append({**params, "mean_log_loss": float(np.mean(losses))})
        if best is None or rows[-1]["mean_log_loss"] < best[1]:
            best = (params, rows[-1]["mean_log_loss"])
    return best[0], rows


def train(name):
    u = attach_features(load_target(name))
    u["oof"] = np.nan
    d = u[u.train]
    selected = {}
    for k in range(N_FOLDS):
        a = d[d.fold != k]
        b = u[u.fold == k]
        params, _ = select(a, name)
        m = classifier(params, JOBS).fit(a[FEATURES], a.y)
        u.loc[b.index, "oof"] = m.predict_proba(b[FEATURES])[:, 1]
        selected[k] = params
        print(f"{name}: outer fold {k} done ({len(b):,} rows, {params})", flush=True)
    d = u[u.train]
    params, grid = select(d, name)
    final = classifier(params, JOBS).fit(d[FEATURES], d.y)
    (BASE / "models").mkdir(parents=True, exist_ok=True)
    (BASE / "oof").mkdir(parents=True, exist_ok=True)
    # Save the Booster: XGBClassifier.save_model fails under xgboost 3.0 with scikit-learn 1.7.
    final.get_booster().save_model(BASE / "models" / f"{name}.json")
    keep = [c for c in ["filing", "permno", "date", "y", "fold", "train", "oof"] if c in u]
    u[keep].to_parquet(BASE / "oof" / f"{name}.parquet", index=False)
    by_fold = {int(k): metrics(g.y, g.oof) for k, g in d.groupby("fold")}
    report = {"rows": len(d), "positives": float(d.y.mean()), "start": str(d.date.min().date()),
              "end": str(d.date.max().date()), "selected_outer": selected, "selected_final": params,
              "final_grid": grid, "oof": metrics(d.y, d.oof), "oof_by_fold": by_fold}
    path = OUT / "models.json"
    allr = json.loads(path.read_text()) if path.exists() else {}
    allr[name] = report
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(allr, indent=2, default=str) + "\n")
    print(f"{name}: OOF {report['oof']}", flush=True)


def score():
    import xgboost as xgb
    models = {}
    for name in NAMES:
        p = BASE / "models" / f"{name}.json"
        if p.exists():
            m = xgb.Booster()
            m.load_model(p)
            models[name] = m
    oof = {}
    for name in models:
        o = pd.read_parquet(BASE / "oof" / f"{name}.parquet", columns=["permno", "date", "oof"])
        oof[name] = o.groupby(["permno", "date"]).oof.mean()
    (BASE / "scores").mkdir(parents=True, exist_ok=True)
    coverage = {}
    for y in SCORE_YEARS:
        f = pd.read_parquet(FEAT / f"year={y}.parquet")
        ok = f[CORE].notna().all(axis=1).to_numpy()
        out = f[["permno", "date"]].copy()
        out["permno"] = out.permno.astype("int64")
        idx = pd.MultiIndex.from_frame(out[["permno", "date"]])
        for name, m in models.items():
            s = np.full(len(f), np.nan, dtype="float32")
            s[ok] = m.predict(xgb.DMatrix(f.loc[ok, FEATURES], feature_names=FEATURES))
            held = oof[name].reindex(idx).to_numpy()
            s = np.where(np.isfinite(held), held, s).astype("float32")
            out[NAMES[name]] = s
        out.to_parquet(BASE / "scores" / f"year={y}.parquet", index=False)
        coverage[y] = float(ok.mean())
        print(f"scored {y}: {ok.mean():.1%} of stock-days", flush=True)
    manifest = {"models": [NAMES[n] for n in models], "years": list(SCORE_YEARS), "scored_share": coverage,
                "rule": "final full-sample model; OOF score on the model's own sample days"}
    (BASE / "scores_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def calibrate():
    """Agreement of each reduced ITI with the posted ITI of the same training data."""
    rows = []
    for y in SCORE_YEARS:
        s = pd.read_parquet(BASE / "scores" / f"year={y}.parquet")
        d = pd.read_parquet(DATA_DIR / "derived/panel/daily.parquet",
                            columns=["permno", "date", "eligible", *POSTED.values()],
                            filters=[("date", ">=", pd.Timestamp(f"{y}-01-01")),
                                     ("date", "<=", pd.Timestamp(f"{y}-12-31"))])
        d = d[d.eligible].merge(s, on=["permno", "date"])
        for key, posted in POSTED.items():
            ours = NAMES[key]
            if ours not in d:
                continue
            x = d[[ours, posted, "date"]].dropna()
            daily = x.groupby("date")[[ours, posted]].corr().xs(ours, level=1)[posted]
            rows.append({"measure": key, "year": y, "rows": len(x),
                         "pooled_corr": x[ours].corr(x[posted]), "mean_daily_corr": daily.mean(),
                         "ours_mean": x[ours].mean(), "posted_mean": x[posted].mean()})
    c = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    c.to_csv(OUT / "calibration_by_year.csv", index=False)
    # Row-weighted averages of the yearly correlations.
    w = c.assign(wp=c.pooled_corr * c.rows, wd=c.mean_daily_corr * c.rows)
    s = w.groupby("measure").agg(rows=("rows", "sum"), wp=("wp", "sum"), wd=("wd", "sum"),
                                 ours_mean=("ours_mean", "mean"), posted_mean=("posted_mean", "mean"))
    s["yearly_corr"] = s.wp / s.rows
    s["daily_cross_section_corr"] = s.wd / s.rows
    s = s.drop(columns=["wp", "wd"]).reset_index()
    s.to_csv(OUT / "calibration.csv", index=False)
    print(s.to_string(index=False))


def main():
    args = sys.argv[1:] or ["train", "score", "calibrate"]
    if "train" in args:
        wanted = [a for a in args if a in NAMES] or list(NAMES)
        for name in wanted:
            train(name)
    if "score" in args:
        score()
    if "calibrate" in args:
        calibrate()


if __name__ == "__main__":
    main()
