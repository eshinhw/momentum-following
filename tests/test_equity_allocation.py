"""Verify the ranked greedy-fill equity allocation logic against known cases.

These check the allocation rules themselves (absolute-momentum filter,
gap filter, fixed-fractional ATR sizing, buy-down-the-list-until-out-
of-cash) against synthetic tables, not real stock data.
"""

import numpy as np
import pandas as pd
import pytest

from momentum_following.data.equity_momentum import (
    allocate_weights,
    is_trend_aligned,
    qualify_and_rank,
    regression_chart_payload,
)
from momentum_following.data.momentum_demo import exponential_regression
from momentum_following.data.prices import simple_moving_average


def make_table(
    scores: dict[str, float],
    price: float = 100.0,
    atr: float = 2.0,
    gap: bool = False,
    trend_aligned: bool = True,
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Price": {label: price for label in scores},
            "ATR": {label: atr for label in scores},
            "Momentum Score": scores,
            "Excessive Gap": {label: gap for label in scores},
            "Trend Aligned": {label: trend_aligned for label in scores},
        }
    )


def test_qualify_and_rank_excludes_non_positive_scores():
    table = make_table({"A": 5.0, "B": -1.0, "C": 0.0, "D": 3.0})
    selected = qualify_and_rank(table)
    assert set(selected.index) == {"A", "D"}


def test_qualify_and_rank_excludes_nan_scores():
    table = make_table({"A": 5.0, "B": float("nan")})
    selected = qualify_and_rank(table)
    assert set(selected.index) == {"A"}


def test_qualify_and_rank_excludes_excessive_gap():
    table = make_table({"A": 5.0, "B": 4.0})
    table.loc["B", "Excessive Gap"] = True
    selected = qualify_and_rank(table)
    assert set(selected.index) == {"A"}


def test_qualify_and_rank_excludes_stocks_not_trend_aligned():
    table = make_table({"A": 5.0, "B": 4.0})
    table.loc["B", "Trend Aligned"] = False
    selected = qualify_and_rank(table)
    assert set(selected.index) == {"A"}


def test_is_trend_aligned_true_when_price_above_stacked_smas():
    assert is_trend_aligned(price=110.0, sma_50=105.0, sma_100=100.0, sma_200=95.0) is True


def test_is_trend_aligned_false_when_price_below_fast_sma():
    assert is_trend_aligned(price=100.0, sma_50=105.0, sma_100=100.0, sma_200=95.0) is False


def test_is_trend_aligned_false_when_smas_not_stacked():
    """Price above all three SMAs, but the 100-day is above the 50-day —
    not a clean multi-timeframe uptrend."""
    assert is_trend_aligned(price=110.0, sma_50=100.0, sma_100=105.0, sma_200=95.0) is False


def test_is_trend_aligned_false_on_nan_sma():
    assert is_trend_aligned(price=110.0, sma_50=105.0, sma_100=100.0, sma_200=float("nan")) is False


def test_qualify_and_rank_orders_by_score_descending():
    table = make_table({"A": 1.0, "B": 5.0, "C": 3.0})
    selected = qualify_and_rank(table)
    assert list(selected.index) == ["B", "C", "A"]


def test_allocate_weights_fills_until_next_position_would_exceed_full_allocation():
    """Risk factor 0.001, price 100, ATR 2 -> target_weight = 0.05 each.
    20 such names exactly fill 100%; a 21st pushes over and is excluded."""
    scores = {f"S{i}": float(100 - i) for i in range(21)}
    table = make_table(scores, price=100.0, atr=2.0)
    ranked = qualify_and_rank(table)

    weights, cash_fraction = allocate_weights(ranked, risk_factor=0.001)

    assert len(weights) == 20
    assert sum(weights.values()) == pytest.approx(1.0)
    assert cash_fraction == pytest.approx(0.0)
    assert "S20" not in weights  # lowest-ranked, the one that would overflow


