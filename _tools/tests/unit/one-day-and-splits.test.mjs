// The 1D horizon compares the latest sessions only (WSW-02), and a price move alone is not a
// split (SW-02). Calendars and splits here are written out by hand.
import test from "node:test";
import assert from "node:assert/strict";
import * as A from "../../../assets/js/stock-dashboard/analytics.js";
import { parsePriceCsv } from "../../../assets/js/market-data/price-import.js";
import { selectBasis } from "../../../assets/js/market-data/contract.js";
import { AV_ADJUSTMENT } from "../../../assets/js/market-data/providers/alphavantage.js";
import { ADJUSTMENT } from "../../../_services/market-data-gateway/src/yahoo-chart.js";

const DAY = 86400000;
const d = s => new Date(`${s}T00:00:00Z`);
const iso = date => date.toISOString().slice(0, 10);
const weekdays = (first, last) => {
  const out = [];
  for (let t = d(first).getTime(); t <= d(last).getTime(); t += DAY) if (![0, 6].includes(new Date(t).getUTCDay())) out.push(iso(new Date(t)));
  return out;
};
const series = (ticker, list, price = i => 100 + i % 5, extra = {}) => ({ ticker, currency: "USD", priceBasis: "close", frequency: "daily", observations: list.map((day, i) => ({ date: d(day), price: price(i) })), ...extra });
const oneDay = (list, now, extra) => A.prepareHistory(series("X", list, undefined, extra), "1D", A.resolveHorizon("1D", new Date(now)), new Date(now));
const dates = prepared => prepared.observations.map(o => iso(o.date));

/* ------------------------------------------------ 1D */
test("the original case: a price from 300 days ago is not a one-day return beside today's", () => {
  const now = "2026-11-24T15:00:00Z";
  const current = oneDay(weekdays("2026-01-02", "2026-11-23"), now);
  assert.deepEqual(dates(current), ["2026-11-20", "2026-11-23"]);
  assert.equal(current.reason, null);
  const old = oneDay(weekdays("2025-01-02", "2026-01-28"), now);
  assert.deepEqual(dates(old), [], "it was compared as a 1D return of the same day");
  assert.equal(old.reason, "X: its latest price is from 2026-01-28. A 1D return needs the two latest sessions, so it is left out.");
});

test("weekends, holidays and an exchange's long closures are not stale prices", () => {
  assert.deepEqual(dates(oneDay(weekdays("2026-11-02", "2026-11-20"), "2026-11-22T12:00:00Z")), ["2026-11-19", "2026-11-20"], "a Sunday");
  assert.deepEqual(dates(oneDay(weekdays("2026-11-02", "2026-11-20"), "2026-11-23T10:00:00Z")), ["2026-11-19", "2026-11-20"], "a Monday morning");
  const thanksgiving = weekdays("2026-11-02", "2026-11-27").filter(day => day !== "2026-11-26");
  assert.deepEqual(dates(oneDay(thanksgiving, "2026-11-28T12:00:00Z")), ["2026-11-25", "2026-11-27"], "the session before the holiday is the previous one");
  // Shanghai was closed from Friday 29 September to Friday 6 October 2023: on the Monday after,
  // eleven days after it, 28 September is still the latest session.
  const beforeNationalDay = weekdays("2023-09-01", "2023-09-28");
  assert.deepEqual(dates(oneDay(beforeNationalDay, "2023-10-09T03:00:00Z", { mic: "XSHG" })), ["2023-09-27", "2023-09-28"]);
  assert.match(oneDay(beforeNationalDay, "2023-10-09T03:00:00Z", { mic: "US" }).reason, /its latest price is from 2023-09-28/);
  assert.deepEqual(dates(oneDay([...beforeNationalDay, "2023-10-09"], "2023-10-10T03:00:00Z", { mic: "XSHG" })), ["2023-09-28", "2023-10-09"], "the first session after it");
});

