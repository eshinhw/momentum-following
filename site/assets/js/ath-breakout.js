const athTableState = {
  stocks: [],
  sortKey: "momentum_score",
  sortDir: -1,
  search: "",
  qualifiedOnly: false,
  allocatedOnly: false,
  expanded: new Set(),
  regressionLookbackDays: null,
  trendShortPeriod: null,
  trendLongPeriod: null,
};

const athDetailChartInstances = [];

function disposeAthDetailCharts() {
  while (athDetailChartInstances.length) {
    athDetailChartInstances.pop().dispose();
  }
}

function renderAthChart(containerEl, chart) {
  const instance = echarts.init(containerEl, null, { renderer: "svg" });
  athDetailChartInstances.push(instance);

  const series = [
    {
      name: "Close",
      type: "line",
      data: chart.close,
      showSymbol: false,
      lineStyle: { color: "#60a5fa", width: 2 },
      itemStyle: { color: "#60a5fa" },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: "rgba(96, 165, 250, 0.22)" },
          { offset: 1, color: "rgba(96, 165, 250, 0)" },
        ]),
      },
      z: 4,
    },
    {
      name: "All-time high",
      type: "line",
      data: chart.ath,
      showSymbol: false,
      connectNulls: false,
      lineStyle: { color: "#facc15", width: 1.5, type: "dashed" },
      itemStyle: { color: "#facc15" },
      z: 3,
    },
  ];

  const smaSeries = [
    { key: "sma_short", name: "Short SMA", color: "#c084fc" },
    { key: "sma_long", name: "Long SMA", color: "#4ade80" },
  ];
  for (const { key, color } of smaSeries) {
    if (!chart[key]) continue;
    series.push({
      name: key,
      type: "line",
      data: chart[key],
      showSymbol: false,
      connectNulls: false,
      lineStyle: { color, width: 1.5 },
      itemStyle: { color },
      z: 2,
    });
  }

  instance.setOption({
    backgroundColor: "transparent",
    textStyle: { color: "#9a9fa6", fontFamily: "inherit" },
    grid: { left: 52, right: 16, top: 16, bottom: 28 },
    legend: { show: false },
    tooltip: {
      trigger: "axis",
      backgroundColor: "#1e2127",
      borderColor: "#2c3038",
      textStyle: { color: "#f2f2f2", fontSize: 12 },
      axisPointer: {
        type: "cross",
        label: { backgroundColor: "#2c3038", color: "#f2f2f2" },
        lineStyle: { color: "#3a3f47" },
      },
      valueFormatter: (value) => (value === null || value === undefined ? "—" : `$${Number(value).toFixed(2)}`),
    },
    xAxis: {
      type: "category",
      data: chart.dates,
      boundaryGap: false,
      axisLine: { lineStyle: { color: "#2c3038" } },
      axisLabel: { color: "#9a9fa6" },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLine: { show: false },
      axisLabel: { color: "#9a9fa6", formatter: (v) => `$${v}` },
      splitLine: { lineStyle: { color: "#2c3038", type: "dashed" } },
    },
    dataZoom: [{ type: "inside", throttle: 50 }],
    animationDuration: 350,
    series,
  });

  new ResizeObserver(() => instance.resize()).observe(containerEl);

  return instance;
}

function buildAthDetailRow(stock, lookbackDays, trendShortPeriod, trendLongPeriod) {
  const row = document.createElement("tr");
  row.className = "ticker-detail";
  const cell = document.createElement("td");
  cell.colSpan = 8;

  if (!stock.chart) {
    cell.innerHTML = `<p class="ticker-detail-meta">Not enough price history for a ${lookbackDays}-day chart.</p>`;
    row.appendChild(cell);
    return row;
  }

  const proximity = (stock.ath_proximity * 100).toFixed(1);
  const momentum = stock.momentum_score >= 0 ? "+" : "";
  cell.innerHTML = `
    <p class="ticker-detail-meta">
      ${stock.ticker} — ${proximity}% of its all-time high, momentum score
      ${momentum}${stock.momentum_score.toFixed(1)} (${lookbackDays}-day regression). Trend filter needs
      price above, and the short SMA above the long SMA, ${trendShortPeriod} > ${trendLongPeriod}-day.
    </p>
    <div class="chart-legend">
      <span><span class="legend-dot" style="background: #60a5fa;"></span>Close</span>
      <span><span class="legend-dot" style="background: #facc15;"></span>All-time high</span>
      <span><span class="legend-dot" style="background: #c084fc;"></span>${trendShortPeriod}d SMA</span>
      <span><span class="legend-dot" style="background: #4ade80;"></span>${trendLongPeriod}d SMA</span>
    </div>
    <div class="ticker-detail-chart"></div>
  `;
  row.appendChild(cell);
  return row;
}

