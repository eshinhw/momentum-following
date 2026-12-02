from pathlib import Path

import pandas as pd

RAW_DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"


def fetch_daily_prices(ticker: str, start: str, end: str | None = None) -> pd.DataFrame:
    import yfinance as yf

    data = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)
    return data[["Open", "High", "Low", "Close", "Volume"]].dropna()


def save_raw_prices(ticker: str, data: pd.DataFrame) -> Path:
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DATA_DIR / f"{ticker.lstrip('^')}.csv"
    data.to_csv(path)
    return path
