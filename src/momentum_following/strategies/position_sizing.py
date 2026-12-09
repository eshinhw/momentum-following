"""ATR-based position sizing for the traded book, following Clenow's "Stocks on the Move".

Run with: python -m momentum_following.strategies.position_sizing

We don't trade the S&P 500 itself — it's a benchmark, not a position —
so only AAPL gets sized here. The S&P 500's total return (via SPY, which
reinvests dividends) is printed alongside it for context, not allocated.

With a single traded name there's nothing to rank or allocate across;
see `momentum_following.data.equity_momentum` for the full Nasdaq-100
cross-sectional strategy this was the single-stock prototype of.
"""

import math
from datetime import datetime

import pandas as pd

from momentum_following.data.momentum_demo import ATR_PERIOD, RISK_FACTOR, START
from momentum_following.data.prices import annualized_return, average_true_range, fetch_daily_prices, total_return

TICKERS = {
    "AAPL": "AAPL",
}
BENCHMARK_TICKER = "SPY"
BENCHMARK_LABEL = "S&P 500 (via SPY, dividends included)"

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


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    rows = {}

    for ticker, label in TICKERS.items():
        data = fetch_daily_prices(ticker, START, end)
        price = float(data["Close"].iloc[-1])
        atr = float(average_true_range(data, ATR_PERIOD).iloc[-1])

        shares = shares_for_risk_factor(ACCOUNT_VALUE, price, atr)
        rows[label] = {
            "Price": price,
            "ATR": atr,
            "ATR %": atr / price,
            "Shares (fixed-risk)": shares,
            "Position $": shares * price,
        }

    table = pd.DataFrame(rows).T
    print(f"Account value: ${ACCOUNT_VALUE:,.0f}  |  risk factor: {RISK_FACTOR:.2%} per ATR move\n")

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["ATR"] = display["ATR"].map(lambda x: f"${x:,.2f}")
    display["ATR %"] = display["ATR %"].map(lambda x: f"{x:.2%}")
    display["Shares (fixed-risk)"] = display["Shares (fixed-risk)"].map(lambda x: f"{int(x):,}")
    display["Position $"] = display["Position $"].map(lambda x: f"${x:,.2f}")
    print(display.to_string())

    benchmark = fetch_daily_prices(BENCHMARK_TICKER, START, end)
    benchmark_close = benchmark["Close"]
    bench_total = total_return(benchmark_close)
    bench_annualized = annualized_return(benchmark_close)
    print(
        f"\n{BENCHMARK_LABEL} since {START}: "
        f"total return {bench_total:+.1%} (annualized {bench_annualized:+.1%}) — benchmark only, not allocated"
    )


if __name__ == "__main__":
    main()