function renderAthTable(tbodyEl, stocks, lookbackDays, trendShortPeriod, trendLongPeriod) {
  disposeAthDetailCharts();
  tbodyEl.innerHTML = "";
  for (const stock of stocks) {
    const isExpanded = athTableState.expanded.has(stock.ticker);

    const row = document.createElement("tr");
    row.className = "ticker-row";
    if (stock.allocation_weight > 0) row.classList.add("is-selected");
    if (isExpanded) row.classList.add("is-expanded");

    const proximity = stock.ath_proximity === null ? "n/a" : `${(stock.ath_proximity * 100).toFixed(1)}%`;
    const momentum = stock.momentum_score === null ? "n/a" : `${stock.momentum_score >= 0 ? "+" : ""}${stock.momentum_score.toFixed(1)}`;
    const gap = stock.excessive_gap
      ? `<span class="trend-fail">FAIL</span>`
      : `<span class="trend-pass">PASS</span>`;
    const trendAligned = stock.trend_aligned
      ? `<span class="trend-pass">PASS</span>`
      : `<span class="trend-fail">FAIL</span>`;

    row.innerHTML = `
      <td><span class="row-toggle">${isExpanded ? "▾" : "▸"}</span>${stock.ticker}</td>
      <td>$${stock.price.toFixed(2)}</td>
      <td>${proximity}</td>
      <td>${momentum}</td>
      <td>${gap}</td>
      <td>${trendAligned}</td>
      <td>${(stock.target_weight * 100).toFixed(2)}%</td>
      <td>${(stock.allocation_weight * 100).toFixed(2)}%</td>
    `;
    row.addEventListener("click", () => {
      if (athTableState.expanded.has(stock.ticker)) {
        athTableState.expanded.delete(stock.ticker);
      } else {
        athTableState.expanded.add(stock.ticker);
      }
      applyAthTableFilters();
    });
    tbodyEl.appendChild(row);

    if (isExpanded) {
      const detailRow = buildAthDetailRow(stock, lookbackDays, trendShortPeriod, trendLongPeriod);
      tbodyEl.appendChild(detailRow);
      if (stock.chart) {
        renderAthChart(detailRow.querySelector(".ticker-detail-chart"), stock.chart);
      }
    }
  }
}

function athSortValue(stock, key) {
  if (key === "excessive_gap") return stock.excessive_gap ? 1 : 0;
  return stock[key];
}

function applyAthTableFilters() {
  const { stocks, sortKey, sortDir, search, qualifiedOnly, allocatedOnly } = athTableState;

  let rows = stocks;
  if (search) {
    rows = rows.filter((stock) => stock.ticker.toLowerCase().includes(search));
  }
  if (qualifiedOnly) {
    rows = rows.filter((stock) => stock.qualifies);
  }
  if (allocatedOnly) {
    rows = rows.filter((stock) => stock.allocation_weight > 0);
  }

  rows = rows.slice().sort((a, b) => {
    const av = athSortValue(a, sortKey);
    const bv = athSortValue(b, sortKey);
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    if (typeof av === "string") return av.localeCompare(bv) * sortDir;
    if (av < bv) return -1 * sortDir;
    if (av > bv) return 1 * sortDir;
    return 0;
  });

  renderAthTable(
    document.getElementById("ath-table-body"),
    rows,
    athTableState.regressionLookbackDays,
    athTableState.trendShortPeriod,
    athTableState.trendLongPeriod
  );

  const countEl = document.getElementById("ath-table-count");
  if (countEl) {
    countEl.textContent = rows.length === stocks.length
      ? `${stocks.length} stocks`
      : `${rows.length} of ${stocks.length} stocks`;
  }
}

function setupAthTableControls() {
  const searchEl = document.getElementById("ath-search");
  const qualifiedEl = document.getElementById("ath-filter-qualified");
  const allocatedEl = document.getElementById("ath-filter-allocated");

  searchEl.addEventListener("input", () => {
    athTableState.search = searchEl.value.trim().toLowerCase();
    applyAthTableFilters();
  });
  qualifiedEl.addEventListener("change", () => {
    athTableState.qualifiedOnly = qualifiedEl.checked;
    applyAthTableFilters();
  });
  allocatedEl.addEventListener("change", () => {
    athTableState.allocatedOnly = allocatedEl.checked;
    applyAthTableFilters();
  });

  const headers = document.querySelectorAll("#ath-table th[data-sort]");
  headers.forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      if (athTableState.sortKey === key) {
        athTableState.sortDir *= -1;
      } else {
        athTableState.sortKey = key;
        athTableState.sortDir = th.dataset.sortDir === "asc" ? 1 : -1;
      }
      headers.forEach((h) => h.classList.remove("sort-asc", "sort-desc"));
      th.classList.add(athTableState.sortDir === 1 ? "sort-asc" : "sort-desc");
      applyAthTableFilters();
    });
  });

  const initialHeader = document.querySelector(`#ath-table th[data-sort="${athTableState.sortKey}"]`);
  if (initialHeader) initialHeader.classList.add("sort-desc");
}

function athAllocationRow(label, weight, isCash) {
  const row = document.createElement("div");
  row.className = "allocation-row" + (isCash ? " is-cash" : "");
  row.innerHTML = `
    <span class="allocation-label">${label}</span>
    <span class="allocation-bar-track"><span class="allocation-bar-fill" style="width:${(weight * 100).toFixed(1)}%"></span></span>
    <span class="allocation-pct">${(weight * 100).toFixed(1)}%</span>
  `;
  return row;
}

