# TradingArx

A systematic trading strategy research platform: data ingestion, strategy
development, backtesting, and performance evaluation in one place.

## Project layout

```
src/tradingarx/
    data/         market data ingestion and storage
    strategies/   signal and strategy definitions
    backtest/     backtesting engine and execution simulation
    research/     analysis and evaluation utilities
tests/
```

## Setup

```bash
pip install -e ".[dev]"
```

## Testing

```bash
pytest
```

## Website

`site/` is a static site (no build step) with pages for About, Strategies,
Research, Datasets, and Contact. Preview it locally with:

```bash
python3 -m http.server 4173 --directory site
```

The Strategies page renders backtest and forward-test results from JSON
files in `site/data/`. Regenerate the sample SMA crossover strategy's
results with:

```bash
python -m tradingarx.backtest.run_sma_crossover
```
