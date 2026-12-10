"""Verify the "Bullish SMA" strategy's pure signal functions against known cases."""

import math

from momentum_following.data.bullish_sma import crossed_down, is_stacked


def test_is_stacked_true_when_fully_aligned():
    assert is_stacked(price=110, sma_short=105, sma_mid=100, sma_long=95, sma_trend=90) is True


def test_is_stacked_false_when_price_below_short_sma():
    assert is_stacked(price=104, sma_short=105, sma_mid=100, sma_long=95, sma_trend=90) is False


def test_is_stacked_false_when_order_is_broken():
    # short > mid holds, but long < trend — not a clean stack.
    assert is_stacked(price=110, sma_short=105, sma_mid=100, sma_long=90, sma_trend=95) is False


def test_is_stacked_false_when_short_below_mid():
    assert is_stacked(price=110, sma_short=99, sma_mid=100, sma_long=95, sma_trend=90) is False


def test_is_stacked_false_with_nan_sma():
    assert is_stacked(price=110, sma_short=105, sma_mid=100, sma_long=95, sma_trend=math.nan) is False


def test_crossed_down_true_when_short_falls_below_mid():
    assert crossed_down(was_short_above_mid=True, is_short_above_mid=False) is True


def test_crossed_down_false_when_still_above():
    assert crossed_down(was_short_above_mid=True, is_short_above_mid=True) is False


def test_crossed_down_false_when_still_below():
    assert crossed_down(was_short_above_mid=False, is_short_above_mid=False) is False


def test_crossed_down_false_when_crossing_up():
    assert crossed_down(was_short_above_mid=False, is_short_above_mid=True) is False
