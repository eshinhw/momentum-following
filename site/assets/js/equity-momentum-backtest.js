const EQUITY_BACKTEST_METRIC_LABELS = [
  ["total_return_pct", "Total return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
];

function renderEquityBacktestMetricsTable(tableEl, strategyMetrics, benchmarkMetrics, benchmarkLabel) {
  tableEl.innerHTML = "";

  const header = document.createElement("tr");
  header.innerHTML = `<td></td><td>Strategy</td><td>${benchmarkLabel}</td>`;
  tableEl.appendChild(header);

  for (const [key, label, suffix] of EQUITY_BACKTEST_METRIC_LABELS) {
    const strategyValue = strategyMetrics[key];
    const benchmarkValue = benchmarkMetrics[key];
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td><td>${format(strategyValue)}</td><td>${format(benchmarkValue)}</td>`;
    tableEl.appendChild(row);
  }
}

function renderEquityBacktestChart(containerEl, strategyCurve, benchmarkCurve, rangeButtonsEl) {
  return renderBacktestChart(
    containerEl,
    [
      { name: "Strategy", color: "#ff6b4a", data: strategyCurve, area: true },
      { name: "Benchmark", color: "#60a5fa", data: benchmarkCurve },
    ],
    rangeButtonsEl
  );
}

async function loadEquityBacktest() {
  const metaEl = document.getElementById("equity-backtest-meta");
  try {
    const res = await fetch("data/equity_momentum_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `${data.rebalance_count} ${data.rebalance_frequency} rebalances across the ${data.universe} universe, ` +
      `regime-gated by the SPY 200-day SMA filter, averaging ${data.avg_positions_held} positions held. ` +
      `Fixed weights held between rebalances; cash earns 0%. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    document.getElementById("equity-backtest-period").textContent =
      `${data.period.start} → ${data.period.end}`;

    document.getElementById("equity-stat-period").textContent =
      `Historical backtest: ${data.period.start} → ${data.period.end}`;

    renderStatStrip(document.getElementById("equity-stat-strip"), [
      { label: "CAGR", value: `${data.strategy.metrics.cagr_pct}%` },
      { label: "Sharpe ratio", value: `${data.strategy.metrics.sharpe_ratio}` },
      { label: "Max drawdown", value: `${data.strategy.metrics.max_drawdown_pct}%` },
      { label: "Total return", value: `${data.strategy.metrics.total_return_pct}%` },
    ]);

    renderEquityBacktestMetricsTable(
      document.getElementById("equity-backtest-metrics"),
      data.strategy.metrics,
      data.benchmark.metrics,
      data.benchmark.label
    );

    const benchmarkLegendEl = document.getElementById("equity-benchmark-legend-label");
    if (benchmarkLegendEl) benchmarkLegendEl.textContent = data.benchmark.label;

    renderEquityBacktestChart(
      document.getElementById("equity-backtest-chart"),
      data.strategy.equity_curve,
      data.benchmark.equity_curve,
      document.getElementById("equity-chart-range")
    );
  } catch (err) {
    metaEl.textContent = "Backtest results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadEquityBacktest);
