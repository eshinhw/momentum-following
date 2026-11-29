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
