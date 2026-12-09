import pandas as pd
import pytest

from momentum_following.data.fmp import FMPError, fetch_daily_prices


class _FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


def test_fetch_daily_prices_parses_and_sorts_ascending(monkeypatch):
    payload = [
        {
            "symbol": "AAPL",
            "date": "2026-01-02",
            "open": 102.0,
            "high": 103.0,
            "low": 101.0,
            "close": 102.5,
            "volume": 200,
        },
        {
            "symbol": "AAPL",
            "date": "2026-01-01",
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.5,
            "volume": 100,
        },
    ]
    monkeypatch.setattr(
        "momentum_following.data.fmp.requests.get",
        lambda *a, **k: _FakeResponse(200, payload),
    )

    data = fetch_daily_prices("AAPL", "2026-01-01", "2026-01-02", api_key="test-key")

    assert list(data.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert list(data.index) == [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-02")]
    assert data.iloc[0]["Close"] == 100.5


def test_fetch_daily_prices_requires_api_key(monkeypatch):
    monkeypatch.delenv("FMP_API_KEY", raising=False)
    with pytest.raises(FMPError, match="No FMP API key"):
        fetch_daily_prices("AAPL", "2026-01-01")


def test_fetch_daily_prices_raises_on_http_error(monkeypatch):
    monkeypatch.setattr(
        "momentum_following.data.fmp.requests.get",
        lambda *a, **k: _FakeResponse(401, "Unauthorized"),
    )
    with pytest.raises(FMPError, match="401"):
        fetch_daily_prices("AAPL", "2026-01-01", api_key="bad-key")


def test_fetch_daily_prices_raises_on_empty_payload(monkeypatch):
    monkeypatch.setattr(
        "momentum_following.data.fmp.requests.get",
        lambda *a, **k: _FakeResponse(200, []),
    )
    with pytest.raises(FMPError, match="no data"):
        fetch_daily_prices("AAPL", "2026-01-01", api_key="test-key")
