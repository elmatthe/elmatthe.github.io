// Monte Carlo engine: reproducibility, extreme inputs and numerical stability.
import test from "node:test";
import assert from "node:assert/strict";
import * as E from "../../../assets/js/monte-carlo/engine.js";

const BASE = { currentPortfolio: 150000, annualContribution: 10000, contributionGrowth: 0, yearsToRetirement: 30, yearsInRetirement: 25,
  expectedReturn: 7, volatility: 12, inflation: 2.5, annualSpending: 60000, pensionIncome: 18000, simulations: 2000 };
const run = (raw, seed = 7) => E.runSimulation(E.validateInputs(raw), { normal: E.boxMuller(E.mulberry32(seed)) });
// null is allowed only where a value is genuinely undefined (real dollars at -100% inflation).
const finiteDeep = value => (typeof value === "number" ? Number.isFinite(value) : value && typeof value === "object" ? Object.values(value).every(v => v === null || finiteDeep(v)) : true);

test("same seed reproduces a run exactly; different seeds differ", () => {
  const a = run(BASE, 123);
  const b = run(BASE, 123);
  const c = run(BASE, 124);
  assert.deepEqual(a.summary, b.summary);
  assert.deepEqual(a.percentilesByYear, b.percentilesByYear);
  assert.notDeepEqual(a.summary, c.summary);
});

test("seeded normal draws have mean ~0 and variance ~1", () => {
  const normal = E.boxMuller(E.mulberry32(99));
  const n = 200000;
  let sum = 0; let sq = 0;
  for (let i = 0; i < n; i += 1) { const z = normal(); sum += z; sq += z * z; }
  const mean = sum / n;
  const variance = sq / n - mean ** 2;
  assert.ok(Math.abs(mean) < 0.01, String(mean));
  assert.ok(Math.abs(variance - 1) < 0.01, String(variance));
});

test("seed parsing", () => {
  assert.equal(E.parseSeed(""), null);
  assert.equal(E.parseSeed(" 42 "), 42);
  assert.equal(E.parseSeed(String(E.MAX_SEED)), E.MAX_SEED);
  for (const bad of ["-1", "1.5", "abc", "4294967296", "1e3"]) assert.throws(() => E.parseSeed(bad), /Seed must be/, bad);
});

test("extreme but valid inputs give finite results or the documented error, never NaN", () => {
  const cases = [
    { ...BASE, volatility: 300, simulations: 500 },
    { ...BASE, expectedReturn: -100, volatility: 0, simulations: 3 },
    { ...BASE, expectedReturn: 100, volatility: 50, yearsToRetirement: 120, yearsInRetirement: 120, simulations: 200 },
    { ...BASE, currentPortfolio: 1e15, annualContribution: 1e15, annualSpending: 1e15, pensionIncome: 0, simulations: 50 },
    { ...BASE, inflation: -100, simulations: 10 },
    { ...BASE, contributionGrowth: 100, yearsToRetirement: 120, simulations: 10 },
  ];
  for (const raw of cases) {
    try {
      const result = run(raw);
      assert.ok(finiteDeep(result.summary), JSON.stringify(raw));
      for (const row of result.percentilesByYear) assert.ok(finiteDeep(row.nominal), JSON.stringify(raw));
      assert.ok(result.summary.successProbability >= 0 && result.summary.successProbability <= 100);
    } catch (error) {
      assert.match(error.message, /non-finite/, JSON.stringify(raw));
    }
  }
});

test("inflation of -100% leaves nominal results intact and marks real values unavailable", () => {
  const r = run({ ...BASE, inflation: -100, simulations: 10 });
  assert.equal(r.summary.realAvailable, false);
  assert.equal(r.summary.medianFinal.real, null);
  assert.ok(Number.isFinite(r.summary.medianFinal.nominal));
  assert.ok(r.percentilesByYear.every(row => row.real.p50 === null));
  assert.equal(run(BASE).summary.realAvailable, true);
});

test("total loss in every year means certain ruin, and percentiles stay ordered", () => {
  const r = run({ ...BASE, expectedReturn: -100, volatility: 0, annualContribution: 0, simulations: 5 });
  assert.equal(r.summary.successProbability, 0);
  assert.equal(r.summary.medianRuinYear, 1);
  for (const row of run(BASE).percentilesByYear) {
    const { p10, p25, p50, p75, p90 } = row.nominal;
    assert.ok(p10 <= p25 && p25 <= p50 && p50 <= p75 && p75 <= p90);
  }
});

test("percentileSorted matches numpy linear interpolation on small arrays", () => {
  const sorted = Float64Array.from([1, 2, 3, 4]);
  assert.equal(E.percentileSorted(sorted, 0.5), 2.5);
  assert.equal(E.percentileSorted(sorted, 0.1), 1.3);
  assert.equal(E.percentileSorted(Float64Array.from([5]), 0.9), 5);
});

