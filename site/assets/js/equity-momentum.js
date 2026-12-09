const equityTableState = {
  stocks: [],
  sortKey: "momentum_score",
  sortDir: -1,
  search: "",
  qualifiedOnly: false,
  allocatedOnly: false,
};

function renderEquityTable(tbodyEl, stocks) {
  tbodyEl.innerHTML = "";
  for (const stock of stocks) {
    const row = document.createElement("tr");
    if (stock.allocation_weight > 0) row.classList.add("is-selected");

    const slope = stock.annualized_slope_pct === null ? "n/a" : `${stock.annualized_slope_pct >= 0 ? "+" : ""}${stock.annualized_slope_pct.toFixed(1)}%`;
    const rSquared = stock.r_squared === null ? "n/a" : stock.r_squared.toFixed(3);
    const momentum = stock.momentum_score === null ? "n/a" : `${stock.momentum_score >= 0 ? "+" : ""}${stock.momentum_score.toFixed(1)}`;
    const gap = stock.excessive_gap
      ? `<span class="trend-fail">fail</span>`
      : `<span class="trend-pass">PASS</span>`;

    row.innerHTML = `
      <td>${stock.ticker}</td>
      <td>$${stock.price.toFixed(2)}</td>
      <td>${(stock.atr_pct * 100).toFixed(2)}%</td>
      <td>${slope}</td>
      <td>${rSquared}</td>
      <td>${momentum}</td>
      <td>${gap}</td>
      <td>${(stock.target_weight * 100).toFixed(2)}%</td>
    `;
    tbodyEl.appendChild(row);
  }
}

function sortValue(stock, key) {
  if (key === "excessive_gap") return stock.excessive_gap ? 1 : 0;
  return stock[key];
}

function applyEquityTableFilters() {
  const { stocks, sortKey, sortDir, search, qualifiedOnly, allocatedOnly } = equityTableState;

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
    const av = sortValue(a, sortKey);
    const bv = sortValue(b, sortKey);
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    if (typeof av === "string") return av.localeCompare(bv) * sortDir;
    if (av < bv) return -1 * sortDir;
    if (av > bv) return 1 * sortDir;
    return 0;
  });

  renderEquityTable(document.getElementById("equity-table-body"), rows);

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
      `all ${data.universe_size} ${data.universe} stocks. Qualified by momentum score > 0 and a gap filter ` +
      `(no single-day move over ${(data.gap_threshold * 100).toFixed(0)}% in ${data.gap_lookback_days} days) ` +
      `— ${qualifiedCount} qualify today, ${data.positions_held} fit in the book. ` +
      `Risk factor ${(data.risk_factor * 100).toFixed(2)}% per ATR move. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    const market = data.market_regime;
    const regimeEl = document.getElementById("market-regime");
    regimeEl.textContent = market.is_bull
      ? `Bull market — ${market.ticker} $${market.price.toFixed(2)} > ${market.sma_period}d SMA $${market.sma.toFixed(2)}`
      : `Bear market — ${market.ticker} $${market.price.toFixed(2)} < ${market.sma_period}d SMA $${market.sma.toFixed(2)}, no new positions`;
    regimeEl.className = "result-period " + (market.is_bull ? "regime-bull" : "regime-bear");

    equityTableState.stocks = data.stocks;
    setupEquityTableControls();
    applyEquityTableFilters();
    renderAllocation(document.getElementById("allocation-list"), data.stocks, data.cash_fraction, market.is_bull);
  } catch (err) {
    metaEl.textContent = "Equity momentum results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadEquityMomentum);
