// A series is annualized only when it has a price for every period the factor counts (SW-04).
//
// Expected values are worked out here from calendars and closed forms, never with the code under
// test. The original case: the 260 weekday closes of 2025-11-25 to 2026-11-23 without the six
// months from 2026-03-02 were annualized at 23.96% (complete: 11.20%), and 3 adjusted closes in
// 210 rows at 9,812,898%, with nothing said.
import test from "node:test";
import assert from "node:assert/strict";
import * as A from "../../../assets/js/stock-dashboard/analytics.js";
import { closedWeekdays, edgesOf, spacingNote, spacingOf } from "../../../assets/js/market-data/spacing.js";
import { selectBasis } from "../../../assets/js/market-data/contract.js";
import { parsePriceCsv } from "../../../assets/js/market-data/price-import.js";
import { buildCsvRows } from "../../../assets/js/stock-dashboard/export.js";

const DAY = 86400000;
const d = s => new Date(`${s}T00:00:00Z`);
const iso = date => date.toISOString().slice(0, 10);
const near = (a, b, tol = 1e-12) => assert.ok(Math.abs(a - b) <= tol * Math.max(1, Math.abs(b)), `${a} vs ${b}`);
function days(first, last, keep = date => ![0, 6].includes(date.getUTCDay())) {
  const out = [];
  for (let t = d(first).getTime(); t <= d(last).getTime(); t += DAY) if (keep(new Date(t))) out.push(iso(new Date(t)));
  return out;
}
const without = (list, ...closed) => list.filter(day => !closed.some(c => (Array.isArray(c) ? day >= c[0] && day <= c[1] : day === c)));
const pairs = list => list.slice(1).map((day, i) => [list[i], day]);
const lastOf = (list, key) => [...new Map(list.map(day => [key(day), day])).values()];

const YEAR = days("2025-11-25", "2026-11-23"); // 260 weekdays
const HOLE = without(YEAR, ["2026-03-02", "2026-08-31"]);
const price = i => 100 * Math.exp(0.0004 * i + 0.012 * Math.sin(1.7 * i));
const at = (list, base = YEAR, f = price) => list.map(day => ({ date: d(day), price: f(base.indexOf(day)) }));
const series = (ticker, observations, extra = {}) => ({ ticker, currency: "USD", priceBasis: "close", frequency: "daily", observations, ...extra });

/* ------------------------------------------------ the rule */
test("holidays are not missing prices, in New York or in Shanghai", () => {
  const nyse = without(YEAR, "2025-11-27", "2025-12-25", "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07");
  let s = spacingOf(pairs(nyse), "daily", "US");
  assert.deepEqual([s.due, s.missing, s.extra, s.gaps, s.uneven], [259, 10, 0, [], false]);
  // Shanghai's 242 sessions of 2023: closed for five weekdays from 23 January and for six from 29 September.
  const sse = without(days("2023-01-03", "2023-12-29"), ["2023-01-23", "2023-01-27"], "2023-04-05", ["2023-05-01", "2023-05-03"], ["2023-06-22", "2023-06-23"], ["2023-09-29", "2023-10-06"]);
  assert.equal(sse.length, 242);
  s = spacingOf(pairs(sse), "daily", "XSHG");
  assert.deepEqual([s.due, s.missing, s.gaps, s.uneven], [258, 17, [], false]);
  s = spacingOf(pairs(sse), "daily", "US");
  assert.deepEqual([s.gaps, s.uneven], [[["2023-01-20", "2023-01-30"], ["2023-09-28", "2023-10-09"]], false], "in New York these would be gaps");
  assert.deepEqual([closedWeekdays("XTKS"), closedWeekdays("XSHE"), closedWeekdays("XLON"), closedWeekdays(null)], [7, 7, 4, 4]);
});

test("a hole, a series with a price twice a week and one with weekend prices are uneven", () => {
  let s = spacingOf(pairs(HOLE));
  assert.deepEqual([s.due, s.missing, s.gaps, s.uneven], [259, 131, [["2026-02-27", "2026-09-01"]], true]);
  s = spacingOf(pairs(days("2025-11-24", "2026-11-23", x => [1, 4].includes(x.getUTCDay()))));
  assert.deepEqual([s.due, s.missing, s.gaps, s.uneven], [260, 156, [], true], "Monday to Thursday misses two weekdays, Thursday to Monday one: 3 of every 5");
  s = spacingOf(pairs(days("2025-11-24", "2026-11-22", () => true)));
  assert.deepEqual([s.due, s.missing, s.extra, s.uneven], [259, 0, 104, true]);
  s = spacingOf(pairs(days("2025-11-23", "2026-11-19", x => x.getUTCDay() <= 4)));
  assert.deepEqual([s.missing, s.extra, s.uneven], [0, 0, false], "a Sunday-to-Thursday market has five sessions a week");
});

