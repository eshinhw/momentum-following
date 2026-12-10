"""Verify the volatility-scaling overlay's math and mechanics against
synthetic, known-shape data.

`exposure_scale`/`realized_vol` are tested directly against closed-form
answers; the backtest-level test checks that a deliberate volatility
regime change in the underlying stocks causes the scaled strategy to
hold less exposure than the unscaled base strategy at the same date,
by exactly the computed scale factor.
"""

import numpy as np
import pandas as pd
import pytest

from momentum_following.backtest.equity_momentum import run_backtest as run_base_backtest
from momentum_following.backtest.equity_momentum import select_rebalance_dates
from momentum_following.backtest.vol_scaled_momentum import (
    MAX_SCALE,
    TARGET_VOL,
    VOL_LOOKBACK_DAYS,
    exposure_scale,
    realized_vol,
    run_backtest,
)
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_TICKER, UNIVERSE


def test_realized_vol_matches_closed_form_for_constant_return():
    """Every day returns exactly `r`: mean squared return is r^2, so
    annualized vol is |r| * sqrt(252) exactly."""
    r = 0.01
    returns = pd.Series(np.full(100, r))
    assert realized_vol(returns) == pytest.approx(abs(r) * np.sqrt(252))


def test_exposure_scale_full_when_insufficient_history():
    returns = pd.Series(np.full(10, 0.05))  # fewer than VOL_LOOKBACK_DAYS
    assert exposure_scale(returns) == 1.0


def test_exposure_scale_capped_at_max_when_realized_vol_is_low():
    """Realized vol well below target: no leverage, scale stays at 1.0."""
    calm_return = 0.0001  # annualized vol ~ 0.16%, far below the 15% target
    returns = pd.Series(np.full(VOL_LOOKBACK_DAYS, calm_return))
    assert exposure_scale(returns) == MAX_SCALE


def test_exposure_scale_reduces_exposure_when_realized_vol_exceeds_target():
    """A return magnitude chosen so realized vol is exactly 2x the target
    should scale exposure down to exactly 0.5."""
    target = 0.15
    r = (target * 2) / np.sqrt(252)
    returns = pd.Series(np.full(VOL_LOOKBACK_DAYS, r))
    assert exposure_scale(returns, target_vol=target) == pytest.approx(0.5, rel=1e-3)


def test_exposure_scale_never_exceeds_max_scale_regardless_of_target():
    returns = pd.Series(np.full(VOL_LOOKBACK_DAYS, 1e-6))
    assert exposure_scale(returns, target_vol=10.0, max_scale=1.0) == 1.0


def _synthetic_ohlcv(daily_rate: float, n_days: int, start: str) -> pd.DataFrame:
    dates = pd.bdate_range(start, periods=n_days)
    close = pd.Series(100.0 * (1 + daily_rate) ** np.arange(n_days), index=dates)
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.5,
            "Low": close - 0.5,
            "Close": close,
            "Volume": np.full(n_days, 1_000_000),
        },
        index=dates,
    )


def _regime_change_ohlcv(calm_rate: float, steep_rate: float, n_calm_days: int, n_steep_days: int) -> pd.DataFrame:
    """A clean, monotonic uptrend throughout (so it never fails the gap or
    trend filters) that steps from a low daily rate to a much higher one
    partway through — raising realized volatility without any reversal.
    """
    calm = _synthetic_ohlcv(calm_rate, n_calm_days, start="2020-01-01")
    steep_start = calm.index[-1] + pd.tseries.offsets.BDay(1)
    steep = _synthetic_ohlcv(steep_rate, n_steep_days, start=steep_start.strftime("%Y-%m-%d"))
    scale = calm["Close"].iloc[-1] / steep["Close"].iloc[0]
    for column in ("Open", "High", "Low", "Close"):
        steep[column] = steep[column] * scale
    return pd.concat([calm, steep])


def test_backtest_scales_down_exposure_after_a_volatility_regime_change():
    n_calm_days, n_steep_days = 300, 160
    calm_rate, steep_rate = 0.0008, 0.02

    ohlcv = {ticker: _regime_change_ohlcv(calm_rate, steep_rate, n_calm_days, n_steep_days) for ticker in UNIVERSE}
    market = _synthetic_ohlcv(0.0008, n_calm_days + n_steep_days, start="2020-01-01")
    ohlcv[MARKET_TICKER] = market
    ohlcv[BENCHMARK_TICKER] = market

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, freq="weekly")

    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)
    _base_strategy, _base_benchmark, base_weight_history = run_base_backtest(ohlcv, rebalance_dates)

    # Once the trailing vol-lookback window is fully inside the steep regime,
    # the scaled strategy should be running at meaningfully less than full
    # exposure, and by exactly the recorded scale factor vs. the base run.
    late_entry = weight_history[-1]
    late_base_entry = base_weight_history[-1]
    assert late_entry["date"] == late_base_entry["date"]

    assert late_entry["exposure_scale"] < 0.8
    scaled_total = sum(late_entry["weights"].values())
    base_total = sum(late_base_entry["weights"].values())
    assert scaled_total == pytest.approx(base_total * late_entry["exposure_scale"], rel=1e-6)


def test_backtest_stays_unscaled_through_a_calm_market():
    """No volatility regime change: realized vol stays well under target
    throughout, so exposure scale should stay at 1.0 (unscaled) once
    there's enough history to estimate it."""
    n_days = 400
    ohlcv = {ticker: _synthetic_ohlcv(0.001, n_days, start="2020-01-01") for ticker in UNIVERSE}
    market = _synthetic_ohlcv(0.0008, n_days, start="2020-01-01")
    ohlcv[MARKET_TICKER] = market
    ohlcv[BENCHMARK_TICKER] = market

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, freq="weekly")
    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert all(entry["exposure_scale"] == pytest.approx(1.0) for entry in weight_history)
