"""Verify the ATH breakout backtest engine against synthetic, known-shape data.

These test the simulation mechanics (regime gating, equity compounding)
rather than real market behavior — `test_ath_breakout.py` covers the
signal and ranking logic itself.
"""

import numpy as np
import pandas as pd
import pytest

from momentum_following.backtest.ath_breakout import MIN_HISTORY_DAYS, run_backtest
from momentum_following.backtest.equity_momentum import select_rebalance_dates
from momentum_following.data.ath_breakout import MARKET_TICKER, UNIVERSE
from momentum_following.data.equity_momentum import BENCHMARK_TICKER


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


def test_backtest_allocates_to_steadily_breaking_out_stocks_in_a_bull_market():
    """A clean, noise-free uptrend is a fresh all-time high on every single
    day, so every stock passes the breakout and trend filters once the
    market regime is bullish."""
    ohlcv = _universe(stock_rate=0.0015, market_rate=0.0008)
    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq="weekly")

    strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert strategy.iloc[-1] > strategy.iloc[0]
    assert all(entry["is_bull"] for entry in weight_history)
    assert all(entry["weights"] for entry in weight_history)
    assert all(len(entry["weights"]) > 1 for entry in weight_history)


def test_backtest_stays_in_cash_through_a_bear_market():
    """Stocks rally but SPY is in a sustained downtrend: the regime filter
    should block every rebalance, leaving the strategy flat regardless of
    how many stocks are making new highs.
    """
    ohlcv = _universe(stock_rate=0.002, market_rate=-0.0015)
    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq="weekly")

    strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert all(not entry["is_bull"] for entry in weight_history)
    assert all(entry["cash_fraction"] == 1.0 for entry in weight_history)
    assert strategy.iloc[-1] == pytest.approx(100.0)


def test_backtest_excludes_a_stock_that_pulls_back_off_its_high():
    """One stock trends up like the rest but then drops well off its own
    high right before rebalancing — it should fail the breakout threshold
    and sit out, while the others (still at fresh highs) get allocated.
    """
    n_days = 400
    ohlcv = _universe(stock_rate=0.0015, market_rate=0.0008, n_days=n_days)
    laggard = UNIVERSE[0]
    dates = ohlcv[laggard].index
    uptrend = np.linspace(100, 300, n_days - 20)
    pullback = np.linspace(300, 200, 20)
    close = pd.Series(np.concatenate([uptrend, pullback]), index=dates)
    ohlcv[laggard] = pd.DataFrame(
        {"Open": close, "High": close + 0.5, "Low": close - 0.5, "Close": close, "Volume": ohlcv[laggard]["Volume"]},
        index=dates,
    )

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq="weekly")
    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert laggard not in weight_history[-1]["weights"]
    assert any(ticker != laggard for ticker in weight_history[-1]["weights"])
