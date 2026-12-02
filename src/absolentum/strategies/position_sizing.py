"""ATR-based risk parity position sizing, following Clenow's "Stocks on the Move".

Run with: python -m absolentum.strategies.position_sizing

Two related but distinct things are computed here:

1. Clenow's fixed-fractional share count: size each position so that a
   single ATR move changes the account by a fixed `risk_factor` (his
   default is 0.1%). This is a per-trade risk budget, independent of how
   many other positions exist.
2. Risk parity weights: normalize those same ATR-based sizes across a
   basket so they sum to 100% of the account, while preserving equal
   risk contribution between positions (the position with the smaller
   ATR, relative to its price, gets the larger weight).
"""

import math
from datetime import datetime

import pandas as pd

from absolentum.data.momentum_demo import ATR_PERIOD, RISK_FACTOR, START
from absolentum.data.prices import average_true_range, fetch_daily_prices

# Share-based sizing needs a tradable instrument, not the raw index — the
# S&P 500 index itself (^GSPC, ~$7,400) isn't something you can buy shares
# of, so SPY stands in for it here.
TICKERS = {
    "SPY": "SPY (S&P 500 proxy)",
    "AAPL": "AAPL",
}

ACCOUNT_VALUE = 100_000


def shares_for_risk_factor(
    account_value: float, price: float, atr: float, risk_factor: float = RISK_FACTOR
) -> int:
    """Clenow's fixed-fractional position size, in whole shares.

    shares = (account_value * risk_factor) / atr, so a single ATR move in
    the stock changes the account by exactly `risk_factor`.
    """
    raw_shares = (account_value * risk_factor) / atr
    return math.floor(raw_shares)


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


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    rows = {}
    atr_pct_by_ticker = {}

    for ticker, label in TICKERS.items():
        data = fetch_daily_prices(ticker, START, end)
        price = float(data["Close"].iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])
        atr_pct = atr / price

        shares = shares_for_risk_factor(ACCOUNT_VALUE, price, atr)
        rows[label] = {
            "Price": price,
            "ATR": atr,
            "ATR %": atr_pct,
            "Shares (fixed-risk)": shares,
            "Position $": shares * price,
        }
        atr_pct_by_ticker[label] = atr_pct

    weights = risk_parity_weights(atr_pct_by_ticker)
    for label, weight in weights.items():
        rows[label]["Risk Parity Weight"] = weight
        rows[label]["Risk Parity $"] = weight * ACCOUNT_VALUE

    table = pd.DataFrame(rows).T
    print(f"Account value: ${ACCOUNT_VALUE:,.0f}  |  risk factor: {RISK_FACTOR:.2%} per ATR move\n")

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["ATR"] = display["ATR"].map(lambda x: f"${x:,.2f}")
    display["ATR %"] = display["ATR %"].map(lambda x: f"{x:.2%}")
    display["Shares (fixed-risk)"] = display["Shares (fixed-risk)"].map(lambda x: f"{int(x):,}")
    display["Position $"] = display["Position $"].map(lambda x: f"${x:,.2f}")
    display["Risk Parity Weight"] = display["Risk Parity Weight"].map(lambda x: f"{x:.1%}")
    display["Risk Parity $"] = display["Risk Parity $"].map(lambda x: f"${x:,.2f}")
    print(display.to_string())


if __name__ == "__main__":
    main()
