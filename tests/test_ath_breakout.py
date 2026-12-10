"""Verify the all-time-high breakout strategy's signal and ranking logic
against synthetic data with known answers.

These check the breakout proximity calculation and the qualify/rank
rules themselves, not real stock data.
"""

import numpy as np
import pandas as pd
import pytest

from momentum_following.data.ath_breakout import (
    ath_proximity,
    breakout_chart_payload,
    qualify_and_rank,
)
from momentum_following.data.momentum_demo import exponential_regression
from momentum_following.data.prices import simple_moving_average


def make_table(
    scores: dict[str, float],
    proximity: float = 1.0,
    price: float = 100.0,
    atr: float = 2.0,
    gap: bool = False,
    trend_aligned: bool = True,
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Price": {label: price for label in scores},
            "ATR": {label: atr for label in scores},
            "ATH Proximity": {label: proximity for label in scores},
            "Momentum Score": scores,
            "Excessive Gap": {label: gap for label in scores},
            "Trend Aligned": {label: trend_aligned for label in scores},
        }
    )


def test_ath_proximity_is_one_at_a_fresh_high():
    close = pd.Series(np.linspace(100, 200, 50))
    assert ath_proximity(close) == pytest.approx(1.0)


def test_ath_proximity_reflects_pullback_from_an_earlier_peak():
    uptrend = np.linspace(100, 200, 50)
    pullback = np.linspace(200, 150, 10)
    close = pd.Series(np.concatenate([uptrend, pullback]))
    assert ath_proximity(close) == pytest.approx(150.0 / 200.0)


def test_qualify_and_rank_excludes_stocks_below_breakout_threshold():
    table = make_table({"A": 5.0, "B": 4.0}, proximity=1.0)
    table.loc["B", "ATH Proximity"] = 0.80
    selected = qualify_and_rank(table)
    assert set(selected.index) == {"A"}


def test_qualify_and_rank_excludes_non_positive_scores():
    table = make_table({"A": 5.0, "B": -1.0, "C": 0.0, "D": 3.0})
    selected = qualify_and_rank(table)
    assert set(selected.index) == {"A", "D"}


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


def test_qualify_and_rank_orders_by_momentum_score_descending():
    table = make_table({"A": 1.0, "B": 5.0, "C": 3.0})
    selected = qualify_and_rank(table)
    assert list(selected.index) == ["B", "C", "A"]


def test_breakout_chart_payload_none_when_regression_is_none():
    close = pd.Series(100.0 * 1.001 ** np.arange(30))
    assert breakout_chart_payload(close, None, lookback=90) is None


def test_breakout_chart_payload_ath_line_matches_running_high():
    n_days = 120
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    uptrend = np.linspace(100, 200, 90)
    pullback = np.linspace(200, 150, n_days - 90)
    close = pd.Series(np.concatenate([uptrend, pullback]), index=dates)
    reg = exponential_regression(close, lookback=90)

    payload = breakout_chart_payload(close, reg, lookback=90)

    assert len(payload["ath"]) == 90
    expected = close.cummax().reindex(close.iloc[-90:].index)
    for actual, value in zip(payload["ath"], expected.to_numpy()):
        assert actual == pytest.approx(float(value), rel=1e-6)


def test_breakout_chart_payload_includes_smas_when_given():
    n_days = 120
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * 1.001 ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)
    sma_short = simple_moving_average(close, period=20)
    sma_long = simple_moving_average(close, period=50)

    payload = breakout_chart_payload(close, reg, lookback=90, sma_short=sma_short, sma_long=sma_long)

    assert len(payload["sma_short"]) == 90
    assert len(payload["sma_long"]) == 90


def test_breakout_chart_payload_omits_smas_when_not_given():
    n_days = 120
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    close = pd.Series(100.0 * 1.001 ** np.arange(n_days), index=dates)
    reg = exponential_regression(close, lookback=90)

    payload = breakout_chart_payload(close, reg, lookback=90)

    assert "sma_short" not in payload
    assert "sma_long" not in payload
