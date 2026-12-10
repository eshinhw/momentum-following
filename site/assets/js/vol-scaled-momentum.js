const VOL_SCALED_BACKTEST_METRIC_LABELS = [
  ["total_return_pct", "Total return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
];

function renderVolScaledMetricsTable(tableEl, strategyMetrics, baseMetrics, benchmarkMetrics, baseLabel, benchmarkLabel) {
  tableEl.innerHTML = "";
  const header = document.createElement("tr");
  header.innerHTML = `<td></td><td>Vol-scaled</td><td>${baseLabel}</td><td>${benchmarkLabel}</td>`;
  tableEl.appendChild(header);

  for (const [key, label, suffix] of VOL_SCALED_BACKTEST_METRIC_LABELS) {
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML =
      `<td>${label}</td><td>${format(strategyMetrics[key])}</td>` +
      `<td>${format(baseMetrics[key])}</td><td>${format(benchmarkMetrics[key])}</td>`;
    tableEl.appendChild(row);
  }
}

function renderVolScaledChart(containerEl, strategyCurve, baseCurve, benchmarkCurve) {
  return renderBacktestChart(containerEl, [
    { name: "Vol-scaled", color: "#ff6b4a", data: strategyCurve, area: true },
    { name: "Unscaled", color: "#c084fc", data: baseCurve },
    { name: "Benchmark", color: "#60a5fa", data: benchmarkCurve },
  ]);
}

async function loadVolScaledMomentum() {
  const metaEl = document.getElementById("vol-scaled-meta");
  try {
    const res = await fetch("data/vol_scaled_momentum_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `An overlay on the equity momentum strategy (Barroso & Santa-Clara): exposure is scaled by ` +
      `min(1.0, ${(data.target_vol * 100).toFixed(0)}% target vol ÷ trailing ${data.vol_lookback_days}-day realized ` +
      `volatility of the strategy's own returns) — no leverage, so it can only move into cash, never above its ` +
      `natural weights. Averaged ${(data.avg_exposure_scale * 100).toFixed(1)}% exposure over ` +
      `${data.rebalance_count} ${data.rebalance_frequency} rebalances. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    document.getElementById("vol-scaled-period").textContent = `${data.period.start} → ${data.period.end}`;

    renderVolScaledMetricsTable(
      document.getElementById("vol-scaled-metrics"),
      data.strategy.metrics,
      data.base_strategy.metrics,
      data.benchmark.metrics,
      data.base_strategy.label,
      data.benchmark.label
    );

    document.getElementById("vol-scaled-base-legend-label").textContent = data.base_strategy.label;
    document.getElementById("vol-scaled-benchmark-legend-label").textContent = data.benchmark.label;

    renderVolScaledChart(
      document.getElementById("vol-scaled-chart"),
      data.strategy.equity_curve,
      data.base_strategy.equity_curve,
      data.benchmark.equity_curve
    );
  } catch (err) {
    metaEl.textContent = "Vol-scaled momentum results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadVolScaledMomentum);