test("spending basis: retirement-year dollars stay the default; today's dollars are converted", () => {
  const legacy = E.validateInputs(BASE);
  assert.equal(legacy.spendingBasis, "retirement");
  assert.deepEqual(E.firstYearWithdrawal(legacy), { entered: 42000, factor: 1, nominal: 42000, basis: "retirement" });
  const today = E.validateInputs({ ...BASE, spendingBasis: "today" });
  const first = E.firstYearWithdrawal(today);
  assert.ok(Math.abs(first.nominal - 88097.838321435) < 1e-6, String(first.nominal));
  const a = run(BASE, 5);
  const b = run({ ...BASE, spendingBasis: "today" }, 5);
  assert.equal(a.summary.netWithdrawal, 42000);
  assert.equal(b.summary.netWithdrawal, first.nominal);
  assert.equal(b.summary.netWithdrawalEntered, 42000);
  assert.ok(b.summary.successProbability < a.summary.successProbability);
  assert.throws(() => E.validateInputs({ ...BASE, spendingBasis: "nominal" }), /Spending basis/);
});

test("one number grammar: decimals and exponents yes; hex, nan, inf, underscores and non-ASCII digits no", () => {
  for (const ok of ["7", "-3.5", "+2", ".5", "5.", "1e3", "1.5E-2", " 42 "]) assert.notEqual(E.parseNumberText(ok), null, ok);
  for (const bad of ["", "abc", "nan", "NaN", "inf", "Infinity", "0x10", "1_000", "1,000", "١٠", "1e", "--1"]) assert.equal(E.parseNumberText(bad), null, bad);
  assert.equal(E.validateInputs({ ...BASE, yearsToRetirement: "30.0", simulations: "1e2" }).simulations, 100);
});

test("assumption warnings flag likely percent mix-ups and impossible returns without changing inputs", () => {
  const codes = raw => E.assumptionWarnings(E.validateInputs(raw)).map(w => w.code);
  assert.deepEqual(codes(BASE), []);
  assert.deepEqual(codes({ ...BASE, expectedReturn: 0.07 }), ["return_looks_fractional"]);
  assert.deepEqual(codes({ ...BASE, volatility: 50 }), ["volatility_high", "returns_below_total_loss"]);
  assert.deepEqual(codes({ ...BASE, volatility: 28 }), []);
  assert.deepEqual(codes({ ...BASE, inflation: -100 }), ["real_values_undefined"]);
  assert.ok(Math.abs(E.totalLossProbability({ expectedReturn: 7, volatility: 50 }) - 0.0162) < 0.0005);
  const r = run({ ...BASE, volatility: 50, simulations: 100 });
  assert.equal(r.warnings.length, 2);
  assert.equal(r.engineVersion, E.ENGINE_VERSION);
  assert.match(r.model, /arithmetic expected return/);
});

test("typical compound growth is below the arithmetic mean and matches simulation medians", () => {
  assert.ok(Math.abs(E.typicalGrowth(7, 12) - 6.33) < 0.01);
  assert.ok(Math.abs(E.typicalGrowth(7, 0) - 7) < 1e-12);
  assert.equal(E.typicalGrowth(-100, 10), null);
  // The audit measured a median CAGR of 6.34% at 7%/12% over 100,000 paths.
  assert.ok(Math.abs(E.typicalGrowth(7, 12) - 6.34) < 0.05);
});

test("draw count: ruined paths stop drawing, and the summary reports how many draws were used", () => {
  let used = 0;
  const normal = () => { used += 1; return 0; };
  const r = E.runSimulation(E.validateInputs({ ...BASE, expectedReturn: -100, volatility: 0, annualContribution: 0, simulations: 4 }), { normal });
  assert.equal(r.summary.draws, used);
  assert.equal(used, 4 * (30 + 1));
});

// One saving and one retirement year without a return: what is left is the portfolio less the spending.
const ONCE = { ...BASE, annualContribution: 0, yearsToRetirement: 1, yearsInRetirement: 1, expectedReturn: 0, volatility: 0, inflation: 0, pensionIncome: 0, simulations: 1 };
const left = (currentPortfolio, annualSpending, more = {}) => { const s = run({ ...ONCE, currentPortfolio, annualSpending, ...more }).summary; return [s.successProbability, s.failedRuns, s.medianFinal.nominal]; };

