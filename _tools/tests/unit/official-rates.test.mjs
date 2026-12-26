// Official exchange rates: what is saved in the browser, and that one plan uses one bank
// (MDW-03, MDW-04, TSTB-04), also right after the page was updated (P03-R1-02). Which rate each bank's
// answer gives is in ../test_fx_latest.py, for the browser and the desktop together. Expected
// values worked out by hand.
import test from "node:test";
import assert from "node:assert/strict";
import { createFxService } from "../../../assets/js/market-data/fx.js";
import { createOfficialRates } from "../../../assets/js/portfolio-rebalancer/official-rates.js";
import { fxQuote } from "../../../assets/js/portfolio-rebalancer/engine.js";
import * as F from "./fixtures.mjs";

const HOUR = 3600000;
const DAY = "2026-11-16";
const BOC = { USD: 1.405, GBP: 1.8477, INR: 0.0158, TWD: 0.0432 };
const [EARLIER, BEFORE] = ["2026-11-13", { USD: 1.399, GBP: 1.84, INR: 0.0157, TWD: 0.043 }];
const ECB = { CAD: 1.6309, USD: 1.156, GBP: 0.8827, INR: 102.5, DKK: 7.46 }; // units per euro
const near = (a, b, what) => assert.ok(Math.abs(a - b) <= 1e-12 * Math.max(1, Math.abs(b)), `${what}: ${a} is not ${b}`);

