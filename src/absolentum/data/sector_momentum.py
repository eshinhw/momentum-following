"""Apply the Clenow momentum toolkit to the 12 State Street sector SPDR ETFs.

Run with: python -m absolentum.data.sector_momentum
Saves raw daily OHLCV to data/raw/ and prints, per ETF, the ATR-adjusted
exponential regression slope (momentum score) and ATR-based Target Weight,
ranked by momentum score for a sector-rotation view.
"""

from datetime import datetime

import pandas as pd

from absolentum.data.momentum_demo import (
    ATR_PERIOD,
    RISK_FACTOR,
    START,
    exponential_regression,
    target_weight,
)
from absolentum.data.prices import average_true_range, fetch_daily_prices, save_raw_prices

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
    "XLSR": "US Sector Rotation",
    "XLU": "Utilities",
}


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    rows = {}

    for ticker, label in TICKERS.items():
        data = fetch_daily_prices(ticker, START, end)
        path = save_raw_prices(ticker, data)
        print(f"{label} ({ticker}): {len(data)} rows saved to {path}")

        close = data["Close"]
        price = float(close.iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        reg = exponential_regression(close)

        rows[label] = {
            "Ticker": ticker,
            "Price": price,
            "ATR": atr,
            "ATR %": atr / price,
            "Annualized Slope": reg["annualized_slope_pct"] / 100 if reg else None,
            "R^2": reg["r_squared"] if reg else None,
            "Momentum Score": reg["momentum_score"] if reg else None,
            "Target Weight": target_weight(price, atr, RISK_FACTOR),
        }

    table = pd.DataFrame(rows).T
    table = table.sort_values("Momentum Score", ascending=False, na_position="last")

    print(f"\nRisk factor: {RISK_FACTOR:.2%} per ATR move  |  regression lookback: 90 trading days\n")

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["ATR"] = display["ATR"].map(lambda x: f"${x:,.2f}")
    display["ATR %"] = display["ATR %"].map(lambda x: f"{x:.2%}")
    display["Annualized Slope"] = display["Annualized Slope"].map(
        lambda x: f"{x:+.1%}" if pd.notna(x) else "n/a"
    )
    display["R^2"] = display["R^2"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "n/a")
    display["Momentum Score"] = display["Momentum Score"].map(
        lambda x: f"{x:+.1f}" if pd.notna(x) else "n/a"
    )
    display["Target Weight"] = display["Target Weight"].map(lambda x: f"{x:.2%}")
    print(display.to_string())


if __name__ == "__main__":
    main()
