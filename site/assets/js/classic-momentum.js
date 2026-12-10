const classicTableState = {
  stocks: [],
  sortKey: "momentum_12_1_pct",
  sortDir: -1,
  search: "",
  selectedOnly: false,
};

function renderClassicTable(tbodyEl, stocks) {
  tbodyEl.innerHTML = "";
  for (const stock of stocks) {
    const row = document.createElement("tr");
    row.className = "ticker-row";
    if (stock.selected) row.classList.add("is-selected");

    const momentum = stock.momentum_12_1_pct === null
      ? "n/a"
      : `${stock.momentum_12_1_pct >= 0 ? "+" : ""}${stock.momentum_12_1_pct.toFixed(1)}%`;
    const selected = stock.selected
      ? `<span class="trend-pass">TOP DECILE</span>`
      : "";

    row.innerHTML = `
      <td>${stock.ticker}</td>
      <td>$${stock.price.toFixed(2)}</td>
      <td>${momentum}</td>
      <td>${selected}</td>
      <td>${(stock.allocation_weight * 100).toFixed(2)}%</td>
    `;
    tbodyEl.appendChild(row);
  }
}

function classicSortValue(stock, key) {
  return stock[key];
}

function applyClassicTableFilters() {
  const { stocks, sortKey, sortDir, search, selectedOnly } = classicTableState;

  let rows = stocks;
  if (search) {
    rows = rows.filter((stock) => stock.ticker.toLowerCase().includes(search));
  }
  if (selectedOnly) {
    rows = rows.filter((stock) => stock.selected);
  }

  rows = rows.slice().sort((a, b) => {
    const av = classicSortValue(a, sortKey);
    const bv = classicSortValue(b, sortKey);
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    if (typeof av === "string") return av.localeCompare(bv) * sortDir;
    if (av < bv) return -1 * sortDir;
    if (av > bv) return 1 * sortDir;
    return 0;
  });

  renderClassicTable(document.getElementById("classic-table-body"), rows);

  const countEl = document.getElementById("classic-table-count");
  if (countEl) {
    countEl.textContent = rows.length === stocks.length
      ? `${stocks.length} stocks`
      : `${rows.length} of ${stocks.length} stocks`;
  }
}

function setupClassicTableControls() {
  const searchEl = document.getElementById("classic-search");
  const selectedEl = document.getElementById("classic-filter-selected");

  searchEl.addEventListener("input", () => {
    classicTableState.search = searchEl.value.trim().toLowerCase();
    applyClassicTableFilters();
  });
  selectedEl.addEventListener("change", () => {
    classicTableState.selectedOnly = selectedEl.checked;
    applyClassicTableFilters();
  });

  const headers = document.querySelectorAll("#classic-table th[data-sort]");
  headers.forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      if (classicTableState.sortKey === key) {
        classicTableState.sortDir *= -1;
      } else {
        classicTableState.sortKey = key;
        classicTableState.sortDir = th.dataset.sortDir === "asc" ? 1 : -1;
      }
      headers.forEach((h) => h.classList.remove("sort-asc", "sort-desc"));
      th.classList.add(classicTableState.sortDir === 1 ? "sort-asc" : "sort-desc");
      applyClassicTableFilters();
    });
  });

  const initialHeader = document.querySelector(`#classic-table th[data-sort="${classicTableState.sortKey}"]`);
  if (initialHeader) initialHeader.classList.add("sort-desc");
}

function classicAllocationRow(label, weight, isCash) {
  const row = document.createElement("div");
  row.className = "allocation-row" + (isCash ? " is-cash" : "");
  row.innerHTML = `
    <span class="allocation-label">${label}</span>
    <span class="allocation-bar-track"><span class="allocation-bar-fill" style="width:${(weight * 100).toFixed(1)}%"></span></span>
    <span class="allocation-pct">${(weight * 100).toFixed(1)}%</span>
  `;
  return row;
}

function renderClassicAllocation(containerEl, stocks, cashFraction) {
  containerEl.innerHTML = "";
  const allocated = stocks.filter((stock) => stock.allocation_weight > 0);
  for (const stock of allocated) {
    containerEl.appendChild(classicAllocationRow(stock.ticker, stock.allocation_weight, false));
  }
  if (cashFraction > 0) {
    containerEl.appendChild(classicAllocationRow("Cash", cashFraction, true));
  }
}

async function loadClassicMomentum() {
  const metaEl = document.getElementById("classic-meta");
  try {
    const res = await fetch("data/classic_momentum.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `Jegadeesh & Titman's classic "12-1" formation return — trailing ${Math.round(data.formation_lookback_days / 21)}-month ` +
      `return, skipping the most recent ${Math.round(data.skip_recent_days / 21)} month — ranked across all ` +
      `${data.universe_size} ${data.universe} stocks. No trend, gap, or market-regime filter: the top ` +
      `${(data.top_decile_fraction * 100).toFixed(0)}% by rank (${data.positions_held} names) is held equal-weighted, ` +
      `always fully invested. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    classicTableState.stocks = data.stocks;
    setupClassicTableControls();
    applyClassicTableFilters();
    renderClassicAllocation(document.getElementById("classic-allocation-list"), data.stocks, data.cash_fraction);
  } catch (err) {
    metaEl.textContent = "Classic momentum results are not available yet.";
    console.error(err);
  }
}

const CLASSIC_BACKTEST_METRIC_LABELS = [
  ["total_return_pct", "Total return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
];

function renderClassicBacktestMetricsTable(tableEl, strategyMetrics, benchmarkMetrics, benchmarkLabel) {
  tableEl.innerHTML = "";
  const header = document.createElement("tr");
  header.innerHTML = `<td></td><td>Strategy</td><td>${benchmarkLabel}</td>`;
  tableEl.appendChild(header);

  for (const [key, label, suffix] of CLASSIC_BACKTEST_METRIC_LABELS) {
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td><td>${format(strategyMetrics[key])}</td><td>${format(benchmarkMetrics[key])}</td>`;
    tableEl.appendChild(row);
  }
}

function renderClassicBacktestChart(containerEl, strategyCurve, benchmarkCurve) {
  const chart = LightweightCharts.createChart(containerEl, {
    layout: { background: { color: "transparent" }, textColor: "#9a9fa6" },
    grid: { vertLines: { color: "#2c3038" }, horzLines: { color: "#2c3038" } },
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
  new ResizeObserver(() => chart.applyOptions({ width: containerEl.clientWidth })).observe(containerEl);
  return chart;
}

async function loadClassicBacktest() {
  const metaEl = document.getElementById("classic-backtest-meta");
  try {
    const res = await fetch("data/classic_momentum_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `${data.rebalance_count} ${data.rebalance_frequency} rebalances across the ${data.universe} universe, ` +
      `averaging ${data.avg_positions_held} positions held — no regime gate, so it stays invested through ` +
      `every downturn. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    document.getElementById("classic-backtest-period").textContent = `${data.period.start} → ${data.period.end}`;

    renderClassicBacktestMetricsTable(
      document.getElementById("classic-backtest-metrics"),
      data.strategy.metrics,
      data.benchmark.metrics,
      data.benchmark.label
    );

    const benchmarkLegendEl = document.getElementById("classic-benchmark-legend-label");
    if (benchmarkLegendEl) benchmarkLegendEl.textContent = data.benchmark.label;

    renderClassicBacktestChart(
      document.getElementById("classic-backtest-chart"),
      data.strategy.equity_curve,
      data.benchmark.equity_curve
    );
  } catch (err) {
    metaEl.textContent = "Backtest results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadClassicMomentum);
document.addEventListener("DOMContentLoaded", loadClassicBacktest);