test("weekly and monthly prices are counted by calendar week and month, whatever day they are dated", () => {
  const fridays = days("2025-11-28", "2026-11-20", x => x.getUTCDay() === 5).map(day => (day === "2026-04-03" ? "2026-04-02" : day));
  let s = spacingOf(pairs(fridays), "weekly", "US");
  assert.deepEqual([s.due, s.missing, s.extra, s.gaps, s.uneven], [51, 0, 0, [], false]);
  s = spacingOf(pairs(without(fridays, "2026-06-12")), "weekly", "US");
  assert.deepEqual([s.missing, s.gaps, s.uneven], [1, [["2026-06-05", "2026-06-19"]], false]);
  assert.equal(spacingOf(pairs(without(fridays, "2026-06-12", "2026-07-17", "2026-08-21")), "weekly", "US").uneven, true, "3 of 51 weeks");
  const closedWeeks = without(fridays, "2026-02-20", "2026-10-09"); // two whole weeks a year, as in Shanghai
  assert.deepEqual([spacingOf(pairs(closedWeeks), "weekly", "XSHG").gaps, spacingOf(pairs(closedWeeks), "weekly", "US").gaps.length], [[], 2]);
  s = spacingOf(pairs(days("2026-01-05", "2026-12-24", x => [1, 4].includes(x.getUTCDay()))), "weekly");
  assert.deepEqual([s.extra, s.uneven], [51, true], "two prices in each of 51 weeks");
  const monthEnds = lastOf(days("2023-11-01", "2026-11-30"), day => day.slice(0, 7));
  assert.equal(monthEnds.length, 37);
  assert.deepEqual([spacingOf(pairs(monthEnds), "monthly").missing, spacingOf(pairs(monthEnds), "monthly").uneven], [0, false]);
  s = spacingOf(pairs(without(monthEnds, "2025-06-30")), "monthly");
  assert.deepEqual([s.due, s.gaps, s.uneven], [36, [["2025-05-30", "2025-07-31"]], false]);
  assert.equal(spacingOf(pairs(without(monthEnds.slice(-13), "2026-06-30")), "monthly").uneven, true, "1 of 12 months");
});

test("how far from the ends of a period prices may start and stop", () => {
  const edges = (first, last, from, to, ...rest) => { const e = edgesOf({ first, last, from, to }, ...rest); return `${e.late ? "late" : ""}${e.early ? "early" : ""}`; };
  assert.equal(edges("2026-01-08", "2026-11-17", "2026-01-02", "2026-11-23"), "", "four weekdays (2, 5, 6, 7 January; 18, 19, 20, 23 November)");
  assert.equal(edges("2026-01-09", "2026-11-16", "2026-01-02", "2026-11-23"), "lateearly", "five");
  assert.equal(edges("2026-01-09", "2026-11-16", "2026-01-02", "2026-11-23", "daily", "XTKS"), "", "Tokyo and Shanghai close for up to seven");
  assert.equal(edges("2023-10-13", "2023-12-29", "2023-09-29", "2023-12-31", "weekly", "XSHG"), "", "the first week after National Day ends on 13 October");
  assert.equal(edges("2026-01-16", "2026-11-13", "2026-01-05", "2026-11-26", "weekly"), "lateearly", "a whole week is missing at each end");
  assert.equal(edges("2026-01-09", "2026-11-20", "2026-01-05", "2026-11-26", "weekly"), "", "the running week is not due");
  assert.equal(edges("2026-01-30", "2026-10-30", "2026-01-01", "2026-11-29", "monthly"), "", "the running month is not due");
  assert.equal(edges("2026-02-27", "2026-09-30", "2026-01-01", "2026-11-29", "monthly"), "lateearly");
});

