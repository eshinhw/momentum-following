"""Historical backtest of the all-time-high breakout momentum strategy
over the Nasdaq-100 universe.

Run with: python -m momentum_following.backtest.ath_breakout [--freq weekly|monthly]
On each rebalance date (each ISO week, or the last trading day of each
calendar month, per --freq), recomputes each stock's proximity to its
own all-time high, momentum score, gap filter, and 20/50-day trend
alignment, and the SPY regime filter, using only price data available
through that date, derives the ranked greedy-fill allocation (see
`momentum_following.data.ath_breakout`), and holds those weights at a
constant mix until the next rebalance date. Cash is assumed to earn 0%.
Benchmarked against buy-and-hold QQQ (Nasdaq-100) over the same window.
Writes site/data/ath_breakout_backtest.json.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.backtest.equity_momentum import compute_metrics, select_rebalance_dates
from momentum_following.data.ath_breakout import (
    ATR_PERIOD,
    GAP_LOOKBACK_DAYS,
    GAP_THRESHOLD,
    REGRESSION_LOOKBACK_DAYS,
    TREND_LONG_PERIOD,
    TREND_SHORT_PERIOD,
    UNIVERSE,
    allocate_weights,
    ath_proximity,
    qualify_and_rank,
)
from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_SMA_PERIOD, MARKET_TICKER
from momentum_following.data.momentum_demo import exponential_regression
from momentum_following.data.prices import average_true_range, has_excessive_gap, is_bull_market, passes_trend_filter

FETCH_START = "2016-01-01"
MIN_HISTORY_DAYS = max(MARKET_SMA_PERIOD, TREND_LONG_PERIOD, REGRESSION_LOOKBACK_DAYS, GAP_LOOKBACK_DAYS + 1)
STARTING_VALUE = 100.0

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "ath_breakout_backtest.json"


def compute_snapshot(ohlcv: dict[str, pd.DataFrame], asof: pd.Timestamp) -> tuple[pd.DataFrame, bool]:
    """Breakout/momentum table and market regime, using only data through `asof`."""
    records = []
    for ticker in UNIVERSE:
        data = ohlcv[ticker].loc[:asof]
        if len(data) < REGRESSION_LOOKBACK_DAYS:
            continue
        close = data["Close"]
        price = float(close.iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        if pd.isna(atr) or atr <= 0:
            continue
        reg = exponential_regression(close, lookback=REGRESSION_LOOKBACK_DAYS)
        excessive_gap = has_excessive_gap(close, GAP_LOOKBACK_DAYS, GAP_THRESHOLD)
        trend_aligned = passes_trend_filter(close, TREND_SHORT_PERIOD, TREND_LONG_PERIOD)
        records.append(
            {
                "Ticker": ticker,
                "Price": price,
                "ATR": atr,
                "ATH Proximity": ath_proximity(close),
                "Momentum Score": reg["momentum_score"] if reg else np.nan,
                "Excessive Gap": excessive_gap,
                "Trend Aligned": trend_aligned,
            }
        )

    columns = ["Price", "ATR", "ATH Proximity", "Momentum Score", "Excessive Gap", "Trend Aligned"]
    table = (
        pd.DataFrame(records, columns=["Ticker", *columns]).set_index("Ticker")
        if records
        else pd.DataFrame(columns=columns)
    )

    market_data = ohlcv[MARKET_TICKER].loc[:asof]
    bull = is_bull_market(market_data["Close"], MARKET_SMA_PERIOD) if len(market_data) >= MARKET_SMA_PERIOD else False
    return table, bull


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

    for i, reb_date in enumerate(rebalance_dates):
        table, bull = compute_snapshot(ohlcv, reb_date)
        qualifying = qualify_and_rank(table)
        ranked = qualifying if bull else qualifying.iloc[0:0]
        weights, cash_fraction = allocate_weights(ranked)

        weight_history.append(
            {
                "date": reb_date.strftime("%Y-%m-%d"),
                "is_bull": bull,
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

    strategy_metrics = compute_metrics(strategy)
    benchmark_metrics = compute_metrics(benchmark)
    print("\nStrategy:  ", strategy_metrics)
    print("Benchmark: ", benchmark_metrics)

    payload = build_json_payload(strategy, benchmark, weight_history, freq=args.freq)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
