// Where a comparison window starts (SW-05). A return is measured from the close before the window
// begins, as published one-year and year-to-date returns are: the last close on or before the
// start day, 31 December for YTD. It does not depend on the time of day, and six months of prices
// are not "less than six months". Dates here are written out by hand or come from the calendar.
import test from "node:test";
import assert from "node:assert/strict";
import * as A from "../../../assets/js/stock-dashboard/analytics.js";
import { selectBasis } from "../../../assets/js/market-data/contract.js";
import { historyBucket, HISTORY_BUCKETS } from "../../../assets/js/market-data/keyless.js";

const DAY = 86400000;
const d = s => new Date(`${s}T00:00:00Z`);
const iso = date => new Date(date).toISOString().slice(0, 10);
const days = (first, last, keep = x => ![0, 6].includes(x.getUTCDay())) => {
  const out = [];
  for (let t = d(first).getTime(); t <= d(last).getTime(); t += DAY) if (keep(new Date(t))) out.push(iso(t));
  return out;
};
// New York: weekdays without these holidays, which are the ones near the starts used below.
const CLOSED = ["2023-01-02", "2024-01-01", "2025-01-01", "2025-11-27", "2025-12-25", "2026-01-01", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"];
const SESSIONS = days("2020-01-02", "2026-12-31").filter(day => !CLOSED.includes(day));
const priceOf = day => 100 + (d(day).getTime() / DAY) % 97 + 20 * Math.sin(d(day).getTime() / DAY / 40);
const series = (list, extra = {}) => ({ ticker: "X", mic: "XNYS", currency: "USD", priceBasis: "adjusted_close", frequency: "daily", observations: list.map(day => ({ date: d(day), price: priceOf(day) })), ...extra });
// What a source has at `now`: nothing from later days.
const window = (list, horizon, now, extra) => A.prepareHistory(series(list.filter(day => day <= now.slice(0, 10)), extra), horizon, A.resolveHorizon(horizon, new Date(now)), new Date(now));
const metric = prepared => A.runComparison({ X: prepared }).metrics[0];
const near = (actual, expected, tolerance = 1e-12) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not ${expected}`);

const STARTS = { "1M": "2026-10-23", "3M": "2026-08-24", "6M": "2026-05-22", "9M": "2026-02-24", YTD: "2025-12-31", "1Y": "2025-11-24", "3Y": "2023-11-24", "5Y": "2021-11-24" };

test("a window starts with the last close on or before its start day, at any time of the day", () => {
  for (const [horizon, first] of Object.entries(STARTS)) {
    for (const time of ["00:00:00.000", "00:00:01.000", "15:00:00.000", "23:59:59.999"]) {
      const m = metric(window(SESSIONS, horizon, `2026-11-24T${time}Z`));
      assert.deepEqual([m.actualStart, m.actualEnd], [first, "2026-11-23"], `${horizon} at ${time}`);
      near(m.totalReturn, priceOf("2026-11-23") / priceOf(first) - 1);
      assert.equal(m.returnObservations, SESSIONS.filter(day => day > first && day <= "2026-11-23").length);
    }
  }
});

test("the range shown is made of days: a year ago, six months ago, the end of last year", () => {
  const shown = horizon => { const r = A.resolveHorizon(horizon, new Date("2026-11-24T15:30:20.500Z")); return [r.start.toISOString(), r.end.toISOString()]; };
  assert.deepEqual(shown("1Y"), ["2025-11-24T00:00:00.000Z", "2026-11-24T15:30:20.500Z"]);
  assert.equal(shown("6M")[0], "2026-05-24T00:00:00.000Z", "a Sunday: the close of Friday the 22nd is used");
  assert.equal(shown("YTD")[0], "2025-12-31T00:00:00.000Z");
  assert.equal(iso(A.resolveHorizon("6M", new Date("2026-08-31T23:00:00Z")).start), "2026-02-28");
});

test("year to date is measured from the last close of the year before", () => {
  // 2 January 2026 is a Friday. Its own return belongs to 2026.
  assert.match(window(SESSIONS, "YTD", "2026-01-02T20:00:00Z").reason, /fewer than two completed sessions in the YTD window; its latest price is from 2025-12-31/);
  const first = metric(window(SESSIONS, "YTD", "2026-01-05T12:00:00Z"));
  assert.deepEqual([first.actualStart, first.actualEnd, first.returnObservations], ["2025-12-31", "2026-01-02", 1]);
  near(first.totalReturn, priceOf("2026-01-02") / priceOf("2025-12-31") - 1);
});

test("a year has 52 weekly and 12 monthly returns", () => {
  const fridays = days("2024-01-05", "2026-11-20", x => x.getUTCDay() === 5);
  const weekly = metric(window(fridays, "1Y", "2026-11-24T15:00:00Z", { frequency: "weekly" }));
  assert.deepEqual([weekly.actualStart, weekly.actualEnd, weekly.returnObservations], ["2025-11-21", "2026-11-20", 52]);
  const monthEnds = days("2024-01-01", "2026-10-31", x => new Date(x.getTime() + DAY).getUTCDate() === 1);
  const monthly = metric(window(monthEnds, "1Y", "2026-11-24T15:00:00Z", { frequency: "monthly" }));
  assert.deepEqual([monthly.actualStart, monthly.actualEnd, monthly.returnObservations], ["2025-10-31", "2026-10-31", 12]);
});

test("without a close shortly before the start, the first one after it is used", () => {
  const now = "2026-11-24T15:00:00Z";
  // The source's prices begin after the start (Yahoo Finance's five years; a new listing).
  let r = window(SESSIONS.filter(day => day >= "2025-11-25"), "1Y", now);
  assert.deepEqual([iso(r.observations[0].date), r.warnings], ["2025-11-25", []]);
  // The last close before the start is five weekdays old: more than a closure of this exchange.
  const hole = (from, to) => SESSIONS.filter(day => day < from || day > to);
  r = window(hole("2025-11-18", "2025-11-24"), "1Y", now);
  assert.equal(iso(r.observations[0].date), "2025-11-25");
  r = window(hole("2025-11-19", "2025-11-24"), "1Y", now);
  assert.equal(iso(r.observations[0].date), "2025-11-18", "four weekdays without a price can be a closure");
  assert.equal(iso(window(hole("2025-11-14", "2025-11-24"), "1Y", now, { mic: "XSHG" }).observations[0].date), "2025-11-13", "seven in Shanghai");
  // A late first price is still said.
  r = window(SESSIONS.filter(day => day >= "2026-02-02"), "1Y", now);
  assert.deepEqual(r.warnings, ["X: requested history is only partially available (first price 2026-02-02)."]);
});

test("six months of prices are never called less than six months, and three months always are", () => {
  const marked = { daily: {}, weekly: {} };
  const fridays = days("2024-12-06", "2026-12-31", x => x.getUTCDay() === 5);
  for (const [frequency, list] of [["daily", SESSIONS.filter(day => day >= "2024-12-02")], ["weekly", fridays]]) {
    for (const horizon of ["3M", "6M", "9M", "1Y"]) {
      marked[frequency][horizon] = days("2026-01-01", "2026-12-31", () => true).filter(day => metric(window(list, horizon, `${day}T15:00:00Z`, { frequency })).shortSample).length;
    }
  }
  assert.deepEqual(marked, { daily: { "3M": 365, "6M": 0, "9M": 0, "1Y": 0 }, weekly: { "3M": 365, "6M": 0, "9M": 0, "1Y": 0 } });
  // It is the prices that count, not the horizon: a year asked for, five months there.
  const part = metric(window(SESSIONS.filter(day => day >= "2026-06-24"), "1Y", "2026-11-24T15:00:00Z"));
  assert.deepEqual([part.actualStart, part.shortSample, part.approximate], ["2026-06-24", true, true]);
  // Year to date: from the first of July on, the year-end close is six months old.
  assert.equal(metric(window(SESSIONS, "YTD", "2026-06-15T15:00:00Z")).shortSample, true);
  assert.equal(metric(window(SESSIONS, "YTD", "2026-07-01T15:00:00Z")).shortSample, false);
});

test("the close a window starts from counts for its price basis and its splits", () => {
  const range = A.resolveHorizon("1Y", new Date("2026-11-22T15:00:00Z")); // starts on Saturday 2025-11-22
  const list = SESSIONS.filter(day => day >= "2025-11-10" && day <= "2026-11-20");
  // Two for one on the first session after the start: the close of Friday the 21st is twice as high.
  const history = { symbol: "X", observations: list.map(day => ({ date: d(day), close: priceOf(day) * (day <= "2025-11-21" ? 2 : 1), adjClose: priceOf(day) })) };
  const since = A.windowStart(history.observations, "1Y", range);
  assert.equal(iso(since), "2025-11-21");
  assert.deepEqual(A.provenSplits(history, since), [{ previousDate: "2025-11-21", date: "2025-11-24", split: "2-for-1 split" }]);
  const plain = selectBasis(history, "close", { since });
  const prepared = A.prepareHistory(series([], { observations: plain.observations, priceBasis: "close", splits: A.provenSplits(history, since) }), "1Y", range, new Date("2026-11-22T15:00:00Z"));
  assert.match(A.runComparison({ X: prepared, REF: series(list, { ticker: "REF" }) }).excluded[0].reason, /2-for-1 split on 2025-11-24/);
  // Friday the 21st without an adjusted close: said, and Thursday the 20th is the last one there is.
  history.observations.find(o => iso(o.date) === "2025-11-21").adjClose = null;
  const adjusted = selectBasis(history, "adjusted", { since });
  assert.match(adjusted.warning, /1 of its \d+ prices in this period has no adjusted close \(2025-11-21\)/);
  assert.equal(iso(A.prepareHistory(series([], { observations: adjusted.observations }), "1Y", range, new Date("2026-11-22T15:00:00Z")).observations[0].date), "2025-11-20");
  assert.equal(A.windowStart(history.observations, "1D", range), range.start, "1D takes the two latest prices, whatever the start");
});

test("the Yahoo Finance request reaches the close before the start, except for five years", () => {
  const covers = Object.fromEntries(HISTORY_BUCKETS);
  for (const horizon of ["1M", "3M", "6M", "9M", "YTD", "1Y", "3Y"]) {
    for (const day of days("2024-01-01", "2028-12-31", () => true)) {
      const range = A.resolveHorizon(horizon, new Date(`${day}T23:59:00Z`));
      const needed = (d(day) - range.start) / DAY + 13; // seven closed weekdays and three weekends before the start
      assert.ok(covers[historyBucket(range)] >= needed, `${horizon} on ${day}: ${historyBucket(range)} for ${needed} days`);
    }
  }
  assert.equal(historyBucket(A.resolveHorizon("5Y", new Date("2026-11-24T15:00:00Z"))), "5y", "the longest there is");
  assert.equal(historyBucket(A.resolveHorizon("1D", new Date("2026-11-24T15:00:00Z"))), "1mo");
});
