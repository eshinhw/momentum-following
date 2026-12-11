""""Dual SMA Trend" — a moving-average trend strategy, in three entry-rule
variants backtested side by side. `is_stacked_20_50` is the official one
live on the site: price above its own 20-day SMA, and the 20-day SMA
above the 50-day SMA. It won on every return and risk-adjusted metric in
backtesting against the other two, and re-enters faster after a
drawdown since it doesn't wait for the 100/200-day SMAs to catch up.

`is_stacked` (the original, stricter spec: 20 > 50 > 100 > 200-day, all
stacked fast-over-slow) and `is_stacked_20_50_above_200` (20/50 plus a
price-above-200-day long-term filter, dropping only the 100-day
requirement) are kept as comparison baselines on the chart, not used
for the live strategy.

Hold (all three variants): once bought, a position is kept regardless
of price dipping back below its 20-day SMA, or the slower SMAs'
stacking loosening — neither of those triggers a sale on its own.

Exit (all three variants): sold only when the 20-day SMA crosses below
the 50-day SMA (`crossed_down`). This is deliberately narrower than the
entry condition — nothing else forces a sale.

No momentum regression or market-regime gate is part of the entry/exit
logic itself (unlike the equity momentum and ATH breakout strategies on
this platform) — the SMA structure is the whole signal. A momentum
score is still computed to rank candidates for the ATR-based position
sizing when more stocks qualify than fit in the book.
"""

import pandas as pd

SMA_SHORT_PERIOD = 20
SMA_MID_PERIOD = 50
SMA_LONG_PERIOD = 100
SMA_TREND_PERIOD = 200


def is_stacked(price: float, sma_short: float, sma_mid: float, sma_long: float, sma_trend: float) -> bool:
    """Price above its 20-day SMA, and the SMAs stacked fast-over-slow:
    20 > 50 > 100 > 200-day. NaN (insufficient history) always fails.

    A chained comparison: `price > sma_short > sma_mid > sma_long > sma_trend`
    implies every pairwise condition by transitivity.
    """
    if pd.isna(sma_short) or pd.isna(sma_mid) or pd.isna(sma_long) or pd.isna(sma_trend):
        return False
    return price > sma_short > sma_mid > sma_long > sma_trend


def is_stacked_20_50(price: float, sma_short: float, sma_mid: float) -> bool:
    """Price above its 20-day SMA, and the 20-day SMA above the 50-day SMA.
    No 100/200-day requirement at all."""
    if pd.isna(sma_short) or pd.isna(sma_mid):
        return False
    return price > sma_short > sma_mid


def is_stacked_20_50_above_200(price: float, sma_short: float, sma_mid: float, sma_trend: float) -> bool:
    """Price above its 20-day SMA, 20-day SMA above the 50-day SMA, and
    price above its 200-day SMA. The 100-day SMA plays no part."""
    if pd.isna(sma_short) or pd.isna(sma_mid) or pd.isna(sma_trend):
        return False
    return price > sma_short > sma_mid and price > sma_trend


def crossed_down(was_short_above_mid: bool, is_short_above_mid: bool) -> bool:
    """True exactly when the 20-day SMA has just crossed below the 50-day
    SMA — was at/above it, and is now below."""
    return was_short_above_mid and not is_short_above_mid
