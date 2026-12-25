// A 1D return is the return of one session (WSW-02): two prices with a session missing between
// them are not one, and two that are not the latest, or cannot be shown to be, are marked as such.
// The calendars here are the exchanges' own lists, written out by hand:
//   NYSE: nyse.com/trade/hours-calendars (2026 to 2028); 2018 to 2025 are the weekdays without a
//   closing value in FRED's S&P 500 series, less the two unscheduled closures named below.
//   TSX: tsx.com, trading calendar and TMX Group holiday operating schedules.
import test from "node:test";
import assert from "node:assert/strict";
import * as A from "../../../assets/js/stock-dashboard/analytics.js";
import { scheduledHoliday } from "../../../assets/js/market-data/holidays.js";
import { buildCsvRows, buildWorkbookSheets } from "../../../assets/js/stock-dashboard/export.js";

const DAY = 86400000;
const d = s => new Date(`${s}T00:00:00Z`);
const iso = date => date.toISOString().slice(0, 10);
const weekdays = (first, last) => {
  const out = [];
  for (let t = d(first).getTime(); t <= d(last).getTime(); t += DAY) if (![0, 6].includes(new Date(t).getUTCDay())) out.push(iso(new Date(t)));
  return out;
};
const series = (ticker, list, extra = {}) => ({ ticker, mic: "US", currency: "USD", priceBasis: "close", splitAdjusted: true, frequency: "daily", observations: list.map((day, i) => (Array.isArray(day) ? { date: d(day[0]), price: day[1] } : { date: d(day), price: 100 + i % 5 })), ...extra });
const oneDay = (list, now, extra) => A.prepareHistory(series(extra?.ticker || "TEST", list, extra), "1D", A.resolveHorizon("1D", new Date(now)), new Date(now));
const dates = prepared => prepared.observations.map(o => iso(o.date));
const without = (list, ...days) => { days.forEach(day => assert.ok(list.includes(day), day)); return list.filter(day => !days.includes(day)); };

const NYSE = {
  2018: "01-01 01-15 02-19 03-30 05-28 07-04 09-03 11-22 12-25", 2019: "01-01 01-21 02-18 04-19 05-27 07-04 09-02 11-28 12-25",
  2020: "01-01 01-20 02-17 04-10 05-25 07-03 09-07 11-26 12-25", 2021: "01-01 01-18 02-15 04-02 05-31 07-05 09-06 11-25 12-24",
  2022: "01-17 02-21 04-15 05-30 06-20 07-04 09-05 11-24 12-26", 2023: "01-02 01-16 02-20 04-07 05-29 06-19 07-04 09-04 11-23 12-25",
  2024: "01-01 01-15 02-19 03-29 05-27 06-19 07-04 09-02 11-28 12-25", 2025: "01-01 01-20 02-17 04-18 05-26 06-19 07-04 09-01 11-27 12-25",
  2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25", 2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
  2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
};
const TSX = { 2026: "01-01 02-16 04-03 05-18 07-01 08-03 09-07 10-12 12-25 12-28", 2027: "01-01 02-15 03-26 05-24 07-01 08-02 09-06 10-11 12-27 12-28" };

test("scheduled holidays are the exchanges' own, day by day", () => {
  for (const [lists, mics] of [[NYSE, ["US", "XNYS", "XNAS", "ARCX"]], [TSX, ["XTSE", "XTSX", "NEOE"]]]) {
    for (const [year, text] of Object.entries(lists)) {
      for (const mic of mics) assert.deepEqual(weekdays(`${year}-01-01`, `${year}-12-31`).filter(day => scheduledHoliday(mic, day)).join(" "), text.split(" ").map(md => `${year}-${md}`).join(" "), `${mic} ${year}`);
    }
  }
  // Closed for a day of mourning: no rule knows that, and none claims to.
  assert.deepEqual(["2018-12-05", "2025-01-09"].map(day => scheduledHoliday("US", day)), [false, false]);
  // Elsewhere the calendar is not known here, which is not the same as open.
  for (const mic of ["XTKS", "XSHG", "XLON", "XETR", null, undefined]) assert.equal(scheduledHoliday(mic, "2026-12-25"), null, String(mic));
});

test("the review's case: two prices three sessions apart are not a 1D return", () => {
  const r = oneDay([["2026-11-18", 100], ["2026-11-23", 110]], "2026-11-25T15:00:00Z");
  assert.deepEqual(dates(r), [], "it was shown as a 1D return of +10%");
  assert.equal(r.reason, "TEST: it has no price for 2026-11-19 and 2026-11-20, which are not scheduled holidays of its exchange, so 2026-11-18 to 2026-11-23 is more than one session. A 1D return needs two sessions in a row, so it is left out. Try again later, or choose another source or a longer horizon.");
});

