"""Classic cross-sectional momentum (Jegadeesh & Titman, "Returns to
Buying Winners and Selling Losers", 1993), applied long-only to the
Nasdaq-100 universe.

Run with: python -m momentum_following.data.classic_momentum
Prints the ranked table and the current top-decile holdings to the
console, and writes site/data/classic_momentum.json for the Strategies
page to render.

The signal is the original "12-1" formation return: each stock's
trailing 12-month return, skipping the most recent month (so a sharp
short-term reversal doesn't distort the ranking). Stocks are ranked by
this return, and the top decile — the 10% of the universe with the
strongest trailing momentum — is held equal-weighted.

Unlike the other two strategies on this platform, this one is
deliberately unfiltered: no trend confirmation, no gap filter, and no
market regime gate. That's faithful to how Jegadeesh & Titman and later
replications actually tested the effect — adding filters would turn
this into a different strategy and make it harder to tell whether the
base cross-sectional momentum effect itself holds up on this universe.
It also means this strategy stays fully invested in its top decile even
through a broad market downturn, unlike the other two.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from momentum_following.data.cache import fetch_daily_prices
from momentum_following.data.momentum_demo import momentum_12_1
from momentum_following.data.nasdaq100 import TICKERS as UNIVERSE

START = "2016-01-01"
FORMATION_LOOKBACK_DAYS = 252  # ~12 months
SKIP_RECENT_DAYS = 21  # ~1 month, skipped to avoid short-term reversal
TOP_DECILE_FRACTION = 0.10

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "classic_momentum.json"


def rank_by_momentum(table: pd.DataFrame) -> pd.DataFrame:
    """Every stock with a computable 12-1 return, ranked descending — no
    other filter. A NaN return (insufficient history) is excluded.
    """
    ranked = table[table["Momentum"].notna()]
    return ranked.sort_values("Momentum", ascending=False)


def select_top_decile(ranked: pd.DataFrame, fraction: float = TOP_DECILE_FRACTION) -> pd.DataFrame:
    """The top `fraction` of the ranked universe by count (at least one name)."""
    top_n = max(1, round(len(ranked) * fraction))
    return ranked.iloc[:top_n]


def equal_weights(selected: pd.DataFrame) -> dict[str, float]:
    """1/N of the book in each selected name — the classic decile-portfolio weighting."""
    if selected.empty:
        return {}
    weight = 1.0 / len(selected)
    return {ticker: weight for ticker in selected.index}


def _safe_float(value) -> float | None:
    return float(value) if pd.notna(value) else None


def build_json_payload(table: pd.DataFrame, selected: pd.DataFrame, weights: dict[str, float]) -> dict:
    selected_tickers = set(selected.index)
    stocks = []
    for ticker, row in table.iterrows():
        stocks.append(
            {
                "ticker": ticker,
                "price": _safe_float(row["Price"]),
                "momentum_12_1_pct": _safe_float(row["Momentum"] * 100 if pd.notna(row["Momentum"]) else None),
                "selected": ticker in selected_tickers,
                "allocation_weight": weights.get(ticker, 0.0),
            }
        )
    cash_fraction = 1.0 - sum(weights.values())
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "universe": "Nasdaq-100",
        "universe_size": len(table),
        "formation_lookback_days": FORMATION_LOOKBACK_DAYS,
        "skip_recent_days": SKIP_RECENT_DAYS,
        "top_decile_fraction": TOP_DECILE_FRACTION,
        "cash_fraction": cash_fraction,
        "positions_held": len(weights),
        "stocks": stocks,
    }


def main():
    end = datetime.today().strftime("%Y-%m-%d")
    records = []

    for i, ticker in enumerate(UNIVERSE, start=1):
        data = fetch_daily_prices(ticker, START, end, source="yfinance")
        print(f"[{i}/{len(UNIVERSE)}] {ticker}: {len(data)} rows cached")

        close = data["Close"]
        price = float(close.iloc[-1])
        momentum = momentum_12_1(close)

        records.append({"Ticker": ticker, "Price": price, "Momentum": momentum})

    table = pd.DataFrame(records).set_index("Ticker")
    table = table.sort_values("Momentum", ascending=False, na_position="last")

    print("\n12-1 formation return (12-month return, skipping the most recent month):\n")

    display = table.copy()
    display["Price"] = display["Price"].map(lambda x: f"${x:,.2f}")
    display["Momentum"] = display["Momentum"].map(lambda x: f"{x:+.1%}" if pd.notna(x) else "n/a")
    print(display.to_string())

    ranked = rank_by_momentum(table)
    selected = select_top_decile(ranked)
    weights = equal_weights(selected)

    print(
        f"\nTop decile ({len(selected)} of {len(ranked)} ranked names, "
        f"{TOP_DECILE_FRACTION:.0%} equal-weighted, no trend/gap/regime filter):"
    )
    for ticker in weights:
        print(f"  {ticker:<8} {weights[ticker]:.2%}")

    payload = build_json_payload(table, selected, weights)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"\nWrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
