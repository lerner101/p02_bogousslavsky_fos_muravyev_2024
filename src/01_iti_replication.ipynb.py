# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.18.1
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # ITI replication: what our data supports
#
# Bogousslavsky, Fos and Muravyev (2024), *Informed Trading Intensity*, JF 79(2).
#
# **Sample:** 2005–7/2019 (the paper uses 1993–7/2019). ITI values are the authors'
# posted file (original vintage); we have not trained our own model. Every number
# below is read from files built by:
#
# | Step | Command | Output |
# |---|---|---|
# | 13D trade-day labels | `doit 13d_validation` | `_data/derived/13d/`, `_output/13d_label_validation.md` |
# | Stock panels | `doit panel` | `_data/derived/panel/{daily,weekly}.parquet` |
# | Exhibits | `doit replication` | `_output/replication/` |
# | Figure 4 | `doit figure4 figure4_diagnose` | `_output/replication/figure4*` |

# %%
"""Tour the rebuilt Schedule 13D labels and the ITI replication exhibits."""

from pathlib import Path

import pandas as pd
from IPython.display import Image, Markdown, display

import paper_values as pv
from settings import THIRTEEN_D_DIR

from validate_13d_labels import PAPER, label_stats

ROOT = Path("..")
REP = ROOT / "_output" / "replication"
D13 = THIRTEEN_D_DIR
pd.set_option("display.float_format", "{:,.4f}".format)

# %% [markdown]
# ## 1. Schedule 13D labels (rebuilt from SEC filing text)
#
# The authors' label file is not public, so we rebuild it from 27,622 original SC 13D
# filings. Screens follow paper footnote 5; the funnel shows the first failed screen.

# %%
events = pd.read_parquet(D13 / "events.parquet")
labels = pd.read_parquet(D13 / "labels_daily.parquet")
funnel = events.exclusion_reason.fillna("included").value_counts().rename("filings").to_frame()
funnel

# %%
paper_period = labels[labels.in_paper_period]
ours = label_stats(paper_period)
authors = label_stats(paper_period[paper_period.in_authors_sample.fillna(False)])
compare_13d = pd.DataFrame({
    "ours (2005-2018)": ours,
    "ours, authors' events": authors,
    "paper": {k: v[0] for k, v in PAPER.items()},
    "source": {k: v[1] for k, v in PAPER.items()},
}).drop(index=["filer_shares_gt_crsp_vol"])
compare_13d

# %% [markdown]
# Trade-day frequency matches the paper (0.36). The filer's share of daily volume is
# about half the paper's, and sales are a larger share of trade days; both are open
# items. Abnormal return around the filing (paper Figure IA.1):

# %%
Image(ROOT / "_output" / "13d_filing_car.png", width=650)

# %% [markdown]
# ## 2. Table 10: weekly ITI predicts next-month returns
#
# Stock-week panel; return over the next 21 trading days after skipping one day,
# delisting-adjusted (Shumway). Week fixed effects, errors clustered by stock and week.
# Price > \$5 and market cap > \$100M at the previous month end. Column 5 controls:
# log size, CAPM beta, last-month and 2–6 month returns, FF4 idiosyncratic volatility,
# Amihud illiquidity, effective spread (**Kyle's lambda omitted**: not computed).

# %%
def side_by_side(ours_long, paper, nobs_paper):
    rows = []
    for col, spec in paper.items():
        o = ours_long[ours_long.column.astype(str) == str(col)].set_index("variable")
        for var, (pc, pt) in spec.items():
            rows.append({"column": col, "variable": var, "paper coef": pc, "paper t": pt,
                         "ours coef": o.loc[var, "coef"], "ours t": o.loc[var, "t"]})
        rows.append({"column": col, "variable": "Obs.", "paper coef": nobs_paper,
                     "ours coef": o.loc["Obs.", "coef"]})
    return pd.DataFrame(rows).set_index(["column", "variable"])


t10 = pd.read_csv(REP / "table10.csv")
side_by_side(t10, pv.TABLE10, pv.TABLE10_NOBS)

# %%
t10[(t10.column == 5) & ~t10.variable.str.startswith("ITI")].set_index("variable")[["coef", "t"]]

