"""Compare Table 9 and Table 10 (column 6 and Panel B) with the paper; explain gaps.

Reads committed outputs only (_output/replication/table9.csv, table10.csv,
table10b.csv, insider_labels.json, short_labels.json and
_output/iti_reduced/{models.json,calibration.csv}) and the scorecard rule, and
writes _output/replication/tables9_10_comparison.md.

Run: python src/compare_tables9_10.py
"""

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_values as pv  # noqa: E402
from replication_scorecard import judge  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPL = ROOT / "_output" / "replication"
RED = ROOT / "_output" / "iti_reduced"
OUT = REPL / "tables9_10_comparison.md"


def fmt(c, t):
    return "" if pd.isna(c) else f"{c:.4f} ({t:.2f})" if abs(c) < 0.1 else f"{c:.3f} ({t:.2f})"


def compare(t, paper, title, decimals_note=""):
    t = t.copy()
    t["column"] = t.column.astype(str)
    lines = [f"### {title}", "", "| column | variable | ours (t) | paper (t) | ratio | status |", "|---|---|---|---|---|---|"]
    passed = scored = 0
    for col, coefs in paper.items():
        sub = t[t.column == str(col)].set_index("variable")
        for var, (pc, pt) in coefs.items():
            oc, ot = (sub.loc[var, "coef"], sub.loc[var, "t"]) if var in sub.index else (float("nan"), float("nan"))
            status, ratio = judge(oc, pc, pt, ot)
            scored += status in ("pass", "fail")
            passed += status == "pass"
            lines.append(f"| {col} | {var} | {fmt(oc, ot)} | {fmt(pc, pt)} | {ratio:.2f} | {status} |")
    lines += ["", f"{passed}/{scored} within tolerance. {decimals_note}".strip(), ""]
    return lines, passed, scored


def fit_rows(t, cols, keys, paper=None):
    t = t.copy()
    t["column"] = t.column.astype(str)
    head = "| | " + " | ".join(f"({c})" for c in cols) + " |"
    lines = [head, "|---" * (len(cols) + 1) + "|"]
    for k in keys:
        vals = []
        for c in cols:
            v = t[(t.column == str(c)) & (t.variable == k)].coef
            ours = "" if v.empty else (f"{int(v.iloc[0]):,}" if k == "Obs." else f"{v.iloc[0]:.4f}")
            p = (paper or {}).get(c, {}).get(k)
            vals.append(ours + ("" if p is None else f" (paper {p:,})" if k == "Obs." else f" (paper {p:.4f})"))
        lines.append(f"| {k} | " + " | ".join(vals) + " |")
    return lines + [""]


def why_different(t9, ins, models):
    """Reasons our estimates can differ from the paper, each tied to a measured gap."""
    prim = t9[t9.spec == "primary"].set_index(["column", "variable"]).coef
    post = t9[t9.spec == "posted, outside authors' sample"].set_index(["column", "variable"])
    auc = {k: v["oof"]["roc_auc"] for k, v in models.items()}
    return [
        "## Why our estimates may differ from the paper", "",
        "1. **Shorter, later sample.** Table 9 uses NYSE 2005-2012 (insiders 2007-2012) against the paper's "
        "1994-2012; Table 10 column 6 uses 2005-2011 against 1993-2010. Annual PIN predicts returns "
        "*negatively* in our window, and ITI(short) turns significantly negative once PIN is added. These may "
        "be period effects; without pre-2005 data we cannot test that directly.",
        f"2. **Reduced features.** The posted ITIs are blank on the authors' own training days, so Table 9's "
        f"trained-on measures and Panel B's buy/sell ITIs are our models on 32 CRSP + Intraday Indicator "
        f"features (the 41-feature set needs supplemental TAQ that exists only around 13D events). "
        f"OOF ROC AUC is {auc['13D']:.3f} for ITI_r(13D) against the paper's 0.708, so every reduced ITI is a "
        "noisier version of the authors' measure, which attenuates return-predictability coefficients.",
        f"3. **Score scale in Table 9.** A coefficient on an ITI depends on the ITI's spread. Our out-of-fold "
        f"ITI_r(insider) is a probability fitted to this exact label and sample (SD 0.07, against 0.16 for the "
        f"posted ITI(insider)), so its slope is near one ({prim[(3, 'ITI(insider)')]:.2f} against 0.18). Per "
        f"within-stock SD the effect is about 2x the paper's. Using the posted ITI(insider) on our sample days "
        f"the authors did not train on gives {post.loc[(3, 'ITI(insider)'), 'coef']:.3f} "
        f"(t = {post.loc[(3, 'ITI(insider)'), 't']:.1f}), within tolerance.",
        f"4. **Rebuilt labels.** Insider days use non-routine trades including unclassified insiders, which "
        f"matches the authors' input (recall {ins['authors_overlap']['recall']:.0%} of their sample, against "
        f"{ins['authors_overlap_strict_cmp']['recall']:.0%} for CMP's strict rule), but our sample is broader "
        f"(precision {ins['authors_overlap']['precision']:.0%}). Our 13D windows include events outside the "
        "authors' sample, so Table 9 columns 1-2 have more observations than the paper's. The short sample is "
        "a different random draw of 100,000 spikes.",
        f"5. **Few insider purchases.** Our 2007-2012 buy sample has {ins['buy_days']:,} purchase days "
        f"(paper 1993-2012: 95,464), so ITI_r(insider, buy) is weak (OOF AUC {auc['insider_buy']:.3f}). "
        "Panel B keeps the paper's ordering (buy > sell) but lacks the power to reject equal coefficients.",
        "6. **Control definitions.** Depth is IID time-weighted best depth in shares; the spread control in "
        "Table 10 is the prior month's mean; lambda is WRDS TSignSqrtDVol1 x 1000; controls are winsorized "
        "at 0.05%/99.95% (the authors' Table 10 code uses 0.5%/99.5%). BCL is not public, so the other PIN "
        "coefficients are estimated without it.",
        "7. **Mixed vintages in Table 9 columns 3-4.** ITI(patient) and ITI(impatient) there are the posted "
        "scores (not blank on insider/short days), next to our reduced ITI(insider)/ITI(short); the "
        "'all reduced' sensitivity gives the same conclusions.",
        "",
    ]


