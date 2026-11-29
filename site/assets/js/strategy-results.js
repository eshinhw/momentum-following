const METRIC_LABELS = [
  ["return_pct", "Total return", "%"],
  ["buy_hold_return_pct", "Buy & hold return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["sortino_ratio", "Sortino ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["value_at_risk_pct", "Value at risk (daily, 95%)", "%"],
  ["cvar_pct", "CVaR (daily, 95%)", "%"],
  ["win_rate_pct", "Win rate", "%"],
  ["profit_factor", "Profit factor", ""],
  ["num_trades", "# Trades", ""],
];

function renderMetricsTable(tableEl, metrics) {
  tableEl.innerHTML = "";
  for (const [key, label, suffix] of METRIC_LABELS) {
    const value = metrics[key];
    const display = value === null || value === undefined ? "—" : `${value}${suffix}`;
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td><td>${display}</td>`;
    tableEl.appendChild(row);
  }
}

function renderEquityChart(containerEl, equityCurve, color) {
  const chart = LightweightCharts.createChart(containerEl, {
    layout: {
      background: { color: "transparent" },
      textColor: "#8b93a7",
    },
    grid: {
      vertLines: { color: "#212636" },
      horzLines: { color: "#212636" },
    },
    rightPriceScale: { borderColor: "#212636" },
    timeScale: { borderColor: "#212636" },
    height: containerEl.clientHeight,
    width: containerEl.clientWidth,
  });

  const series = chart.addLineSeries({ color, lineWidth: 2 });
  series.setData(equityCurve.map((point) => ({ time: point.date, value: point.equity })));
  chart.timeScale().fitContent();

  new ResizeObserver(() => {
    chart.applyOptions({ width: containerEl.clientWidth });
  }).observe(containerEl);

  return chart;
}

async function loadStrategyResults() {
  const metaEl = document.getElementById("result-meta");
  try {
    const res = await fetch("data/sma_crossover.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent = `${data.description} Ticker: ${data.ticker}. Parameters: fast=${data.parameters.fast_period}, slow=${data.parameters.slow_period}. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    document.getElementById("backtest-period").textContent =
      `${data.backtest.period.start} → ${data.backtest.period.end}`;
    document.getElementById("forward-period").textContent =
      `${data.forward_test.period.start} → ${data.forward_test.period.end}`;

    renderMetricsTable(document.getElementById("backtest-metrics"), data.backtest.metrics);
    renderMetricsTable(document.getElementById("forward-metrics"), data.forward_test.metrics);

    renderEquityChart(document.getElementById("backtest-chart"), data.backtest.equity_curve, "#4fd1c5");
    renderEquityChart(document.getElementById("forward-chart"), data.forward_test.equity_curve, "#f6ad55");
  } catch (err) {
    metaEl.textContent = "Sample strategy results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadStrategyResults);
