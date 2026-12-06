"""LaTeX tables and number macros for reports/report.tex, from committed outputs.

The report imports generated replication tables, diagnostic tables and text statistics
from _output/report/.
Run after replication_scorecard.py and validation_exhibits.py.

Run: python src/report_latex_tables.py
"""

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_values as pv  # noqa: E402
from settings import END_DATE, START_DATE, UPDATE_END_DATE, UPDATE_START_DATE, config  # noqa: E402
from replicate_table9 import END as TABLE9_END, START as TABLE9_START  # noqa: E402
from build_iid_features import FEATURES as REDUCED_FEATURES  # noqa: E402
from iti_features import FEATURES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "_output"
REPL = OUTPUT / "replication"
REPORT = OUTPUT / "report"
UPDATE = OUTPUT / "update"


def tex_name(s):
    s = s.replace("&", r"\&").replace("#", r"\#")
    return s.replace("%", r"\%").replace("*", r"$\times$").replace("_", r"\_")


def regression_table(csv, paper, path, decimals=4, spec=None):
    """Format project estimates beside the corresponding published values."""
    t = pd.read_csv(csv)
    if spec is not None:
        t = t[t.spec == spec]
    t["column"] = t.column.astype(str)
    cols = [str(c) for c in paper]
    variables = list(dict.fromkeys(v for c in paper.values() for v in c))
    lines = [r"\begin{tabular}{l" + "rr" * len(cols) + "}", r"\toprule",
             " & " + " & ".join(rf"\multicolumn{{2}}{{c}}{{({c})}}" for c in cols) + r" \\",
             " & " + " & ".join(["Ours & Paper"] * len(cols)) + r" \\", r"\midrule"]
    for var in variables:
        coef, tstat = [tex_name(var)], [""]
        for c in cols:
            ours = t[(t.column == c) & (t.variable == var)]
            p = paper[int(c)].get(var)
            coef += [f"{ours.coef.iloc[0]:.{decimals}f}" if len(ours) else "",
                     f"{p[0]:.{decimals}f}" if p else ""]
            tstat += [f"({ours.t.iloc[0]:.2f})" if len(ours) else "", f"({p[1]:.2f})" if p else ""]
        lines += [" & ".join(coef) + r" \\", " & ".join(tstat) + r" \\"]
    obs = ["Obs."]
    for c in cols:
        o = t[(t.column == c) & (t.variable == "Obs.")]
        obs += [f"{int(o.coef.iloc[0]):,}" if len(o) else "", ""]
    lines += [r"\midrule", " & ".join(obs) + r" \\", r"\bottomrule", r"\end{tabular}"]
    path.write_text("\n".join(lines) + "\n")


def fmt_num(x):
    """Format a number for a table cell without scientific notation leaking as plain text.

    Whole numbers print as integers with thousands separators, small magnitudes
    as LaTeX powers of ten, and everything else with five significant digits.
    """
    if pd.isna(x):
        return "--"
    x = float(x)
    if x.is_integer() and abs(x) >= 1000:
        return f"{int(x):,}"
    if x != 0 and (abs(x) < 1e-3 or abs(x) >= 1e7):
        mantissa, exponent = f"{x:.3e}".split("e")
        return rf"${mantissa}\times10^{{{int(exponent)}}}$"
    text = f"{x:,.5g}" if abs(x) < 1e5 else f"{x:,.0f}"
    return text


def latex_frame(frame):
    """Render a frame to tabular code: labels escaped, numeric cells via fmt_num."""
    frame = frame.copy()
    numeric = frame.select_dtypes("number").columns
    for column in numeric:
        frame[column] = frame[column].map(fmt_num)
    other = [c for c in frame.columns if c not in numeric]
    for column in other:
        frame[column] = frame[column].map(lambda v: "--" if pd.isna(v) else tex_name(str(v)))
    frame.columns = [tex_name(str(c)) for c in frame.columns]
    return frame.to_latex(index=False, escape=False, column_format="l" + "r" * (frame.shape[1] - 1))


def dataframe_table(frame, path):
    """Write a TeX table with escaped labels and readable numeric precision."""
    path.write_text(latex_frame(frame), encoding="utf-8")


