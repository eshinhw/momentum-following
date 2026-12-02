"""Fetch daily price data for the S&P 500 and AAPL, and demo momentum calculations.

Run with: python -m absolentum.data.momentum_demo
Saves raw daily OHLCV to data/raw/ and prints trailing-return momentum
scores to the console.
"""

from datetime import datetime

import pandas as pd

from absolentum.data.prices import fetch_daily_prices, save_raw_prices

TICKERS = {
    "^GSPC": "S&P 500",
    "AAPL": "AAPL",
}
START = "2019-01-01"

LOOKBACKS_TRADING_DAYS = {
    "1m": 21,
    "3m": 63,
    "6m": 126,
    "12m": 252,
}


def trailing_return(close: pd.Series, days: int) -> float | None:
    if len(close) <= days:
        return None
    return float(close.iloc[-1] / close.iloc[-1 - days] - 1)


def momentum_12_1(close: pd.Series) -> float | None:
    """Classic academic momentum: 12-month return, skipping the most recent month."""
    if len(close) <= 252:
        return None
    return float(close.iloc[-22] / close.iloc[-253] - 1)


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    scores = {}

    for ticker, label in TICKERS.items():
        data = fetch_daily_prices(ticker, START, end)
        path = save_raw_prices(ticker, data)
        print(f"{label}: {len(data)} rows saved to {path}")

        close = data["Close"]
        scores[label] = {
            **{window: trailing_return(close, days) for window, days in LOOKBACKS_TRADING_DAYS.items()},
            "12-1m": momentum_12_1(close),
        }

    print()
    table = pd.DataFrame(scores).T
    for col in table.columns:
        table[col] = table[col].map(lambda x: f"{x:+.1%}" if x is not None else "n/a")
    print(table)


if __name__ == "__main__":
    main()
