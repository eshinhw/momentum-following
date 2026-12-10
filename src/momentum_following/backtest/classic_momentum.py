"""Historical backtest of classic cross-sectional momentum (Jegadeesh &
Titman, 1993) over the Nasdaq-100 universe.

Run with: python -m momentum_following.backtest.classic_momentum [--freq monthly|weekly]
On each rebalance date (the last trading day of each calendar month by
default, matching how the original studies held their portfolios, or
each ISO week via --freq weekly), recomputes each stock's 12-1
formation return using only price data available through that date,
ranks the universe, and holds the top decile equal-weighted until the
next rebalance. No trend, gap, or market-regime filter — see
`momentum_following.data.classic_momentum` for why. Benchmarked against
buy-and-hold QQQ over the same window. Writes
site/data/classic_momentum_backtest.json.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from momentum_following.backtest.equity_momentum import compute_metrics, select_rebalance_dates
from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.classic_momentum import (
    FORMATION_LOOKBACK_DAYS,
    UNIVERSE,
    equal_weights,
    rank_by_momentum,
    select_top_decile,
)
from momentum_following.data.equity_momentum import BENCHMARK_TICKER, MARKET_TICKER
from momentum_following.data.momentum_demo import momentum_12_1

FETCH_START = "2016-01-01"
MIN_HISTORY_DAYS = FORMATION_LOOKBACK_DAYS + 1
STARTING_VALUE = 100.0

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "classic_momentum_backtest.json"


def compute_snapshot(ohlcv: dict[str, pd.DataFrame], asof: pd.Timestamp) -> pd.DataFrame:
    """12-1 formation return for every stock, using only data through `asof`."""
    records = []
    for ticker in UNIVERSE:
        data = ohlcv[ticker].loc[:asof]
        if len(data) <= FORMATION_LOOKBACK_DAYS:
            continue
        close = data["Close"]
        records.append(
            {
                "Ticker": ticker,
                "Price": float(close.iloc[-1]),
                "Momentum": momentum_12_1(close),
            }
        )

    columns = ["Price", "Momentum"]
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

    for i, reb_date in enumerate(rebalance_dates):
        table = compute_snapshot(ohlcv, reb_date)
        ranked = rank_by_momentum(table)
        selected = select_top_decile(ranked)
        weights = equal_weights(selected)

        weight_history.append(
            {
                "date": reb_date.strftime("%Y-%m-%d"),
                "cash_fraction": 1.0 - sum(weights.values()),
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
    parser.add_argument("--freq", choices=["monthly", "weekly"], default="monthly")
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