function renderAthAllocation(containerEl, stocks, cashFraction, isBull) {
  containerEl.innerHTML = "";
  const allocated = stocks.filter((stock) => stock.allocation_weight > 0);

  for (const stock of allocated) {
    containerEl.appendChild(athAllocationRow(stock.ticker, stock.allocation_weight, false));
  }
  const cashLabel = isBull ? "Cash (remaining after greedy fill)" : "Cash (bear market — no new positions)";
  if (cashFraction > 0 || allocated.length === 0) {
    containerEl.appendChild(athAllocationRow(cashLabel, cashFraction, true));
  }
}

async function loadAthBreakout() {
  const metaEl = document.getElementById("ath-meta");
  try {
    const res = await fetch("data/ath_breakout.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    const qualifiedCount = data.stocks.filter((stock) => stock.qualifies).length;
    metaEl.textContent =
      `52-week-high style momentum: ${(data.breakout_threshold * 100).toFixed(0)}% of all-time high or closer, ` +
      `confirmed trend (price above, short SMA above long SMA, ${data.trend_short_period} > ${data.trend_long_period}-day), ` +
      `no excessive gap (over ${(data.gap_threshold * 100).toFixed(0)}% in ${data.gap_lookback_days} days), and a positive ` +
      `momentum score — ${qualifiedCount} qualify today, ${data.positions_held} fit in the book. ` +
      `Generated ${new Date(data.generated_at).toLocaleString()}.`;

    const market = data.market_regime;
    const regimeEl = document.getElementById("ath-market-regime");
    regimeEl.textContent = market.is_bull
      ? `Bull market — ${market.ticker} $${market.price.toFixed(2)} > ${market.sma_period}d SMA $${market.sma.toFixed(2)}`
      : `Bear market — ${market.ticker} $${market.price.toFixed(2)} < ${market.sma_period}d SMA $${market.sma.toFixed(2)}, no new positions`;
    regimeEl.className = "result-period " + (market.is_bull ? "regime-bull" : "regime-bear");

    athTableState.stocks = data.stocks;
    athTableState.regressionLookbackDays = data.regression_lookback_days;
    athTableState.trendShortPeriod = data.trend_short_period;
    athTableState.trendLongPeriod = data.trend_long_period;
    setupAthTableControls();
    applyAthTableFilters();
    renderAthAllocation(document.getElementById("ath-allocation-list"), data.stocks, data.cash_fraction, market.is_bull);
  } catch (err) {
    metaEl.textContent = "ATH breakout results are not available yet.";
    console.error(err);
  }
}

const ATH_BACKTEST_METRIC_LABELS = [
  ["total_return_pct", "Total return", "%"],
  ["cagr_pct", "CAGR", "%"],
  ["volatility_pct", "Annualized volatility", "%"],
  ["sharpe_ratio", "Sharpe ratio", ""],
  ["max_drawdown_pct", "Max drawdown", "%"],
];

function renderAthBacktestMetricsTable(tableEl, strategyMetrics, benchmarkMetrics, benchmarkLabel) {
  tableEl.innerHTML = "";
  const header = document.createElement("tr");
  header.innerHTML = `<td></td><td>Strategy</td><td>${benchmarkLabel}</td>`;
  tableEl.appendChild(header);

  for (const [key, label, suffix] of ATH_BACKTEST_METRIC_LABELS) {
    const format = (value) => (value === null || value === undefined ? "—" : `${value}${suffix}`);
    const row = document.createElement("tr");
    row.innerHTML = `<td>${label}</td><td>${format(strategyMetrics[key])}</td><td>${format(benchmarkMetrics[key])}</td>`;
    tableEl.appendChild(row);
  }
}

function renderAthBacktestChart(containerEl, strategyCurve, benchmarkCurve) {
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

async function loadAthBacktest() {
  const metaEl = document.getElementById("ath-backtest-meta");
  try {
    const res = await fetch("data/ath_breakout_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    metaEl.textContent =
      `${data.rebalance_count} ${data.rebalance_frequency} rebalances across the ${data.universe} universe, ` +
      `regime-gated by the SPY 200-day SMA filter, averaging ${data.avg_positions_held} positions held. ` +
      `Generated ${new Date(data.generated_at).toLocaleString()}.`;

    document.getElementById("ath-backtest-period").textContent = `${data.period.start} → ${data.period.end}`;

    renderAthBacktestMetricsTable(
      document.getElementById("ath-backtest-metrics"),
      data.strategy.metrics,
      data.benchmark.metrics,
      data.benchmark.label
    );

    const benchmarkLegendEl = document.getElementById("ath-benchmark-legend-label");
    if (benchmarkLegendEl) benchmarkLegendEl.textContent = data.benchmark.label;

    renderAthBacktestChart(
      document.getElementById("ath-backtest-chart"),
      data.strategy.equity_curve,
      data.benchmark.equity_curve
    );
  } catch (err) {
    metaEl.textContent = "Backtest results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadAthBreakout);
document.addEventListener("DOMContentLoaded", loadAthBacktest);
