"""Volatility-scaled overlay on the equity momentum strategy (Barroso &
Santa-Clara, "Momentum Has Its Moments", 2015): scale the strategy's own
position weights down when its trailing realized volatility rises above
a target level, holding the rest in cash.

Run with: python -m momentum_following.backtest.vol_scaled_momentum [--freq weekly|monthly]
Reuses the exact same stock selection, ranking, and position sizing as
`momentum_following.backtest.equity_momentum` — only the portfolio-level
exposure differs. At each rebalance, the base strategy's weights are
multiplied by `min(1.0, TARGET_VOL / trailing_realized_vol)`, where
trailing_realized_vol is the annualized volatility of the *scaled*
strategy's own daily returns over the trailing `VOL_LOOKBACK_DAYS` —
using only its own already-realized history, so the simulation stays
causal (no lookahead).

This is a deliberately conservative version of Barroso & Santa-Clara's
approach: their original strategy also levers up when volatility is
low, which is a large part of the Sharpe improvement they report. This
platform holds no margin or leverage anywhere else, so exposure here is
capped at 100% (`MAX_SCALE`) — it can only ever move *into* cash, never
beyond the base strategy's own weights. That captures the crash-
avoidance half of their result, not the leverage-driven return boost.

Writes site/data/vol_scaled_momentum_backtest.json, including the base
(unscaled) strategy and the QQQ benchmark side by side for comparison.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.backtest.equity_momentum import (
    MIN_HISTORY_DAYS,
    compute_metrics,
    compute_snapshot,
    select_rebalance_dates,
)
from momentum_following.backtest.equity_momentum import run_backtest as run_base_backtest
from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.equity_momentum import (
    BENCHMARK_TICKER,
    MARKET_TICKER,
    UNIVERSE,
    allocate_weights,
    qualify_and_rank,
)

FETCH_START = "2016-01-01"
STARTING_VALUE = 100.0

TARGET_VOL = 0.15  # annualized; the strategy runs unscaled whenever its trailing vol is at or below this
VOL_LOOKBACK_DAYS = 126  # ~6 months of daily returns, matching Barroso & Santa-Clara
MAX_SCALE = 1.0  # no leverage: this platform holds no margin anywhere else

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "vol_scaled_momentum_backtest.json"


def realized_vol(daily_returns: pd.Series, trading_days_per_year: int = 252) -> float:
    """Annualized realized volatility from the trailing daily returns given,
    using the average-squared-return estimator (assumes ~zero mean daily
    returns) — the same estimator Barroso & Santa-Clara use.
    """
    mean_sq = float((daily_returns**2).mean())
    return float(np.sqrt(mean_sq * trading_days_per_year))


def exposure_scale(
    strategy_daily_returns: pd.Series,
    lookback: int = VOL_LOOKBACK_DAYS,
    target_vol: float = TARGET_VOL,
    max_scale: float = MAX_SCALE,
) -> float:
    """How much of the base strategy's weights to actually hold, given its
    own trailing realized volatility. Returns 1.0 (full exposure, no
    scaling) until there's enough of the strategy's own return history to
    estimate volatility from.
    """
    if len(strategy_daily_returns) < lookback:
        return 1.0
    window = strategy_daily_returns.iloc[-lookback:]
    vol = realized_vol(window)
    if vol <= 0:
        return max_scale
    return float(min(max_scale, target_vol / vol))


def run_backtest(
    ohlcv: dict[str, pd.DataFrame], rebalance_dates: list[pd.Timestamp]
) -> tuple[pd.Series, pd.Series, list[dict]]:
    """Simulate the volatility-scaled strategy and a QQQ buy-and-hold
    benchmark over the same dates. Returns (strategy_equity,
    benchmark_equity, weight_history).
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
        base_weights, _base_cash = allocate_weights(ranked)

        strategy_returns_so_far = pd.Series(equity, index=dates).pct_change().dropna()
        scale = exposure_scale(strategy_returns_so_far)
        weights = {ticker: weight * scale for ticker, weight in base_weights.items()}
        cash_fraction = 1 - sum(weights.values())

        weight_history.append(
            {
                "date": reb_date.strftime("%Y-%m-%d"),
                "is_bull": bull,
                "exposure_scale": scale,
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
    strategy: pd.Series,
    base_strategy: pd.Series,
    benchmark: pd.Series,
    weight_history: list[dict],
    freq: str,
) -> dict:
    avg_positions = (
        sum(len(entry["weights"]) for entry in weight_history) / len(weight_history) if weight_history else 0
    )
    avg_exposure_scale = (
        sum(entry["exposure_scale"] for entry in weight_history) / len(weight_history) if weight_history else 1.0
    )
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "universe": "Nasdaq-100",
        "rebalance_frequency": freq,
        "target_vol": TARGET_VOL,
        "vol_lookback_days": VOL_LOOKBACK_DAYS,
        "max_scale": MAX_SCALE,
        "avg_positions_held": round(avg_positions, 1),
        "avg_exposure_scale": round(avg_exposure_scale, 4),
        "period": {
            "start": strategy.index.min().strftime("%Y-%m-%d"),
            "end": strategy.index.max().strftime("%Y-%m-%d"),
        },
        "strategy": {
            "label": "Vol-scaled equity momentum",
            "equity_curve": [
                {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)} for idx, val in strategy.items()
            ],
            "metrics": compute_metrics(strategy),
        },
        "base_strategy": {
            "label": "Equity momentum (unscaled)",
            "equity_curve": [
                {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)}
                for idx, val in base_strategy.items()
            ],
            "metrics": compute_metrics(base_strategy),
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
    base_strategy, _base_benchmark, _base_weight_history = run_base_backtest(ohlcv, rebalance_dates)

    print("\nVol-scaled:", compute_metrics(strategy))
    print("Unscaled:  ", compute_metrics(base_strategy))
    print("Benchmark: ", compute_metrics(benchmark))
    avg_scale = sum(entry["exposure_scale"] for entry in weight_history) / len(weight_history)
    print(f"\nAverage exposure scale: {avg_scale:.1%} (target vol {TARGET_VOL:.0%}, {VOL_LOOKBACK_DAYS}-day lookback)")

    payload = build_json_payload(strategy, base_strategy, benchmark, weight_history, freq=args.freq)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