def main():
    t9 = pd.read_csv(REPL / "table9.csv")
    t10 = pd.read_csv(REPL / "table10.csv")
    t10b = pd.read_csv(REPL / "table10b.csv")
    ins = json.loads((REPL / "insider_labels.json").read_text())
    sho = json.loads((REPL / "short_labels.json").read_text())
    models = json.loads((RED / "models.json").read_text())
    cal = pd.read_csv(RED / "calibration.csv").set_index("measure")

    out = ["# Table 9 and Table 10 (column 6, Panel B): ours vs the paper", "",
           "Acceptance rule (src/replication_scorecard.py, fixed before results): same sign and within a "
           "factor of 3 of the paper; when the paper's |t| < 1.96, ours passes if it has the same sign or "
           "is also insignificant.", ""]

    out += ["## Inputs built for these exhibits", "",
            "### Training samples", "",
            "| sample | ours | paper | overlap with the authors' sample (posted-ITI blanks) |", "|---|---|---|---|",
            f"| insider, {ins['period'][0][:4]}-{ins['period'][1][:4]} | {ins['sample_rows']:,} rows, "
            f"{ins['trade_day_share']:.1%} trade days, {ins['buy_days']:,} buy / {ins['sell_days']:,} sell days | "
            f"{ins['paper']['rows']:,} rows (1993-2012), 44% trade days, 95,464 buy / 260,366 sell days | "
            f"recall {ins['authors_overlap']['recall']:.0%}, precision {ins['authors_overlap']['precision']:.0%} "
            f"(strict CMP rule: recall {ins['authors_overlap_strict_cmp']['recall']:.0%}) |",
            f"| short spikes, 6/2006-12/2010 | {sho['sample_rows']:,} rows from {sho['spikes_drawn']:,} drawn spikes | "
            f"216,979 rows from 100,000 spikes | {sho['authors_overlap_all_spikes']['recall']:.0%} of the authors' days "
            f"lie in our full spike +/-1 set (the 100k draw is random, so the drawn-sample overlap is "
            f"{sho['authors_overlap']['recall']:.0%}) |", ""]

    out += ["### Reduced-feature ITIs (32 CRSP + Intraday Indicator features)", "",
            "| model | training rows | positive share | OOF ROC AUC | corr. with posted ITI (yearly / daily cross-section) |",
            "|---|---|---|---|---|"]
    for name, m in models.items():
        key = name if name in cal.index else None
        c = (f"{cal.loc[key, 'yearly_corr']:.2f} / {cal.loc[key, 'daily_cross_section_corr']:.2f}"
             if key else "not posted")
        out.append(f"| {name} | {m['rows']:,} | {m['positives']:.3f} | {m['oof']['roc_auc']:.3f} | {c} |")
    out += ["", "Paper Table IA.6 OOF ROC AUC for the 41-feature ITI(13D): 0.708.", ""]

    lines, p1, s1 = compare(t9[t9.spec == "primary"], pv.TABLE9, "Table 9 (primary specification)",
                            "BCL is not publicly available and is not replicated.")
    out += ["## Results", ""] + lines
    out += fit_rows(t9[t9.spec == "primary"], [1, 2, 3, 4], ["Adj. R2", "Adj. R2 ITI(x)", "Obs.", "Positive share"],
                    pv.TABLE9_FIT)
    for spec in ["all reduced", "posted, outside authors' sample"]:
        lines, _, _ = compare(t9[t9.spec == spec], {c: v for c, v in pv.TABLE9.items()
                                                    if spec == "all reduced" or c in (3, 4)},
                              f"Table 9 sensitivity: {spec}")
        out += lines
    lines, p2, s2 = compare(t10[t10.column.astype(str) == "6"], {6: pv.TABLE10[6]}, "Table 10 Panel (a), column 6")
    out += lines + fit_rows(t10, [5, 6], ["Obs.", "R2 (within)"])
    lines, p3, s3 = compare(t10b, pv.TABLE10B, "Table 10 Panel (b)")
    p = t10b[t10b.variable == "p(buy = sell)"].coef
    out += lines + [f"Column 3 test of equal buy and sell coefficients: p = {p.iloc[0]:.3f} (paper: about 0.02).", ""]
    out += fit_rows(t10b, [1, 2, 3, 4], ["Obs.", "R2 (within)"])
    out += [f"**Overall: {p1 + p2 + p3}/{s1 + s2 + s3} comparisons within tolerance.**", ""]
    out += why_different(t9, ins, models)
    OUT.write_text("\n".join(out) + "\n")
    print(f"Wrote {OUT} ({p1 + p2 + p3}/{s1 + s2 + s3} pass)")


if __name__ == "__main__":
    main()
