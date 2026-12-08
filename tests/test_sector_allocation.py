"""Verify the qualify-then-rank sector allocation logic against known cases.

These check the allocation rules themselves (absolute-momentum filter,
equal risk budget per slot, cash for unfilled slots) against synthetic
tables, not real sector data.
"""

import pandas as pd
import pytest

from momentum_following.data.sector_momentum import allocate_weights, qualify_and_rank


def make_table(scores: dict[str, float], price: float = 100.0, atr: float = 2.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Price": {label: price for label in scores},
            "ATR": {label: atr for label in scores},
            "Momentum Score": scores,
            "Trend Filter": {label: True for label in scores},
        }
    )


def test_qualify_and_rank_excludes_non_positive_scores():
    table = make_table({"A": 5.0, "B": -1.0, "C": 0.0, "D": 3.0})
    selected = qualify_and_rank(table, k=4)
    assert set(selected.index) == {"A", "D"}


def test_qualify_and_rank_excludes_nan_scores():
    table = make_table({"A": 5.0, "B": float("nan")})
    selected = qualify_and_rank(table, k=4)
    assert set(selected.index) == {"A"}


def test_qualify_and_rank_excludes_failed_trend_filter():
    """A positive momentum score alone isn't enough: the dual-SMA trend
    filter must also pass."""
    table = make_table({"A": 5.0, "B": 4.0})
    table.loc["B", "Trend Filter"] = False
    selected = qualify_and_rank(table, k=4)
    assert set(selected.index) == {"A"}


def test_qualify_and_rank_caps_at_k_even_with_more_qualifiers():
    table = make_table({"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0, "E": 5.0})
    selected = qualify_and_rank(table, k=3)
    assert list(selected.index) == ["E", "D", "C"]


def test_allocate_weights_fully_invested_when_k_slots_filled():
    table = make_table({"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0})
    selected = qualify_and_rank(table, k=4)
    weights, cash_fraction = allocate_weights(selected, k=4)

    assert cash_fraction == pytest.approx(0.0)
    assert sum(weights.values()) == pytest.approx(1.0)
    assert set(weights) == {"A", "B", "C", "D"}


def test_allocate_weights_leaves_cash_for_unfilled_slots():
    """Only 2 of 4 slots qualify: each filled slot keeps its 1/k risk
    budget, and the other half of the book sits in cash."""
    table = make_table({"A": 1.0, "B": 2.0})
    selected = qualify_and_rank(table, k=4)
    weights, cash_fraction = allocate_weights(selected, k=4)

    assert cash_fraction == pytest.approx(0.5)
    assert sum(weights.values()) == pytest.approx(0.5)


def test_allocate_weights_all_cash_when_nothing_qualifies():
    table = make_table({"A": -1.0, "B": -2.0})
    selected = qualify_and_rank(table, k=4)
    weights, cash_fraction = allocate_weights(selected, k=4)

    assert weights == {}
    assert cash_fraction == pytest.approx(1.0)


def test_allocate_weights_favors_lower_relative_volatility():
    """Within the selected sleeve, a lower ATR % should get a larger
    share of the (fully invested) risk budget."""
    table = pd.DataFrame(
        {
            "Price": {"LowVol": 100.0, "HighVol": 100.0},
            "ATR": {"LowVol": 1.0, "HighVol": 5.0},
            "Momentum Score": {"LowVol": 1.0, "HighVol": 2.0},
            "Trend Filter": {"LowVol": True, "HighVol": True},
        }
    )
    selected = qualify_and_rank(table, k=2)
    weights, cash_fraction = allocate_weights(selected, k=2)

    assert cash_fraction == pytest.approx(0.0)
    assert weights["LowVol"] > weights["HighVol"]
