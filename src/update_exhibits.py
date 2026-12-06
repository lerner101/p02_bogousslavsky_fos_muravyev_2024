"""Post-publication update: Table 11 decile sorts on 2020-2024 data.

The paper's sample ends in July 2019. The authors' extended ITI release runs
through December 2024, so Table 11 (prior-week ITI deciles, next-month raw
returns and four-factor alphas) can be rerun out of sample with the same code
as the replication (replicate_exhibits.table11), on the update panel built by
``build_panel.py --update``.

Outputs in _output/update/:
  table11.csv             the 2020-2024 Table 11, same layout as the replication
  table11_comparison.csv  high-minus-low spread and alpha: paper (1993-2019),
                          our replication (2005-2019) and the update (2020-2024)
  hl_by_year.csv          high-minus-low raw spread and FF4 alpha, year by year
  hl_by_year.png          the same alphas as small multiples, one per ITI measure
  summary.json            sample window, weeks and stock-weeks used

Run: python src/update_exhibits.py
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_values as pv  # noqa: E402
from paper_values import ITI_NAMES  # noqa: E402
from regress import newey_west_mean  # noqa: E402
from replicate_exhibits import table11  # noqa: E402
from settings import DATA_DIR, UPDATE_END_DATE, UPDATE_START_DATE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PANEL = DATA_DIR / "derived" / "panel_update"
FF_FILE = DATA_DIR / "public" / "ff4_daily_update.parquet"
REPLICATION = ROOT / "_output" / "replication" / "table11.csv"
OUT = ROOT / "_output" / "update"
FACTORS = ["mkt_rf", "smb", "hml", "mom"]

# Reference palette: categorical slot 1 for the data, text inks for reference lines.
BAR, INK, INK_2 = "#257de0", "#191919", "#666666"


def by_year(spreads, factors):
    """High-minus-low raw spread and FF4 alpha within each calendar year of formation."""
    rows = []
    year = spreads.index.year
    for name in ITI_NAMES:
        for y in sorted(set(year)):
            s, f = spreads.loc[year == y, name], factors.loc[year == y, FACTORS]
            raw, raw_t = newey_west_mean(s, 8)
            alpha, alpha_t = newey_west_mean(s, 8, f)
            rows.append({"measure": name, "year": int(y), "weeks": int(s.notna().sum()),
                         "raw": raw, "raw_t": raw_t, "alpha": alpha, "alpha_t": alpha_t})
    return pd.DataFrame(rows)


def comparison(update):
    """Line up the high-minus-low results across the paper, the replication and the update."""
    replication = pd.read_csv(REPLICATION)
    rows = []
    for name in ITI_NAMES:
        ours = replication[(replication.measure == name) & (replication.portfolio == "H-L")].iloc[0]
        new = update[(update.measure == name) & (update.portfolio == "H-L")].iloc[0]
        rows.append({
            "measure": name,
            "paper_raw": pv.TABLE11_RAW[name][-1], "paper_raw_t": pv.TABLE11_RAW_HL_T[name],
            "paper_alpha": pv.TABLE11_ALPHA[name][-1], "paper_alpha_t": pv.TABLE11_ALPHA_HL_T[name],
            "replication_raw": ours.raw, "replication_raw_t": ours.raw_t,
            "replication_alpha": ours.alpha, "replication_alpha_t": ours.alpha_t,
            "update_raw": new.raw, "update_raw_t": new.raw_t,
            "update_alpha": new.alpha, "update_alpha_t": new.alpha_t,
        })
    return pd.DataFrame(rows)


def plot_by_year(years, compare, path):
    """Small multiples: yearly H-L FF4 alpha against the paper's and our earlier full-sample alpha."""
    fig, axes = plt.subplots(1, len(ITI_NAMES), figsize=(13, 3.2), sharey=True)
    for ax, name in zip(axes, ITI_NAMES):
        y = years[years.measure == name]
        ref = compare.set_index("measure").loc[name]
        ax.bar(y.year, 100 * y.alpha, width=0.6, color=BAR, zorder=2)
        ax.axhline(100 * ref.paper_alpha, color=INK, ls="--", lw=1.2, label="Paper, 1993–2019")
        ax.axhline(100 * ref.replication_alpha, color=INK_2, ls=":", lw=1.5, label="Ours, 2005–2019")
        ax.axhline(0, color=INK_2, lw=0.6)
        ax.set_title(name, fontsize=10, color=INK)
        ax.set_xticks(list(y.year))
        ax.tick_params(colors=INK_2, labelsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.grid(axis="y", color="#e6e6e6", lw=0.6, zorder=0)
    axes[0].set_ylabel("H–L four-factor alpha (% per month)", fontsize=9, color=INK)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, fontsize=9,
               bbox_to_anchor=(0.5, 1.04))
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    """Rerun Table 11 on 2020-2024 and compare it with the paper and the replication."""
    OUT.mkdir(parents=True, exist_ok=True)
    update, spreads, factors = table11(PANEL, FF_FILE, UPDATE_START_DATE, UPDATE_END_DATE, OUT / "table11.csv")
    compare = comparison(update)
    compare.to_csv(OUT / "table11_comparison.csv", index=False)
    years = by_year(spreads, factors)
    years.to_csv(OUT / "hl_by_year.csv", index=False)
    plot_by_year(years, compare, OUT / "hl_by_year.png")
    weekly = pd.read_parquet(PANEL / "weekly.parquet", columns=["date", "fwd_ret", "ITI(13D)"])
    used = weekly[(weekly.date >= UPDATE_START_DATE) & (weekly.date <= spreads.index.max())]
    summary = {
        "iti_vintage": "authors' extended release (ITIs_extended_1993_2024.csv)",
        "start": str(spreads.index.min().date()), "last_formation_week": str(spreads.index.max().date()),
        "weeks": int(len(spreads)), "stock_weeks": int(used.dropna(subset=["fwd_ret"]).shape[0]),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(compare.round(4).to_string(index=False))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