test("any balance above $0 is success, however small beside the withdrawal; $0 and less is ruin (P03-R1-01)", () => {
  assert.deepEqual(left(1000000000500, 1000000000000), [100, 0, 500]);
  assert.deepEqual(left(1000000000001, 1000000000000), [100, 0, 1]);
  assert.deepEqual(left(1000000001001, 1000000000000), [100, 0, 1001]);
  assert.deepEqual(left(1000000000000, 1000000000000), [0, 1, 0]);
  assert.deepEqual(left(999999999999, 1000000000000), [0, 1, 0]);
  // The largest amount, and the number below it: 1/8 less.
  for (const spending of [999999999999999.875, "999999999999999.875"]) assert.deepEqual(left(1e15, spending), [100, 0, 0.125]);
  assert.deepEqual(left(999999999999999.875, 1e15), [0, 1, 0]);
  // 100 x 1.1 x 1.1 is 121; in binary numbers it is 3e-14 more.
  assert.deepEqual(left(100, 121, { expectedReturn: 10 }), [0, 1, 0]);
  assert.equal(left(100, 120.99, { expectedReturn: 10 })[0], 100);
  assert.equal(left(100, 121.01, { expectedReturn: 10 })[0], 0);
});

test("a path is worked out exactly once at most, however many of its years need it (P03-R1-01)", () => {
  // Amounts this small are decided exactly in every year. Going back to the first year each time made
  // 10,000 such paths take a quarter of an hour; the longest exact plans take seconds.
  const start = performance.now();
  const { summary } = run({ ...BASE, currentPortfolio: "2e-322", annualContribution: 0, yearsToRetirement: 120, yearsInRetirement: 120, inflation: 6, annualSpending: "2e-321", pensionIncome: 0, simulations: 1000 });
  const ms = Math.round(performance.now() - start);
  assert.ok(summary.failedRuns > 200 && summary.failedRuns < 800, `${summary.failedRuns} of 1,000: both outcomes occur`);
  assert.ok(ms < 8000, `${ms} ms`);
});

test("an input with more digits than a number holds is kept as typed, and decides as typed (P03-R1-01)", () => {
  const typed = text => E.validateInputs({ ...ONCE, annualSpending: text }).typed;
  for (const text of ["60000", " 60000.00 ", "6e4", "+60000.", "0060000", "0.1", ".7", "5.", "1.5E-2", "208229.64865671168", 60000, 0.1]) assert.equal(typed(text), undefined, `${text}: the number is what was typed`);
  const inputs = E.validateInputs({ ...ONCE, currentPortfolio: "1000000000000000", annualSpending: " 999999999999999.99 " });
  assert.deepEqual([inputs.annualSpending, inputs.typed], [1e15, { annualSpending: "999999999999999.99" }], "a number has no cents at this size");
  const summary = changed => E.runSimulation({ ...inputs, ...changed }, { normal: () => 0 }).summary;
  assert.deepEqual([summary({}).failedRuns, summary({}).medianFinal.nominal], [0, 0.01]);
  assert.deepEqual(left("999999999999999.99", "1000000000000000"), [0, 1, 0]);
  assert.deepEqual([summary({ annualSpending: 999999999999000 }).medianFinal.nominal, summary({ currentPortfolio: 999999999999999 }).failedRuns], [1000, 1], "what was typed belongs to that number only");
  // Too long or too small to be an amount: read as the number, at once.
  for (const text of ["1e-999999999", `0.${"0".repeat(5000)}1`]) assert.equal(E.validateInputs({ ...ONCE, contributionGrowth: text }).typed, undefined);
});

test("success reads 100.0% only when no path failed and 0.0% only when every path did", () => {
  for (const total of [1, 2, 3, 500, 1999, 2000, 9999, E.LIMITS.maxSimulations]) {
    for (let failed = 0; failed <= total; failed += 1) {
      const text = E.successText(failed, total);
      assert.equal(text === "100.0%" || Number.parseFloat(text) === 100, failed === 0, `${failed} of ${total}: ${text}`);
      assert.equal(Number.parseFloat(text) === 0, failed === total, `${failed} of ${total}: ${text}`);
      assert.ok(Math.abs(Number.parseFloat(text) - (total - failed) / total * 100) <= 0.0500001, `${failed} of ${total}: ${text}`);
    }
  }
  assert.deepEqual([0, 1, 5, 6, 5000, 9994, 9995, 9999, 10000].map(failed => E.successText(failed, 10000)),
    ["100.0%", "99.99%", "99.95%", "99.9%", "50.0%", "0.1%", "0.05%", "0.01%", "0.0%"]);
});

test("the withdrawal rate is n/a when undefined, and a very low one is not shown as zero", () => {
  assert.equal(E.withdrawalRateText(null), "n/a");
  assert.equal(E.withdrawalRateText(4.126), "4.13%");
  assert.equal(E.withdrawalRateText(0.0051), "0.01%");
  assert.equal(E.withdrawalRateText(0.0049), "<0.01%");
  assert.equal(E.withdrawalRateText(1e-9), "<0.01%");
});
