"""Client for Financial Modeling Prep's (FMP) historical price API.

Requires an API key: set FMP_API_KEY in the environment, or in a local
.env file (loaded automatically, and already gitignored).
"""

import os

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://financialmodelingprep.com/stable"


class FMPError(RuntimeError):
    pass


def _api_key(api_key: str | None) -> str:
    key = api_key or os.environ.get("FMP_API_KEY")
    if not key:
        raise FMPError(
            "No FMP API key found. Set FMP_API_KEY in the environment or in a .env file."
        )
    return key


def fetch_daily_prices(
    symbol: str, start: str, end: str | None = None, api_key: str | None = None
) -> pd.DataFrame:
    """Fetch full daily OHLCV history for `symbol` between `start` and `end` (inclusive).

    Returns a DataFrame indexed by date (ascending) with columns
    Open/High/Low/Close/Volume, matching the shape of
    `momentum_following.data.prices.fetch_daily_prices` so the two sources
    are interchangeable.
    """
    params = {"symbol": symbol, "from": start, "apikey": _api_key(api_key)}
    if end is not None:
        params["to"] = end

    response = requests.get(f"{BASE_URL}/historical-price-eod/full", params=params, timeout=30)
    if response.status_code != 200:
        raise FMPError(f"FMP request failed ({response.status_code}): {response.text}")

    payload = response.json()
    if isinstance(payload, dict) and "Error Message" in payload:
        raise FMPError(payload["Error Message"])
    if not payload:
        raise FMPError(f"FMP returned no data for {symbol!r} between {start} and {end}")

    data = pd.DataFrame(payload)
    data["date"] = pd.to_datetime(data["date"])
    data = data.set_index("date").sort_index()
    data = data.rename(
        columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"}
    )
    return data[["Open", "High", "Low", "Close", "Volume"]]


def fetch_nasdaq_100_constituents(api_key: str | None = None) -> pd.DataFrame:
    """Current constituents of the Nasdaq-100 index: symbol, name, sector, sub-sector."""
    response = requests.get(
        f"{BASE_URL}/nasdaq-constituent", params={"apikey": _api_key(api_key)}, timeout=30
    )
    if response.status_code != 200:
        raise FMPError(f"FMP request failed ({response.status_code}): {response.text}")

    payload = response.json()
    if isinstance(payload, dict) and "Error Message" in payload:
        raise FMPError(payload["Error Message"])

    return pd.DataFrame(payload).sort_values("symbol").reset_index(drop=True)
