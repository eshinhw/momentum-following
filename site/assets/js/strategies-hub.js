function renderCardStats(containerEl, metrics) {
  containerEl.innerHTML = `
    <div>
      <div class="card-stat-value">${metrics.cagr_pct}%</div>
      <div class="card-stat-label">CAGR</div>
    </div>
    <div>
      <div class="card-stat-value">${metrics.sharpe_ratio}</div>
      <div class="card-stat-label">Sharpe</div>
    </div>
    <div>
      <div class="card-stat-value">${metrics.max_drawdown_pct}%</div>
      <div class="card-stat-label">Max DD</div>
    </div>
  `;
}

async function loadHubStats() {
  try {
    const res = await fetch("data/equity_momentum_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();
    renderCardStats(document.getElementById("hub-equity-stats"), data.strategy.metrics);
  } catch (err) {
    console.error(err);
  }

  try {
    const res = await fetch("data/dual_sma_trend_backtest.json");
    if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
    const data = await res.json();
    renderCardStats(document.getElementById("hub-dual-sma-stats"), data.strategies[0].metrics);
  } catch (err) {
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", loadHubStats);