def initial_replication_tables():
    """Render the descriptive table and every fitted specification in Tables 2–4."""
    summary = pd.read_csv(REPL / "table1_comparison.csv")
    columns = {"variable": "Variable", "n": "Rows", "mean": "Mean", "sd": "SD",
               "sd_within": "Within SD", "p50": "Median", "paper_mean": "Paper mean"}
    dataframe_table(summary[list(columns)].rename(columns=columns), REPORT / "table1.tex")
    benchmarks = pd.read_csv(REPL / "tables_comparison.csv", dtype={"column": str})
    for number in (2, 3, 4):
        estimates = pd.read_csv(REPL / f"table{number}.csv", dtype={"column": str})
        paper = benchmarks.loc[benchmarks.table.eq(number)].drop(columns="table")
        comparison = estimates.merge(paper[["column", "variable", "paper_coef", "paper_t"]],
                                     on=["column", "variable"], how="left", validate="one_to_one")
        comparison["Project"] = [
            f"{fmt_num(estimate)} ({t:.2f})" if pd.notna(t) else fmt_num(estimate)
            for estimate, t in zip(comparison.coef, comparison.t)
        ]
        comparison["Paper"] = [
            f"{fmt_num(estimate)} ({t:.2f})" if pd.notna(t) else fmt_num(estimate)
            for estimate, t in zip(comparison.paper_coef, comparison.paper_t)
        ]
        comparison["Estimate"] = [
            project if pd.isna(benchmark) else f"{project} / {paper}"
            for project, paper, benchmark in zip(comparison.Project, comparison.Paper, comparison.paper_coef)
        ]
        matrix = comparison.pivot(index="variable", columns="column", values="Estimate")
        matrix = matrix.reindex(index=estimates.variable.unique(), columns=estimates.column.unique())
        dataframe_table(matrix.rename_axis("Term").reset_index(), REPORT / f"table{number}.tex")


