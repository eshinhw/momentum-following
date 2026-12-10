""""Bullish SMA" — a four-timeframe stacked moving-average trend strategy.

Entry: price above its own 20-day SMA, and the SMAs themselves stacked
fast-over-slow (20 > 50 > 100 > 200-day) — a fuller version of Clenow's
dual/triple-SMA trend filter, used here as the entire entry signal
rather than a filter layered on top of a momentum regression.

Hold: once bought, a position is kept regardless of price dipping back
below its 20-day SMA, or the slower SMAs' stacking loosening — neither
of those triggers a sale on its own.

Exit: sold only when the 20-day SMA crosses below the 50-day SMA. This
is deliberately narrower than the entry condition — nothing else forces
a sale, exactly as specified.

No momentum regression or market-regime gate is part of the entry/exit
logic itself (unlike the equity momentum and ATH breakout strategies on
this platform) — the SMA structure is the whole signal. A momentum
score is still computed to rank candidates for the ATR-based position
sizing when more stocks qualify than fit in the book.

Two lighter-weight entry variants are also defined here, used by the
backtest module to chart side-by-side comparisons: `is_stacked_20_50`
(drop the 100/200-day requirement entirely) and
`is_stacked_20_50_above_200` (drop only the 100-day requirement, keeping
a long-term price-above-200-day-SMA filter). Both reuse the same exit
rule (`crossed_down`).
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
