"""Fetch daily price data for AAPL from Financial Modeling Prep and print a summary.

Run with: python -m momentum_following.data.fmp_demo
Requires FMP_API_KEY (environment variable or .env file). Served through
the local DuckDB cache (momentum_following.data.cache), so re-running
this with the same date range makes no FMP API calls.
"""

from datetime import datetime

from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.prices import average_true_range

TICKER = "AAPL"
START = "2024-01-01"


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    data = fetch_daily_prices(TICKER, START, end, source="fmp")

    print(f"{TICKER}: {len(data)} rows from {data.index[0].date()} to {data.index[-1].date()}")
    print(data.tail())

    atr = average_true_range(data).iloc[-1]
    latest_close = data["Close"].iloc[-1]
    print(f"\nLatest close: ${latest_close:.2f}  |  20-day ATR: ${atr:.2f}")


if __name__ == "__main__":
    main()