def test_allocate_weights_stops_at_the_first_position_that_would_overflow():
    """Two names each sized at 60% of the book: only the top-ranked one
    fits, and the rest is cash rather than a partial second position."""
    table = make_table({"A": 2.0, "B": 1.0}, price=100.0, atr=1.0)  # target_weight = 0.1 each... too small
    # Use a bigger risk_factor so each position alone is 60% of the book.
    ranked = qualify_and_rank(table)
    weights, cash_fraction = allocate_weights(ranked, risk_factor=0.006)

    assert set(weights) == {"A"}
    assert cash_fraction == pytest.approx(0.4)


def test_allocate_weights_all_cash_when_nothing_qualifies():
    table = make_table({"A": -1.0, "B": -2.0})
    ranked = qualify_and_rank(table)
    weights, cash_fraction = allocate_weights(ranked)

    assert weights == {}
    assert cash_fraction == pytest.approx(1.0)


def test_allocate_weights_gives_lower_atr_a_bigger_weight():
    table = pd.DataFrame(
        {
            "Price": {"LowVol": 100.0, "HighVol": 100.0},
            "ATR": {"LowVol": 1.0, "HighVol": 5.0},
            "Momentum Score": {"LowVol": 1.0, "HighVol": 2.0},
            "Excessive Gap": {"LowVol": False, "HighVol": False},
            "Trend Aligned": {"LowVol": True, "HighVol": True},
        }
    )
    ranked = qualify_and_rank(table)
    weights, _cash_fraction = allocate_weights(ranked, risk_factor=0.001)

    assert weights["LowVol"] > weights["HighVol"]


def test_regression_chart_payload_fitted_curve_matches_clean_exponential_series():
    """On a noise-free exponential series the fitted curve should reproduce
    the actual closes almost exactly (R^2 = 1 by construction)."""
    daily_rate = 0.0015
    n_days = 120
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * (1 + daily_rate) ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)

    payload = regression_chart_payload(close, reg, lookback=90)

    assert len(payload["dates"]) == len(payload["close"]) == len(payload["fitted"]) == 90
    for actual, fitted in zip(payload["close"], payload["fitted"]):
        assert fitted == pytest.approx(actual, rel=1e-6)


def test_regression_chart_payload_none_when_regression_is_none():
    close = pd.Series(100.0 * 1.001 ** np.arange(30))
    assert regression_chart_payload(close, None, lookback=90) is None


def test_regression_chart_payload_includes_aligned_sma_when_given():
    n_days = 220
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * 1.001 ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)
    sma_100 = simple_moving_average(close, period=100)

    payload = regression_chart_payload(close, reg, lookback=90, sma_100=sma_100)

    assert len(payload["sma_100"]) == 90
    expected = sma_100.reindex(close.iloc[-90:].index)
    for actual, value in zip(payload["sma_100"], expected.to_numpy()):
        assert actual == pytest.approx(float(value), rel=1e-6)


def test_regression_chart_payload_omits_smas_when_not_given():
    daily_rate = 0.0015
    n_days = 120
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * (1 + daily_rate) ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)

    payload = regression_chart_payload(close, reg, lookback=90)

    assert "sma_50" not in payload
    assert "sma_100" not in payload
    assert "sma_200" not in payload


def test_regression_chart_payload_includes_aligned_sma_200_when_given():
    n_days = 220
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * 1.001 ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)
    sma_200 = simple_moving_average(close, period=200)

    payload = regression_chart_payload(close, reg, lookback=90, sma_200=sma_200)

    assert len(payload["sma_200"]) == 90
    expected = sma_200.reindex(close.iloc[-90:].index)
    for actual, value in zip(payload["sma_200"], expected.to_numpy()):
        if pd.isna(value):
            assert actual is None
        else:
            assert actual == pytest.approx(float(value), rel=1e-6)


def test_regression_chart_payload_includes_aligned_sma_50_when_given():
    n_days = 120
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * 1.001 ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)
    sma_50 = simple_moving_average(close, period=50)

    payload = regression_chart_payload(close, reg, lookback=90, sma_50=sma_50)

    assert len(payload["sma_50"]) == 90
    expected = sma_50.reindex(close.iloc[-90:].index)
    for actual, value in zip(payload["sma_50"], expected.to_numpy()):
        if pd.isna(value):
            assert actual is None
        else:
            assert actual == pytest.approx(float(value), rel=1e-6)