// Both banks behind one fetch; `bank.boc` and `bank.ecb` are the HTTP status each answers with,
// `bank.day` the date of the fixings, `bank.now` the clock; `bank.first` holds the statuses of
// the Bank of Canada's first answers. The currencies in `bank.late` have no fixing there on
// `bank.day`, only the one of EARLIER, a day on which the others have theirs too if `bank.common`.
function market() {
  const bank = { boc: 200, ecb: 200, first: [], day: DAY, late: [], common: true, now: Date.parse("2026-11-17T15:00:00Z") };
  const fetchImpl = F.stubFetch(url => {
    if (url.hostname === "www.bankofcanada.ca") {
      const series = url.pathname.split("/").at(-2).split(",");
      const status = bank.first.shift() ?? bank.boc;
      const row = (d, rates, has) => ({ d, ...Object.fromEntries(series.filter(s => has(s.slice(2, 5))).map(s => [s, rates[s.slice(2, 5)]])) });
      const late = code => bank.late.includes(code);
      return status === 200 ? F.response(200, F.bocJson([row(EARLIER, BEFORE, code => late(code) || bank.common), row(bank.day, BOC, code => !late(code))], series)) : F.response(status, "no");
    }
    assert.equal(url.hostname, "data-api.ecb.europa.eu");
    const codes = url.pathname.split("/").at(-1).split(".")[1].split("+");
    return bank.ecb === 200 ? F.response(200, F.ecbCsv(codes.map(c => [c, bank.day, ECB[c]]))) : F.response(bank.ecb, "no");
  });
  const storage = F.memory();
  const open = () => createFxService({ fetchImpl, storage, now: () => bank.now }); // the page opened (again)
  return { bank, calls: fetchImpl.calls, storage, open, fx: open() };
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
  assert.deepEqual([first.series.USD, second.series.GBP], [[{ date: EARLIER, cadPer: 1.399 }, { date: DAY, cadPer: 1.405 }], [{ date: EARLIER, cadPer: 1.84 }, { date: DAY, cadPer: 1.8477 }]]);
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

/* ---------------- what an earlier version of the page saved (P03-R1-02) ---------------- */
// An answer in the format of the published version (41cc0eb): of every currency its own last day.
// Nothing in it says whether the bank had a day with all of them, because nobody looked.
const savedBefore = (points, savedAt, provider = "Bank of Canada") => JSON.stringify({ savedAt, value: {
  cadPer: { CAD: { date: null, cadPer: 1 }, ...points }, provider, attribution: `Source: ${provider} daily average exchange rates (indicative, published once per business day).`,
  retrievedAt: new Date(savedAt).toISOString(), failures: [] } });
const TWO_DAYS = { GBP: { date: EARLIER, cadPer: 1.84 }, USD: { date: DAY, cadPer: 1.405 } };

test("after an update the first load asks the bank instead of using rates of two days saved before (P03-R1-02)", async () => {
  const { open, bank, calls, storage } = market();
  bank.late = ["GBP"];
  storage.setItem("md.fx.v1:latest:GBP,USD", savedBefore(TWO_DAYS, bank.now - 1000));
  const official = createOfficialRates(open());
  assert.equal(await official.ensure(["GBP", "USD"]), true);
  assert.equal(calls.length, 1, "the bank was asked");
  near(fxQuote(official.rates, {}, "GBP", "USD").rate, 1.84 / 1.399, "USD per GBP of the day that has both");
  assert.equal(fxQuote(official.rates, {}, "GBP", "USD").label, `Bank of Canada, ${EARLIER}`);
  assert.doesNotMatch(official.note(), /different days/);
  const first = official.rates;
  await official.ensure([], { force: true });
  assert.deepEqual(official.rates, first, "a reload has nothing to correct");
  const sent = calls.length;
  const again = createOfficialRates(open());
  assert.equal(await again.ensure(["USD", "GBP"]), true);
  assert.deepEqual([again.rates, again.note(), calls.length], [first, official.note(), sent], "opened again: the answer just saved, without a request");
});

test("no answer an earlier version saved is used, whatever is in it (P03-R1-02)", async () => {
  const on = (date, rate = 1.3) => ({ date, cadPer: rate });
  for (const [what, codes, points, provider] of [
    ["one day for all", ["GBP", "USD"], { GBP: on(DAY), USD: on(DAY) }],
    ["one currency", ["USD"], { USD: on(DAY) }],
    ["of the other bank", ["GBP", "USD"], { GBP: on(DAY), USD: on(DAY) }, "European Central Bank"],
    ["dated after today", ["GBP", "USD"], { GBP: on("2026-11-18"), USD: on("2026-11-18") }],
    ["fixings of eight days ago", ["GBP", "USD"], { GBP: on("2026-11-09"), USD: on("2026-11-09") }],
    ["without one of the currencies", ["GBP", "USD"], { USD: on(DAY) }],
  ]) {
    const { open, bank, calls, storage } = market();
    storage.setItem(`md.fx.v1:latest:${codes.join(",")}`, savedBefore(points, bank.now - 1000, provider));
    bank.boc = bank.ecb = 404;
    await assert.rejects(open().latest(codes), e => e.kind === "unavailable", `${what}: not while the banks do not answer`);
    bank.boc = 200;
    const sent = calls.length;
    const got = await open().latest(codes);
    assert.deepEqual([got.cached, calls.length - sent, got.provider, got.missing], [false, 1, "Bank of Canada", {}], what);
    assert.deepEqual(codes.map(c => got.cadPer[c]), codes.map(c => ({ date: DAY, cadPer: BOC[c], provider: "Bank of Canada" })), what);
  }
});

test("while no bank answers, only a copy made by the present rule is offered, and no search is claimed (P03-R1-02)", async () => {
  const { open, bank, storage } = market();
  bank.late = ["GBP"];
  bank.boc = bank.ecb = 404;
  storage.setItem("md.fx.v1:latest:GBP,USD", savedBefore(TWO_DAYS, bank.now - 2 * HOUR));
  const official = createOfficialRates(open());
  assert.equal(await official.ensure(["GBP", "USD"]), false);
  assert.deepEqual(Object.keys(official.rates), ["CAD"]);
  assert.match(official.note(), /unavailable right now/);
  assert.doesNotMatch(official.note(), /no recent day|different days/);
  bank.boc = 200;
  await open().latest(["GBP", "USD"]);
  bank.boc = 404;
  bank.now += 2 * HOUR;
  const later = createOfficialRates(open());
  assert.equal(await later.ensure(["GBP", "USD"]), true);
  assert.deepEqual([later.rates.GBP.label, later.rates.USD.label], Array(2).fill(`Bank of Canada, ${EARLIER} (saved copy; refresh failed)`));
});

test("rates of two days that the present rule had to use are saved and shown with their note again", async () => {
  const { open, bank, calls } = market();
  Object.assign(bank, { late: ["GBP"], common: false, ecb: 404 });
  const official = createOfficialRates(open());
  await official.ensure(["GBP", "USD"]);
  assert.match(official.note(), /of different days, because no recent day has them all/);
  const sent = calls.length;
  const again = createOfficialRates(open());
  await again.ensure(["GBP", "USD"]);
  assert.deepEqual([again.rates, again.note(), calls.length], [official.rates, official.note(), sent]);
});

test("a history an earlier version saved stays in use: its rule is the same (P03-R1-02)", async () => {
  const { open, bank, calls, storage } = market();
  const series = { USD: [{ date: EARLIER, cadPer: 1.399 }, { date: DAY, cadPer: 1.405 }] };
  const value = { series, provider: "Bank of Canada", attribution: "Source: Bank of Canada", retrievedAt: new Date(bank.now - HOUR).toISOString() };
  storage.setItem("md.fx.v1:history:USD:2026-11-01:2026-11-17", JSON.stringify({ savedAt: bank.now - HOUR, value }));
  const got = await open().history(["USD"], "2026-11-01", "2026-11-17");
  assert.deepEqual([got.cached, got.series, calls.length], [true, series, 0]);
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

test("all rates are of one day when the bank has a day with all of them", async () => {
  const { fx, bank } = market();
  const official = createOfficialRates(fx);
  bank.late = ["GBP"];
  assert.equal(await official.ensure(["USD", "GBP"]), true);
  assert.equal(fxQuote(official.rates, {}, "GBP", "USD").label, `Bank of Canada, ${EARLIER}`);
  near(fxQuote(official.rates, {}, "GBP", "USD").rate, 1.84 / 1.399, "USD per GBP on one day");
  assert.doesNotMatch(official.note(), /different days/);
});

test("rates of different days are used only when no day has them all, and the note says so", async () => {
  const { fx, bank } = market();
  const official = createOfficialRates(fx);
  Object.assign(bank, { late: ["GBP"], common: false });
  await official.ensure(["USD", "GBP"]);
  assert.deepEqual(banks(official.rates), ["European Central Bank"], "the ECB has them all on one day");
  bank.ecb = 404;
  assert.equal(await official.ensure([], { force: true }), true);
  assert.equal(fxQuote(official.rates, {}, "GBP", "USD").label, `GBP: Bank of Canada, ${EARLIER}; USD: Bank of Canada, ${DAY}`);
  assert.match(official.note(), /of different days/);
});

test("a rate loaded on a page left open is not used once its fixing is more than a week old", async () => {
  const { fx, bank } = market();
  const official = createOfficialRates(fx);
  await official.ensure(["USD", "GBP"]);
  bank.now = Date.parse("2026-11-23T23:00:00Z"); // seven days after the fixing
  assert.equal(fxQuote(official.rates, {}, "USD", "CAD").rate, 1.405);
  assert.doesNotMatch(official.note(), /more than a week old/);
  bank.now = Date.parse("2026-11-24T01:00:00Z"); // eight
  assert.deepEqual([fxQuote(official.rates, {}, "USD", "CAD"), Object.keys(official.rates)], [null, ["CAD"]]);
  assert.match(official.note(), /GBP, USD.* more than a week old/);
  bank.boc = bank.ecb = 404;
  assert.equal(await official.ensure(["USD"]), false);
  assert.deepEqual(Object.keys(official.rates), ["CAD"]);
  assert.doesNotMatch(official.note(), /stay in use/);
  Object.assign(bank, { boc: 200, day: "2026-11-23" });
  assert.equal(await official.ensure(["USD"]), true, "asked for again although it was loaded once");
  assert.deepEqual([official.rates.USD.label, official.rates.GBP.label], ["Bank of Canada, 2026-11-23", "Bank of Canada, 2026-11-23"], "with the others that were in use");
  assert.doesNotMatch(official.note(), /more than a week old/);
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
