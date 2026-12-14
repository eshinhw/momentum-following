# Momentum Following

A systematic trading strategy research platform: data ingestion, strategy
development, backtesting, and performance evaluation in one place.

## Project layout

```
src/momentum_following/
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
Research, and Contact. Preview it locally with:

```bash
python3 -m http.server 4173 --directory site
```

Deployed on [Vercel](https://vercel.com) as a static site (see
`vercel.json`), redeployed automatically on every push to `main`.

The Strategies page renders backtest and forward-test results from JSON
files in `site/data/`, regenerated via:

```bash
python -m momentum_following.data.equity_momentum
python -m momentum_following.backtest.equity_momentum
python -m momentum_following.backtest.dual_sma_trend
```
