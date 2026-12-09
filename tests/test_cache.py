import pandas as pd
import pytest

from momentum_following.data import cache


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(cache, "DB_PATH", tmp_path / "test_prices.duckdb")


def _synthetic_ohlcv(start: str, end: str) -> pd.DataFrame:
    dates = pd.bdate_range(start, end)
    return pd.DataFrame(
        {
            "Open": 100.0,
            "High": 101.0,
            "Low": 99.0,
            "Close": 100.5,
            "Volume": 1000,
        },
        index=dates,
    )


def _fake_fetcher(calls):
    def fetch(symbol, start, end):
        calls.append((start, end))
        return _synthetic_ohlcv(start, end)

    return fetch


def test_fetch_daily_prices_fetches_once_and_reuses_cache(monkeypatch):
    calls = []
    monkeypatch.setitem(cache._FETCHERS, "test", _fake_fetcher(calls))

    first = cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-10", source="test")
    second = cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-10", source="test")

    assert len(calls) == 1
    pd.testing.assert_frame_equal(first, second)
    assert not first.empty


def test_fetch_daily_prices_only_fetches_the_forward_gap(monkeypatch):
    calls = []
    monkeypatch.setitem(cache._FETCHERS, "test", _fake_fetcher(calls))

    cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-10", source="test")
    calls.clear()
    extended = cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-20", source="test")

    assert len(calls) == 1
    gap_start, gap_end = calls[0]
    assert gap_start > "2026-01-10"
    assert extended.index.max() == pd.Timestamp("2026-01-20")


def test_fetch_daily_prices_only_fetches_the_backward_gap(monkeypatch):
    calls = []
    monkeypatch.setitem(cache._FETCHERS, "test", _fake_fetcher(calls))

    cache.fetch_daily_prices("AAPL", "2026-01-10", "2026-01-20", source="test")
    calls.clear()
    extended = cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-20", source="test")

    assert len(calls) == 1
    gap_start, gap_end = calls[0]
    assert gap_end < "2026-01-10"
    assert extended.index.min() == pd.Timestamp("2026-01-01")


def test_fetch_daily_prices_different_sources_are_independent(monkeypatch):
    calls_a, calls_b = [], []
    monkeypatch.setitem(cache._FETCHERS, "test_a", _fake_fetcher(calls_a))
    monkeypatch.setitem(cache._FETCHERS, "test_b", _fake_fetcher(calls_b))

    cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-10", source="test_a")
    cache.fetch_daily_prices("AAPL", "2026-01-01", "2026-01-10", source="test_b")

    assert len(calls_a) == 1
    assert len(calls_b) == 1


def test_fetch_daily_prices_rejects_unknown_source():
    with pytest.raises(ValueError, match="unknown source"):
        cache.fetch_daily_prices("AAPL", "2026-01-01", source="nope")