/* ------------------------------------------------ the figures */
test("the original case: six months without prices give no annualized figure, and the reason", () => {
  const r = A.runComparison({ FULL: series("FULL", at(YEAR)), HOLE: series("HOLE", at(HOLE)) }, { riskFreeAnnual: 0.03 });
  const [full, hole] = r.metrics;
  const total = price(259) / price(0) - 1;
  near(full.totalReturn, total);
  near(full.annualizedReturn, Math.exp(Math.log(1 + total) / 259 * 252) - 1);
  assert.equal(full.annualizedReturn.toFixed(4), "0.1120");
  assert.deepEqual([full.approximate, full.uneven], [false, false]);
  near(hole.totalReturn, total);
  assert.deepEqual([hole.annualizedReturn, hole.annualizedVolatility, hole.sharpe], [null, null, null], "it was 23.96%, 21.52% and 0.94");
  assert.equal(hole.returnObservations, 128);
  near(hole.maxDrawdown, Math.min(...at(HOLE).map((o, i, all) => o.price / Math.max(...all.slice(0, i + 1).map(x => x.price)) - 1)));
  const said = r.warnings.filter(w => /annualized return, volatility and Sharpe ratio/.test(w));
  assert.deepEqual(said, ["HOLE: annualized return, volatility and Sharpe ratio are left out. They assume a price for every trading day, but 131 of the 260 weekdays from 2025-11-25 to 2026-11-23 have none (nothing between 2026-02-27 and 2026-09-01). Total return and drawdown describe the prices there are."]);
  assert.deepEqual(r.notes, said);
});

test("the metrics file says why a figure is empty, and is unchanged when none is", () => {
  const rows = histories => {
    const r = A.runComparison(histories);
    return buildCsvRows("metrics", { ...r, tickers: Object.keys(histories), series: Object.values(histories), basis: "close", warnings: r.warnings, provenance: [] });
  };
  const withHole = rows({ FULL: series("FULL", at(YEAR)), HOLE: series("HOLE", at(HOLE)) });
  assert.deepEqual(withHole[2].slice(4, 9).map(v => v === null), [false, true, true, true, false], "total return and drawdown stay");
  const notes = withHole.filter(r => r[0] === "Note");
  assert.equal(notes.length, 1);
  assert.match(notes[0][1], /^HOLE: annualized return, volatility and Sharpe ratio are left out/);
  assert.ok(!rows({ FULL: series("FULL", at(YEAR)) }).some(r => r[0] === "Note"));
});

test("one missing week in a year leaves the figures, marked as approximate, with the dates", () => {
  const r = A.runComparison({ X: series("X", at(without(YEAR, ["2026-05-04", "2026-05-08"]))) });
  const [m] = r.metrics;
  near(m.annualizedReturn, Math.exp(Math.log(price(259) / price(0)) / 254 * 252) - 1);
  assert.deepEqual([m.shortSample, m.approximate, m.uneven], [false, true, false]);
  assert.deepEqual(r.notes, ["X: it has no prices between 2026-05-01 and 2026-05-11, so its annualized return, volatility and Sharpe ratio are only approximate."]);
});

test("prices on other days than a trading day each are named for what they are", () => {
  const thrice = days("2025-11-24", "2026-11-23", x => [1, 4].includes(x.getUTCDay()));
  const [m] = A.runComparison({ T: series("T", at(thrice, thrice)) }).metrics;
  assert.deepEqual([m.annualizedReturn, m.annualizedVolatility, m.uneven], [null, null, true]);
  const every = days("2025-11-24", "2026-11-22", () => true);
  const r = A.runComparison({ C: series("C", at(every, every)) });
  assert.equal(r.metrics[0].annualizedReturn, null);
  assert.deepEqual(r.notes, ["C: annualized return, volatility and Sharpe ratio are left out. They assume one price per trading day, but 104 of its 364 prices are on extra days (weekends). Total return and drawdown describe the prices there are."]);
  assert.match(spacingNote("W", spacingOf(pairs(days("2026-01-05", "2026-12-24", x => [1, 4].includes(x.getUTCDay()))), "weekly")), /They assume one price per week, but 51 of its 102 prices share a week with the one before/);
  assert.equal(spacingNote("X", spacingOf(pairs(YEAR))), null);
});

test("beta stays; alpha is annualized only over intervals of one period", () => {
  const half = i => 40 * Math.sqrt(price(i));  // half of every log return: beta 0.5, alpha 0
  const both = A.runComparison({ Y: series("Y", at(HOLE, YEAR, half)), X: series("X", at(HOLE)) });
  let r = A.regression(both.returns.Y, both.returns.X, 0, 252);
  near(r.beta, 0.5, 1e-9);
  assert.deepEqual([r.n, r.alphaAnnualized], [128, null], "the two share the six-month interval");
  const one = A.runComparison({ Y: series("Y", at(YEAR, YEAR, half)), X: series("X", at(HOLE)) });
  r = A.regression(one.returns.Y, one.returns.X, 0, 252);
  near(r.beta, 0.5, 1e-9);
  assert.equal(r.n, 127, "the complete series has no six-month interval to pair");
  assert.ok(Math.abs(r.alphaAnnualized) < 1e-9 && r.alphaAnnualized !== null);
});

