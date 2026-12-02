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


def average_true_range(data: pd.DataFrame, period: int = 20) -> pd.Series:
    """N-day simple average of the daily true range, as used in "Stocks on the Move"."""
    prev_close = data["Close"].shift(1)
    true_range = pd.concat(
        [
            data["High"] - data["Low"],
            (data["High"] - prev_close).abs(),
            (data["Low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.rolling(period).mean()


def total_return(close: pd.Series) -> float:
    """Cumulative return over the full series.

    Dividends are only included if `close` comes from a dividend-paying,
    auto-adjusted series (e.g. SPY) — a raw price index like ^GSPC has no
    dividend data to adjust for, so this understates the true total return
    of the S&P 500 if computed on ^GSPC directly.
    """
    return float(close.iloc[-1] / close.iloc[0] - 1)


def annualized_return(close: pd.Series, trading_days_per_year: int = 252) -> float:
    years = len(close) / trading_days_per_year
    return float((close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1)
