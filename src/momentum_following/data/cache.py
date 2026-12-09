"""Local DuckDB cache for daily OHLCV price data.

Sits in front of the FMP and yfinance fetchers so repeated backtests and
demos don't re-request data we already have — FMP's free tier is capped
at 250 calls/day. Caches rows by (symbol, date, source) in a single
DuckDB file (data/cache/prices.duckdb, gitignored) and, when a request
extends an already-cached series backward or forward, only fetches the
missing head/tail — not the whole range again.

Known limitation: does not detect or backfill gaps in the *middle* of an
already-cached range. If you suspect a hole (e.g. a fetch failed
partway through earlier), delete the cache file and refetch.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from momentum_following.data import fmp as fmp_module
from momentum_following.data import prices as yf_module

CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "cache"
DB_PATH = CACHE_DIR / "prices.duckdb"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    symbol VARCHAR NOT NULL,
    date DATE NOT NULL,
    source VARCHAR NOT NULL,
    open DOUBLE,
    high DOUBLE,
    low DOUBLE,
    close DOUBLE,
    volume BIGINT,
    PRIMARY KEY (symbol, date, source)
);
CREATE TABLE IF NOT EXISTS coverage (
    symbol VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    start DATE NOT NULL,
    "end" DATE NOT NULL,
    PRIMARY KEY (symbol, source)
)
"""

_FETCHERS = {
    "fmp": fmp_module.fetch_daily_prices,
    "yfinance": yf_module.fetch_daily_prices,
}


def _connect() -> duckdb.DuckDBPyConnection:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute(_SCHEMA)
    return con


def _covered_range(con, symbol: str, source: str) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    row = con.cursor().execute(
        'SELECT start, "end" FROM coverage WHERE symbol = ? AND source = ?',
        [symbol, source],
    ).fetchone()
    if row is None:
        return None
    return pd.Timestamp(row[0]), pd.Timestamp(row[1])


def _extend_coverage(con, symbol: str, source: str, start: str, end: str) -> None:
    existing = _covered_range(con, symbol, source)
    if existing is not None:
        start = min(pd.Timestamp(start), existing[0]).strftime("%Y-%m-%d")
        end = max(pd.Timestamp(end), existing[1]).strftime("%Y-%m-%d")
    con.execute(
        'DELETE FROM coverage WHERE symbol = ? AND source = ?', [symbol, source]
    )
    con.execute(
        'INSERT INTO coverage VALUES (?, ?, ?, ?)', [symbol, source, start, end]
    )


def _read_cached(con, symbol: str, source: str, start: str, end: str) -> pd.DataFrame:
    df = con.cursor().execute(
        """
        SELECT date, open AS "Open", high AS "High", low AS "Low",
               close AS "Close", volume AS "Volume"
        FROM prices
        WHERE symbol = ? AND source = ? AND date BETWEEN ? AND ?
        ORDER BY date
        """,
        [symbol, source, start, end],
    ).df()
    return df.set_index("date")


def _upsert(con, symbol: str, source: str, data: pd.DataFrame) -> None:
    if data.empty:
        return
    records = data.rename(columns=str.lower).reset_index()
    records.columns = ["date", *records.columns[1:]]
    records["symbol"] = symbol
    records["source"] = source

    con.register("_incoming", records)
    con.execute(
        "DELETE FROM prices WHERE symbol = ? AND source = ? AND date IN (SELECT date FROM _incoming)",
        [symbol, source],
    )
    con.execute(
        "INSERT INTO prices SELECT symbol, date, source, open, high, low, close, volume FROM _incoming"
    )
    con.unregister("_incoming")


def _call_fetcher(fetch, symbol: str, source: str, start: str, end: str, api_key: str | None):
    if source == "fmp":
        return fetch(symbol, start, end, api_key=api_key)
    return fetch(symbol, start, end)


def _fetch_and_store_gap(con, fetch, symbol: str, source: str, start: str, end: str, api_key):
    try:
        data = _call_fetcher(fetch, symbol, source, start, end, api_key)
    except fmp_module.FMPError as exc:
        if "no data" not in str(exc).lower():
            raise
    else:
        _upsert(con, symbol, source, data)
    _extend_coverage(con, symbol, source, start, end)


def fetch_daily_prices(
    symbol: str,
    start: str,
    end: str | None = None,
    source: str = "fmp",
    api_key: str | None = None,
) -> pd.DataFrame:
    """Daily OHLCV for `symbol`, served from the local cache when possible.

    Only requests the date range(s) not already cached for (symbol,
    source) — extending an existing series backward or forward — then
    persists whatever was fetched before returning the full requested
    range from the cache.
    """
    if source not in _FETCHERS:
        raise ValueError(f"unknown source: {source!r} (expected one of {list(_FETCHERS)})")
    fetch = _FETCHERS[source]
    end = end or datetime.today().strftime("%Y-%m-%d")
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)

    con = _connect()
    try:
        covered = _covered_range(con, symbol, source)

        if covered is None:
            _fetch_and_store_gap(con, fetch, symbol, source, start, end, api_key)
        else:
            covered_start, covered_end = covered
            if start_ts < covered_start:
                gap_end = min(covered_start - timedelta(days=1), end_ts)
                if start_ts <= gap_end:
                    _fetch_and_store_gap(
                        con, fetch, symbol, source, start, gap_end.strftime("%Y-%m-%d"), api_key
                    )
            if end_ts > covered_end:
                gap_start = max(covered_end + timedelta(days=1), start_ts)
                if gap_start <= end_ts:
                    _fetch_and_store_gap(
                        con, fetch, symbol, source, gap_start.strftime("%Y-%m-%d"), end, api_key
                    )

        return _read_cached(con, symbol, source, start, end)
    finally:
        con.close()
