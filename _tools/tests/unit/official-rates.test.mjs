// Official exchange rates: what is saved in the browser, and that one plan uses one bank
// (MDW-03, MDW-04, TSTB-04). Which rate each bank's answer gives is in ../test_fx_latest.py,
// for the browser and the desktop together. Expected values worked out by hand.
import test from "node:test";
import assert from "node:assert/strict";
import { createFxService } from "../../../assets/js/market-data/fx.js";
import { createOfficialRates } from "../../../assets/js/portfolio-rebalancer/official-rates.js";
import { fxQuote } from "../../../assets/js/portfolio-rebalancer/engine.js";
import * as F from "./fixtures.mjs";

const HOUR = 3600000;
const DAY = "2026-11-16";
const BOC = { USD: 1.405, GBP: 1.8477, INR: 0.0158, TWD: 0.0432 };
const ECB = { CAD: 1.6309, USD: 1.156, GBP: 0.8827, INR: 102.5, DKK: 7.46 }; // units per euro
const near = (a, b, what) => assert.ok(Math.abs(a - b) <= 1e-12 * Math.max(1, Math.abs(b)), `${what}: ${a} is not ${b}`);

// Both banks behind one fetch; `bank.boc` and `bank.ecb` are the HTTP status each answers with,
// `bank.day` the date of the fixings, `bank.now` the clock; `bank.first` holds the statuses of
// the Bank of Canada's first answers.
function market() {
  const bank = { boc: 200, ecb: 200, first: [], day: DAY, now: Date.parse("2026-11-17T15:00:00Z") };
  const fetchImpl = F.stubFetch(url => {
    if (url.hostname === "www.bankofcanada.ca") {
      const series = url.pathname.split("/").at(-2).split(",");
      const status = bank.first.shift() ?? bank.boc;
      return status === 200 ? F.response(200, F.bocJson([{ d: bank.day, ...Object.fromEntries(series.map(s => [s, BOC[s.slice(2, 5)]])) }], series)) : F.response(status, "no");
    }
    assert.equal(url.hostname, "data-api.ecb.europa.eu");
    const codes = url.pathname.split("/").at(-1).split(".")[1].split("+");
    return bank.ecb === 200 ? F.response(200, F.ecbCsv(codes.map(c => [c, bank.day, ECB[c]]))) : F.response(bank.ecb, "no");
  });
  const storage = F.memory();
  return { bank, calls: fetchImpl.calls, storage, fx: createFxService({ fetchImpl, storage, now: () => bank.now }) };
}
const banks = rates => [...new Set(Object.entries(rates).filter(([c]) => c !== "CAD").map(([, r]) => r.label.split(",")[0]))];

/* ---------------- what the service saves ---------------- */
test("saved rates belong to the currencies they were asked for (TSTB-04)", async () => {
  const { fx, calls } = market();
  const usd = await fx.latest(["USD"]);
  const gbp = await fx.latest(["GBP"]);
  assert.deepEqual([Object.keys(usd.cadPer), Object.keys(gbp.cadPer)], [["CAD", "USD"], ["CAD", "GBP"]]);
  assert.deepEqual([usd.cadPer.USD.cadPer, gbp.cadPer.GBP.cadPer, gbp.cached], [1.405, 1.8477, false]);
  assert.equal(calls.length, 2);
  assert.equal((await fx.latest(["USD"])).cached, true, "the same currencies again: the saved copy");
  const range = ["2026-11-01", "2026-11-17"];
  const first = await fx.history(["USD"], ...range);
  const second = await fx.history(["GBP"], ...range);
  assert.deepEqual([first.series.USD, second.series.GBP], [[{ date: DAY, cadPer: 1.405 }], [{ date: DAY, cadPer: 1.8477 }]]);
  assert.equal(second.series.USD, undefined);
  assert.equal(calls.length, 4);
  assert.equal((await fx.history(["USD"], "2026-11-02", "2026-11-17")).cached, false, "and to their own period");
});

test("an answer without one of the currencies is not saved: the next request can find it", async () => {
  const { fx, bank, calls } = market();
  bank.boc = 404;
  const without = await fx.latest(["USD", "TWD"]);
  assert.deepEqual([Object.keys(without.cadPer).sort(), Object.keys(without.missing)], [["CAD", "USD"], ["TWD"]]);
  assert.match(without.missing.TWD, /Bank of Canada: .*European Central Bank: does not publish TWD/);
  bank.boc = 200;
  const complete = await fx.latest(["USD", "TWD"]);
  assert.deepEqual([complete.cadPer.TWD.cadPer, complete.provider, complete.missing], [0.0432, "Bank of Canada", {}]);
  // A currency no bank publishes will not appear within the hour: that answer is saved.
  await fx.latest(["USD", "AED"]);
  const sent = calls.length;
  assert.equal((await fx.latest(["USD", "AED"])).cached, true);
  assert.equal(calls.length, sent);
});

test("a saved copy is used while the banks do not answer, but not once its fixings are too old (MDW-04)", async () => {
  const { fx, bank } = market();
  await fx.latest(["USD"]);
  bank.boc = bank.ecb = 404;
  bank.now += 5 * 24 * HOUR; // 22 November: the fixing of the 16th is six days old
  const saved = await fx.latest(["USD"]);
  assert.deepEqual([saved.stale, saved.cadPer.USD.date], [true, DAY]);
  bank.now += 1.9 * 24 * HOUR; // 24 November: the copy is 6.9 days old, its fixing eight
  await assert.rejects(fx.latest(["USD"]), e => e.kind === "unavailable");
});

