"""Historical backtest of the "Bullish SMA" strategy over the Nasdaq-100
universe.

Run with: python -m momentum_following.backtest.bullish_sma [--freq weekly|monthly]

Unlike the other backtests on this platform, this strategy's exits are
path-dependent: a position, once bought, is only sold when its 20-day
SMA crosses below its 50-day SMA — not simply because it no longer
qualifies for entry. So each rebalance carries state forward (which
tickers are currently held, and whether each ticker's 20-day SMA was
above its 50-day SMA at the previous rebalance) rather than
recomputing a stateless snapshot. New entries and position sizing
still use Clenow's fixed-fractional ATR allocation (`allocate_weights`),
ranked by momentum score when more stocks qualify than fit in the book.
There's no market-regime gate and no gap filter — the SMA structure is
the entire signal, exactly as specified. Benchmarked against buy-and-hold
QQQ over the same window.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.backtest.equity_momentum import compute_metrics, select_rebalance_dates
from momentum_following.data.bullish_sma import (
    SMA_LONG_PERIOD,
    SMA_MID_PERIOD,
    SMA_SHORT_PERIOD,
    SMA_TREND_PERIOD,
    crossed_down,
    is_stacked,
)
from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_TICKER, allocate_weights
from momentum_following.data.momentum_demo import exponential_regression
from momentum_following.data.nasdaq100 import TICKERS as UNIVERSE
from momentum_following.data.prices import average_true_range, simple_moving_average

FETCH_START = "2016-01-01"
ATR_PERIOD = 20
REGRESSION_LOOKBACK_DAYS = 90
MIN_HISTORY_DAYS = max(SMA_TREND_PERIOD, REGRESSION_LOOKBACK_DAYS)
STARTING_VALUE = 100.0

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "bullish_sma_backtest.json"


def compute_snapshot(ohlcv: dict[str, pd.DataFrame], asof: pd.Timestamp) -> pd.DataFrame:
    """SMA stack, crossover state, ATR, and momentum score for every stock
    with enough history, using only price data through `asof`.
    """
    records = []
    for ticker in UNIVERSE:
        data = ohlcv[ticker].loc[:asof]
        if len(data) < SMA_TREND_PERIOD:
            continue
        close = data["Close"]
        price = float(close.iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        if pd.isna(atr) or atr <= 0:
            continue

        sma_short = float(simple_moving_average(close, SMA_SHORT_PERIOD).iloc[-1])
        sma_mid = float(simple_moving_average(close, SMA_MID_PERIOD).iloc[-1])
        sma_long = float(simple_moving_average(close, SMA_LONG_PERIOD).iloc[-1])
        sma_trend = float(simple_moving_average(close, SMA_TREND_PERIOD).iloc[-1])
        reg = exponential_regression(close, lookback=REGRESSION_LOOKBACK_DAYS)

        records.append(
            {
                "Ticker": ticker,
                "Price": price,
                "ATR": atr,
                "Momentum Score": reg["momentum_score"] if reg else np.nan,
                "Stacked": is_stacked(price, sma_short, sma_mid, sma_long, sma_trend),
                "Short Above Mid": sma_short > sma_mid,
            }
        )

    columns = ["Price", "ATR", "Momentum Score", "Stacked", "Short Above Mid"]
    return (
        pd.DataFrame(records, columns=["Ticker", *columns]).set_index("Ticker")
        if records
        else pd.DataFrame(columns=columns)
    )


def run_backtest(
    ohlcv: dict[str, pd.DataFrame], rebalance_dates: list[pd.Timestamp]
) -> tuple[pd.Series, pd.Series, list[dict]]:
    """Simulate the strategy and a QQQ buy-and-hold benchmark over the same dates.

    Returns (strategy_equity, benchmark_equity, weight_history).
    """
    all_dates = ohlcv[MARKET_TICKER].loc[rebalance_dates[0] :].index
    daily_returns = {ticker: data["Close"].pct_change() for ticker, data in ohlcv.items()}

    equity = [STARTING_VALUE]
    benchmark = [STARTING_VALUE]
    dates = [rebalance_dates[0]]
    weight_history = []

    held: set[str] = set()
    was_short_above_mid: dict[str, bool] = {}

    for i, reb_date in enumerate(rebalance_dates):
        table = compute_snapshot(ohlcv, reb_date)

        exited = {
            ticker
            for ticker in held
            if ticker in table.index
            and crossed_down(was_short_above_mid.get(ticker, True), bool(table.loc[ticker, "Short Above Mid"]))
        }
        held -= exited
        held &= set(table.index)  # drop any held ticker that dropped out of the snapshot entirely

        newly_stacked = set(table.index[table["Stacked"]])
        candidates = held | newly_stacked

        ranked = (
            table.loc[sorted(candidates)].sort_values("Momentum Score", ascending=False)
            if candidates
            else table.iloc[0:0]
        )
        weights, cash_fraction = allocate_weights(ranked)
        held = set(weights.keys())

        for ticker in table.index:
            was_short_above_mid[ticker] = bool(table.loc[ticker, "Short Above Mid"])

        weight_history.append(
            {
                "date": reb_date.strftime("%Y-%m-%d"),
                "cash_fraction": cash_fraction,
                "weights": weights,
            }
        )

        period_end = rebalance_dates[i + 1] if i + 1 < len(rebalance_dates) else all_dates[-1]
        period_dates = all_dates[(all_dates > reb_date) & (all_dates <= period_end)]
        for date in period_dates:
            period_return = sum(weight * daily_returns[ticker].loc[date] for ticker, weight in weights.items())
            equity.append(equity[-1] * (1 + period_return))
            benchmark.append(benchmark[-1] * (1 + daily_returns[BENCHMARK_TICKER].loc[date]))
            dates.append(date)

    return pd.Series(equity, index=dates), pd.Series(benchmark, index=dates), weight_history


def build_json_payload(strategy: pd.Series, benchmark: pd.Series, weight_history: list[dict], freq: str) -> dict:
    avg_positions = (
        sum(len(entry["weights"]) for entry in weight_history) / len(weight_history) if weight_history else 0
    )
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "universe": "Nasdaq-100",
        "rebalance_frequency": freq,
        "avg_positions_held": round(avg_positions, 1),
        "period": {
            "start": strategy.index.min().strftime("%Y-%m-%d"),
            "end": strategy.index.max().strftime("%Y-%m-%d"),
        },
        "strategy": {
            "equity_curve": [
                {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)} for idx, val in strategy.items()
            ],
            "metrics": compute_metrics(strategy),
        },
        "benchmark": {
            "label": f"{BENCHMARK_TICKER} buy & hold",
            "equity_curve": [
                {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)} for idx, val in benchmark.items()
            ],
            "metrics": compute_metrics(benchmark),
        },
        "rebalance_count": len(weight_history),
        "last_rebalance": weight_history[-1] if weight_history else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freq", choices=["monthly", "weekly"], default="weekly")
    args = parser.parse_args()

    end = datetime.today().strftime("%Y-%m-%d")
    ohlcv = {}
    tickers = [*UNIVERSE, MARKET_TICKER, BENCHMARK_TICKER]
    for i, ticker in enumerate(tickers, start=1):
        data = fetch_daily_prices(ticker, FETCH_START, end, source="yfinance")
        ohlcv[ticker] = data
        print(f"[{i}/{len(tickers)}] {ticker}: {len(data)} rows cached")

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, min_history=MIN_HISTORY_DAYS, freq=args.freq)
    print(
        f"\n{len(rebalance_dates)} {args.freq} rebalances "
        f"from {rebalance_dates[0].date()} to {rebalance_dates[-1].date()}"
    )

    strategy, benchmark, weight_history = run_backtest(ohlcv, rebalance_dates)

    avg_positions = sum(len(entry["weights"]) for entry in weight_history) / len(weight_history)
    print(f"Average positions held: {avg_positions:.1f}")

    print("\nStrategy:  ", compute_metrics(strategy))
    print("Benchmark: ", compute_metrics(benchmark))

    payload = build_json_payload(strategy, benchmark, weight_history, freq=args.freq)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