test("two prices weeks apart are not one session apart", () => {
  const r = oneDay([...weekdays("2026-09-01", "2026-10-30"), "2026-11-23"], "2026-11-24T15:00:00Z");
  assert.deepEqual(dates(r), []);
  assert.equal(r.reason, "X: its two latest prices are from 2026-10-30 and 2026-11-23, too far apart for a 1D return, so it is left out.");
  assert.equal(oneDay(["2026-11-23"], "2026-11-24T15:00:00Z").reason, "X: fewer than two completed sessions in the 1D window.");
  assert.equal(A.prepareHistory(series("W", ["2026-11-13", "2026-11-20"], undefined, { frequency: "weekly" }), "1D", A.resolveHorizon("1D", d("2026-11-24")), d("2026-11-24")).reason, "W: the 1D horizon needs daily prices; this series is weekly.");
});

test("a longer window without two prices says when the last one was", () => {
  const now = d("2026-11-24");
  const r = A.prepareHistory(series("X", weekdays("2025-01-02", "2026-01-28")), "3M", A.resolveHorizon("3M", now), now);
  assert.equal(r.reason, "X: fewer than two completed sessions in the 3M window; its latest price is from 2026-01-28.");
});

test("1D returns of different days are never shown as one day's", () => {
  const now = "2026-11-24T15:00:00Z";
  const us = oneDay(weekdays("2026-11-02", "2026-11-23"), now), tokyo = { ...oneDay(weekdays("2026-11-02", "2026-11-20"), now), ticker: "7203.T" };
  assert.equal(A.sessionNote({ A: { ...us, ticker: "A" }, B: { ...us, ticker: "B" } }), null);
  assert.equal(A.sessionNote({ A: { ...us, ticker: "A" }, T: tokyo }), "The latest sessions are not the same, so these 1D returns are for different days: A 2026-11-20 to 2026-11-23; 7203.T 2026-11-19 to 2026-11-20.");
});

/* ------------------------------------------------ splits */
const drop = (at, factor) => i => (100 + 0.1 * i + (i % 3)) * (i >= at ? factor : 1);
const SESSIONS = weekdays("2026-01-05", "2026-11-23");
const compare = histories => A.runComparison({ REF: series("REF", SESSIONS, i => 50 + i % 7), ...histories });
const excluded = r => r.excluded.map(e => e.ticker);

test("closes the source has already adjusted for splits are not checked for one", () => {
  const crash = drop(105, 0.8); // -20% on one day, as after a profit warning
  const r = compare({ YAHOO: series("YAHOO", SESSIONS, crash, { splitAdjusted: true }), TRADED: series("TRADED", SESSIONS, crash, { splitAdjusted: false }), FILE: series("FILE", SESSIONS, crash) });
  assert.deepEqual(excluded(r), ["TRADED", "FILE"]);
  const [, yahoo] = r.metrics;
  assert.ok(Math.abs(yahoo.totalReturn - (crash(SESSIONS.length - 1) / crash(0) - 1)) < 1e-12);
  assert.match(r.excluded[0].reason, /^its unadjusted closes move by a split-like ratio \(-21\.4% on 2026-06-01, like a 5-for-4 split\); .* Use a longer horizon \(weekly adjusted closes\) or a CSV of adjusted prices\.$/);
  assert.match(r.excluded[1].reason, /^its closes move by a split-like ratio \(-21\.4% on 2026-06-01, like a 5-for-4 split\), and nothing says whether they are already adjusted for splits; .* If they are, name the column "Adj Close" in the file\.$/);
});

test("what a source says about its closes", () => {
  const says = close => A.closesSplitAdjusted({ adjustment: { close } });
  assert.equal(says(ADJUSTMENT.close), true, "Yahoo Finance, in the gateway's own words");
  assert.equal(says(AV_ADJUSTMENT.daily), false);
  assert.equal(says("Alpha Vantage weekly close: as traded (price return)."), false);
  assert.equal(says("Close as supplied in your file."), null);
  assert.equal(A.closesSplitAdjusted({}), null);
});

