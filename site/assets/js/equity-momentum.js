const equityTableState = {
  stocks: [],
  sortKey: "momentum_score",
  sortDir: -1,
  search: "",
  qualifiedOnly: false,
  allocatedOnly: false,
  aboveSmaOnly: false,
  expanded: new Set(),
  smaFastPeriod: null,
  trendSmaPeriod: null,
};

const detailChartInstances = [];

function disposeDetailCharts() {
  while (detailChartInstances.length) {
    detailChartInstances.pop().dispose();
  }
}

function renderRegressionChart(containerEl, chart) {
  const instance = echarts.init(containerEl, null, { renderer: "svg" });
  detailChartInstances.push(instance);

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
      name: "Fitted regression",
      type: "line",
      data: chart.fitted,
      showSymbol: false,
      lineStyle: { color: "#ff6b4a", width: 2, type: "dashed" },
      itemStyle: { color: "#ff6b4a" },
      z: 3,
    },
  ];

  const smaSeries = [
    { key: "sma_50", name: "50d SMA", color: "#c084fc" },
    { key: "sma_100", name: "100d SMA", color: "#4ade80" },
    { key: "sma_200", name: "200d SMA", color: "#facc15" },
  ];
  for (const { key, name, color } of smaSeries) {
    if (!chart[key]) continue;
    series.push({
      name,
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

function buildDetailRow(stock, lookbackDays, smaFastPeriod, smaPeriod, trendSmaPeriod) {
  const row = document.createElement("tr");
  row.className = "ticker-detail";
  const cell = document.createElement("td");
  cell.colSpan = 9;

  if (!stock.chart) {
    cell.innerHTML = `<p class="ticker-detail-meta">Not enough price history for a ${lookbackDays}-day regression chart.</p>`;
    row.appendChild(cell);
    return row;
  }

  const slope = stock.annualized_slope_pct >= 0 ? "+" : "";
  const momentum = stock.momentum_score >= 0 ? "+" : "";
  const sma50Legend = stock.chart.sma_50
    ? `<span><span class="legend-dot" style="background: #c084fc;"></span>${smaFastPeriod}d SMA</span>`
    : "";
  const sma100Legend = stock.chart.sma_100
    ? `<span><span class="legend-dot" style="background: #4ade80;"></span>${smaPeriod}d SMA</span>`
    : "";
  const sma200Legend = stock.chart.sma_200
    ? `<span><span class="legend-dot" style="background: #facc15;"></span>${trendSmaPeriod}d SMA</span>`
    : "";
  cell.innerHTML = `
    <p class="ticker-detail-meta">
      ${stock.ticker} — ${lookbackDays}-day exponential regression: annualized slope
      ${slope}${stock.annualized_slope_pct.toFixed(1)}%, R² ${stock.r_squared.toFixed(3)},
      momentum score ${momentum}${stock.momentum_score.toFixed(1)}. Trend filter needs price above, and
      SMAs stacked, ${smaFastPeriod} > ${smaPeriod} > ${trendSmaPeriod}-day.
    </p>
    <div class="chart-legend">
      <span><span class="legend-dot" style="background: #60a5fa;"></span>Close</span>
      <span><span class="legend-dot" style="background: #ff6b4a;"></span>Fitted regression</span>
      ${sma50Legend}
      ${sma100Legend}
      ${sma200Legend}
    </div>
    <div class="ticker-detail-chart"></div>
  `;
  row.appendChild(cell);
  return row;
}

function renderEquityTable(tbodyEl, stocks, lookbackDays, smaFastPeriod, smaPeriod, trendSmaPeriod) {
  disposeDetailCharts();
  tbodyEl.innerHTML = "";
  for (const stock of stocks) {
    const isExpanded = equityTableState.expanded.has(stock.ticker);

    const row = document.createElement("tr");
    row.className = "ticker-row";
    if (stock.allocation_weight > 0) row.classList.add("is-selected");
    if (isExpanded) row.classList.add("is-expanded");

    const slope = stock.annualized_slope_pct === null ? "n/a" : `${stock.annualized_slope_pct >= 0 ? "+" : ""}${stock.annualized_slope_pct.toFixed(1)}%`;
    const rSquared = stock.r_squared === null ? "n/a" : stock.r_squared.toFixed(3);
    const momentum = stock.momentum_score === null ? "n/a" : `${stock.momentum_score >= 0 ? "+" : ""}${stock.momentum_score.toFixed(1)}`;
    const gap = stock.excessive_gap
      ? `<span class="trend-fail">fail</span>`
      : `<span class="trend-pass">PASS</span>`;
    const trendAligned = stock.trend_aligned
      ? `<span class="trend-pass">PASS</span>`
      : `<span class="trend-fail">fail</span>`;

    row.innerHTML = `
      <td><span class="row-toggle">${isExpanded ? "▾" : "▸"}</span>${stock.ticker}</td>
      <td>$${stock.price.toFixed(2)}</td>
      <td>${(stock.atr_pct * 100).toFixed(2)}%</td>
      <td>${slope}</td>
      <td>${rSquared}</td>
      <td>${momentum}</td>
      <td>${gap}</td>
      <td>${trendAligned}</td>
      <td>${(stock.target_weight * 100).toFixed(2)}%</td>
    `;
    row.addEventListener("click", () => {
      if (equityTableState.expanded.has(stock.ticker)) {
        equityTableState.expanded.delete(stock.ticker);
      } else {
        equityTableState.expanded.add(stock.ticker);
      }
      applyEquityTableFilters();
    });
    tbodyEl.appendChild(row);

    if (isExpanded) {
      const detailRow = buildDetailRow(stock, lookbackDays, smaFastPeriod, smaPeriod, trendSmaPeriod);
      tbodyEl.appendChild(detailRow);
      if (stock.chart) {
        renderRegressionChart(detailRow.querySelector(".ticker-detail-chart"), stock.chart);
      }
    }
  }
}

function sortValue(stock, key) {
  if (key === "excessive_gap") return stock.excessive_gap ? 1 : 0;
  return stock[key];
}

function applyEquityTableFilters() {
  const { stocks, sortKey, sortDir, search, qualifiedOnly, allocatedOnly, aboveSmaOnly } = equityTableState;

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
  if (aboveSmaOnly) {
    rows = rows.filter((stock) => stock.above_sma_100);
  }

  rows = rows.slice().sort((a, b) => {
    const av = sortValue(a, sortKey);
    const bv = sortValue(b, sortKey);
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    if (typeof av === "string") return av.localeCompare(bv) * sortDir;
    if (av < bv) return -1 * sortDir;
    if (av > bv) return 1 * sortDir;
    return 0;
  });

  renderEquityTable(
    document.getElementById("equity-table-body"),
    rows,
    equityTableState.regressionLookbackDays,
    equityTableState.smaFastPeriod,
    equityTableState.smaPeriod,
    equityTableState.trendSmaPeriod
  );

  const countEl = document.getElementById("equity-table-count");
  if (countEl) {
    countEl.textContent = rows.length === stocks.length
      ? `${stocks.length} stocks`
      : `${rows.length} of ${stocks.length} stocks`;
  }
}

function setupEquityTableControls() {
  const searchEl = document.getElementById("equity-search");
  const qualifiedEl = document.getElementById("equity-filter-qualified");
  const allocatedEl = document.getElementById("equity-filter-allocated");
  const aboveSmaEl = document.getElementById("equity-filter-above-sma");

  searchEl.addEventListener("input", () => {
    equityTableState.search = searchEl.value.trim().toLowerCase();
    applyEquityTableFilters();
  });
  qualifiedEl.addEventListener("change", () => {
    equityTableState.qualifiedOnly = qualifiedEl.checked;
    applyEquityTableFilters();
  });
  allocatedEl.addEventListener("change", () => {
    equityTableState.allocatedOnly = allocatedEl.checked;
    applyEquityTableFilters();
  });
  aboveSmaEl.addEventListener("change", () => {
    equityTableState.aboveSmaOnly = aboveSmaEl.checked;
    applyEquityTableFilters();
  });

  const headers = document.querySelectorAll("#equity-table th[data-sort]");
  headers.forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      if (equityTableState.sortKey === key) {
        equityTableState.sortDir *= -1;
      } else {
        equityTableState.sortKey = key;
        equityTableState.sortDir = th.dataset.sortDir === "asc" ? 1 : -1;
      }
      headers.forEach((h) => h.classList.remove("sort-asc", "sort-desc"));
      th.classList.add(equityTableState.sortDir === 1 ? "sort-asc" : "sort-desc");
      applyEquityTableFilters();
    });
  });

  const initialHeader = document.querySelector(`#equity-table th[data-sort="${equityTableState.sortKey}"]`);
  if (initialHeader) initialHeader.classList.add("sort-desc");
}

