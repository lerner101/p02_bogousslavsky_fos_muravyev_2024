"""Tests for the 2020-2024 post-publication update of Table 11.

The unit test checks the one rule the update adds to the replication code: a
formation week counts only if its whole holding month lies inside the data.
The validation test checks the committed update output for gaps through time.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from paper_values import ITI_NAMES  # noqa: E402
from replicate_exhibits import table11  # noqa: E402
from settings import UPDATE_END_DATE, UPDATE_START_DATE  # noqa: E402


def synthetic_inputs(tmp_path, days=80, stocks=40):
    """Daily factors and a weekly panel where high ITI earns 1% more next month."""
    dates = pd.bdate_range("2024-01-01", periods=days)
    rng = np.random.default_rng(0)
    ff = pd.DataFrame({"date": dates, **{k: rng.normal(0, 0.005, days) for k in
                                         ["mkt_rf", "smb", "hml", "mom"]}, "rf": 0.0001})
    ff_path = tmp_path / "ff.parquet"
    ff.to_parquet(ff_path)
    rows = []
    for date in dates:
        week = (date + pd.offsets.Week(weekday=4)).normalize() if date.weekday() != 4 else date
        for permno in range(stocks):
            iti = permno / stocks
            rows.append({"permno": permno, "week": week, "date": date,
                         "fwd_ret": 0.01 * iti + rng.normal(0, 0.001),
                         **{name: iti for name in ITI_NAMES}})
    w = pd.DataFrame(rows)
    # One row per stock and week, dated on the week's last trading day, as build_panel writes it.
    w = w.sort_values("date").groupby(["permno", "week"]).last().reset_index()
    panel = tmp_path / "panel"
    panel.mkdir()
    w.to_parquet(panel / "weekly.parquet")
    return panel, ff_path, dates


def test_update_drops_weeks_whose_holding_month_runs_past_the_data(tmp_path):
    panel, ff_path, dates = synthetic_inputs(tmp_path)
    out, spreads, factors = table11(panel, ff_path, dates[0], dates[-1], tmp_path / "t11.csv")
    last_full = dates[-1 - 22]  # skip one day, then a 21-trading-day month
    assert spreads.index.max() <= last_full
    assert factors.notna().all().all(), "every kept week has its full factor window"
    # The planted 1% spread between the top and bottom ITI deciles is recovered.
    hl = out[(out.measure == "ITI(13D)") & (out.portfolio == "H-L")].raw.iloc[0]
    assert abs(hl - 0.009) < 0.001


def test_update_covers_every_year_without_gaps():
    """Each update year has close to a full year of formation weeks (the last loses its final month)."""
    years = pd.read_csv(ROOT / "_output/update/hl_by_year.csv")
    weeks = years[years.measure == "ITI(13D)"].set_index("year").weeks
    assert list(weeks.index) == list(range(UPDATE_START_DATE.year, UPDATE_END_DATE.year + 1))
    assert (weeks.drop(UPDATE_END_DATE.year) >= 50).all()
    assert weeks[UPDATE_END_DATE.year] >= 44
