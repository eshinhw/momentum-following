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

// One color per entry in STRATEGY_VARIANTS (backtest/bullish_sma.py), plus the benchmark.
const BULLISH_SMA_SERIES_COLORS = ["#ff6b4a", "#34d399", "#c084fc", "#60a5fa"];

function renderBullishSmaMetricsTable(tableEl, columns) {
  tableEl.innerHTML = "";
  const header = document.createElement("tr");
  header.innerHTML = `<td></td>${columns.map((c) => `<td>${c.label}</td>`).join("")}`;
  tableEl.appendChild(header);

  for (const [key, label, suffix] of BULLISH_SMA_METRIC_LABELS) {
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td>${columns.map((c) => `<td>${format(c.metrics[key])}</td>`).join("")}`;
    tableEl.appendChild(row);
  }
}

function renderBullishSmaLegend(containerEl, series) {
  containerEl.innerHTML = "";
  for (const s of series) {
    const span = document.createElement("span");
    span.innerHTML = `<span class="legend-dot" style="background: ${s.color};"></span>${s.name}`;
    containerEl.appendChild(span);
  }
}

function renderBullishSmaChart(containerEl, series) {
  return renderBacktestChart(containerEl, series);
}

async function loadBullishSma() {
  const metaEl = document.getElementById("bullish-sma-meta");
  try {
    const res = await fetch("data/bullish_sma_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `Buy when price is above its 20-day SMA and the 20-day SMA is above the 50-day SMA; hold through ` +
      `price dips; sell only on a 20-day SMA cross below the 50-day. Two stricter variants — requiring a ` +
      `fuller 20/50/100/200-day SMA stack, or a long-term price-above-200-day-SMA filter — are charted ` +
      `alongside it for comparison, but underperformed it on every return and risk-adjusted metric in ` +
      `backtesting. ${data.rebalance_count} ${data.rebalance_frequency} rebalances across the ${data.universe} ` +
      `universe, averaging ${data.avg_positions_held} positions held. Generated ${new Date(data.generated_at).toLocaleString()}.`;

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

    const series = data.strategies.map((s, i) => ({
      name: s.label,
      color: BULLISH_SMA_SERIES_COLORS[i],
      data: s.equity_curve,
      area: i === 0,
    }));
    series.push({
      name: data.benchmark.label,
      color: BULLISH_SMA_SERIES_COLORS[BULLISH_SMA_SERIES_COLORS.length - 1],
      data: data.benchmark.equity_curve,
    });

    renderBullishSmaLegend(document.getElementById("bullish-sma-legend"), series);

    renderBullishSmaMetricsTable(document.getElementById("bullish-sma-metrics"), [
      ...data.strategies.map((s) => ({ label: s.label, metrics: s.metrics })),
      { label: data.benchmark.label, metrics: data.benchmark.metrics },
    ]);

    renderBullishSmaChart(document.getElementById("bullish-sma-chart"), series);
  } catch (err) {
    metaEl.textContent = "Bullish SMA results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadBullishSma);
