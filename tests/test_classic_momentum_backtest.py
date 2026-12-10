"""Verify the classic momentum backtest engine against synthetic, known-shape data.

These test the simulation mechanics (always-invested equal-weighting,
no regime gate) rather than real market behavior — `test_classic_momentum.py`
covers the ranking/weighting logic itself.
"""

import numpy as np
import pandas as pd

from momentum_following.backtest.classic_momentum import MIN_HISTORY_DAYS, run_backtest
from momentum_following.backtest.equity_momentum import select_rebalance_dates
from momentum_following.data.classic_momentum import TOP_DECILE_FRACTION, UNIVERSE
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_TICKER


def _synthetic_ohlcv(daily_rate: float, n_days: int, start: str = "2020-01-01") -> pd.DataFrame:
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


def test_backtest_always_stays_fully_invested_with_no_regime_gate():
    """No trend, gap, or market-regime filter exists for this strategy —
    it should hold a full top-decile book (zero cash) at every rebalance,
    even when the broader market (here, every stock) is in a downtrend."""
    n_days = 400
    ohlcv = {ticker: _synthetic_ohlcv(-0.0015, n_days) for ticker in UNIVERSE}
    ohlcv[MARKET_TICKER] = _synthetic_ohlcv(-0.0015, n_days)
    ohlcv[BENCHMARK_TICKER] = _synthetic_ohlcv(-0.0015, n_days)

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq="monthly")
    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    assert len(weight_history) > 0
    assert all(entry["cash_fraction"] == 0.0 for entry in weight_history)
    assert all(entry["weights"] for entry in weight_history)


def test_backtest_holds_exactly_a_top_decile_sized_book():
    n_days = 400
    ohlcv = {ticker: _synthetic_ohlcv(0.001, n_days) for ticker in UNIVERSE}
    ohlcv[MARKET_TICKER] = _synthetic_ohlcv(0.001, n_days)
    ohlcv[BENCHMARK_TICKER] = _synthetic_ohlcv(0.001, n_days)

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq="monthly")
    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    expected_n = max(1, round(len(UNIVERSE) * TOP_DECILE_FRACTION))
    assert all(len(entry["weights"]) == expected_n for entry in weight_history)
    for entry in weight_history:
        for weight in entry["weights"].values():
            assert weight == 1.0 / expected_n


def test_backtest_selects_the_clear_winner_over_a_laggard():
    """One stock trends up strongly, another drifts down, the rest are
    flat — the winner should be in the top decile and the laggard should
    not be, once there's enough formation history."""
    n_days = 400
    ohlcv = {ticker: _synthetic_ohlcv(0.0, n_days) for ticker in UNIVERSE}
    winner, laggard = UNIVERSE[0], UNIVERSE[1]
    ohlcv[winner] = _synthetic_ohlcv(0.004, n_days)
    ohlcv[laggard] = _synthetic_ohlcv(-0.004, n_days)
    ohlcv[MARKET_TICKER] = _synthetic_ohlcv(0.0, n_days)
    ohlcv[BENCHMARK_TICKER] = _synthetic_ohlcv(0.0, n_days)

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq="monthly")
    _strategy, _benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    late_entry = weight_history[-1]
    assert winner in late_entry["weights"]
    assert laggard not in late_entry["weights"]
