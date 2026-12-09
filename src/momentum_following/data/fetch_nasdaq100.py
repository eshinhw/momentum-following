"""Pull historical daily prices for every Nasdaq-100 ticker from FMP.

Run with: python -m momentum_following.data.fetch_nasdaq100
Each ticker is served through the local DuckDB cache
(momentum_following.data.cache), so re-running this only fetches new
data past what's already cached. One FMP call per ticker not yet
cached for the requested range (101 tickers, well under the free
tier's 250 calls/day).
"""

import time
from datetime import datetime

from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.fmp import FMPError
from momentum_following.data.nasdaq100 import TICKERS

START = "2016-01-01"
REQUEST_DELAY_SECONDS = 0.25


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    succeeded, failed = [], []

    for i, ticker in enumerate(TICKERS, start=1):
        try:
            data = fetch_daily_prices(ticker, START, end, source="fmp")
            succeeded.append((ticker, len(data)))
            print(f"[{i}/{len(TICKERS)}] {ticker}: {len(data)} rows cached")
        except FMPError as exc:
            failed.append((ticker, str(exc)))
            print(f"[{i}/{len(TICKERS)}] {ticker}: FAILED - {exc}")
        time.sleep(REQUEST_DELAY_SECONDS)

    print(f"\n{len(succeeded)}/{len(TICKERS)} tickers cached successfully.")
    if failed:
        print(f"{len(failed)} failed:")
        for ticker, error in failed:
            print(f"  {ticker}: {error}")


if __name__ == "__main__":
    main()
