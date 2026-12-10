function bullishSmaAllocationRow(label, weight, isCash) {
  const row = document.createElement("div");
  row.className = "allocation-row" + (isCash ? " is-cash" : "");
  row.innerHTML = `
    <span class="allocation-label">${label}</span>
    <span class="allocation-bar-track"><span class="allocation-bar-fill" style="width:${(weight * 100).toFixed(1)}%"></span></span>
    <span class="allocation-pct">${(weight * 100).toFixed(1)}%</span>
  `;
  return row;
}

function renderBullishSmaAllocation(containerEl, weights, cashFraction) {
  containerEl.innerHTML = "";
  const tickers = Object.keys(weights).sort((a, b) => weights[b] - weights[a]);
  for (const ticker of tickers) {
    containerEl.appendChild(bullishSmaAllocationRow(ticker, weights[ticker], false));
  }
  if (cashFraction > 0 || tickers.length === 0) {
    containerEl.appendChild(bullishSmaAllocationRow("Cash", cashFraction, true));
  }
}

const BULLISH_SMA_METRIC_LABELS = [
  ["total_return_pct", "Total return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
];

function renderBullishSmaMetricsTable(tableEl, strategyMetrics, benchmarkMetrics, benchmarkLabel) {
  tableEl.innerHTML = "";
  const header = document.createElement("tr");
  header.innerHTML = `<td></td><td>Strategy</td><td>${benchmarkLabel}</td>`;
  tableEl.appendChild(header);

  for (const [key, label, suffix] of BULLISH_SMA_METRIC_LABELS) {
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td><td>${format(strategyMetrics[key])}</td><td>${format(benchmarkMetrics[key])}</td>`;
    tableEl.appendChild(row);
  }
}

function renderBullishSmaChart(containerEl, strategyCurve, benchmarkCurve) {
  return renderBacktestChart(containerEl, [
    { name: "Strategy", color: "#ff6b4a", data: strategyCurve, area: true },
    { name: "Benchmark", color: "#60a5fa", data: benchmarkCurve },
  ]);
}

async function loadBullishSma() {
  const metaEl = document.getElementById("bullish-sma-meta");
  try {
    const res = await fetch("data/bullish_sma_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `Buy when price is above its 20-day SMA and the 20/50/100/200-day SMAs are stacked bullishly; ` +
      `hold through price dips or loosened stacking; sell only on a 20-day SMA cross below the 50-day. ` +
      `${data.rebalance_count} ${data.rebalance_frequency} rebalances across the ${data.universe} universe, ` +
      `averaging ${data.avg_positions_held} positions held. No trend/gap/regime filter beyond the SMA structure ` +
      `itself. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    if (data.last_rebalance) {
      renderBullishSmaAllocation(
        document.getElementById("bullish-sma-allocation-list"),
        data.last_rebalance.weights,
        data.last_rebalance.cash_fraction
      );
      document.getElementById("bullish-sma-allocation-date").textContent =
        `As of ${data.last_rebalance.date}`;
    }

    document.getElementById("bullish-sma-period").textContent = `${data.period.start} → ${data.period.end}`;

    renderBullishSmaMetricsTable(
      document.getElementById("bullish-sma-metrics"),
      data.strategy.metrics,
      data.benchmark.metrics,
      data.benchmark.label
    );

    const benchmarkLegendEl = document.getElementById("bullish-sma-benchmark-legend-label");
    if (benchmarkLegendEl) benchmarkLegendEl.textContent = data.benchmark.label;

    renderBullishSmaChart(
      document.getElementById("bullish-sma-chart"),
      data.strategy.equity_curve,
      data.benchmark.equity_curve
    );
  } catch (err) {
    metaEl.textContent = "Bullish SMA results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadBullishSma);
