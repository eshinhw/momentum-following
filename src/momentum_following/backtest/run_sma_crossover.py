"""Generate backtest and forward-test results for the SMA crossover sample strategy.

Run with: python -m momentum_following.backtest.run_sma_crossover
Writes site/data/sma_crossover.json for the Strategies page to render.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from momentum_following.backtest.engine import fetch_price_history, run_backtest, summarize_run
from momentum_following.strategies.sma_crossover import SmaCrossover

TICKER = "SPY"
FULL_START = "2015-01-01"
FORWARD_TEST_DAYS = 365
WARMUP_BUFFER_DAYS = 120

OUTPUT_PATH = Path(__file__).resolve().parents[3] / "site" / "data" / "sma_crossover.json"


def main():
    end = datetime.today()
    forward_start = end - timedelta(days=FORWARD_TEST_DAYS)
    backtest_end = forward_start - timedelta(days=1)
    forward_fetch_start = forward_start - timedelta(days=WARMUP_BUFFER_DAYS)

    full_data = fetch_price_history(TICKER, FULL_START, end.strftime("%Y-%m-%d"))
    backtest_data = full_data.loc[: backtest_end.strftime("%Y-%m-%d")]
    forward_data = full_data.loc[forward_fetch_start.strftime("%Y-%m-%d") :]

    params = {"fast_period": 20, "slow_period": 50}

    backtest_stats = run_backtest(backtest_data, SmaCrossover, **params)
    forward_stats = run_backtest(forward_data, SmaCrossover, **params)

    result = {
        "strategy": "SMA Crossover (20/50)",
        "description": (
            "Goes long when the 20-day SMA crosses above the 50-day SMA, "
            "and exits when it crosses back below."
        ),
        "ticker": TICKER,
        "parameters": params,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "backtest": summarize_run(backtest_stats, "Backtest (in-sample)"),
        "forward_test": summarize_run(forward_stats, "Forward test (out-of-sample)"),
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(result, indent=2))
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
