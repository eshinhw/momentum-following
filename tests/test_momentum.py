"""Verify the momentum/position-sizing math against synthetic data with known answers.

These aren't testing a strategy's performance — they're testing that the
formulas (exponential regression, ATR, target weight) compute exactly what
Clenow's "Stocks on the Move" defines them to compute.
"""

import numpy as np
import pandas as pd
import pytest

from momentum_following.data.momentum_demo import exponential_regression, momentum_12_1, target_weight, trailing_return
from momentum_following.data.prices import (
    average_true_range,
    has_excessive_gap,
    is_bull_market,
    passes_trend_filter,
    simple_moving_average,
)


def test_exponential_regression_recovers_exact_growth_rate():
    """A pure, noise-free exponential series should fit perfectly (R^2 = 1)
    and the slope should exactly match the known daily growth rate."""
    daily_rate = 0.0015
    n_days = 120
    close = pd.Series(100.0 * (1 + daily_rate) ** np.arange(n_days))

    result = exponential_regression(close, lookback=90)

    assert result["r_squared"] == pytest.approx(1.0, abs=1e-9)
    assert result["daily_log_slope"] == pytest.approx(np.log(1 + daily_rate), abs=1e-9)

    expected_annualized_pct = ((1 + daily_rate) ** 252 - 1) * 100
    assert result["annualized_slope_pct"] == pytest.approx(expected_annualized_pct, rel=1e-6)


def test_exponential_regression_detects_downtrend():
    daily_rate = -0.001
    close = pd.Series(100.0 * (1 + daily_rate) ** np.arange(100))

    result = exponential_regression(close, lookback=90)

    assert result["daily_log_slope"] < 0
    assert result["annualized_slope_pct"] < 0
    assert result["momentum_score"] < 0


def test_exponential_regression_noisy_trend_has_lower_r_squared():
    rng = np.random.default_rng(42)
    daily_rate = 0.001
    clean = 100.0 * (1 + daily_rate) ** np.arange(100)
    noisy = pd.Series(clean * (1 + rng.normal(0, 0.02, size=100)))

    clean_result = exponential_regression(pd.Series(clean), lookback=90)
    noisy_result = exponential_regression(noisy, lookback=90)

    assert noisy_result["r_squared"] < clean_result["r_squared"]
    assert 0 < noisy_result["r_squared"] < 1


def test_exponential_regression_returns_none_when_insufficient_history():
    close = pd.Series(100.0 * 1.001 ** np.arange(30))
    assert exponential_regression(close, lookback=90) is None


def test_trailing_return_known_value():
    close = pd.Series([100.0] * 10 + [110.0])  # 11 points, last return vs. 10 days ago
    assert trailing_return(close, 10) == pytest.approx(0.10)


def test_momentum_12_1_skips_the_most_recent_month():
    close = pd.Series(np.linspace(100, 200, 300))
    result = momentum_12_1(close)
    expected = close.iloc[-22] / close.iloc[-253] - 1
    assert result == pytest.approx(expected)


def test_simple_moving_average_on_constant_series():
    close = pd.Series(np.full(150, 100.0))
    sma = simple_moving_average(close, period=100)
    assert sma.iloc[-1] == pytest.approx(100.0)
    assert sma.iloc[:99].isna().all()


def test_simple_moving_average_matches_known_mean_on_a_ramp():
    close = pd.Series(np.arange(1, 201, dtype=float))  # 1..200
    sma = simple_moving_average(close, period=100)
    # Last 100 values are 101..200, whose mean is 150.5.
    assert sma.iloc[-1] == pytest.approx(150.5)


def test_average_true_range_on_constant_daily_range():
    """If the high-low range is a constant C every day and price doesn't gap,
    true range is C every day, so the N-day average should also be exactly C."""
    n_days = 40
    mid = pd.Series(np.full(n_days, 100.0))
    data = pd.DataFrame(
        {
            "Open": mid,
            "High": mid + 1.0,
            "Low": mid - 1.0,
            "Close": mid,
            "Volume": np.full(n_days, 1_000_000),
        }
    )

    atr = average_true_range(data, period=20)

    assert atr.iloc[-1] == pytest.approx(2.0)


def test_target_weight_implies_risk_factor_exactly():
    """target_weight is derived so that weight * (atr / price) == risk_factor."""
    price, atr, risk_factor = 273.50, 8.90, 0.001
    weight = target_weight(price, atr, risk_factor)
    assert weight * atr / price == pytest.approx(risk_factor)


def test_target_weight_is_lower_for_higher_relative_volatility():
    price = 100.0
    low_vol_weight = target_weight(price, atr=1.0)
    high_vol_weight = target_weight(price, atr=5.0)
    assert high_vol_weight < low_vol_weight


def test_is_bull_market_true_for_uptrend():
    """An uptrending series sits above its own trailing average by construction."""
    close = pd.Series(np.linspace(100, 200, 250))
    assert is_bull_market(close, period=50) is True


def test_is_bull_market_false_for_downtrend():
    close = pd.Series(np.linspace(200, 100, 250))
    assert is_bull_market(close, period=50) is False


def test_passes_trend_filter_true_for_sustained_uptrend():
    """A steady uptrend sits above both SMAs with the short SMA above the long one."""
    close = pd.Series(np.linspace(100, 200, 100))
    assert passes_trend_filter(close, short_period=20, long_period=50) is True


def test_passes_trend_filter_false_for_sustained_downtrend():
    close = pd.Series(np.linspace(200, 100, 100))
    assert passes_trend_filter(close, short_period=20, long_period=50) is False


def test_passes_trend_filter_false_after_a_recent_pullback():
    """A long uptrend followed by a sharp recent drop fails on price-vs-short-SMA,
    even though the short SMA may still sit above the long SMA."""
    uptrend = np.linspace(100, 200, 80)
    pullback = np.linspace(200, 150, 20)
    close = pd.Series(np.concatenate([uptrend, pullback]))
    assert passes_trend_filter(close, short_period=20, long_period=50) is False


def test_passes_trend_filter_false_with_insufficient_history():
    close = pd.Series(np.linspace(100, 110, 30))
    assert passes_trend_filter(close, short_period=20, long_period=50) is False


def test_has_excessive_gap_false_for_smooth_trend():
    close = pd.Series(np.linspace(100, 150, 100))
    assert has_excessive_gap(close, lookback=90, threshold=0.15) is False


def test_has_excessive_gap_true_for_a_single_large_jump():
    """A smooth trend with one 20% overnight jump should fail even though
    every other day is calm."""
    close = pd.Series(np.linspace(100, 150, 100))
    close.iloc[60] = close.iloc[59] * 1.20
    assert has_excessive_gap(close, lookback=90, threshold=0.15) is True


def test_has_excessive_gap_false_when_jump_is_outside_lookback():
    """The same jump, now further back than the lookback window, shouldn't count."""
    close = pd.Series(np.linspace(100, 150, 100))
    close.iloc[5] = close.iloc[4] * 1.20
    assert has_excessive_gap(close, lookback=90, threshold=0.15) is False


def test_has_excessive_gap_true_with_insufficient_history():
    close = pd.Series(np.linspace(100, 110, 30))
    assert has_excessive_gap(close, lookback=90, threshold=0.15) is True
