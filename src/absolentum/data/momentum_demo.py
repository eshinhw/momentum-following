"""Fetch daily price data for the S&P 500 and AAPL, and demo momentum calculations.

Run with: python -m absolentum.data.momentum_demo
Saves raw daily OHLCV to data/raw/ and prints trailing-return momentum
scores to the console.
"""

from datetime import datetime

import numpy as np
import pandas as pd
from scipy.stats import linregress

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

ATR_PERIOD = 20
RISK_FACTOR = 0.001  # Clenow's default: 0.1% of account value per 1x ATR move


def trailing_return(close: pd.Series, days: int) -> float | None:
    if len(close) <= days:
        return None
    return float(close.iloc[-1] / close.iloc[-1 - days] - 1)


def momentum_12_1(close: pd.Series) -> float | None:
    """Classic academic momentum: 12-month return, skipping the most recent month."""
    if len(close) <= 252:
        return None
    return float(close.iloc[-22] / close.iloc[-253] - 1)


def average_true_range(data: pd.DataFrame, period: int = ATR_PERIOD) -> pd.Series:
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


def target_weight(price: float, atr: float, risk_factor: float = RISK_FACTOR) -> float:
    """Clenow's volatility-parity position size, expressed as a % of the account.

    Sizes each position so that a single ATR move equals `risk_factor` of
    account value: shares = (account_value * risk_factor) / atr, and
    weight = shares * price / account_value = risk_factor * price / atr.
    """
    return risk_factor * price / atr


def exponential_regression(close: pd.Series, lookback: int = 90) -> dict | None:
    """Fit ln(price) ~ time over the trailing `lookback` trading days.

    This is the trend-following momentum score popularized by Andreas
    Clenow's "Stocks on the Move": the regression slope on log price
    captures the exponential growth rate of the trend, and R^2 captures
    how smooth (vs. choppy) that trend has been.
    """
    if len(close) < lookback:
        return None

    window = close.iloc[-lookback:]
    x = np.arange(len(window))
    y = np.log(window.to_numpy())

    slope, intercept, r_value, p_value, std_err = linregress(x, y)
    annualized_slope_pct = float(np.exp(slope * 252) - 1) * 100
    r_squared = float(r_value**2)

    return {
        "lookback_days": lookback,
        "daily_log_slope": float(slope),
        "annualized_slope_pct": annualized_slope_pct,
        "r_squared": r_squared,
        "momentum_score": annualized_slope_pct * r_squared,
    }


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    scores = {}
    regressions = {}

    for ticker, label in TICKERS.items():
        data = fetch_daily_prices(ticker, START, end)
        path = save_raw_prices(ticker, data)
        print(f"{label}: {len(data)} rows saved to {path}")

        close = data["Close"]
        latest_price = float(close.iloc[-1])
        latest_atr = float(average_true_range(data).iloc[-1])

        scores[label] = {
            **{window: trailing_return(close, days) for window, days in LOOKBACKS_TRADING_DAYS.items()},
            "12-1m": momentum_12_1(close),
            "ATR": latest_atr,
            "Target Weight": target_weight(latest_price, latest_atr),
        }
        regressions[label] = exponential_regression(close)

    print()
    table = pd.DataFrame(scores).T
    pct_cols = [*LOOKBACKS_TRADING_DAYS, "12-1m", "Target Weight"]
    for col in pct_cols:
        table[col] = table[col].map(lambda x: f"{x:+.1%}" if x is not None else "n/a")
    table["ATR"] = table["ATR"].map(lambda x: f"${x:.2f}" if x is not None else "n/a")
    print(table)

    print("\nExponential regression (trailing 90 trading days, ln(price) vs. time):")
    for label, reg in regressions.items():
        if reg is None:
            print(f"  {label}: not enough history")
            continue
        print(
            f"  {label}: slope={reg['daily_log_slope']:+.6f}/day "
            f"(annualized {reg['annualized_slope_pct']:+.1f}%), "
            f"R^2={reg['r_squared']:.3f}, "
            f"momentum score={reg['momentum_score']:+.1f}"
        )


if __name__ == "__main__":
    main()
