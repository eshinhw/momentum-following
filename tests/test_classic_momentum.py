"""Verify the classic cross-sectional momentum strategy's ranking and
weighting logic against synthetic data with known answers.
"""

import pandas as pd
import pytest

from momentum_following.data.classic_momentum import (
    equal_weights,
    rank_by_momentum,
    select_top_decile,
)


def make_table(momentum: dict[str, float], price: float = 100.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Price": {label: price for label in momentum},
            "Momentum": momentum,
        }
    )


def test_rank_by_momentum_excludes_nan():
    table = make_table({"A": 0.10, "B": float("nan"), "C": 0.05})
    ranked = rank_by_momentum(table)
    assert set(ranked.index) == {"A", "C"}


def test_rank_by_momentum_orders_descending():
    table = make_table({"A": 0.05, "B": 0.20, "C": 0.10})
    ranked = rank_by_momentum(table)
    assert list(ranked.index) == ["B", "C", "A"]


def test_rank_by_momentum_does_not_require_positive_return():
    """Unlike the other strategies, there's no absolute-momentum filter —
    the top decile is held even if every return is negative."""
    table = make_table({"A": -0.01, "B": -0.20, "C": -0.05})
    ranked = rank_by_momentum(table)
    assert list(ranked.index) == ["A", "C", "B"]


def test_select_top_decile_picks_the_top_tenth_by_count():
    momentum = {f"S{i}": float(100 - i) for i in range(20)}
    table = make_table(momentum)
    ranked = rank_by_momentum(table)
    selected = select_top_decile(ranked, fraction=0.10)

    assert len(selected) == 2
    assert list(selected.index) == ["S0", "S1"]


def test_select_top_decile_always_keeps_at_least_one_name():
    table = make_table({"A": 0.05, "B": 0.01, "C": -0.02})
    ranked = rank_by_momentum(table)
    selected = select_top_decile(ranked, fraction=0.10)
    assert len(selected) == 1
    assert selected.index[0] == "A"


def test_equal_weights_splits_evenly_and_sums_to_one():
    table = make_table({"A": 0.3, "B": 0.2, "C": 0.1, "D": 0.0})
    ranked = rank_by_momentum(table)
    selected = select_top_decile(ranked, fraction=0.5)  # top 2 of 4

    weights = equal_weights(selected)

    assert set(weights) == {"A", "B"}
    assert weights["A"] == pytest.approx(0.5)
    assert sum(weights.values()) == pytest.approx(1.0)


def test_equal_weights_empty_when_nothing_selected():
    empty = pd.DataFrame(columns=["Price", "Momentum"])
    assert equal_weights(empty) == {}
