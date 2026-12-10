"""Verify the equity momentum backtest engine against synthetic, known-shape data.

These test the simulation mechanics (rebalance-date selection, equity
compounding, regime gating, and metric formulas) rather than real market
behavior.
"""

import numpy as np
import pandas as pd
import pytest

from momentum_following.backtest.equity_momentum import (
    MIN_HISTORY_DAYS,
    compute_metrics,
    run_backtest,
    select_rebalance_dates,
)
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_TICKER, UNIVERSE


def _synthetic_ohlcv(daily_rate: float, n_days: int = 400, start: str = "2020-01-01") -> pd.DataFrame:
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


def _universe(stock_rate: float, market_rate: float, n_days: int = 400) -> dict[str, pd.DataFrame]:
    ohlcv = {ticker: _synthetic_ohlcv(stock_rate, n_days) for ticker in UNIVERSE}
    ohlcv[MARKET_TICKER] = _synthetic_ohlcv(market_rate, n_days)
    ohlcv[BENCHMARK_TICKER] = _synthetic_ohlcv(market_rate, n_days)
    return ohlcv


def test_select_rebalance_dates_requires_minimum_history():
    dates = pd.bdate_range("2020-01-01", periods=400)
    rebalance_dates = select_rebalance_dates(dates, min_history=MIN_HISTORY_DAYS, freq="weekly")

    assert all(dates.get_loc(date) + 1 >= MIN_HISTORY_DAYS for date in rebalance_dates)
    assert rebalance_dates[0] >= dates[MIN_HISTORY_DAYS - 1]


def test_select_rebalance_dates_weekly_more_frequent_than_monthly():
    dates = pd.bdate_range("2020-01-01", periods=400)
    weekly = select_rebalance_dates(dates, min_history=MIN_HISTORY_DAYS, freq="weekly")
    monthly = select_rebalance_dates(dates, min_history=MIN_HISTORY_DAYS, freq="monthly")
    assert len(weekly) > len(monthly)


def test_compute_metrics_matches_closed_form_for_constant_growth():
    daily_rate = 0.001
    n_days = 253
    equity = pd.Series(100.0 * (1 + daily_rate) ** np.arange(n_days), index=pd.bdate_range("2021-01-01", periods=n_days))

    metrics = compute_metrics(equity)

    expected_total_return = (1 + daily_rate) ** (n_days - 1) - 1
    assert metrics["total_return_pct"] == pytest.approx(expected_total_return * 100, rel=1e-3)
    assert metrics["max_drawdown_pct"] == pytest.approx(0.0, abs=1e-9)
    assert metrics["cagr_pct"] > 0
    assert metrics["sharpe_ratio"] > 0


def test_compute_metrics_detects_drawdown():
    equity = pd.Series([100.0, 110.0, 90.0, 95.0], index=pd.bdate_range("2021-01-01", periods=4))
    metrics = compute_metrics(equity)
    expected_drawdown = 90.0 / 110.0 - 1
    assert metrics["max_drawdown_pct"] == pytest.approx(expected_drawdown * 100, abs=0.01)


def test_backtest_allocates_when_stocks_and_market_both_trend_up():
    ohlcv = _universe(stock_rate=0.0015, market_rate=0.0008)
    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, freq="weekly")

    strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert strategy.iloc[-1] > strategy.iloc[0]
    assert all(entry["is_bull"] for entry in weight_history)
    assert all(entry["weights"] for entry in weight_history)
    assert all(len(entry["weights"]) > 1 for entry in weight_history)


def test_backtest_stays_in_cash_through_a_bear_market():
    """Stocks rally but SPY is in a sustained downtrend: the regime filter
    should block every rebalance, leaving the strategy flat regardless of
    how well the individual stocks do.
    """
    ohlcv = _universe(stock_rate=0.002, market_rate=-0.0015)
    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, freq="weekly")

    strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert all(not entry["is_bull"] for entry in weight_history)
    assert all(entry["cash_fraction"] == 1.0 for entry in weight_history)
    assert strategy.iloc[-1] == pytest.approx(100.0)
