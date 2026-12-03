function renderSectorTable(tbodyEl, sectors) {
  tbodyEl.innerHTML = "";
  for (const sector of sectors) {
    const row = document.createElement("tr");
    if (sector.qualifies) row.classList.add("is-selected");

    const slope = sector.annualized_slope_pct === null ? "n/a" : `${sector.annualized_slope_pct >= 0 ? "+" : ""}${sector.annualized_slope_pct.toFixed(1)}%`;
    const rSquared = sector.r_squared === null ? "n/a" : sector.r_squared.toFixed(3);
    const momentum = sector.momentum_score === null ? "n/a" : `${sector.momentum_score >= 0 ? "+" : ""}${sector.momentum_score.toFixed(1)}`;
    const trend = sector.trend_filter
      ? `<span class="trend-pass">PASS</span>`
      : `<span class="trend-fail">fail</span>`;

    row.innerHTML = `
      <td>${sector.label}</td>
      <td>${sector.ticker}</td>
      <td>$${sector.price.toFixed(2)}</td>
      <td>${(sector.atr_pct * 100).toFixed(2)}%</td>
      <td>${slope}</td>
      <td>${rSquared}</td>
      <td>${momentum}</td>
      <td>${trend}</td>
      <td>${(sector.target_weight * 100).toFixed(2)}%</td>
    `;
    tbodyEl.appendChild(row);
  }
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

function renderAllocation(containerEl, sectors, cashFraction, isBull) {
  containerEl.innerHTML = "";
  const allocated = sectors.filter((sector) => sector.allocation_weight > 0);

  for (const sector of allocated) {
    containerEl.appendChild(allocationRow(sector.label, sector.allocation_weight, false));
  }
  const cashLabel = isBull ? "Cash (unfilled slots)" : "Cash (bear market — no new positions)";
  if (cashFraction > 0 || allocated.length === 0) {
    containerEl.appendChild(allocationRow(cashLabel, cashFraction, true));
  }
}

async function loadSectorMomentum() {
  const metaEl = document.getElementById("sector-meta");
  try {
    const res = await fetch("data/sector_momentum.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();

    const qualifiedCount = data.sectors.filter((sector) => sector.qualifies).length;
    metaEl.textContent =
      `ATR-adjusted exponential regression (${data.regression_lookback_days}-day lookback) ranked across ` +
      `all 11 sector SPDRs. Top ${data.top_k} slots, qualified by momentum score > 0 and a 20/50-day SMA trend ` +
      `filter (${qualifiedCount} qualify today). ` +
      `Risk factor ${(data.risk_factor * 100).toFixed(2)}% per ATR move. Generated ${new Date(data.generated_at).toLocaleString()}.`;

    const market = data.market_regime;
    const regimeEl = document.getElementById("market-regime");
    regimeEl.textContent = market.is_bull
      ? `Bull market — ${market.ticker} $${market.price.toFixed(2)} > ${market.sma_period}d SMA $${market.sma.toFixed(2)}`
      : `Bear market — ${market.ticker} $${market.price.toFixed(2)} < ${market.sma_period}d SMA $${market.sma.toFixed(2)}, no new positions`;
    regimeEl.className = "result-period " + (market.is_bull ? "regime-bull" : "regime-bear");

    renderSectorTable(document.getElementById("sector-table-body"), data.sectors);
    renderAllocation(document.getElementById("allocation-list"), data.sectors, data.cash_fraction, market.is_bull);
  } catch (err) {
    metaEl.textContent = "Sector rotation results are not available yet.";
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadSectorMomentum);
