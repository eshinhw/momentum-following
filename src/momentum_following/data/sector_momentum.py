"""Apply the Clenow momentum toolkit to the 11 State Street sector SPDR ETFs.

Run with: python -m momentum_following.data.sector_momentum
Saves raw daily OHLCV to data/raw/, prints the ranked momentum table and
qualify-then-rank allocation to the console, and writes
site/data/sector_momentum.json for the Strategies page to render.

With only 11 names, a flat top-N allocation would force capital into a
losing sector whenever breadth is poor. Instead, `qualify_and_rank` applies
an absolute-momentum filter (momentum score must be positive) and a dual-SMA
trend filter (price above its 20- and 50-day SMA, with the 20-day above the
50-day) before ranking, and `allocate_weights` gives each of TOP_K slots an
equal risk budget: unfilled slots (fewer than TOP_K sectors qualify) are
left as cash rather than concentrated into the few that do.

A market-level regime filter sits on top of that: new positions are only
taken while the S&P 500 (via SPY) is above its own 200-day SMA. Below it,
the whole allocation goes to cash regardless of individual sector scores —
Clenow's rule that a strong sector isn't worth buying into during a broad
bear market.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from momentum_following.data.momentum_demo import (
    ATR_PERIOD,
    RISK_FACTOR,
    START,
    exponential_regression,
    target_weight,
)
from momentum_following.data.prices import (
    average_true_range,
    fetch_daily_prices,
    is_bull_market,
    passes_trend_filter,
    risk_parity_weights,
    save_raw_prices,
)

TICKERS = {
    "XLC": "Communication Services",
    "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples",
    "XLE": "Energy",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLRE": "Real Estate",
    "XLK": "Technology",
    "XLU": "Utilities",
}

TOP_K = 4
REGRESSION_LOOKBACK_DAYS = 90

TREND_SHORT_PERIOD = 20
TREND_LONG_PERIOD = 50

MARKET_TICKER = "SPY"
MARKET_SMA_PERIOD = 200

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "sector_momentum.json"


def qualify_and_rank(table: pd.DataFrame, k: int = TOP_K) -> pd.DataFrame:
    """Absolute-momentum filter (score > 0) and dual-SMA trend filter, then
    the top `k` by score.

    A NaN score (insufficient history) fails the `> 0` comparison and is
    excluded automatically.
    """
    qualified = table[(table["Momentum Score"] > 0) & table["Trend Filter"]]
    return qualified.sort_values("Momentum Score", ascending=False).head(k)


def allocate_weights(selected: pd.DataFrame, k: int = TOP_K) -> tuple[dict[str, float], float]:
    """Risk-parity weight the selected sectors, scaled so each of the `k`
    slots carries an equal risk budget; unfilled slots become cash.
    """
    if selected.empty:
        return {}, 1.0

    invested_fraction = len(selected) / k
    atr_pct = (selected["ATR"] / selected["Price"]).to_dict()
    weights = risk_parity_weights(atr_pct)
    scaled = {label: weight * invested_fraction for label, weight in weights.items()}
    return scaled, 1 - invested_fraction


def _safe_float(value) -> float | None:
    return float(value) if pd.notna(value) else None


def build_json_payload(
    table: pd.DataFrame,
    qualifying: pd.DataFrame,
    weights: dict[str, float],
    cash_fraction: float,
    market: dict,
) -> dict:
    qualified_labels = set(qualifying.index)
    sectors = []
    for label, row in table.iterrows():
        sectors.append(
            {
                "label": label,
                "ticker": row["Ticker"],
                "price": _safe_float(row["Price"]),
                "atr": _safe_float(row["ATR"]),
                "atr_pct": _safe_float(row["ATR %"]),
                "annualized_slope_pct": _safe_float(row["Annualized Slope %"]),
                "r_squared": _safe_float(row["R^2"]),
                "momentum_score": _safe_float(row["Momentum Score"]),
                "target_weight": _safe_float(row["Target Weight"]),
                "trend_filter": bool(row["Trend Filter"]),
                "qualifies": label in qualified_labels,
                "allocation_weight": weights.get(label, 0.0),
            }
        )
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "risk_factor": RISK_FACTOR,
        "top_k": TOP_K,
        "regression_lookback_days": REGRESSION_LOOKBACK_DAYS,
        "market_regime": market,
        "cash_fraction": cash_fraction,
        "sectors": sectors,
    }


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    records = []

    for ticker, label in TICKERS.items():
        data = fetch_daily_prices(ticker, START, end)
        path = save_raw_prices(ticker, data)
        print(f"{label} ({ticker}): {len(data)} rows saved to {path}")

        close = data["Close"]
        price = float(close.iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        reg = exponential_regression(close, lookback=REGRESSION_LOOKBACK_DAYS)
        trend_ok = passes_trend_filter(close, TREND_SHORT_PERIOD, TREND_LONG_PERIOD)

        records.append(
            {
                "Label": label,
                "Ticker": ticker,
                "Price": price,
                "ATR": atr,
                "ATR %": atr / price,
                "Annualized Slope %": reg["annualized_slope_pct"] if reg else None,
                "R^2": reg["r_squared"] if reg else None,
                "Momentum Score": reg["momentum_score"] if reg else None,
                "Target Weight": target_weight(price, atr, RISK_FACTOR),
                "Trend Filter": trend_ok,
            }
        )

    table = pd.DataFrame(records).set_index("Label")
    table.index.name = None
    table = table.sort_values("Momentum Score", ascending=False, na_position="last")

    market_data = fetch_daily_prices(MARKET_TICKER, START, end)
    market_close = market_data["Close"]
    market_price = float(market_close.iloc[-1])
    market_sma = float(market_close.rolling(MARKET_SMA_PERIOD).mean().iloc[-1])
    bull = is_bull_market(market_close, MARKET_SMA_PERIOD)

    print(f"\nRisk factor: {RISK_FACTOR:.2%} per ATR move  |  regression lookback: {REGRESSION_LOOKBACK_DAYS} trading days\n")

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["ATR"] = display["ATR"].map(lambda x: f"${x:,.2f}")
    display["ATR %"] = display["ATR %"].map(lambda x: f"{x:.2%}")
    display["Annualized Slope %"] = display["Annualized Slope %"].map(
        lambda x: f"{x:+.1f}%" if pd.notna(x) else "n/a"
    )
    display["R^2"] = display["R^2"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "n/a")
    display["Momentum Score"] = display["Momentum Score"].map(
        lambda x: f"{x:+.1f}" if pd.notna(x) else "n/a"
    )
    display["Target Weight"] = display["Target Weight"].map(lambda x: f"{x:.2%}")
    display["Trend Filter"] = display["Trend Filter"].map(lambda x: "PASS" if x else "fail")
    print(display.to_string())

    regime_label = "BULL" if bull else "BEAR"
    print(
        f"\nMarket regime ({MARKET_TICKER} vs {MARKET_SMA_PERIOD}-day SMA): {regime_label} "
        f"(price ${market_price:,.2f} vs SMA ${market_sma:,.2f})"
    )

    qualifying = qualify_and_rank(table)
    allocated = qualifying if bull else qualifying.iloc[0:0]
    weights, cash_fraction = allocate_weights(allocated)

    print(f"\nAllocation (top {TOP_K}, qualified by momentum score > 0 and 20/50-day SMA trend filter):")
    if not bull:
        print("  Bear market — no new positions. 100% cash.")
    elif not weights:
        print("  No sector qualifies — 100% cash.")
    else:
        for label in allocated.index:
            print(f"  {label:<24} {weights[label]:.1%}")
        print(f"  {'Cash (unfilled slots)':<24} {cash_fraction:.1%}")

    market = {
        "ticker": MARKET_TICKER,
        "price": market_price,
        "sma_period": MARKET_SMA_PERIOD,
        "sma": market_sma,
        "is_bull": bull,
    }
    payload = build_json_payload(table, qualifying, weights, cash_fraction, market)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
