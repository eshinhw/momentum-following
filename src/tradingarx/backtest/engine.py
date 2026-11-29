import numpy as np
import pandas as pd
import quantstats as qs
from backtesting import Backtest


def fetch_price_history(ticker: str, start: str, end: str | None = None) -> pd.DataFrame:
    import yfinance as yf

    data = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)
    return data[["Open", "High", "Low", "Close", "Volume"]].dropna()


def run_backtest(data: pd.DataFrame, strategy_cls, cash: float = 10_000, commission: float = 0.001, **params):
    bt = Backtest(data, strategy_cls, cash=cash, commission=commission, finalize_trades=True)
    stats = bt.run(**params)
    return stats


def risk_metrics(equity_curve: pd.Series) -> dict:
    returns = equity_curve.pct_change().dropna()
    if returns.empty:
        return {"volatility_pct": None, "value_at_risk_pct": None, "cvar_pct": None}
    return {
        "volatility_pct": round(float(qs.stats.volatility(returns, annualize=True)) * 100, 2),
        "value_at_risk_pct": round(float(qs.stats.var(returns)) * 100, 2),
        "cvar_pct": round(float(qs.stats.cvar(returns)) * 100, 2),
    }


def summarize_run(stats, label: str) -> dict:
    equity_curve = stats["_equity_curve"]["Equity"]
    trades = stats["_trades"]

    metrics = {
        "return_pct": round(float(stats["Return [%]"]), 2),
        "buy_hold_return_pct": round(float(stats["Buy & Hold Return [%]"]), 2),
        "cagr_pct": round(float(stats.get("CAGR [%]", np.nan)), 2) if "CAGR [%]" in stats.index else None,
        "sharpe_ratio": round(float(stats["Sharpe Ratio"]), 2) if pd.notna(stats["Sharpe Ratio"]) else None,
        "sortino_ratio": round(float(stats["Sortino Ratio"]), 2) if pd.notna(stats["Sortino Ratio"]) else None,
        "max_drawdown_pct": round(float(stats["Max. Drawdown [%]"]), 2),
        "win_rate_pct": round(float(stats["Win Rate [%]"]), 2) if pd.notna(stats["Win Rate [%]"]) else None,
        "profit_factor": round(float(stats["Profit Factor"]), 2) if pd.notna(stats["Profit Factor"]) else None,
        "num_trades": int(stats["# Trades"]),
    }
    metrics.update(risk_metrics(equity_curve))

    return {
        "label": label,
        "period": {
            "start": equity_curve.index.min().strftime("%Y-%m-%d"),
            "end": equity_curve.index.max().strftime("%Y-%m-%d"),
        },
        "equity_curve": [
            {"date": idx.strftime("%Y-%m-%d"), "equity": round(float(val), 2)}
            for idx, val in equity_curve.items()
        ],
        "metrics": metrics,
        "trade_count": int(len(trades)),
    }