function allocationRow(label, weight, isCash) {
  const row = document.createElement("div");
  row.className = "allocation-row" + (isCash ? " is-cash" : "");
  row.innerHTML = `
    <span class="allocation-label">${label}</span>
    <span class="allocation-bar-track"><span class="allocation-bar-fill" style="width:${(weight * 100).toFixed(1)}%"></span></span>
    <span class="allocation-pct">${(weight * 100).toFixed(1)}%</span>
  `;
  return row;
}

function renderAllocation(containerEl, stocks, cashFraction, isBull) {
  containerEl.innerHTML = "";
  const allocated = stocks.filter((stock) => stock.allocation_weight > 0);

  for (const stock of allocated) {
    containerEl.appendChild(allocationRow(stock.ticker, stock.allocation_weight, false));
  }
  const cashLabel = isBull ? "Cash (remaining after greedy fill)" : "Cash (bear market — no new positions)";
  if (cashFraction > 0 || allocated.length === 0) {
    containerEl.appendChild(allocationRow(cashLabel, cashFraction, true));
  }
}

async function loadEquityMomentum() {
  const metaEl = document.getElementById("equity-meta");
  try {
    const res = await fetch("data/equity_momentum.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    const qualifiedCount = data.stocks.filter((stock) => stock.qualifies).length;
    metaEl.textContent =
      `ATR-adjusted exponential regression (${data.regression_lookback_days}-day lookback) ranked across ` +
      `all ${data.universe_size} ${data.universe} stocks. Qualified by momentum score > 0, a gap filter ` +
      `(no single-day move over ${(data.gap_threshold * 100).toFixed(0)}% in ${data.gap_lookback_days} days), ` +
      `and a confirmed trend (price above, and SMAs stacked, ${data.sma_fast_period} > ${data.sma_period} > ` +
      `${data.trend_sma_period}-day) ` +
      `— ${qualifiedCount} qualify today, ${data.positions_held} fit in the book. ` +
      `Risk factor ${(data.risk_factor * 100).toFixed(2)}% per ATR move. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    const market = data.market_regime;
    const regimeEl = document.getElementById("market-regime");
    regimeEl.textContent = market.is_bull
      ? `Bull market — ${market.ticker} $${market.price.toFixed(2)} > ${market.sma_period}d SMA $${market.sma.toFixed(2)}`
      : `Bear market — ${market.ticker} $${market.price.toFixed(2)} < ${market.sma_period}d SMA $${market.sma.toFixed(2)}, no new positions`;
    regimeEl.className = "result-period " + (market.is_bull ? "regime-bull" : "regime-bear");

    equityTableState.stocks = data.stocks;
    equityTableState.regressionLookbackDays = data.regression_lookback_days;
    equityTableState.smaFastPeriod = data.sma_fast_period;
    equityTableState.smaPeriod = data.sma_period;
    equityTableState.trendSmaPeriod = data.trend_sma_period;
    setupEquityTableControls();
    applyEquityTableFilters();
    renderAllocation(document.getElementById("allocation-list"), data.stocks, data.cash_fraction, market.is_bull);
  } catch (err) {
    metaEl.textContent = "Equity momentum results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadEquityMomentum);
