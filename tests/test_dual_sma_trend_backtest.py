"""Verify the "Dual SMA Trend" backtest's path-dependent entry/hold/exit state
machine against a single synthetic ticker with a known price path:
a long uptrend (establishes the stack), a brief pullback (should NOT
trigger a sale), a sustained decline (should cross the 20-day SMA below
the 50-day SMA and trigger a sale), then a renewed uptrend (should
re-enter once the stack re-forms).

Crossover and re-entry days are computed directly from the constructed
series with the real SMA/stacking functions, rather than guessed, so
the test stays correct even if the synthetic path's shape changes.
"""

import numpy as np
import pandas as pd

from momentum_following.backtest.dual_sma_trend import MIN_HISTORY_DAYS, run_backtest
from momentum_following.data.dual_sma_trend import (
    SMA_LONG_PERIOD,
    SMA_MID_PERIOD,
    SMA_SHORT_PERIOD,
    SMA_TREND_PERIOD,
    is_stacked,
)
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_TICKER
from momentum_following.data.nasdaq100 import TICKERS as UNIVERSE
from momentum_following.data.prices import simple_moving_average


def _ohlcv_from_close(close: pd.Series) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.5,
            "Low": close - 0.5,
            "Close": close,
            "Volume": np.full(len(close), 1_000_000),
        },
        index=close.index,
    )


def _build_winner_close() -> pd.Series:
    """Uptrend -> brief dip -> uptrend -> sustained decline -> uptrend."""
    rates = np.concatenate(
        [
            np.full(250, 0.003),  # establish the stack
            np.full(5, -0.015),  # brief pullback
            np.full(145, 0.003),  # resume — should NOT have been sold
            np.full(80, -0.010),  # sustained decline — should cross and sell
            np.full(400, 0.003),  # renewed uptrend — should re-enter
        ]
    )
    dates = pd.bdate_range("2018-01-01", periods=len(rates))
    close = pd.Series(100.0 * np.cumprod(1 + rates), index=dates)
    return close


def test_dual_sma_trend_backtest_state_machine():
    winner_close = _build_winner_close()
    sma_short = simple_moving_average(winner_close, SMA_SHORT_PERIOD)
    sma_mid = simple_moving_average(winner_close, SMA_MID_PERIOD)
    sma_long = simple_moving_average(winner_close, SMA_LONG_PERIOD)
    sma_trend = simple_moving_average(winner_close, SMA_TREND_PERIOD)
    stacked = pd.Series(
        [
            is_stacked(winner_close.iloc[i], sma_short.iloc[i], sma_mid.iloc[i], sma_long.iloc[i], sma_trend.iloc[i])
            for i in range(len(winner_close))
        ],
        index=winner_close.index,
    )
    short_above_mid = sma_short > sma_mid

    held_check_day = 290  # well after the brief dip, before the decline phase (day 255+145=400)
    assert stacked.iloc[held_check_day], "setup check: should be stacked before the decline phase"

    decline_start = 400
    cross_day = next(i for i in range(decline_start, len(winner_close)) if not short_above_mid.iloc[i])
    reentry_day = next(i for i in range(cross_day, len(winner_close)) if stacked.iloc[i])

    assert held_check_day < decline_start < cross_day < reentry_day

    flat_close = pd.Series(100.0, index=winner_close.index)
    market_close = pd.Series(100.0 * 1.0001 ** np.arange(len(winner_close)), index=winner_close.index)

    winner = UNIVERSE[0]
    ohlcv = {ticker: _ohlcv_from_close(flat_close) for ticker in UNIVERSE}
    ohlcv[winner] = _ohlcv_from_close(winner_close)
    ohlcv[MARKET_TICKER] = _ohlcv_from_close(market_close)
    ohlcv[BENCHMARK_TICKER] = _ohlcv_from_close(market_close)

    assert held_check_day >= MIN_HISTORY_DAYS

    rebalance_dates = [
        winner_close.index[held_check_day],
        winner_close.index[cross_day],
        winner_close.index[reentry_day],
    ]
    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert winner in weight_history[0]["weights"], "should be held after the brief dip — no 20/50 cross happened"
    assert winner not in weight_history[1]["weights"], "should be sold once the 20-day SMA crosses below the 50-day"
    assert winner in weight_history[2]["weights"], "should re-enter once the stack re-forms"
