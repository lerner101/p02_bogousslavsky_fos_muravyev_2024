"""Unit tests for the insider/short labels and the reduced-feature ITI pipeline.

Each test pins down a rule the paper states and that a silent change would
break: CMP routine classification, the +/-1-day comparison window, the Markit
settlement-date shift (T+3, then T+2 from 2017-09-05), calendar folds that
keep an event and its comparison days together, and standardization that
uses only past observations. No data access required.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from build_iid_features import FEATURES, GROUPS, rolling_prev  # noqa: E402
from build_insider_labels import classify  # noqa: E402
from build_short_labels import settlement_to_trade  # noqa: E402
from label_samples import window_mask  # noqa: E402
from train_iti_reduced import block_folds  # noqa: E402


def _trades(rows):
    return pd.DataFrame(rows, columns=["personid", "year", "month"])


def test_routine_needs_same_month_in_three_prior_years():
    t = _trades([(1, 2004, 3), (1, 2005, 3), (1, 2006, 3),      # March every year: routine in 2007
                 (2, 2004, 1), (2, 2005, 2), (2, 2006, 3),      # active, no repeated month: opportunistic
                 (3, 2005, 3), (3, 2006, 3)])                   # two years of history: unclassified
    k = classify(t).set_index(["personid", "year"]).kind
    assert k[(1, 2007)] == "routine"
    assert k[(2, 2007)] == "opportunistic"
    assert (3, 2007) not in k.index


def test_window_mask_adds_neighbours_within_stock_only():
    days = pd.DataFrame({"permno": [1, 1, 1, 2, 2, 2], "date": pd.to_datetime(
        ["2010-01-04", "2010-01-05", "2010-01-06"] * 2)})
    event = np.array([False, False, True, True, False, False])
    keep = window_mask(days, event)
    # Stock 1: event on its last day pulls in the day before, never stock 2's first day twice.
    assert keep.tolist() == [False, True, True, True, True, False]


def test_markit_settlement_shift_switches_to_t_plus_2():
    cal = pd.bdate_range("2017-08-28", "2017-09-15")
    settle = pd.Series(pd.to_datetime(["2017-09-01", "2017-09-12"]))
    trade = settlement_to_trade(settle, cal)
    assert trade.iloc[0] == pd.Timestamp("2017-08-29")   # three trading days back
    assert trade.iloc[1] == pd.Timestamp("2017-09-08")   # two trading days back (T+2 era)


def test_block_folds_are_calendar_ordered_and_keep_clusters_whole():
    d = pd.DataFrame({"cluster": np.repeat(np.arange(10), 3),
                      "date": pd.to_datetime("2008-01-01") + pd.to_timedelta(np.repeat(np.arange(10) * 30, 3), "D")})
    f = block_folds(d, n=5)
    assert pd.Series(f).groupby(d.cluster).nunique().eq(1).all()
    assert (np.diff(pd.Series(f).groupby(d.cluster).first().to_numpy()) >= 0).all()
    assert set(f) == set(range(5))


def test_standardization_uses_only_previous_rows():
    x = np.arange(10, dtype=float)
    permno = np.array([1] * 6 + [2] * 4)
    s1, s2, n = rolling_prev(x, permno, window=3)
    # Row 4 (stock 1) sees rows 1-3; the first row of stock 2 sees nothing.
    assert (s1[4], n[4]) == (1 + 2 + 3, 3)
    assert (s1[6], n[6]) == (0, 0)
    assert s2[2] == 0 ** 2 + 1 ** 2


def test_reduced_feature_contract():
    assert len(FEATURES) == 32
    assert sum(len(v) for v in GROUPS.values()) == 32
