// Monte Carlo Retirement Simulator web app controller.
// Runs entirely in the browser: no network requests and no backend. The model is
// in ./engine.js and matches the desktop program (see _tools/tests/test_engine_parity.py).
// Warnings from a run stay listed until the next run; editing an input after a run
// marks the results as stale.

import {
  validateInputs, runSimulation, LIMITS, ValidationError, boxMuller, mulberry32, parseSeed, MAX_SEED,
  firstYearWithdrawal, typicalGrowth, parseNumberText, asEntered, successText, withdrawalRateText, SPENDING_BASES, ENGINE_VERSION, RNG_NAME,
} from "./engine.js";
import { toCsv, downloadBlob, timestampSlug } from "../shared/export-files.js";

const root = document.getElementById("mc-app");
if (root) init();

function init() {
  const $ = id => document.getElementById(id);
  const FIELDS = ["currentPortfolio", "annualContribution", "contributionGrowth", "yearsToRetirement", "yearsInRetirement",
    "expectedReturn", "volatility", "inflation", "annualSpending", "pensionIncome", "simulations"];
  const input = field => $(`mc-${field}`);
  const state = { mode: "nominal", result: null, runtimeMs: 0, chart: null, seed: null, stale: false };
  const CHART = typeof window.Chart === "function";

  const money = v => (Number.isFinite(v) ? new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(v) : "n/a");
  const count = v => new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(v);
  const pick = pair => (state.mode === "real" ? pair.real : pair.nominal);
  const unit = () => (state.mode === "real" ? "real $" : "nominal $");
  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (className) node.className = className;
    return node;
  }
  function setStatus(text, tone) {
    const node = $("mcStatus");
    node.textContent = text;
    if (tone) node.dataset.tone = tone; else delete node.dataset.tone;
  }
  function clearInvalid() { [...FIELDS, "seed", "spendingBasis"].forEach(f => input(f).removeAttribute("aria-invalid")); }
  const rawInputs = () => ({ ...Object.fromEntries(FIELDS.map(f => [f, input(f).value])), spendingBasis: input("spendingBasis").value });

  // Live notes: the first-year withdrawal the model will use, and typical compound growth.
  function refreshNotes() {
    const raw = rawInputs();
    const spending = parseNumberText(raw.annualSpending);
    const pension = parseNumberText(raw.pensionIncome);
    const inflation = parseNumberText(raw.inflation);
    const years = parseNumberText(raw.yearsToRetirement);
    const note = $("mc-spendingNote");
    if (spending === null || pension === null) note.textContent = "Enter spending and pension to see the first-year withdrawal.";
    // The conversion is multiplied out year by year, so only for values that a run accepts.
    else if (raw.spendingBasis === "today" && !(inflation !== null && Math.abs(inflation) <= LIMITS.maxAbsRate && Number.isInteger(years) && years >= 1 && years <= LIMITS.maxYears)) {
      note.textContent = `Enter inflation (-${LIMITS.maxAbsRate}% to ${LIMITS.maxAbsRate}%) and years to retirement (1 to ${LIMITS.maxYears}) to convert today's dollars.`;
    } else {
      const first = firstYearWithdrawal({ annualSpending: spending, pensionIncome: pension, inflation: inflation ?? 0, yearsToRetirement: years ?? 0, spendingBasis: raw.spendingBasis });
      note.textContent = raw.spendingBasis === "today"
        ? `First-year net withdrawal: ${money(first.entered)} in today's dollars = ${money(first.nominal)} in the first year of retirement (× ${first.factor.toFixed(4)} = (1 + inflation)^${years}).`
        : `First-year net withdrawal: ${money(first.nominal)} in first-retirement-year dollars (spending minus pension). Choose “Today's dollars” if these amounts are in today's prices.`;
    }
    const mu = parseNumberText(raw.expectedReturn);
    const sigma = parseNumberText(raw.volatility);
    const growth = mu !== null && sigma !== null && sigma >= 0 ? typicalGrowth(mu, sigma) : null;
    $("mc-growthNote").textContent = growth === null
      ? "The expected return is an arithmetic mean of yearly returns."
      : `The expected return is an arithmetic mean; with this volatility, typical (median) compound growth is about ${growth.toFixed(2)}% a year.`;
  }
  function markStale() {
    if (!state.result || state.stale) return;
    state.stale = true;
    $("mcStale").hidden = false;
    $("mcResults").dataset.stale = "true";
  }
  function renderWarnings(warnings) {
    const list = $("mcWarnings");
    list.replaceChildren(...warnings.map(w => { const li = el("li", w.message); li.dataset.code = w.code; return li; }));
    list.hidden = warnings.length === 0;
  }

  // Randomized but plausible sample, same ranges as the desktop "Load Sample Scenario".
  function loadSample() {
    const step = (min, max, s) => Math.round((min + s * Math.round(Math.random() * Math.round((max - min) / s))) * 100) / 100;
    const values = {
      currentPortfolio: step(25000, 750000, 5000), annualContribution: step(0, 40000, 1000), contributionGrowth: step(0, 5, 0.5),
      yearsToRetirement: step(5, 40, 1), yearsInRetirement: step(15, 35, 1), expectedReturn: step(4, 9, 0.5),
      volatility: step(8, 20, 0.5), inflation: step(1.5, 3.5, 0.5), annualSpending: step(30000, 120000, 5000),
      simulations: [500, 1000, 2000][Math.floor(Math.random() * 3)],
    };
    values.pensionIncome = Math.min(step(0, 40000, 1000), values.annualSpending - 5000);
    Object.entries(values).forEach(([f, v]) => { input(f).value = String(v); });
    clearInvalid();
    refreshNotes();
    markStale();
    setStatus("Random sample scenario loaded. Run the simulation to see results.", null);
  }

  function renderTiles(result) {
    const s = result.summary;
    const host = $("mcTiles");
    host.replaceChildren();
    const add = (label, value, cls) => { const t = el("div", null, "pj-tile"); t.append(el("span", label), el("strong", value, cls)); host.append(t); };
    add("Probability of success", successText(s.failedRuns, s.totalRuns), s.successProbability >= 85 ? "good" : s.successProbability >= 70 ? "warn" : "bad");
    add(`Median at retirement (${unit()})`, money(pick(s.medianRetirement)));
    add(`Median final value (${unit()})`, money(pick(s.medianFinal)));
    add("Initial withdrawal rate", withdrawalRateText(s.swr));
    add("Failed simulations", `${count(s.failedRuns)} of ${count(s.totalRuns)}`);
    add("Median ruin year (failed paths)", s.medianRuinYear === null ? "None" : `Year ${s.medianRuinYear.toFixed(1)} of retirement`);
    add(`10th percentile final (${unit()})`, money(pick(s.finalP10)));
    add(`90th percentile final (${unit()})`, money(pick(s.finalP90)));
  }

  function checkpoints(result) {
    const years = new Set([0, result.retirementYear, result.totalYears]);
    for (let plus = 5; plus <= result.inputs.yearsInRetirement; plus += 5) years.add(result.retirementYear + plus);
    return [...years].filter(y => y >= 0 && y <= result.totalYears).sort((a, b) => a - b);
  }
  function renderTable(result) {
    const table = el("table", null, "pj-table mc-checkpoints");
    const caption = el("caption", `Portfolio value percentiles at checkpoints (${unit()})`, "muted");
    caption.style.cssText = "caption-side:top;text-align:left;padding:.5rem .75rem;";
    const head = el("thead");
    const hr = el("tr");
    const HEADS = ["Checkpoint", "P10", "P25", "Median", "P75", "P90"];
    HEADS.forEach((h, i) => { const th = el("th", h, i ? "num" : ""); th.scope = "col"; hr.append(th); });
    head.append(hr);
    const body = el("tbody");
    checkpoints(result).forEach(year => {
      const row = result.percentilesByYear[year];
      const values = state.mode === "real" ? row.real : row.nominal;
      const tr = el("tr");
      const label = year === 0 ? "Today" : year === result.retirementYear ? `Retirement (year ${year})` : year > result.retirementYear ? `${year - result.retirementYear} yrs into retirement` : `Year ${year}`;
      const th = el("th", label);
      th.scope = "row";
      tr.append(th);
      ["p10", "p25", "p50", "p75", "p90"].forEach((k, i) => { const td = el("td", money(values[k]), "num"); td.dataset.label = HEADS[i + 1]; tr.append(td); });
      if (year === result.retirementYear) tr.className = "mc-retirement-row";
      body.append(tr);
    });
    table.append(caption, head, body);
    $("mcTable").replaceChildren(table);
    fitTable();
  }
  // Stack the checkpoint table into labelled rows whenever it would not fit its column
  // (large values or narrow layouts), so it never scrolls or clips sideways.
  let fittedWidth = -1;
  function fitTable() {
    const wrap = $("mcTable");
    fittedWidth = wrap.clientWidth;
    wrap.classList.remove("mc-stacked");
    if (wrap.scrollWidth > wrap.clientWidth + 1) wrap.classList.add("mc-stacked");
  }
  if (typeof ResizeObserver === "function") {
    new ResizeObserver(() => { if ($("mcTable").clientWidth !== fittedWidth) fitTable(); }).observe($("mcTable"));
  }

  const retirementMarker = {
    id: "mcRetirementMarker",
    afterDatasetsDraw(chart, _args, options) {
      if (!options || typeof options.year !== "number") return;
      const { ctx, chartArea, scales } = chart;
      const x = scales.x.getPixelForValue(options.year);
      ctx.save();
      ctx.strokeStyle = "#9db2d2";
      ctx.setLineDash([6, 4]);
      ctx.beginPath();
      ctx.moveTo(x, chartArea.top);
      ctx.lineTo(x, chartArea.bottom);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#d9e3f4";
      ctx.font = "12px sans-serif";
      ctx.fillText("Retirement", Math.min(x + 6, chartArea.right - 70), chartArea.top + 14);
      ctx.restore();
    },
  };
  function renderChart(result) {
    $("mcChartBox").hidden = !CHART;
    $("mcChartLegend").hidden = !CHART;
    if (!CHART) return;
    state.chart?.destroy();
    const rows = result.percentilesByYear.map(r => (state.mode === "real" ? r.real : r.nominal));
    const series = key => rows.map(r => r[key]);
    const band = "rgba(127, 177, 240, 0.16)";
    const inner = "rgba(127, 177, 240, 0.30)";
    state.chart = new window.Chart($("mcChart"), {
      type: "line",
      data: {
        labels: result.percentilesByYear.map(r => r.year),
        datasets: [
          { label: "P10", data: series("p10"), borderWidth: 0, pointRadius: 0, backgroundColor: band },
          { label: "P90", data: series("p90"), borderWidth: 0, pointRadius: 0, backgroundColor: band, fill: "-1" },
          { label: "P25", data: series("p25"), borderWidth: 0, pointRadius: 0, backgroundColor: inner },
          { label: "P75", data: series("p75"), borderWidth: 0, pointRadius: 0, backgroundColor: inner, fill: "-1" },
          { label: "Median", data: series("p50"), borderColor: "#7fb1f0", borderWidth: 2.5, pointRadius: 0, tension: 0.15 },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        scales: {
          x: { title: { display: true, text: "Year", color: "#9db2d2" }, ticks: { color: "#9db2d2" }, grid: { color: "rgba(127,177,240,0.08)" } },
          y: { title: { display: true, text: `Portfolio value (${unit()})`, color: "#9db2d2" }, ticks: { color: "#9db2d2", callback: v => money(v) }, grid: { color: "rgba(127,177,240,0.08)" } },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            filter: item => item.datasetIndex === 4,
            callbacks: {
              title: items => `Year ${items[0].label}`,
              label: ctx => ["p10", "p25", "p50", "p75", "p90"].map(k => `${k.toUpperCase()}: ${money(rows[ctx.dataIndex][k])}`),
            },
          },
          mcRetirementMarker: { year: result.retirementYear },
        },
      },
      plugins: [retirementMarker],
    });
  }

  function renderAll() {
    const r = state.result;
    if (!r) return;
    $("mcResults").hidden = false;
    $("mcEmpty").hidden = true;
    const basis = r.summary.spendingBasis === "today"
      ? `first-year net withdrawal ${money(r.summary.netWithdrawal)} (${money(r.summary.netWithdrawalEntered)} in today's dollars)`
      : `first-year net withdrawal ${money(r.summary.netWithdrawal)} (retirement-year dollars)`;
    $("mcMeta").textContent = `${count(r.summary.totalRuns)} simulations · ${r.inputs.yearsToRetirement} years saving · ${r.inputs.yearsInRetirement} years in retirement · ${basis} · seed ${state.seed} (enter it to reproduce this run) · ${state.runtimeMs.toFixed(0)} ms`;
    renderTiles(r);
    renderChart(r);
    renderTable(r);
    $("mcExportCsv").disabled = false;
  }

  function run() {
    clearInvalid();
    let inputs;
    let seed;
    try {
      inputs = validateInputs(rawInputs());
      seed = parseSeed(input("seed").value);
      // A blank seed draws a fresh one, which is shown with the results.
      if (seed === null) seed = Math.floor(Math.random() * MAX_SEED);
    } catch (error) {
      if (error instanceof ValidationError && error.field) { input(error.field).setAttribute("aria-invalid", "true"); input(error.field).focus(); }
      setStatus(error.message, "error");
      return;
    }
    $("mcRun").disabled = true;
    setStatus(`Running ${count(inputs.simulations)} simulations…`, null);
    // Yield once so the status paints before the synchronous simulation runs.
    setTimeout(() => {
      try {
        const started = performance.now();
        state.result = runSimulation(inputs, { normal: boxMuller(mulberry32(seed)) });
        state.seed = seed;
        state.runtimeMs = performance.now() - started;
        state.stale = false;
        $("mcStale").hidden = true;
        delete $("mcResults").dataset.stale;
        renderAll();
        const warnings = [...state.result.warnings];
        if (!CHART) warnings.push({ code: "chart_unavailable", message: "The chart library did not load, so the fan chart is hidden; the tiles, table and CSV export are complete." });
        renderWarnings(warnings);
        const n = warnings.length;
        setStatus(`Done. ${count(inputs.simulations)} simulations complete.${n ? ` ${n} warning${n === 1 ? "" : "s"} below.` : ""}`, n ? "warn" : "ok");
      } catch (error) {
        setStatus(error.message, "error");
      } finally {
        $("mcRun").disabled = false;
      }
    }, 20);
  }

  $("mcRun").addEventListener("click", run);
  $("mcForm").addEventListener("submit", event => { event.preventDefault(); run(); });
  $("mcSample").addEventListener("click", loadSample);
  input("spendingBasis").addEventListener("change", () => { refreshNotes(); markStale(); });
  root.querySelectorAll('input[name="mcMode"]').forEach(radio => radio.addEventListener("change", () => {
    state.mode = radio.value;
    renderAll();
  }));
  [...FIELDS, "seed"].forEach(f => input(f).addEventListener("input", () => { input(f).removeAttribute("aria-invalid"); refreshNotes(); markStale(); }));
  $("mcExportCsv").addEventListener("click", () => {
    const r = state.result;
    if (!r) return;
    const rows = [
      ["Monte Carlo Retirement Simulator - browser export", new Date().toISOString()],
      ["Probability of success (%)", r.summary.successProbability],
      ["Failed simulations", r.summary.failedRuns, "of", r.summary.totalRuns],
      ["Initial withdrawal rate (%)", r.summary.swr ?? "n/a"],
      ["Spending basis", SPENDING_BASES[r.summary.spendingBasis]],
      ["First-year net withdrawal (retirement-year dollars)", r.summary.netWithdrawal],
      ["Inputs", ...FIELDS.map(f => `${f}=${asEntered(r.inputs, f)}`), `spendingBasis=${r.inputs.spendingBasis}`],
      ["Random seed", state.seed],
      ["Random generator", RNG_NAME],
      ["Engine version", ENGINE_VERSION],
      ["Model", r.model],
      ["Warnings", ...(r.warnings.length ? r.warnings.map(w => w.message) : ["None"])],
      [],
      ["Year", "P10 nominal", "P25 nominal", "Median nominal", "P75 nominal", "P90 nominal", "P10 real", "P25 real", "Median real", "P75 real", "P90 real"],
      ...r.percentilesByYear.map(row => [row.year, ...["p10", "p25", "p50", "p75", "p90"].map(k => row.nominal[k]), ...["p10", "p25", "p50", "p75", "p90"].map(k => row.real[k])]),
    ];
    const name = `monte-carlo-percentiles-${timestampSlug()}.csv`;
    // UTF-8 byte-order mark so spreadsheet programs read the text as UTF-8.
    downloadBlob(new Blob(["\uFEFF", toCsv(rows)], { type: "text/csv;charset=utf-8" }), name);
    setStatus(`Downloaded ${name}.`, "ok");
  });

  input("simulations").max = String(LIMITS.maxSimulations);
  refreshNotes();
  if (!CHART) setStatus("The chart library did not load; results and tables still work.", "warn");
  else setStatus("Ready. Adjust the assumptions and run the simulation.", null);
  root.dataset.ready = "true";
}
