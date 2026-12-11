"""Historical backtest of the "Dual SMA Trend" strategy over the Nasdaq-100
universe.

Run with: python -m momentum_following.backtest.dual_sma_trend [--freq weekly|monthly]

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

Of the three entry-rule variants in `STRATEGY_VARIANTS`, "20/50 only" is
the official one: it won on every return and risk-adjusted metric in
backtesting (best Sharpe, CAGR, and total return of the three), and the
simpler rule re-enters faster after a drawdown than the stricter
100/200-day-stacked version. It's listed first, backs the live
Allocation section (`primary_weight_history`), and is the production
strategy. The other two variants are kept on the chart purely as
reference comparisons.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.backtest.equity_momentum import compute_metrics, select_rebalance_dates
from momentum_following.data.dual_sma_trend import (
    SMA_LONG_PERIOD,
    SMA_MID_PERIOD,
    SMA_SHORT_PERIOD,
    SMA_TREND_PERIOD,
    crossed_down,
    is_stacked,
    is_stacked_20_50,
    is_stacked_20_50_above_200,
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

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "dual_sma_trend_backtest.json"

# Entry-rule variants charted side by side for comparison. Each names the
# `compute_snapshot` column that decides which stocks newly qualify; the
# exit rule (20/50-day SMA crossover) and position sizing are identical
# across all three — only how a stock earns its way into the book differs.
# Listed with the official variant first (see module docstring).
STRATEGY_VARIANTS = [
    {"key": "stacked_20_50", "label": "20/50 only (official)", "column": "Stacked20_50"},
    {"key": "stacked_4ma", "label": "20/50/100/200 stacked", "column": "Stacked"},
    {"key": "stacked_20_50_200", "label": "20/50 + price>200MA", "column": "Stacked20_50_200"},
]


def compute_snapshot(ohlcv: dict[str, pd.DataFrame], asof: pd.Timestamp) -> pd.DataFrame:
    """SMA stack (in all three variants), crossover state, ATR, and
    momentum score for every stock with enough history, using only price
    data through `asof`.
    """
    records = []
    for ticker in UNIVERSE:
        data = ohlcv[ticker].loc[:asof]
        # The loosest requirement across all three variants: momentum_score
        # needs REGRESSION_LOOKBACK_DAYS of history, same as a 20/50-day
        # SMA. A ticker without SMA_LONG/TREND_PERIOD days yet still gets a
        # row here — `is_stacked` (which needs those) safely returns False
        # on NaN, so the stricter variants are unaffected either way.
        if len(data) < REGRESSION_LOOKBACK_DAYS:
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
                "Stacked20_50": is_stacked_20_50(price, sma_short, sma_mid),
                "Stacked20_50_200": is_stacked_20_50_above_200(price, sma_short, sma_mid, sma_trend),
                "Short Above Mid": sma_short > sma_mid,
            }
        )

    columns = ["Price", "ATR", "Momentum Score", "Stacked", "Stacked20_50", "Stacked20_50_200", "Short Above Mid"]
    return (
        pd.DataFrame(records, columns=["Ticker", *columns]).set_index("Ticker")
        if records
        else pd.DataFrame(columns=columns)
    )


def run_backtest(
    ohlcv: dict[str, pd.DataFrame],
    rebalance_dates: list[pd.Timestamp],
    stacked_column: str = "Stacked",
) -> tuple[pd.Series, pd.Series, list[dict]]:
    """Simulate the strategy and a QQQ buy-and-hold benchmark over the same dates.

    `stacked_column` selects which `compute_snapshot` column decides new
    entries (see `STRATEGY_VARIANTS`). Defaults to the full 20/50/100/200
    stack for backward compatibility (this default is what the existing
    state-machine test exercises) — the site's official entry rule is
    "20/50 only", selected explicitly by `main()`, not by this default.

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

        newly_stacked = set(table.index[table[stacked_column]])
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


def build_json_payload(
    strategy_runs: list[dict],
    benchmark: pd.Series,
    primary_weight_history: list[dict],
    freq: str,
) -> dict:
    """`strategy_runs` is a list of {"key", "label", "equity": pd.Series}
    — one per entry in `STRATEGY_VARIANTS`. `primary_weight_history` (the
    official 20/50-only variant's) backs `avg_positions_held` and
    `last_rebalance`, since that's the strategy actually "live" on the site.
    """
    avg_positions = (
        sum(len(entry["weights"]) for entry in primary_weight_history) / len(primary_weight_history)
        if primary_weight_history
        else 0
    )
    period_start = min(run["equity"].index.min() for run in strategy_runs)
    period_end = max(run["equity"].index.max() for run in strategy_runs)
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "universe": "Nasdaq-100",
        "rebalance_frequency": freq,
        "avg_positions_held": round(avg_positions, 1),
        "period": {
            "start": period_start.strftime("%Y-%m-%d"),
            "end": period_end.strftime("%Y-%m-%d"),
        },
        "strategies": [
            {
                "key": run["key"],
                "label": run["label"],
                "equity_curve": [
                    {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)}
                    for idx, val in run["equity"].items()
                ],
                "metrics": compute_metrics(run["equity"]),
            }
            for run in strategy_runs
        ],
        "benchmark": {
            "label": f"{BENCHMARK_TICKER} buy & hold",
            "equity_curve": [
                {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)} for idx, val in benchmark.items()
            ],
            "metrics": compute_metrics(benchmark),
        },
        "rebalance_count": len(primary_weight_history),
        "last_rebalance": primary_weight_history[-1] if primary_weight_history else None,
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

    strategy_runs = []
    primary_weight_history = None
    benchmark = None
    for variant in STRATEGY_VARIANTS:
        strategy, benchmark, weight_history = run_backtest(ohlcv, rebalance_dates, stacked_column=variant["column"])
        strategy_runs.append({"key": variant["key"], "label": variant["label"], "equity": strategy})
        if variant["column"] == "Stacked20_50":
            primary_weight_history = weight_history
        print(f"\n{variant['label']}: ", compute_metrics(strategy))

    avg_positions = sum(len(entry["weights"]) for entry in primary_weight_history) / len(primary_weight_history)
    print(f"\nAverage positions held (official variant): {avg_positions:.1f}")
    print("Benchmark: ", compute_metrics(benchmark))

    payload = build_json_payload(strategy_runs, benchmark, primary_weight_history, freq=args.freq)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