test("ordinary weekly and monthly moves are not splits", () => {
  const fridays = SESSIONS.filter(day => d(day).getUTCDay() === 5);
  for (const [frequency, list] of [["weekly", fridays], ["monthly", ["2025-10-31", "2025-11-28", "2025-12-31", "2026-01-30", "2026-02-27", "2026-03-31", "2026-04-30", "2026-05-29", "2026-06-30", "2026-07-31"]]]) {
    for (const factor of [0.8, 0.75, 2 / 3, 1.25, 1.5]) {
      const r = A.runComparison({ X: series("X", list, drop(5, factor), { frequency }), REF: series("REF", list, undefined, { frequency }) });
      assert.deepEqual([excluded(r), r.metrics.length], [[], 2], `${frequency} x ${factor}`);
    }
  }
});

// Closes as traded with a 2-for-1 split, and what an adjusting source gives beside them.
const split = (at, ratio) => ({ close: i => (100 + 0.1 * i) * (i >= at ? 1 / ratio : 1), adjusted: i => (100 + 0.1 * i) / ratio * (i >= 60 ? 1 : 0.995) }); // and a 0.5% dividend on day 60
const both = (list, { close, adjusted }, frequency = "daily") => ({ symbol: "X", frequency, currency: "USD", observations: list.map((day, i) => ({ date: d(day), close: close(i), adjClose: adjusted(i) })) });
const fromHistory = (h, basis, since = null) => { const chosen = selectBasis(h, basis, { since }); return { ticker: "X", currency: "USD", frequency: h.frequency, priceBasis: chosen.priceBasis, splits: A.provenSplits(h, since), splitAdjusted: A.closesSplitAdjusted(h), observations: chosen.observations.filter(o => !since || o.date >= since) }; };

test("where a series has both, its adjusted closes prove a split or rule it out", () => {
  const h = both(SESSIONS, split(105, 2));
  assert.deepEqual(A.provenSplits(h).map(s => [s.previousDate, s.date, s.split]), [["2026-05-29", "2026-06-01", "2-for-1 split"]]);
  let r = compare({ X: fromHistory(h, "close") });
  assert.deepEqual(excluded(r), ["X"]);
  assert.equal(r.excluded[0].reason, 'its adjusted closes show a 2-for-1 split on 2026-06-01 (or a payout of that size), for which its closes are not adjusted; its return, volatility and drawdown would be misstated. Choose "Adjusted close" as the price basis.');
  assert.deepEqual(excluded(compare({ X: fromHistory(h, "adjusted") })), [], "adjusted closes account for it");
  // The same halving in both columns is a fall in price, not a split.
  const fall = both(SESSIONS, { close: drop(105, 0.5), adjusted: i => drop(105, 0.5)(i) * 0.97 });
  assert.deepEqual(A.provenSplits(fall), []);
  assert.deepEqual(excluded(compare({ X: fromHistory(fall, "close") })), []);
  const reverse = both(SESSIONS, split(105, 0.1));
  assert.deepEqual(A.provenSplits(reverse).map(s => s.split), ["1-for-10 reverse split"]);
});

test("a large special dividend is not a split where the source says its closes are adjusted for splits", () => {
  // The price falls by the 20 paid out of 100, and only the adjusted closes make up for it: between
  // the two columns this looks exactly like a 5-for-4 split.
  const close = drop(105, 0.8);
  const paid = { ...both(SESSIONS, { close, adjusted: i => close(i) * (i >= 105 ? 1 : 0.8) }), adjustment: ADJUSTMENT };
  const r = compare({ X: fromHistory(paid, "close") });
  assert.deepEqual(excluded(r), [], "Yahoo Finance, in the gateway's own words");
  assert.ok(Math.abs(r.metrics.find(m => m.ticker === "X").totalReturn - (close(SESSIONS.length - 1) / close(0) - 1)) < 1e-12, "the price return, as the basis says");
  // As traded, or nothing known: a split and a payout look the same, so the text names both.
  for (const words of [AV_ADJUSTMENT.daily, "Close as supplied in your file."]) {
    const unknown = compare({ X: fromHistory({ ...paid, adjustment: { close: words } }, "close") });
    assert.deepEqual(excluded(unknown), ["X"]);
    assert.match(unknown.excluded[0].reason, /^its adjusted closes show a 5-for-4 split on 2026-06-01 \(or a payout of that size\), for which its closes are not adjusted;/);
  }
});