test("a period that prices do not reach is called partial at both ends", () => {
  const now = d("2026-11-24"), range = A.resolveHorizon("1Y", now);
  const said = (list, extra) => A.prepareHistory(series("X", at(list, list), extra), "1Y", range, now).warnings;
  assert.deepEqual(said(days("2025-11-24", "2026-11-23")), []);
  assert.deepEqual(said(days("2026-02-02", "2026-11-23")), ["X: requested history is only partially available (first price 2026-02-02)."]);
  assert.deepEqual(said(days("2025-11-24", "2026-03-31")), ["X: requested history is only partially available (last price 2026-03-31)."]);
  assert.deepEqual(said(days("2026-02-02", "2026-03-31")), ["X: requested history is only partially available (first price 2026-02-02, last price 2026-03-31)."]);
  const fridays = days("2025-11-28", "2026-11-20", x => x.getUTCDay() === 5);
  assert.deepEqual(said(fridays, { frequency: "weekly" }), []);
  assert.deepEqual(said(fridays.slice(0, -1), { frequency: "weekly" }), [], "on a Tuesday last week's price may still be on its way, as for up to four days of daily prices");
  assert.deepEqual(said(fridays.slice(0, -2), { frequency: "weekly" }), ["X: requested history is only partially available (last price 2026-11-06)."]);
});

/* ------------------------------------------------ one price basis */
const file = (rows, header = "Date,Close,Adj Close,Currency") => parsePriceCsv(`${header}\n${rows.map(r => r.join(",")).join("\n")}\n`, "X.csv").histories.X;
const rowsOf = (list, adjusted, close = () => true) => list.map((day, i) => [day, close(i) ? price(i) : "", adjusted(i) ? price(i) * 0.98 : "", "USD"]);

test("three adjusted closes in 210 rows: what is left out is said, and nothing is annualized", () => {
  const list = YEAR.slice(50);
  const h = file(rowsOf(list, i => [0, 120, 209].includes(i)));
  const chosen = selectBasis(h, "adjusted");
  assert.deepEqual([chosen.priceBasis, chosen.observations.length], ["adjusted_close", 3]);
  assert.equal(chosen.warning, `X: 207 of its 210 prices in this period have no adjusted close (${list.slice(1, 6).join(", ")}, …). They are left out and nothing is filled in; choose "Close" as the price basis to use them.`);
  const [m] = A.runComparison({ X: series("X", chosen.observations, { priceBasis: "adjusted_close" }) }).metrics;
  near(m.totalReturn, price(209) / price(0) - 1);
  assert.deepEqual([m.annualizedReturn, m.annualizedVolatility, m.sharpe], [null, null, null], "it was 2,592,226% in the audit's case");
  const plain = selectBasis(h, "close");
  assert.deepEqual([plain.priceBasis, plain.observations.length, plain.warning], ["close", 210, null]);
});

test("the basis is chosen for the period compared, and never mixed inside it", () => {
  const list = days("2023-11-01", "2026-11-23");
  const old = file(rowsOf(list, i => list[i] < "2025-01-01"));
  let chosen = selectBasis(old, "adjusted", { since: d("2025-11-24") });
  assert.equal(chosen.priceBasis, "close", "none of the prices compared has an adjusted close");
  assert.match(chosen.warning, /returned no adjusted closes; unadjusted closes/);
  chosen = selectBasis(old, "adjusted", { since: d("2023-11-24") });
  assert.equal(chosen.priceBasis, "adjusted_close");
  assert.match(chosen.warning, /^X: 494 of its 782 prices in this period have no adjusted close \(2025-01-01, /);
  assert.ok(chosen.observations.every(o => old.observations.find(x => x.date === o.date).adjClose === o.price), "every price is an adjusted close");
  assert.equal(selectBasis(file(rowsOf(list, () => true)), "adjusted").warning, null);
});

test("a kind of price a file does not have is not replaced silently", () => {
  const list = YEAR.slice(0, 100);
  const adjustedOnly = file(rowsOf(list, () => true).map(r => [r[0], r[2], r[3]]), "Date,Adj Close,Currency");
  assert.throws(() => selectBasis(adjustedOnly, "close"), /X: it has adjusted closes only. Choose "Adjusted close" as the price basis/);
  assert.equal(selectBasis(adjustedOnly, "adjusted").observations.length, 100);
  const some = selectBasis(file(rowsOf(list, () => true, i => i !== 7)), "close");
  assert.deepEqual([some.priceBasis, some.observations.length], ["close", 99]);
  assert.equal(some.warning, `X: 1 of its 100 prices in this period has no plain close (${list[7]}). It is left out and nothing is filled in; choose "Adjusted close" as the price basis to use it.`);
});
