"""All-time-high breakout momentum strategy, applied to the Nasdaq-100 universe.

Run with: python -m momentum_following.data.ath_breakout
Prints the ranked table and allocation to the console, and writes
site/data/ath_breakout.json for the Strategies page to render.

The breakout signal: how close each stock's latest close is to its own
all-time high over the full history available (2016-present) —
`close / close.cummax()`. This is the "52-week-high effect" from George
& Hwang's momentum research generalized to the whole price history:
stocks trading near their own highs tend to keep outperforming. Stocks
within `BREAKOUT_THRESHOLD` of their all-time high qualify; names
further off their highs don't, however strong their trend otherwise.

Among qualifying breakout stocks, positions are ranked by Clenow's
90-day exponential-regression momentum score — the same measure used in
`momentum_following.data.equity_momentum` — so "based on momentum" means
the strongest trend among the breakouts gets bought first, not just
whichever stock happens to be closest to its high. Sizing reuses the
same fixed-fractional ATR formula and greedy-fill allocation.

Two more filters guard against false breakouts: a faster dual-SMA
(20/50-day) trend filter confirms the stock's own recent price
structure is genuinely trending, and the gap filter excludes stocks
whose "breakout" is really a single-day earnings jump rather than a
sustained move. A market-level regime filter (SPY vs. its own 200-day
SMA) gates whether any new positions are taken at all, same as the
other strategy.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.equity_momentum import (
    MARKET_SMA_PERIOD,
    MARKET_TICKER,
    allocate_weights,
)
from momentum_following.data.momentum_demo import RISK_FACTOR, exponential_regression, target_weight
from momentum_following.data.nasdaq100 import TICKERS as UNIVERSE
from momentum_following.data.prices import (
    average_true_range,
    has_excessive_gap,
    is_bull_market,
    passes_trend_filter,
    windowed_series,
)

START = "2016-01-01"
ATR_PERIOD = 20
REGRESSION_LOOKBACK_DAYS = 90

GAP_LOOKBACK_DAYS = 90
GAP_THRESHOLD = 0.15

TREND_SHORT_PERIOD = 20
TREND_LONG_PERIOD = 50

BREAKOUT_THRESHOLD = 0.95  # qualify within 5% of the stock's own all-time high

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "ath_breakout.json"


def ath_proximity(close: pd.Series) -> float:
    """How close the latest close is to the stock's own all-time high over
    the full series given, as a ratio in (0, 1]. 1.0 means today's close
    *is* a new all-time high (the strongest possible breakout reading).
    """
    return float(close.iloc[-1] / close.cummax().iloc[-1])


def qualify_and_rank(table: pd.DataFrame) -> pd.DataFrame:
    """Within `BREAKOUT_THRESHOLD` of its own all-time high, trend-confirmed,
    no excessive gap, and positive momentum — ranked by momentum score
    descending, so the strongest breakouts are bought first, not just
    whichever stock happens to be nearest its high.
    """
    qualified = table[
        (table["ATH Proximity"] >= BREAKOUT_THRESHOLD)
        & table["Trend Aligned"]
        & ~table["Excessive Gap"]
        & (table["Momentum Score"] > 0)
    ]
    return qualified.sort_values("Momentum Score", ascending=False)


def _safe_float(value) -> float | None:
    return float(value) if pd.notna(value) else None


def breakout_chart_payload(
    close: pd.Series,
    reg: dict | None,
    lookback: int,
    sma_short: pd.Series | None = None,
    sma_long: pd.Series | None = None,
) -> dict | None:
    """Trailing `lookback`-day close prices alongside the fitted exponential
    regression curve, the stock's running all-time-high line, and (if
    given) the 20/50-day SMAs, for charting the breakout and its momentum
    and trend confirmation.

    Returns None when there isn't enough history for a regression (`reg`
    is None), mirroring the momentum score itself being unavailable.
    """
    if reg is None:
        return None

    window = close.iloc[-lookback:]
    t = np.arange(len(window))
    fitted = np.exp(reg["intercept"] + reg["daily_log_slope"] * t)
    ath_line = close.cummax()

    payload = {
        "dates": [d.strftime("%Y-%m-%d") for d in window.index],
        "close": [round(float(v), 4) for v in window.to_numpy()],
        "fitted": [round(float(v), 4) for v in fitted],
        "ath": windowed_series(ath_line, window),
    }
    if sma_short is not None:
        payload["sma_short"] = windowed_series(sma_short, window)
    if sma_long is not None:
        payload["sma_long"] = windowed_series(sma_long, window)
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
                "all_time_high": _safe_float(row["All-Time High"]),
                "ath_proximity": _safe_float(row["ATH Proximity"]),
                "annualized_slope_pct": _safe_float(row["Annualized Slope %"]),
                "r_squared": _safe_float(row["R^2"]),
                "momentum_score": _safe_float(row["Momentum Score"]),
                "target_weight": _safe_float(row["Target Weight"]),
                "excessive_gap": bool(row["Excessive Gap"]),
                "trend_aligned": bool(row["Trend Aligned"]),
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
        "breakout_threshold": BREAKOUT_THRESHOLD,
        "trend_short_period": TREND_SHORT_PERIOD,
        "trend_long_period": TREND_LONG_PERIOD,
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
        all_time_high = float(close.cummax().iloc[-1])
        proximity = ath_proximity(close)
        reg = exponential_regression(close, lookback=REGRESSION_LOOKBACK_DAYS)
        excessive_gap = has_excessive_gap(close, GAP_LOOKBACK_DAYS, GAP_THRESHOLD)
        trend_aligned = passes_trend_filter(close, TREND_SHORT_PERIOD, TREND_LONG_PERIOD)
        sma_short_series = close.rolling(TREND_SHORT_PERIOD).mean()
        sma_long_series = close.rolling(TREND_LONG_PERIOD).mean()
        chart_data[ticker] = breakout_chart_payload(
            close,
            reg,
            REGRESSION_LOOKBACK_DAYS,
            sma_short=sma_short_series,
            sma_long=sma_long_series,
        )

        records.append(
            {
                "Ticker": ticker,
                "Price": price,
                "ATR": atr,
                "ATR %": atr / price,
                "All-Time High": all_time_high,
                "ATH Proximity": proximity,
                "Annualized Slope %": reg["annualized_slope_pct"] if reg else None,
                "R^2": reg["r_squared"] if reg else None,
                "Momentum Score": reg["momentum_score"] if reg else None,
                "Target Weight": target_weight(price, atr, RISK_FACTOR),
                "Excessive Gap": excessive_gap,
                "Trend Aligned": trend_aligned,
            }
        )

    table = pd.DataFrame(records).set_index("Ticker")
    table = table.sort_values("ATH Proximity", ascending=False)

    market_data = fetch_daily_prices(MARKET_TICKER, START, end, source="yfinance")
    market_close = market_data["Close"]
    market_price = float(market_close.iloc[-1])
    market_sma = float(market_close.rolling(MARKET_SMA_PERIOD).mean().iloc[-1])
    bull = is_bull_market(market_close, MARKET_SMA_PERIOD)

    print(
        f"\nBreakout threshold: within {(1 - BREAKOUT_THRESHOLD):.0%} of the stock's own all-time high  |  "
        f"risk factor: {RISK_FACTOR:.2%} per ATR move\n"
    )

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["ATR"] = display["ATR"].map(lambda x: f"${x:,.2f}")
    display["ATR %"] = display["ATR %"].map(lambda x: f"{x:.2%}")
    display["All-Time High"] = display["All-Time High"].map(lambda x: f"${x:,.2f}")
    display["ATH Proximity"] = display["ATH Proximity"].map(lambda x: f"{x:.1%}")
    display["Annualized Slope %"] = display["Annualized Slope %"].map(
        lambda x: f"{x:+.1f}%" if pd.notna(x) else "n/a"
    )
    display["R^2"] = display["R^2"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "n/a")
    display["Momentum Score"] = display["Momentum Score"].map(lambda x: f"{x:+.1f}" if pd.notna(x) else "n/a")
    display["Target Weight"] = display["Target Weight"].map(lambda x: f"{x:.2%}")
    display["Excessive Gap"] = display["Excessive Gap"].map(lambda x: "fail" if x else "PASS")
    display["Trend Aligned"] = display["Trend Aligned"].map(lambda x: "PASS" if x else "fail")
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
        f"\nAllocation ({len(weights)} positions, qualified by proximity to all-time high, a confirmed "
        f"{TREND_SHORT_PERIOD}/{TREND_LONG_PERIOD}-day trend, the gap filter, and positive momentum):"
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