test("one missing session is enough", () => {
  const r = oneDay(without(weekdays("2026-11-02", "2026-11-24"), "2026-11-23"), "2026-11-25T15:00:00Z");
  assert.match(r.reason, /^TEST: it has no price for 2026-11-23, which is not a scheduled holiday of its exchange, so 2026-11-20 to 2026-11-24 is more than one session\./);
  // A Tuesday after a Monday without a price, where Monday was a holiday in Toronto only.
  const days = without(weekdays("2026-08-03", "2026-10-13"), "2026-10-12");
  assert.equal(oneDay(days, "2026-10-14T15:00:00Z", { mic: "XTSE" }).reason, null);
  assert.match(oneDay(days, "2026-10-14T15:00:00Z", { mic: "US" }).reason, /no price for 2026-10-12, which is not a scheduled holiday/);
});

test("confirmed: weekends and scheduled holidays, with no word of doubt", () => {
  const holiday = (list, ...closed) => without(list, ...closed);
  for (const [name, list, now, expected, mic] of [
    ["Tuesday to Wednesday", weekdays("2026-11-02", "2026-11-18"), "2026-11-19T15:00:00Z", ["2026-11-17", "2026-11-18"], "US"],
    ["Friday to Monday", weekdays("2026-11-02", "2026-11-23"), "2026-11-24T15:00:00Z", ["2026-11-20", "2026-11-23"], "US"],
    ["on the Sunday", weekdays("2026-11-02", "2026-11-20"), "2026-11-22T12:00:00Z", ["2026-11-19", "2026-11-20"], "US"],
    ["on the Monday morning", weekdays("2026-11-02", "2026-11-20"), "2026-11-23T10:00:00Z", ["2026-11-19", "2026-11-20"], "US"],
    ["over Thanksgiving", holiday(weekdays("2026-11-02", "2026-11-27"), "2026-11-26"), "2026-11-28T12:00:00Z", ["2026-11-25", "2026-11-27"], "US"],
    ["on Good Friday", weekdays("2026-03-02", "2026-04-02"), "2026-04-04T12:00:00Z", ["2026-04-01", "2026-04-02"], "US"],
    ["over Good Friday", holiday(weekdays("2026-03-02", "2026-04-06"), "2026-04-03"), "2026-04-07T15:00:00Z", ["2026-04-02", "2026-04-06"], "XTSE"],
    ["over Christmas and Boxing Day in Toronto", holiday(weekdays("2026-12-01", "2026-12-29"), "2026-12-25", "2026-12-28"), "2026-12-30T15:00:00Z", ["2026-12-24", "2026-12-29"], "XTSE"],
    ["New Year's Day of 2028 is a Saturday: New York trades on the Friday and the Monday", weekdays("2027-12-27", "2028-01-03"), "2028-01-04T15:00:00Z", ["2027-12-31", "2028-01-03"], "US"],
    ["every day of the week", ["2026-11-19", "2026-11-20", "2026-11-21", "2026-11-22"], "2026-11-23T15:00:00Z", ["2026-11-21", "2026-11-22"], "US"],
  ]) {
    const r = oneDay(list, now, { mic });
    assert.deepEqual([dates(r), r.reason, r.warnings, r.session], [expected, null, [], { status: "confirmed", missing: [], note: null }], name);
  }
});

test("one session, but not the latest: kept and marked", () => {
  // Wednesday 25: Tuesday's price is not there, so this is Monday's return.
  const r = oneDay(weekdays("2026-11-02", "2026-11-23"), "2026-11-25T15:00:00Z");
  assert.deepEqual([dates(r), r.reason, r.session.status, r.session.missing], [["2026-11-20", "2026-11-23"], null, "not_latest", ["2026-11-24"]]);
  const text = "TEST: this 1D return is for 2026-11-20 to 2026-11-23, not for the latest session: there is no price yet for 2026-11-24, which is not a scheduled holiday of its exchange.";
  assert.deepEqual([r.session.note, r.warnings], [text, [text]]);
  // Four sessions behind is still said; more than any closure explains is left out as before.
  assert.deepEqual(oneDay(weekdays("2026-11-02", "2026-11-18"), "2026-11-25T15:00:00Z").session.missing, ["2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24"]);
  assert.match(oneDay(weekdays("2026-11-02", "2026-11-17"), "2026-11-25T15:00:00Z").reason, /^TEST: its latest price is from 2026-11-17\./);
});