# %% [markdown]
# Signs match for ITI(13D), ITI(impatient) and ITI(short); ITI(impatient) beats
# ITI(patient) as in the paper. Coefficients are roughly 40% of the paper's and
# t-statistics about half, consistent with weaker return predictability after 2005.
# ITI(insider) is weak here.
#
# ## 3. Table 11: decile portfolios on prior-week ITI
#
# Equal-weighted, next-month return (same window as Table 10); weekly overlapping
# observations, Newey-West with 8 lags. Alphas from FF4 factors compounded over the
# same window.

# %%
t11 = pd.read_csv(REP / "table11.csv")
order = ["Low", "2", "3", "4", "5", "6", "7", "8", "9", "High", "H-L"]
alpha = t11.pivot(index="measure", columns="portfolio", values="alpha")[order]
paper_alpha = pd.DataFrame(pv.TABLE11_ALPHA, index=order).T
hl = t11[t11.portfolio == "H-L"].set_index("measure")[["raw", "raw_t", "alpha", "alpha_t"]]
hl["paper raw"] = pd.Series({k: v[-1] for k, v in pv.TABLE11_RAW.items()})
hl["paper raw t"] = pd.Series(pv.TABLE11_RAW_HL_T)
hl["paper alpha"] = pd.Series({k: v[-1] for k, v in pv.TABLE11_ALPHA.items()})
hl["paper alpha t"] = pd.Series(pv.TABLE11_ALPHA_HL_T)
hl

# %%
display(Markdown("**FF4 alphas by decile, ours**"))
display(alpha)
display(Markdown("**FF4 alphas by decile, paper**"))
paper_alpha

# %% [markdown]
# High-minus-low FF4 alphas are positive and significant for ITI(13D) and
# ITI(impatient), insignificant for ITI(short), as in the paper, but about a third
# of the paper's size. ITI(insider) and ITI(patient) are not significant here.
#
# ## 4. Table 5: return reversal is weaker on high-ITI days
#
# Daily ret(t+1) on ret(t), ITI(13D) and their interaction, date fixed effects,
# errors clustered by stock and date. Column 3 controls come from WRDS Intraday
# Indicators (effective spread, price impact, depth, intraday volatility, order
# imbalance) and CRSP turnover; **lambda omitted**. "2 (col 3 sample)" re-runs
# column 2 on the rows with all controls.

# %%
t5 = pd.read_csv(REP / "table5.csv")
side_by_side(t5, pv.TABLE5, pv.TABLE5_NOBS)

# %% [markdown]
# The key result replicates: ret×ITI(13D) is positive and significant (t ≈ 7 without
# controls, 4.5 with). Units of our spread and volatility controls differ from the
# paper's, so their interaction coefficients are not comparable in size.
#
# ## 5. Figure 4: ITI around earnings announcements and news events
#
# Built by `src/replicate_figure4.py`, following the authors' `ITI_main.py`. Day 0 is
# the higher-volume of Compustat `rdq` and the next trading day. Day indicators
# are shifts within each stock's sequence of posted-ITI days, after dropping sparse
# stocks; rows must have all available controls (lambda is not built for the
# general panel). Stock fixed effects; errors double-clustered by stock and date;
# bars are ±2 SE, as the authors export them. Panel (b) runs one regression per
# quartile of |day-0 return|. Panel (c) uses BFKR news days for S&P 500 stocks,
# 2005–2015, excluding earnings ±2 days. Dashed lines are read off the paper's plots.

# %%
display(Markdown((REP / "figure4_comparison.md").read_text(encoding="utf-8").split("## Panel")[0]))
Image(REP / "figure4.png", width=700)

# %%
for name in ["figure4_diagnosis.csv", "figure4_subperiods.csv"]:
    if (REP / name).exists():
        display(pd.read_csv(REP / name).round(4))

# %% [markdown]
# Same shape as the paper: ITI rises from day −2, spikes on day 0, decays over ten
# days, and the spike is larger for large-|r| announcements. The earnings profiles
# correlate above 0.98 with the paper's, but sit above them by the same amount in
# all three series: +0.028 at day 0 (0.123 vs 0.095, 0.183 vs 0.155, 0.086 vs
# 0.058), fading to about +0.003 by day 10. The authors' sample rules barely move it
# (diagnosis table).
#
# The subperiod split (`figure4_subperiods.csv`) does not support a sample-period
# explanation. Day 0 drifts little through 2014, and the 2015–19 rise is mostly in
# large |r| (+0.057 vs +0.010 for small), so it scales with the surprise rather than
# shifting every series equally. Matching the paper would need 1993–2004 day-0
# responses of roughly 0.06 / 0.12 / 0.02 (all / large / small), well below 2005–09.
# Earnings dates remain the main open candidate: misdated events have small day-0
# returns and sort into the bottom quartile, so their dilution need not be
# proportional to the peak. The gap is otherwise unexplained.
#
# Panel (c) matches the paper closely: day 0 is 0.0115 vs 0.0120.
#
# ## 6. Figure IA.5: ITI(13D) around M&A announcements
#
# SDC completed acquisitions of US public targets (merger, acquisition, majority or
# remaining interest), linked by 6-digit CUSIP.