/* ---------------- the rates of one plan ---------------- */
test("a currency added later never puts a second bank into the plan (MDW-03)", async () => {
  const { fx, bank } = market();
  const official = createOfficialRates(fx);
  bank.boc = 404; // only the first request fails
  assert.equal(await official.ensure(["USD"]), true);
  assert.deepEqual(banks(official.rates), ["European Central Bank"]);
  bank.boc = 200;
  assert.equal(await official.ensure(["GBP"]), true);
  assert.deepEqual(banks(official.rates), ["Bank of Canada"], "every rate comes from the new answer");
  near(fxQuote(official.rates, {}, "GBP", "USD").rate, 1.8477 / 1.405, "USD per GBP from one bank");
  assert.equal(fxQuote(official.rates, {}, "GBP", "USD").label, `Bank of Canada, ${DAY}`);
  assert.match(official.note(), /Bank of Canada/);
  assert.doesNotMatch(official.note(), /European Central Bank/);
});

test("a currency only the ECB publishes moves the whole plan to the ECB, and the note follows", async () => {
  const { fx } = market();
  const official = createOfficialRates(fx);
  await official.ensure(["USD", "GBP"]);
  await official.ensure(["DKK"]);
  assert.deepEqual(banks(official.rates), ["European Central Bank"]);
  near(fxQuote(official.rates, {}, "DKK", "USD").rate, 1.156 / 7.46, "USD per DKK"); // the CAD leg cancels
  assert.match(official.note(), /European Central Bank/);
  assert.doesNotMatch(official.note(), /Bank of Canada/);
});

test("when no bank has every currency, two are used and both the rates and the note say so", async () => {
  const { fx } = market();
  const official = createOfficialRates(fx);
  await official.ensure(["USD", "TWD"]);
  await official.ensure(["DKK"]);
  assert.deepEqual(banks(official.rates).sort(), ["Bank of Canada", "European Central Bank"]);
  assert.equal(fxQuote(official.rates, {}, "DKK", "USD").label, `DKK: European Central Bank, ${DAY}; USD: Bank of Canada, ${DAY}`);
  assert.match(official.note(), /Rates of both banks are in use/);
});

test("a currency without a rate is named; the rates already loaded stay", async () => {
  const { fx, bank } = market();
  const official = createOfficialRates(fx);
  await official.ensure(["USD"]);
  assert.equal(await official.ensure(["AED"]), false);
  assert.deepEqual(Object.keys(official.rates).sort(), ["CAD", "USD"]);
  assert.match(official.note(), /No official rate for AED/);
  bank.boc = bank.ecb = 404;
  assert.equal(await official.ensure(["GBP"]), false);
  assert.equal(official.rates.USD.cadPer, 1.405);
  assert.match(official.note(), /unavailable right now.*The rates loaded before stay in use/);
  bank.boc = 404; bank.ecb = 200; // TWD needs the Bank of Canada; USD now comes from the ECB
  assert.equal(await official.ensure(["TWD", "GBP"]), false);
  assert.deepEqual([banks(official.rates), official.rates.TWD], [["European Central Bank"], undefined]);
});

test("a rate the new answer lacks is kept, and the note says that two banks are in use", async () => {
  const { fx, bank } = market();
  const official = createOfficialRates(fx);
  await official.ensure(["USD", "TWD"]);
  bank.boc = 404;
  assert.equal(await official.ensure(["GBP"]), true);
  assert.deepEqual([official.rates.TWD.label, official.rates.USD.label, official.rates.GBP.label], [`Bank of Canada, ${DAY}`, `European Central Bank, ${DAY}`, `European Central Bank, ${DAY}`]);
  assert.match(official.note(), /Rates of both banks are in use/);
});

test("requests made at the same time are answered in turn and end with one bank", async () => {
  const { fx, bank, calls } = market();
  const official = createOfficialRates(fx);
  bank.first = [404];
  assert.deepEqual(await Promise.all([["USD"], ["USD"], ["GBP"]].map(codes => official.ensure(codes))), [true, true, true]);
  assert.deepEqual(banks(official.rates), ["Bank of Canada"]);
  assert.equal(calls.length, 3, "USD at both banks once for both callers, then USD and GBP together");
  assert.equal(await official.ensure(["USD", "GBP", "CAD"]), true);
  assert.equal(calls.length, 3, "nothing is missing: no request");
});

test("reloading asks the banks again for every currency, past the saved copy", async () => {
  const { fx, bank, calls } = market();
  const official = createOfficialRates(fx);
  await official.ensure(["USD", "GBP"]);
  bank.day = "2026-11-17";
  assert.equal(await official.ensure([], { force: true }), true);
  assert.equal(calls.length, 2);
  assert.deepEqual([official.rates.USD.label, official.rates.GBP.label], ["Bank of Canada, 2026-11-17", "Bank of Canada, 2026-11-17"]);
  assert.equal(await official.ensure(["AED"], { force: true }), true, "an answer arrived, although no bank publishes AED");
  bank.boc = bank.ecb = 404;
  await official.ensure(["GBP", "USD"], { force: true });
  assert.equal(official.rates.USD.label, "Bank of Canada, 2026-11-17 (saved copy; refresh failed)");
  assert.equal(await createOfficialRates(fx).ensure(["JPY"], { force: true }), false);
});