test("an exchange whose holidays are not known here: kept, and said not to be confirmed", () => {
  // Tokyo was closed on Monday 2026-11-23 (Labour Thanksgiving Day). Nothing here knows that.
  const tokyo = oneDay(without(weekdays("2026-11-02", "2026-11-24"), "2026-11-23"), "2026-11-25T15:00:00Z", { mic: "XTKS", ticker: "7203.T" });
  assert.deepEqual([dates(tokyo), tokyo.reason, tokyo.session.status], [["2026-11-20", "2026-11-24"], null, "unconfirmed"]);
  assert.equal(tokyo.session.note, "7203.T: this 1D return (2026-11-20 to 2026-11-24) is not confirmed: there is no price for 2026-11-23, and this page does not know whether its exchange was closed then. It may cover more than one session.");
  // The same review case where the exchange is not known at all.
  const file = oneDay([["2026-11-18", 100], ["2026-11-23", 110]], "2026-11-25T15:00:00Z", { mic: null });
  assert.equal(file.session.note, "TEST: this 1D return (2026-11-18 to 2026-11-23) is not confirmed: there is no price for 2026-11-19, 2026-11-20 and 2026-11-24, and this page does not know whether its exchange was closed then. It may cover more than one session, or not be the latest one.");
  const late = oneDay(weekdays("2026-11-02", "2026-11-23"), "2026-11-25T15:00:00Z", { mic: "XLON" });
  assert.match(late.session.note, /no price for 2026-11-24, and .* closed then\. It may not be the latest one\.$/);
  // Shanghai's National Day week: a legitimate closure keeps its return, with the doubt said.
  const shanghai = oneDay([...weekdays("2023-09-01", "2023-09-28"), "2023-10-09"], "2023-10-10T03:00:00Z", { mic: "XSHG" });
  assert.deepEqual([dates(shanghai), shanghai.session.status, shanghai.session.missing.length], [["2023-09-28", "2023-10-09"], "unconfirmed", 6]);
});

test("the mark is in the results and in every export that shows the return", () => {
  const now = "2026-11-25T15:00:00Z";
  const good = oneDay(weekdays("2026-11-02", "2026-11-24"), now, { ticker: "GOOD" });
  const doubt = oneDay([["2026-11-18", 100], ["2026-11-23", 110]], now, { mic: null, ticker: "DOUBT" });
  const run = A.runComparison({ GOOD: good, DOUBT: doubt });
  const [g, m] = run.metrics;
  assert.deepEqual([g.session.status, g.note, m.session.status, m.note], ["confirmed", null, "unconfirmed", doubt.session.note]);
  assert.ok(Math.abs(m.totalReturn - 0.1) < 1e-12);
  assert.ok(run.warnings.includes(doubt.session.note) && run.notes.includes(doubt.session.note));
  const comparison = { tickers: ["GOOD", "DOUBT"], horizon: "1D", source: "Your CSV file", provenance: [], series: [good, doubt], basis: "close", frequency: "daily", requestedStart: "2026-11-15", requestedEnd: "2026-11-25", riskFree: 0, ...run };
  const csv = buildCsvRows("metrics", comparison);
  assert.ok(csv.some(row => row[0] === "Note" && row[1] === doubt.session.note), "metrics CSV");
  const prices = buildCsvRows("prices", comparison);
  assert.deepEqual(prices[0], ["Date", "Ticker", "Price", "Price basis", "Currency", "Source", "Native currency"], "the tables themselves are unchanged");
  const summary = buildWorkbookSheets({ comparison })[1].rows.map(r => r.cells || r);
  const at = summary.findIndex(r => r[0] === "DOUBT");
  assert.equal(summary[at][4], m.totalReturn);
  assert.ok(summary.slice(at).some(r => r[0] === "Note" && r[1] === doubt.session.note), "beside the figure in the workbook, not only on its first sheet");
});

test("one security left out changes nothing for the others", () => {
  const now = "2026-11-25T15:00:00Z";
  const good = { A: oneDay(weekdays("2026-11-02", "2026-11-24"), now, { ticker: "A" }), B: oneDay(weekdays("2026-11-03", "2026-11-24"), now, { ticker: "B" }) };
  const bad = oneDay([["2026-11-18", 100], ["2026-11-23", 110]], now);
  assert.ok(bad.reason);
  const run = A.runComparison(good);
  assert.deepEqual(run.metrics.map(m => [m.ticker, m.returnObservations, m.session.status]), [["A", 1, "confirmed"], ["B", 1, "confirmed"]]);
  assert.deepEqual([run.excluded, run.notes], [[], []]);
});

test("horizons other than 1D have no session to confirm", () => {
  const now = d("2026-11-25");
  const r = A.prepareHistory(series("X", weekdays("2026-01-02", "2026-11-24")), "3M", A.resolveHorizon("3M", now), now);
  assert.equal(r.session, undefined);
  assert.equal(A.runComparison({ X: r }).metrics[0].session, null);
});