# %%
fia5 = pd.read_csv(REP / "figureIA5.csv")
display(Markdown(f"Events: {fia5.n_events.iloc[0]:,} (paper: {pv.FIGIA5_EVENTS:,}, 1996–2010)"))
Image(REP / "figureIA5.png", width=700)

# %% [markdown]
# The post-announcement jump replicates and is larger than the paper's; the paper's
# small pre-announcement run-up (days −5 to −1) does not appear in our sample.
#
# ## 7. What is replicated, and what is not
#
# Our assigned exhibits are Tables 1–5 and 9–11, Figures 1–4 and Figure IA.5.
# Every one of them is now built; the scorecard compares each number with the
# paper. What remains differs from the paper because an input is missing.
#
# | Item | Status | What is missing or different |
# |---|---|---|
# | Our own ITI(13D) model; Tables 1–4 | Replicated | Bounded 2005–2018 training sample, not 1994–2018 |
# | Table 10, column 6 (annual PIN) | Replicated | PIN sample 2005–2011 (paper: 1993–2010) |
# | Table 10, Panel B (insider buy/sell) | Replicated | Our reduced-feature models, 2007–2012 insider sample |
# | Kyle's lambda in Table 10 controls | Replicated | — |
# | Kyle's lambda in Table 5 controls | Partly | Table 5 still uses the intraday-indicator price impact in its place |
# | Figure 4(c) (news days) | Replicated | BFKR news file, 2005–2015 (paper: 2000–2015) |
# | Table 9 | Replicated except the BCL row | No public source for the BCL measure |
# | Insider-trained ITI | Partly | Our own labels and models for 2007–2012; no pre-2004 insider history |
# | Exact 13D sample | Not possible | Authors' `sc13_1994_2018.dta` is not public; we rebuild labels from filing text |
# | Full 1993–2019 period | Not done | Inputs before 2004 not collected (~30–40 GB) |
# | Tables 6–8 | Not assigned | Outside our replication targets |
#
# ## 8. Update: Table 11 after publication (2020–2024)
#
# The authors' extended ITI release runs through December 2024. `doit update`
# rebuilds the weekly panel for 2019–2024 from CRSP and that release
# (`build_panel.py --update`) and reruns Table 11 with the replication code
# (`src/update_exhibits.py`). The last formation week is the last one whose
# holding month ends inside the data.

# %%
UPD = ROOT / "_output" / "update"
comparison = pd.read_csv(UPD / "table11_comparison.csv").set_index("measure")
cols = ["paper_alpha", "paper_alpha_t", "replication_alpha", "replication_alpha_t",
        "update_alpha", "update_alpha_t"]
display(Markdown("**High-minus-low FF4 alpha, % per month (t-statistics)**"))
(comparison[cols].mul([100, 1, 100, 1, 100, 1])
 .rename(columns=lambda c: c.replace("replication", "ours 2005–2019")
         .replace("update", "update 2020–2024").replace("paper", "paper 1993–2019").replace("_", " ")))

# %%
by_year = pd.read_csv(UPD / "hl_by_year.csv")
display(by_year.pivot(index="year", columns="measure", values="alpha").mul(100).round(2))
Image(UPD / "hl_by_year.png", width=900)

# %% [markdown]
# Out of sample the ITI(13D) and ITI(impatient) spreads keep the paper's sign but
# lose significance, and most of what remains comes from one or two years.
# ITI(insider) reverses sign. Return predictability from ITI was already smaller
# after 2005 than in the paper's full sample, and it has weakened further since
# publication. Tables 5 and 10 and Figure 4 are not yet updated: they need the WRDS
# Intraday Indicators controls and CRSP–TAQ links for 2020–2024.