def diagnostic_tables():
    """Typeset compact audit, sample, sensitivity and calibration outputs."""
    specs = {
        "label_audit": (
            # Frozen single-run score; the doit output was rescored after fixes.
            ROOT / "data_manual" / "13d_audit" / "holdout_eval_frozen.md",
            "Out-of-sample extraction accuracy: the extractor was scored once on 15 held-out "
            "filings before any further change. Two fixes prompted by these misses were applied "
            "afterward, so rescoring the same filings would no longer be out-of-sample. The "
            "reference transcription was independent of the extractor and awaits human verification.",
        ),
        "model_performance": (
            OUTPUT / "ml_model/model_performance.csv",
            "Calendar-fold evaluation measures performance on unseen filing windows. "
            "The author-window subset has higher pooled discrimination than the primary sample.",
        ),
        "group_performance": (
            REPL / "table3_model_performance.csv",
            "The volume features are the strongest standalone group by ROC AUC.",
        ),
        "turnover_diagnostics": (
            REPL / "table2_turnover_diagnostics.csv",
            "The dollar-volume proxy has a much larger extreme tail than share turnover, "
            "and both definitions flag quantities that merit a filing-level check.",
        ),
        "turnover_sensitivity": (
            REPL / "table2_turnover_sensitivity.csv",
            "Turnover-based estimates are sensitive to unusually large reported trades. "
            "The same six specifications are compared after winsorizing or dropping turnover above one.",
        ),
        "portfolio_deciles": (
            REPL / "table11.csv",
            "Monthly returns and four-factor alphas across all deciles. The ITI(13D) and "
            "ITI(impatient) spreads are more pronounced than the insider and short-interest spreads.",
        ),
        "earnings_specifications": (
            REPL / "figure4_diagnosis.csv",
            "The day-zero earnings coefficient changes little as the event-time sequence and controls are refined.",
        ),
        "earnings_subperiods": (
            REPL / "figure4_subperiods.csv",
            "Large earnings surprises have a stronger day-zero ITI response than small surprises in each subperiod.",
        ),
        "reduced_calibration": (
            OUTPUT / "iti_reduced/calibration.csv",
            "Reduced-feature impatient and short-sale scores correlate more strongly with the posted "
            "measures than the reduced-feature insider score.",
        ),
    }
    lines = []
    for name, (source, caption) in specs.items():
        if source.suffix == ".md":
            # Use the compact summary above the filing-level audit export.
            summary = source.read_text(encoding="utf-8").split("## By filing", 1)[0]
            rows = [line.strip("| ").split("|") for line in summary.splitlines() if line.startswith("|")]
            frame = pd.DataFrame([[value.strip() for value in row] for row in rows[2:]],
                                 columns=[value.strip() for value in rows[0]])
        else:
            frame = pd.read_csv(source)
        if name == "turnover_sensitivity":
            frame = frame.loc[frame.variable.isin(["ITI", "Obs.", "Adj. R2 (within)"])]
        if name == "portfolio_deciles":
            frame = frame.pivot(index="portfolio", columns="measure", values="alpha")
            frame = (100 * frame.reindex(["Low", *map(str, range(2, 10)), "High", "H-L"])).reset_index()
            caption = "Monthly four-factor alphas, in percent, across all deciles. " + caption.split(". ", 1)[1]
        if name == "earnings_specifications":
            frame = frame.loc[:, ["step", "day0_coef", "day_minus1_coef", "day1_coef", "nobs"]]
        if name == "earnings_subperiods":
            frame = frame.loc[:, ["period", "group", "day0_coef", "day0_se", "n_events"]]
        frame.columns = frame.columns.str.replace("_", " ")
        lines.extend([r"\begin{table}[H]", r"\centering\small", rf"\caption{{{caption}}}",
                      r"\resizebox{\textwidth}{!}{" +
                      latex_frame(frame).strip() +
                      "}", r"\end{table}"])
    (REPORT / "diagnostic_tables.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def table11(path):
    """Format the return and alpha comparisons for ITI portfolios."""
    t = pd.read_csv(REPL / "table11.csv")
    lines = [r"\begin{tabular}{lrrrrrrrr}", r"\toprule",
             r" & \multicolumn{4}{c}{Raw return} & \multicolumn{4}{c}{FF4 alpha} \\",
             r"\cmidrule(lr){2-5}\cmidrule(lr){6-9}",
             r"Sort variable & Low & High & H$-$L (ours) & H$-$L (paper) & Low & High & H$-$L (ours) & H$-$L (paper) \\",
             r"\midrule"]
    for name in pv.ITI_NAMES:
        g = t[t.measure == name].set_index("portfolio")
        hl = g.loc["H-L"]
        lines.append(
            f"{name} & {g.loc['Low', 'raw']*100:.2f} & {g.loc['High', 'raw']*100:.2f} & "
            f"{hl.raw*100:.2f} ({hl.raw_t:.1f}) & {pv.TABLE11_RAW[name][-1]*100:.2f} ({pv.TABLE11_RAW_HL_T[name]:.1f}) & "
            f"{g.loc['Low', 'alpha']*100:.2f} & {g.loc['High', 'alpha']*100:.2f} & "
            f"{hl.alpha*100:.2f} ({hl.alpha_t:.1f}) & {pv.TABLE11_ALPHA[name][-1]*100:.2f} ({pv.TABLE11_ALPHA_HL_T[name]:.1f}) \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    path.write_text("\n".join(lines) + "\n")


def table11_update(path):
    """High-minus-low spread and alpha: paper, our 2005-2019 replication and the 2020-2024 update."""
    c = pd.read_csv(UPDATE / "table11_comparison.csv")
    periods = [("paper", "Paper"), ("replication", "Ours"), ("update", "Update")]

    def cell(row, period, kind):
        return f"{row[f'{period}_{kind}'] * 100:.2f} ({row[f'{period}_{kind}_t']:.1f})"

    lines = [r"\begin{tabular}{lrrrrrr}", r"\toprule",
             r" & \multicolumn{3}{c}{H$-$L raw return} & \multicolumn{3}{c}{H$-$L FF4 alpha} \\",
             r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
             r"Sort variable & " + " & ".join(
                 f"{label} ({years})" for _ in range(2) for label, years in
                 [("Paper", "1993--2019"), ("Ours", f"{START_DATE.year}--{config('PAPER_END_DATE').year}"),
                  ("Update", f"{UPDATE_START_DATE.year}--{UPDATE_END_DATE.year}")]) + r" \\",
             r"\midrule"]
    for _, row in c.iterrows():
        lines.append(row.measure + " & " + " & ".join(
            [cell(row, period, "raw") for period, _ in periods] +
            [cell(row, period, "alpha") for period, _ in periods]) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    path.write_text("\n".join(lines) + "\n")


def update_macros():
    """Numbers quoted in the report's Updated Results section."""
    c = pd.read_csv(UPDATE / "table11_comparison.csv").set_index("measure")
    years = pd.read_csv(UPDATE / "hl_by_year.csv")
    summary = json.loads((UPDATE / "summary.json").read_text())
    y13 = years[years.measure == "ITI(13D)"].set_index("year")
    best = y13.alpha.idxmax()
    return {
        "UpdateYears": f"{UPDATE_START_DATE.year}--{UPDATE_END_DATE.year}",
        "UpdateLastWeek": summary["last_formation_week"],
        "UpdateWeeks": summary["weeks"], "UpdateStockWeeks": f"{summary['stock_weeks']:,}",
        "UpdateAlpha": f"{c.loc['ITI(13D)', 'update_alpha'] * 100:.2f}",
        "UpdateAlphaT": f"{c.loc['ITI(13D)', 'update_alpha_t']:.1f}",
        "UpdateImpAlpha": f"{c.loc['ITI(impatient)', 'update_alpha'] * 100:.2f}",
        "UpdateImpAlphaT": f"{c.loc['ITI(impatient)', 'update_alpha_t']:.1f}",
        "UpdateInsAlpha": f"{c.loc['ITI(insider)', 'update_alpha'] * 100:.2f}",
        "UpdateInsAlphaT": f"{c.loc['ITI(insider)', 'update_alpha_t']:.1f}",
        "UpdatePositiveYears": int((y13.alpha > 0).sum()), "UpdateYearCount": len(y13),
        "UpdateBestYear": int(best), "UpdateBestAlpha": f"{y13.loc[best, 'alpha'] * 100:.2f}",
        "UpdateBestAlphaT": f"{y13.loc[best, 'alpha_t']:.1f}",
    }


def stats(path):
    """Generate the numerical values cited in the report text and captions."""
    card = json.loads((REPORT / "scorecard.json").read_text())
    estimates = pd.read_csv(REPORT / "scorecard.csv").set_index(["exhibit", "item"])
    val = json.loads((REPORT / "validation_summary.json").read_text())
    perf = pd.read_csv(OUTPUT / "ml_model" / "model_performance.csv")
    pooled = perf[(perf["sample"] == "primary") & (perf.fold == "pooled")].iloc[0]
    agree = pd.read_csv(OUTPUT / "ml_model" / "agreement_overall.csv", index_col=0).iloc[:, 0]
    t10 = pd.read_csv(REPL / "table10.csv")
    t10["column"] = t10.column.astype(str)
    c1 = t10[(t10.column == "1") & (t10.variable == "ITI(13D)")].iloc[0]
    t11 = pd.read_csv(REPL / "table11.csv").set_index(["measure", "portfolio"])
    f4a = pd.read_csv(REPL / "figure4a.csv").set_index("day")
    f4c = pd.read_csv(REPL / "figure4c.csv").set_index("day")
    ia5 = pd.read_csv(REPL / "figureIA5.csv").set_index("day")
    f1 = pd.read_csv(REPL / "figure1.csv")
    c6 = t10[t10.column == "6"].set_index("variable")
    t10b = pd.read_csv(REPL / "table10b.csv")
    t10b["column"] = t10b.column.astype(str)
    b1 = t10b[(t10b.column == "1") & (t10b.variable == "ITI(insider, buy)")].iloc[0]
    bs_p = t10b[t10b.variable == "p(buy = sell)"].coef.iloc[0]
    t9 = pd.read_csv(REPL / "table9.csv")
    t9 = t9[t9.spec == "primary"].set_index(["column", "variable"])
    post9 = pd.read_csv(REPL / "table9.csv")
    post9 = post9[post9.spec == "posted, outside authors' sample"].set_index(["column", "variable"])
    ins = json.loads((REPL / "insider_labels.json").read_text())
    sho = json.loads((REPL / "short_labels.json").read_text())
    red = json.loads((OUTPUT / "iti_reduced" / "models.json").read_text())
    cal = pd.read_csv(OUTPUT / "iti_reduced" / "calibration.csv").set_index("measure")
    alpha = t11.loc[("ITI(13D)", "H-L"), "alpha"]
    macros = {
        "SampleYears": f"{START_DATE.year}--{END_DATE.year}",
        "TrainingEndYear": config("PAPER_13D_LAST_YEAR"),
        "FullFeatures": len(FEATURES),
        "ReducedFeatures": len(REDUCED_FEATURES),
        "AlphaRatio": f"{alpha / pv.TABLE11_ALPHA['ITI(13D)'][-1]:.2f}",
        "TenRatioPercent": f"{100 * c1.coef / pv.TABLE10[1]['ITI(13D)'][0]:.0f}",
        "SmallEarningsRatio": f"{estimates.loc[('Figure 4(b)', 'small day -1'), 'ratio']:.2f}",
        "SpreadInteractionRatio": f"{estimates.loc[('Table 5', 'col 3: ret*ES%'), 'ratio']:.2f}",
        "SpreadInteractionPaperT": f"{pv.TABLE5[3]['ret*ES%'][1]:.2f}",
        "TrainingCoverageFloor": f"{100 * val['tolerances']['min_input_coverage']:.0f}",
        "NewsDayZero": f"{f4c.loc[0, 'coef']:.3f}",
        "NewsDayZeroPaper": f"{f4c.loc[0, 'paper']:.3f}",
        "NewsDays": f"{int(f4c.loc[0, 'n_news_days']):,}",
        "InsiderPaperShare": f"{pv.INSIDER_SAMPLE['trade_day_share'] * 100:.0f}",
        "NineImpOnePaper": f"{pv.TABLE9[1]['ITI(impatient)'][0]:.3f}",
        "NineImpTwoPaper": f"{pv.TABLE9[2]['ITI(impatient)'][0]:.3f}",
        "NineInsiderRatio": f"{t9.loc[(3, 'ITI(insider)'), 'coef'] / pv.TABLE9[3]['ITI(insider)'][0]:.1f}",
        "TenBuyPaper": f"{pv.TABLE10B[1]['ITI(insider, buy)'][0]:.4f}",
        "TenBuySellPaperP": f"{pv.TABLE10B_BUY_SELL_P:.2f}",

        "ScoreScored": card["scored"], "ScorePassed": card["passed"],
        "ScoreBand": f"{card['ratio_band']:g}",
        "TrainRows": f"{int(pooled.rows):,}", "ModelAUC": f"{pooled.roc_auc:.3f}",
        "PaperAUC": f"{pv.IA6_XGB['roc_auc']:.3f}",
        "AgreePearson": f"{agree['pearson']:.2f}", "AgreeRows": f"{int(agree['rows']):,}",
        "AgreeStocks": f"{int(agree['stocks']):,}",
        "TenCoef": f"{c1.coef:.4f}", "TenT": f"{c1.t:.2f}",
        "ElevenAlpha": f"{t11.loc[('ITI(13D)', 'H-L'), 'alpha']*100:.2f}",
        "ElevenAlphaT": f"{t11.loc[('ITI(13D)', 'H-L'), 'alpha_t']:.1f}",
        "ImpAlpha": f"{t11.loc[('ITI(impatient)', 'H-L'), 'alpha']*100:.2f}",
        "FourDayZero": f"{f4a.loc[0, 'coef']:.3f}", "FourDayZeroPaper": f"{dict(zip(pv.DAYS, pv.FIG4A))[0]:.3f}",
        "IAFiveDayOne": f"{ia5.loc[1, 'coef']:.3f}", "IAFiveEvents": f"{int(ia5.n_events.iloc[0]):,}",
        "FigOneIti": f"{f1.iti_adjusted_r2.mean():.3f}", "FigOneCtrl": f"{f1.controls_adjusted_r2.mean():.3f}",
        "FigOnePaperIti": f"{f1.paper_iti_adjusted_r2.mean():.3f}",
        "ItradeOurs": f"{val['itrade_ours']:.3f}", "ItradePaper": f"{val['itrade_paper']:.3f}",
        "VolRatioMin": f"{val['volume_ratio_min']:.3f}",
        "MinCoverage": f"{val['min_input_coverage_train']:.2f}",
        "MinCoverageYear": val["min_input_coverage_year"],
        "MinPearson": f"{val['min_yearly_pearson']:.2f}",
        "TenSixCoef": f"{c6.loc['ITI(13D)', 'coef']:.4f}", "TenSixT": f"{c6.loc['ITI(13D)', 't']:.2f}",
        "TenSixPin": f"{c6.loc['PIN', 'coef']:.4f}", "TenSixPinT": f"{c6.loc['PIN', 't']:.2f}",
        "TenSixObs": f"{int(c6.loc['Obs.', 'coef']):,}",
        "TenBuyCoef": f"{b1.coef:.4f}", "TenBuyT": f"{b1.t:.2f}", "TenBuySellP": f"{bs_p:.2f}",
        "NineImpOne": f"{t9.loc[(1, 'ITI(impatient)'), 'coef']:.3f}",
        "NineImpTwo": f"{t9.loc[(2, 'ITI(impatient)'), 'coef']:.3f}",
        "NineInsiderPosted": f"{post9.loc[(3, 'ITI(insider)'), 'coef']:.3f}",
        "NineInsiderPostedT": f"{post9.loc[(3, 'ITI(insider)'), 't']:.1f}",
        "InsiderRecall": f"{ins['authors_overlap']['recall'] * 100:.0f}",
        "InsiderStrictRecall": f"{ins['authors_overlap_strict_cmp']['recall'] * 100:.0f}",
        "InsiderTradeShare": f"{ins['trade_day_share'] * 100:.1f}",
        "InsiderBuyDays": f"{ins['buy_days']:,}",
        "ShortCoverage": f"{sho['authors_overlap_all_spikes']['recall'] * 100:.0f}",
        "ReducedAUC": f"{red['13D']['oof']['roc_auc']:.3f}",
        "ReducedBuyAUC": f"{red['insider_buy']['oof']['roc_auc']:.3f}",
        "ReducedCorrImp": f"{cal.loc['impatient', 'yearly_corr']:.2f}",
        "ReducedCorrIns": f"{cal.loc['insider', 'yearly_corr']:.2f}",
        "InsiderYears": "--".join(d[:4] for d in ins["period"]),
        "NineYears": f"{TABLE9_START[:4]}--{TABLE9_END[:4]}",
        "PinYears": f"{START_DATE.year}--{pv.PIN_ANNUAL_LAST_YEAR + 1}",
        "PaperPinYears": "--".join(map(str, pv.PAPER_PIN_SAMPLE)),
        **update_macros(),
    }
    path.write_text("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in macros.items()))


def main():
    """Regenerate the LaTeX tables and statistic macros for the report."""
    REPORT.mkdir(parents=True, exist_ok=True)
    initial_replication_tables()
    diagnostic_tables()
    regression_table(REPL / "table5.csv", pv.TABLE5, REPORT / "table5.tex", decimals=3)
    regression_table(REPL / "table10.csv", pv.TABLE10, REPORT / "table10.tex")
    regression_table(REPL / "table10b.csv", pv.TABLE10B, REPORT / "table10b.tex")
    regression_table(REPL / "table9.csv", pv.TABLE9, REPORT / "table9.tex", decimals=3, spec="primary")
    table11(REPORT / "table11.tex")
    table11_update(REPORT / "table11_update.tex")
    stats(REPORT / "stats.tex")
    print("Wrote report tables to", REPORT)


if __name__ == "__main__":
    main()
