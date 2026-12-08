"""Historical backtest of the sector rotation strategy.

Run with: python -m momentum_following.backtest.sector_rotation [--freq monthly|weekly] [--k N]
On each rebalance date (the last trading day of each calendar month, or
each ISO week, per --freq), recomputes momentum scores, ATR, the dual-SMA
trend filter, and the SPY regime filter using only price data available
through that date, derives the qualify-then-rank allocation over the top
--k sectors (see `momentum_following.data.sector_momentum`), and holds those weights
at a constant
mix (equivalent to rebalancing daily back to target) until the next
rebalance date. Cash is assumed to earn 0%. Benchmarked against buy-and-hold
SPY over the same window. Writes site/data/sector_rotation_backtest.json.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.data.momentum_demo import ATR_PERIOD, exponential_regression
from momentum_following.data.prices import average_true_range, fetch_daily_prices, is_bull_market, passes_trend_filter
from momentum_following.data.sector_momentum import (
    MARKET_SMA_PERIOD,
    MARKET_TICKER,
    REGRESSION_LOOKBACK_DAYS,
    TOP_K,
    TREND_LONG_PERIOD,
    TREND_SHORT_PERIOD,
    TICKERS,
    allocate_weights,
    qualify_and_rank,
)

FETCH_START = "2016-01-01"
MIN_HISTORY_DAYS = max(MARKET_SMA_PERIOD, REGRESSION_LOOKBACK_DAYS)
STARTING_VALUE = 100.0

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "sector_rotation_backtest.json"


def select_rebalance_dates(
    index: pd.DatetimeIndex, min_history: int = MIN_HISTORY_DAYS, freq: str = "monthly"
) -> list[pd.Timestamp]:
    """The last trading day of each calendar month (freq="monthly") or each
    ISO week (freq="weekly") in `index`, once at least `min_history` trading
    days of prior history are available.
    """
    if freq == "monthly":
        group_keys = [index.year, index.month]
    elif freq == "weekly":
        iso = index.isocalendar()
        group_keys = [iso["year"], iso["week"]]
    else:
        raise ValueError(f"unsupported freq: {freq!r} (expected 'monthly' or 'weekly')")

    period_ends = pd.Series(index, index=index).groupby(group_keys).max().tolist()
    return [date for date in period_ends if index.get_loc(date) + 1 >= min_history]


def compute_snapshot(ohlcv: dict[str, pd.DataFrame], asof: pd.Timestamp) -> tuple[pd.DataFrame, bool]:
    """Momentum table and market regime, using only data through `asof`."""
    records = []
    for ticker, label in TICKERS.items():
        data = ohlcv[ticker].loc[:asof]
        if len(data) < REGRESSION_LOOKBACK_DAYS:
            continue
        close = data["Close"]
        price = float(close.iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        if pd.isna(atr) or atr <= 0:
            continue
        reg = exponential_regression(close, lookback=REGRESSION_LOOKBACK_DAYS)
        trend_ok = passes_trend_filter(close, TREND_SHORT_PERIOD, TREND_LONG_PERIOD)
        records.append(
            {
                "Label": label,
                "Ticker": ticker,
                "Price": price,
                "ATR": atr,
                "Momentum Score": reg["momentum_score"] if reg else np.nan,
                "Trend Filter": trend_ok,
            }
        )

    columns = ["Ticker", "Price", "ATR", "Momentum Score", "Trend Filter"]
    table = pd.DataFrame(records, columns=["Label", *columns]).set_index("Label") if records else pd.DataFrame(columns=columns)

    market_data = ohlcv[MARKET_TICKER].loc[:asof]
    bull = is_bull_market(market_data["Close"], MARKET_SMA_PERIOD) if len(market_data) >= MARKET_SMA_PERIOD else False
    return table, bull


def run_backtest(
    ohlcv: dict[str, pd.DataFrame], rebalance_dates: list[pd.Timestamp], k: int = TOP_K
) -> tuple[pd.Series, pd.Series, list[dict]]:
    """Simulate the strategy and a SPY buy-and-hold benchmark over the same dates.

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
        qualifying = qualify_and_rank(table, k=k)
        allocated = qualifying if bull else qualifying.iloc[0:0]
        weights, cash_fraction = allocate_weights(allocated, k=k)
        ticker_weights = {table.loc[label, "Ticker"]: weight for label, weight in weights.items()}

        weight_history.append(
            {
                "date": reb_date.strftime("%Y-%m-%d"),
                "is_bull": bull,
                "cash_fraction": cash_fraction,
                "weights": {label: weights[label] for label in weights},
            }
        )

        period_end = rebalance_dates[i + 1] if i + 1 < len(rebalance_dates) else all_dates[-1]
        period_dates = all_dates[(all_dates > reb_date) & (all_dates <= period_end)]
        for date in period_dates:
            period_return = sum(weight * daily_returns[ticker].loc[date] for ticker, weight in ticker_weights.items())
            equity.append(equity[-1] * (1 + period_return))
            benchmark.append(benchmark[-1] * (1 + daily_returns[MARKET_TICKER].loc[date]))
            dates.append(date)

    return pd.Series(equity, index=dates), pd.Series(benchmark, index=dates), weight_history


def compute_metrics(equity: pd.Series, trading_days_per_year: int = 252) -> dict:
    returns = equity.pct_change().dropna()
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    total_return = float(equity.iloc[-1] / equity.iloc[0] - 1)
    cagr = float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1) if years > 0 else None
    volatility = float(returns.std(ddof=0) * np.sqrt(trading_days_per_year))
    sharpe = float(returns.mean() * trading_days_per_year / volatility) if volatility else None
    drawdown = equity / equity.cummax() - 1
    max_drawdown = float(drawdown.min())

    return {
        "total_return_pct": round(total_return * 100, 2),
        "cagr_pct": round(cagr * 100, 2) if cagr is not None else None,
        "volatility_pct": round(volatility * 100, 2),
        "sharpe_ratio": round(sharpe, 2) if sharpe is not None else None,
        "max_drawdown_pct": round(max_drawdown * 100, 2),
    }


def build_json_payload(
    strategy: pd.Series, benchmark: pd.Series, weight_history: list[dict], freq: str, k: int
) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rebalance_frequency": freq,
        "top_k": k,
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
            "label": f"{MARKET_TICKER} buy & hold",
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
    parser.add_argument("--k", type=int, default=TOP_K)
    args = parser.parse_args()

    end = datetime.today().strftime("%Y-%m-%d")
    ohlcv = {}
    for ticker in [*TICKERS, MARKET_TICKER]:
        data = fetch_daily_prices(ticker, FETCH_START, end)
        ohlcv[ticker] = data
        print(f"{ticker}: {len(data)} rows fetched")

    rebalance_dates = select_rebalance_dates(ohlcv[MARKET_TICKER].index, freq=args.freq)
    print(
        f"\n{len(rebalance_dates)} {args.freq} rebalances (top {args.k}) "
        f"from {rebalance_dates[0].date()} to {rebalance_dates[-1].date()}"
    )

    strategy, benchmark, weight_history = run_backtest(ohlcv, rebalance_dates, k=args.k)

    strategy_metrics = compute_metrics(strategy)
    benchmark_metrics = compute_metrics(benchmark)
    print("\nStrategy:  ", strategy_metrics)
    print("Benchmark: ", benchmark_metrics)

    payload = build_json_payload(strategy, benchmark, weight_history, freq=args.freq, k=args.k)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
