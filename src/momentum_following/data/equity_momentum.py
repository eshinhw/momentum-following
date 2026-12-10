"""Clenow's systematic equity momentum strategy ("Stocks on the Move"),
applied to the Nasdaq-100 universe.

Run with: python -m momentum_following.data.equity_momentum
Prints the ranked momentum table and allocation to the console, and
writes site/data/equity_momentum.json for the Strategies page to render.

Each stock is screened for positive momentum and no excessive single-day
gap (Clenow's gap filter, which screens out earnings-jump-driven "fake"
trends rather than genuine sustained momentum), then ranked by momentum
score. Starting from the top of that ranked list, positions are sized
by Clenow's fixed-fractional ATR formula — `target_weight`, the same
risk_factor * price / ATR sizing as the single-stock prototype in
`momentum_following.strategies.position_sizing` — and added one at a
time until the next position would push total allocation over 100% of
the account; the remainder is held as cash. There's no fixed position
count: how many names make it in depends entirely on their ATR-implied
weights.

Stocks must also trade above their own trailing 200-day SMA to
qualify — a stock-level trend filter on top of the momentum score, so a
name whose regression still looks positive after rolling over recently
doesn't get bought.

A market-level regime filter sits on top of all of this: new positions
are only taken while the S&P 500 (via SPY) is above its own 200-day
SMA. Below it, the whole allocation goes to cash regardless of how
well individual stocks score.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.momentum_demo import RISK_FACTOR, exponential_regression, target_weight
from momentum_following.data.nasdaq100 import TICKERS as UNIVERSE
from momentum_following.data.prices import (
    average_true_range,
    has_excessive_gap,
    is_bull_market,
    simple_moving_average,
)

START = "2016-01-01"
ATR_PERIOD = 20
REGRESSION_LOOKBACK_DAYS = 90

GAP_LOOKBACK_DAYS = 90
GAP_THRESHOLD = 0.15

SMA_PERIOD = 100
TREND_SMA_PERIOD = 200

MARKET_TICKER = "SPY"
MARKET_SMA_PERIOD = 200

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "equity_momentum.json"


def qualify_and_rank(table: pd.DataFrame) -> pd.DataFrame:
    """Positive momentum, no excessive gap, and price above its own trend
    SMA, ranked by momentum score descending.

    A NaN score (insufficient history) fails the `> 0` comparison and is
    excluded automatically.
    """
    qualified = table[
        (table["Momentum Score"] > 0) & ~table["Excessive Gap"] & table["Above Trend SMA"]
    ]
    return qualified.sort_values("Momentum Score", ascending=False)


def allocate_weights(ranked: pd.DataFrame, risk_factor: float = RISK_FACTOR) -> tuple[dict[str, float], float]:
    """Buy down the ranked list, sizing each position by Clenow's
    fixed-fractional ATR weight, until the next position would push
    total allocation over 100%. The remainder is cash.
    """
    weights = {}
    cumulative = 0.0
    for ticker, row in ranked.iterrows():
        weight = target_weight(row["Price"], row["ATR"], risk_factor)
        if cumulative + weight > 1.0 + 1e-9:
            break
        weights[ticker] = weight
        cumulative += weight
    return weights, 1 - cumulative


def _safe_float(value) -> float | None:
    return float(value) if pd.notna(value) else None


def regression_chart_payload(
    close: pd.Series,
    reg: dict | None,
    lookback: int,
    sma: pd.Series | None = None,
    trend_sma: pd.Series | None = None,
) -> dict | None:
    """Trailing `lookback`-day close prices alongside the fitted exponential
    regression curve (and, if given, a simple moving average and/or a
    trend-filter SMA), for charting the momentum score's regression fit.

    Returns None when there isn't enough history for a regression (`reg`
    is None), mirroring the momentum score itself being unavailable.
    """
    if reg is None:
        return None

    window = close.iloc[-lookback:]
    t = np.arange(len(window))
    fitted = np.exp(reg["intercept"] + reg["daily_log_slope"] * t)

    payload = {
        "dates": [d.strftime("%Y-%m-%d") for d in window.index],
        "close": [round(float(v), 4) for v in window.to_numpy()],
        "fitted": [round(float(v), 4) for v in fitted],
    }
    if sma is not None:
        sma_window = sma.reindex(window.index)
        payload["sma"] = [round(float(v), 4) if pd.notna(v) else None for v in sma_window.to_numpy()]
    if trend_sma is not None:
        trend_sma_window = trend_sma.reindex(window.index)
        payload["trend_sma"] = [
            round(float(v), 4) if pd.notna(v) else None for v in trend_sma_window.to_numpy()
        ]
    return payload


def build_json_payload(
    table: pd.DataFrame,
    qualifying: pd.DataFrame,
    weights: dict[str, float],
    cash_fraction: float,
    market: dict,
    chart_data: dict[str, dict | None],
) -> dict:
    qualified_tickers = set(qualifying.index)
    stocks = []
    for ticker, row in table.iterrows():
        stocks.append(
            {
                "ticker": ticker,
                "price": _safe_float(row["Price"]),
                "atr": _safe_float(row["ATR"]),
                "atr_pct": _safe_float(row["ATR %"]),
                "annualized_slope_pct": _safe_float(row["Annualized Slope %"]),
                "r_squared": _safe_float(row["R^2"]),
                "momentum_score": _safe_float(row["Momentum Score"]),
                "target_weight": _safe_float(row["Target Weight"]),
                "excessive_gap": bool(row["Excessive Gap"]),
                "sma_100": _safe_float(row["SMA 100"]),
                "above_sma_100": bool(row["Above SMA 100"]),
                "trend_sma": _safe_float(row["Trend SMA"]),
                "above_trend_sma": bool(row["Above Trend SMA"]),
                "qualifies": ticker in qualified_tickers,
                "allocation_weight": weights.get(ticker, 0.0),
                "chart": chart_data.get(ticker),
            }
        )
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "universe": "Nasdaq-100",
        "universe_size": len(table),
        "risk_factor": RISK_FACTOR,
        "regression_lookback_days": REGRESSION_LOOKBACK_DAYS,
        "gap_lookback_days": GAP_LOOKBACK_DAYS,
        "gap_threshold": GAP_THRESHOLD,
        "sma_period": SMA_PERIOD,
        "trend_sma_period": TREND_SMA_PERIOD,
        "market_regime": market,
        "cash_fraction": cash_fraction,
        "positions_held": len(weights),
        "stocks": stocks,
    }


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    records = []
    chart_data = {}

    for i, ticker in enumerate(UNIVERSE, start=1):
        data = fetch_daily_prices(ticker, START, end, source="yfinance")
        print(f"[{i}/{len(UNIVERSE)}] {ticker}: {len(data)} rows cached")

        close = data["Close"]
        price = float(close.iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        reg = exponential_regression(close, lookback=REGRESSION_LOOKBACK_DAYS)
        excessive_gap = has_excessive_gap(close, GAP_LOOKBACK_DAYS, GAP_THRESHOLD)
        sma_100_series = simple_moving_average(close, SMA_PERIOD)
        sma_100 = sma_100_series.iloc[-1]
        trend_sma_series = simple_moving_average(close, TREND_SMA_PERIOD)
        trend_sma = trend_sma_series.iloc[-1]
        chart_data[ticker] = regression_chart_payload(
            close, reg, REGRESSION_LOOKBACK_DAYS, sma=sma_100_series, trend_sma=trend_sma_series
        )

        records.append(
            {
                "Ticker": ticker,
                "Price": price,
                "ATR": atr,
                "ATR %": atr / price,
                "Annualized Slope %": reg["annualized_slope_pct"] if reg else None,
                "R^2": reg["r_squared"] if reg else None,
                "Momentum Score": reg["momentum_score"] if reg else None,
                "Target Weight": target_weight(price, atr, RISK_FACTOR),
                "Excessive Gap": excessive_gap,
                "SMA 100": sma_100,
                "Above SMA 100": pd.notna(sma_100) and price > sma_100,
                "Trend SMA": trend_sma,
                "Above Trend SMA": pd.notna(trend_sma) and price > trend_sma,
            }
        )

    table = pd.DataFrame(records).set_index("Ticker")
    table = table.sort_values("Momentum Score", ascending=False, na_position="last")

    market_data = fetch_daily_prices(MARKET_TICKER, START, end, source="yfinance")
    market_close = market_data["Close"]
    market_price = float(market_close.iloc[-1])
    market_sma = float(market_close.rolling(MARKET_SMA_PERIOD).mean().iloc[-1])
    bull = is_bull_market(market_close, MARKET_SMA_PERIOD)

    print(
        f"\nRisk factor: {RISK_FACTOR:.2%} per ATR move  |  regression lookback: "
        f"{REGRESSION_LOOKBACK_DAYS} trading days  |  gap filter: {GAP_THRESHOLD:.0%} over "
        f"{GAP_LOOKBACK_DAYS} days\n"
    )

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["ATR"] = display["ATR"].map(lambda x: f"${x:,.2f}")
    display["ATR %"] = display["ATR %"].map(lambda x: f"{x:.2%}")
    display["Annualized Slope %"] = display["Annualized Slope %"].map(
        lambda x: f"{x:+.1f}%" if pd.notna(x) else "n/a"
    )
    display["R^2"] = display["R^2"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "n/a")
    display["Momentum Score"] = display["Momentum Score"].map(lambda x: f"{x:+.1f}" if pd.notna(x) else "n/a")
    display["Target Weight"] = display["Target Weight"].map(lambda x: f"{x:.2%}")
    display["Excessive Gap"] = display["Excessive Gap"].map(lambda x: "fail" if x else "PASS")
    display["SMA 100"] = display["SMA 100"].map(lambda x: f"${x:,.2f}" if pd.notna(x) else "n/a")
    display["Above SMA 100"] = display["Above SMA 100"].map(lambda x: "PASS" if x else "fail")
    display["Trend SMA"] = display["Trend SMA"].map(lambda x: f"${x:,.2f}" if pd.notna(x) else "n/a")
    display["Above Trend SMA"] = display["Above Trend SMA"].map(lambda x: "PASS" if x else "fail")
    print(display.to_string())

    regime_label = "BULL" if bull else "BEAR"
    print(
        f"\nMarket regime ({MARKET_TICKER} vs {MARKET_SMA_PERIOD}-day SMA): {regime_label} "
        f"(price ${market_price:,.2f} vs SMA ${market_sma:,.2f})"
    )

    qualifying = qualify_and_rank(table)
    ranked = qualifying if bull else qualifying.iloc[0:0]
    weights, cash_fraction = allocate_weights(ranked)

    print(
        f"\nAllocation ({len(weights)} positions, qualified by momentum score > 0, the gap filter, "
        f"and price above its {TREND_SMA_PERIOD}-day SMA):"
    )
    if not bull:
        print("  Bear market — no new positions. 100% cash.")
    elif not weights:
        print("  No stock qualifies — 100% cash.")
    else:
        for ticker in weights:
            print(f"  {ticker:<8} {weights[ticker]:.2%}")
        print(f"  {'Cash':<8} {cash_fraction:.2%}")

    market = {
        "ticker": MARKET_TICKER,
        "price": market_price,
        "sma_period": MARKET_SMA_PERIOD,
        "sma": market_sma,
        "is_bull": bull,
    }
    payload = build_json_payload(table, qualifying, weights, cash_fraction, market, chart_data)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
