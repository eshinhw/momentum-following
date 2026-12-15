// Shared ECharts renderer for "Historical backtest" equity-curve charts,
// used across every strategy page. Replaces the plain two-series line
// chart (Lightweight Charts) with the richer axis-crosshair tooltip,
// zoom/pan, and end-of-line value labels already established for the
// per-stock detail charts elsewhere on the site.

function renderStatStrip(containerEl, tiles) {
  containerEl.innerHTML = tiles
    .map(
      (tile) => `
    <div class="stat-tile">
      <div class="stat-value">${tile.value}</div>
      <div class="stat-label">${tile.label}</div>
    </div>
  `
    )
    .join("");
}

const backtestChartInstances = [];

function disposeBacktestCharts() {
  while (backtestChartInstances.length) {
    backtestChartInstances.pop().dispose();
  }
}

function hexToRgba(hex, alpha) {
  const value = hex.replace("#", "");
  const r = parseInt(value.substring(0, 2), 16);
  const g = parseInt(value.substring(2, 4), 16);
  const b = parseInt(value.substring(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

const BACKTEST_CHART_RANGES = [
  { label: "1Y", years: 1 },
  { label: "3Y", years: 3 },
  { label: "5Y", years: 5 },
  { label: "All", years: null },
];

function renderChartRangeButtons(containerEl, instance, dates) {
  containerEl.innerHTML = BACKTEST_CHART_RANGES.map(
    (range, i) =>
      `<button type="button" class="chart-range-btn${i === BACKTEST_CHART_RANGES.length - 1 ? " is-active" : ""}" data-range-index="${i}">${range.label}</button>`
  ).join("");

  const lastDate = new Date(dates[dates.length - 1]);
  const buttons = containerEl.querySelectorAll(".chart-range-btn");
  buttons.forEach((btn, i) => {
    btn.addEventListener("click", () => {
      buttons.forEach((b) => b.classList.remove("is-active"));
      btn.classList.add("is-active");

      const years = BACKTEST_CHART_RANGES[i].years;
      if (years === null) {
        instance.dispatchAction({ type: "dataZoom", start: 0, end: 100 });
        return;
      }
      const cutoff = new Date(lastDate);
      cutoff.setFullYear(cutoff.getFullYear() - years);
      const cutoffStr = cutoff.toISOString().slice(0, 10);
      const startIndex = Math.max(0, dates.findIndex((d) => d >= cutoffStr));
      instance.dispatchAction({
        type: "dataZoom",
        startValue: startIndex,
        endValue: dates.length - 1,
      });
    });
  });
}

function rebaseSeriesData(rawData, baseIndex, initialValue) {
  const base = rawData[baseIndex];
  if (!base && base !== 0) return rawData;
  return rawData.map((v) => (v === null || v === undefined ? v : (v / base) * initialValue));
}

function attachRebaseOnZoom(instance, dates, rawSeriesData, initialValue) {
  instance.on("datazoom", () => {
    const dz = instance.getOption().dataZoom[0];
    const startIndex =
      dz.startValue !== undefined && dz.startValue !== null
        ? Math.round(dz.startValue)
        : Math.round((dz.start / 100) * (dates.length - 1));
    const clampedIndex = Math.max(0, Math.min(startIndex, dates.length - 1));
    instance.setOption({
      series: rawSeriesData.map((data) => ({ data: rebaseSeriesData(data, clampedIndex, initialValue) })),
    });
  });
}

/**
 * @param containerEl - element to render into
 * @param series - [{ name, color, data: [{date, equity}], area }]
 *   `area` (optional): true to fill under the line with a gradient —
 *   use for the "hero" series only, typically the strategy itself.
 * @param rangeButtonsEl - optional element to render 1Y/3Y/5Y/All quick-zoom buttons into
 * @param options.rebase - when true, re-bases every series so they all read
 *   the same initial value at the left edge of whatever range is currently
 *   zoomed to (via the range buttons, the slider, or drag-to-zoom), so
 *   comparisons within a zoomed window aren't skewed by compounding that
 *   happened before the window started.
 */
function renderBacktestChart(containerEl, series, rangeButtonsEl, options = {}) {
  const instance = echarts.init(containerEl, null, { renderer: "svg" });
  backtestChartInstances.push(instance);

  const dates = series[0].data.map((point) => point.date);

  const yearStarts = new Set();
  let prevYear = null;
  dates.forEach((date) => {
    const year = date.slice(0, 4);
    if (year !== prevYear) {
      yearStarts.add(date);
      prevYear = year;
    }
  });

  const echartSeries = series.map((s, index) => {
    const option = {
      name: s.name,
      type: "line",
      data: s.data.map((point) => point.equity),
      showSymbol: false,
      lineStyle: { color: s.color, width: 2 },
      itemStyle: { color: s.color },
      endLabel: {
        show: true,
        formatter: (params) => Number(params.value).toFixed(2),
        color: s.color,
        fontWeight: 600,
        backgroundColor: "#1e2127",
        padding: [2, 6],
        borderRadius: 4,
      },
      z: series.length - index + 1,
    };
    if (s.area) {
      option.areaStyle = {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: hexToRgba(s.color, 0.22) },
          { offset: 1, color: hexToRgba(s.color, 0) },
        ]),
      };
    }
    return option;
  });

  instance.setOption({
    backgroundColor: "transparent",
    textStyle: { color: "#9a9fa6", fontFamily: "inherit" },
    grid: { left: 52, right: 56, top: 16, bottom: 48 },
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
      valueFormatter: (value) => (value === null || value === undefined ? "—" : Number(value).toFixed(2)),
    },
    xAxis: {
      type: "category",
      data: dates,
      boundaryGap: false,
      axisLine: { lineStyle: { color: "#2c3038" } },
      axisLabel: {
        color: "#9a9fa6",
        hideOverlap: true,
        interval: (index, value) => yearStarts.has(value),
        formatter: (value) => value.slice(0, 4),
      },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLine: { show: false },
      axisLabel: { color: "#9a9fa6" },
      splitLine: { lineStyle: { color: "#2c3038", type: "dashed" } },
    },
    dataZoom: [
      { type: "inside", throttle: 50 },
      {
        type: "slider",
        height: 18,
        bottom: 6,
        borderColor: "#2c3038",
        fillerColor: "rgba(96, 165, 250, 0.12)",
        handleStyle: { color: "#60a5fa" },
        textStyle: { color: "#9a9fa6" },
      },
    ],
    animationDuration: 350,
    series: echartSeries,
  });

  new ResizeObserver(() => instance.resize()).observe(containerEl);

  if (rangeButtonsEl) {
    renderChartRangeButtons(rangeButtonsEl, instance, dates);
  }

  if (options.rebase) {
    const rawSeriesData = series.map((s) => s.data.map((point) => point.equity));
    const initialValue = rawSeriesData[0][0];
    attachRebaseOnZoom(instance, dates, rawSeriesData, initialValue);
  }

  return instance;
}