test("a weekly series with a real split is still left out, on the evidence of its adjusted closes", () => {
  const fridays = SESSIONS.filter(day => d(day).getUTCDay() === 5);
  const h = both(fridays, split(20, 10), "weekly");
  const r = A.runComparison({ X: fromHistory(h, "close"), REF: series("REF", fridays, undefined, { frequency: "weekly" }) });
  assert.deepEqual(excluded(r), ["X"]);
  assert.match(r.excluded[0].reason, /a 10-for-1 split on 2026-05-29/);
});

test("a split outside the period compared does not matter; missing adjusted closes prove nothing", () => {
  const h = both(SESSIONS, split(105, 2));
  assert.deepEqual(excluded(compare({ X: fromHistory(h, "close", d("2026-06-01")) })), [], "the first price compared is after it");
  assert.deepEqual(excluded(compare({ X: fromHistory(h, "close", d("2026-05-29")) })), ["X"]);
  const later = fromHistory(h, "close");
  later.observations = later.observations.filter(o => o.date >= d("2026-06-01"));
  assert.deepEqual(excluded(compare({ X: later })), []);
  h.observations[30].adjClose = null;
  assert.equal(A.provenSplits(h).length, 1, "a jump is still proof");
  const quiet = both(SESSIONS, { close: drop(500, 1), adjusted: drop(500, 1) });
  quiet.observations[30].adjClose = null;
  assert.equal(A.provenSplits(quiet), null, "no jump between the rest is not");
});

test("a fall across a hole in the prices is not a split on one day", () => {
  const hole = SESSIONS.filter(day => day < "2026-03-02" || day > "2026-08-31");
  const at = hole.indexOf("2026-09-01");
  const r = compare({ X: series("X", hole, i => (100 + i % 3) * (i >= at ? 0.5 : 1)) });
  assert.deepEqual(excluded(r), []);
  assert.ok(r.warnings.some(w => /^X: 1 unusually large one-period move \(2026-09-01 -50%\)/.test(w)), "it is still pointed out");
});

test("one excluded series changes nothing for the others", () => {
  const good = { A: series("A", SESSIONS, i => 80 + (i * 7) % 11), B: series("B", SESSIONS, i => 200 + (i * 5) % 13) };
  const alone = A.runComparison(good), withBad = A.runComparison({ ...good, BAD: series("BAD", SESSIONS, drop(105, 0.5)) });
  assert.deepEqual(excluded(withBad), ["BAD"]);
  assert.deepEqual([withBad.metrics, withBad.matrix, withBad.counts], [alone.metrics, alone.matrix, alone.counts]);
  // Nor is what remains called mixed because of the currency or price basis of the one left out.
  const foreign = A.runComparison({ ...good, BAD: series("BAD", SESSIONS, drop(105, 0.5), { currency: "CAD" }) });
  assert.deepEqual([foreign.excluded.length, foreign.mixedCurrencies, foreign.currencies, foreign.warnings.filter(w => /Mixed currencies/.test(w))], [1, false, ["USD"], []]);
  const adjusted = Object.fromEntries(Object.entries(good).map(([t, s]) => [t, { ...s, priceBasis: "adjusted_close" }]));
  const plain = A.runComparison({ ...adjusted, BAD: series("BAD", SESSIONS, drop(105, 0.5)) });
  assert.deepEqual([plain.excluded.length, plain.mixedBases, plain.warnings.filter(w => /not directly comparable/.test(w))], [1, false, []]);
  const all = A.runComparison({ BAD: series("BAD", SESSIONS, drop(105, 0.5)) });
  assert.deepEqual([all.metrics, all.excluded.length], [[], 1]);
});

test("a file whose closes are already adjusted for splits is included once its column says so", () => {
  const rows = SESSIONS.map((day, i) => `${day},${drop(105, 0.8)(i).toFixed(4)}`).join("\n");
  const use = header => { const h = parsePriceCsv(`${header}\n${rows}\n`, "X.csv").histories.X; return fromHistory(h, "adjusted"); };
  assert.deepEqual(excluded(compare({ X: use("Date,Close") })), ["X"]);
  assert.deepEqual(excluded(compare({ X: use("Date,Adj Close") })), []);
});
