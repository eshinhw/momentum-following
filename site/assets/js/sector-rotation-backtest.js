const ROTATION_METRIC_LABELS = [
  ["total_return_pct", "Total return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
];

function renderRotationMetricsTable(tableEl, strategyMetrics, benchmarkMetrics) {
  tableEl.innerHTML = "";

  const header = document.createElement("tr");
  header.innerHTML = "<td></td><td>Strategy</td><td>SPY buy &amp; hold</td>";
  tableEl.appendChild(header);

  for (const [key, label, suffix] of ROTATION_METRIC_LABELS) {
    const strategyValue = strategyMetrics[key];
    const benchmarkValue = benchmarkMetrics[key];
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td><td>${format(strategyValue)}</td><td>${format(benchmarkValue)}</td>`;
    tableEl.appendChild(row);
  }
}

function renderRotationBacktestChart(containerEl, strategyCurve, benchmarkCurve) {
  const chart = LightweightCharts.createChart(containerEl, {
    layout: {
      background: { color: "transparent" },
      textColor: "#9a9fa6",
    },
    grid: {
      vertLines: { color: "#2c3038" },
      horzLines: { color: "#2c3038" },
    },
    rightPriceScale: { borderColor: "#2c3038" },
    timeScale: { borderColor: "#2c3038" },
    height: containerEl.clientHeight,
    width: containerEl.clientWidth,
  });

  const strategySeries = chart.addLineSeries({ color: "#ff6b4a", lineWidth: 2 });
  strategySeries.setData(strategyCurve.map((point) => ({ time: point.date, value: point.equity })));

  const benchmarkSeries = chart.addLineSeries({ color: "#60a5fa", lineWidth: 2 });
  benchmarkSeries.setData(benchmarkCurve.map((point) => ({ time: point.date, value: point.equity })));

  chart.timeScale().fitContent();

  new ResizeObserver(() => {
    chart.applyOptions({ width: containerEl.clientWidth });
  }).observe(containerEl);

  return chart;
}

async function loadRotationBacktest() {
  const metaEl = document.getElementById("rotation-backtest-meta");
  try {
    const res = await fetch("data/sector_rotation_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `${data.rebalance_count} monthly rebalances, regime-gated by the SPY 200-day SMA filter. ` +
      `Fixed weights held between rebalances; cash earns 0%. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    document.getElementById("rotation-backtest-period").textContent =
      `${data.period.start} → ${data.period.end}`;

    renderRotationMetricsTable(
      document.getElementById("rotation-backtest-metrics"),
      data.strategy.metrics,
      data.benchmark.metrics
    );

    renderRotationBacktestChart(
      document.getElementById("rotation-backtest-chart"),
      data.strategy.equity_curve,
      data.benchmark.equity_curve
    );
  } catch (err) {
    metaEl.textContent = "Backtest results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadRotationBacktest);
