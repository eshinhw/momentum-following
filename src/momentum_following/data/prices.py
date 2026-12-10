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


def simple_moving_average(close: pd.Series, period: int) -> pd.Series:
    return close.rolling(period).mean()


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


def is_bull_market(close: pd.Series, period: int = 200) -> bool:
    """Clenow's market regime filter: the broad market is in an uptrend
    (and new positions are allowed) when its latest close is above its
    own `period`-day simple moving average.
    """
    sma = close.rolling(period).mean()
    return bool(close.iloc[-1] > sma.iloc[-1])


def passes_trend_filter(close: pd.Series, short_period: int = 20, long_period: int = 50) -> bool:
    """A dual-SMA trend filter: price above both SMAs, and the short SMA
    above the long SMA — a stricter, more immediate uptrend check than the
    momentum score alone, since it reacts to the asset's own recent price
    structure rather than a 90-day regression fit.
    """
    if len(close) < long_period:
        return False
    short_sma = close.rolling(short_period).mean().iloc[-1]
    long_sma = close.rolling(long_period).mean().iloc[-1]
    price = close.iloc[-1]
    return bool(price > short_sma and price > long_sma and short_sma > long_sma)


def has_excessive_gap(close: pd.Series, lookback: int = 90, threshold: float = 0.15) -> bool:
    """Clenow's gap filter: True if any single-day return within the
    trailing `lookback` days exceeds `threshold` in absolute value.

    Screens out stocks whose trend is really one earnings-day jump
    (or other single-event shock) rather than genuine sustained
    momentum. Insufficient history is treated as failing the filter
    (conservative: unknown gap history excludes the stock).
    """
    if len(close) < lookback + 1:
        return True
    window = close.iloc[-(lookback + 1) :]
    daily_returns = window.pct_change().dropna()
    return bool((daily_returns.abs() > threshold).any())


def windowed_series(series: pd.Series, window: pd.Series) -> list[float | None]:
    """Reindex `series` to `window`'s dates, for charting a signal alongside
    a trailing price window it may not have full history for.
    """
    aligned = series.reindex(window.index)
    return [round(float(v), 4) if pd.notna(v) else None for v in aligned.to_numpy()]


def risk_parity_weights(atr_pct: dict[str, float]) -> dict[str, float]:
    """Normalize inverse-volatility weights so a basket sums to 100%.

    Each asset's raw weight is proportional to 1 / atr_pct (its ATR
    expressed as a fraction of price) — lower relative volatility gets a
    larger share of the book. Normalizing preserves that ratio between
    assets while fully allocating the account.
    """
    inverse = {ticker: 1 / pct for ticker, pct in atr_pct.items()}
    total = sum(inverse.values())
    return {ticker: value / total for ticker, value in inverse.items()}
