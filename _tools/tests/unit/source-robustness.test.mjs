// Malformed, missing or passing answers in the browser's market-data layer (MDD-02 and MDD-10
// in the browser, MDW-05, MDW-06, MDW-07) and the transport rules that had no test (TSTB-03,
// TSTB-07, TSTB-08). The desktop half is ../test_market_data_robustness.py. Keys are made up.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createMarketData } from "../../../assets/js/market-data/index.js";
import { classifyFreshness } from "../../../assets/js/market-data/contract.js";
import { DataError } from "../../../assets/js/market-data/http.js";
import { planOf } from "../../../assets/js/market-data/catalog.js";
import * as S from "../../../assets/js/market-data/sources.js";
import { parseGlobalQuote, parseSeries } from "../../../assets/js/market-data/providers/alphavantage.js";
import { ADAPTERS } from "../../../assets/js/market-data/providers/quote-adapters.js";
import { fetchRecentCadRates } from "../../../assets/js/market-data/providers/boc.js";
import * as F from "./fixtures.mjs";

const REFERENCE = JSON.parse(fs.readFileSync(new URL("../../../assets/data/instruments.v1.json", import.meta.url), "utf8"));
const NOW = Date.parse("2026-11-03T15:00:00Z");
const DAY = 86400000;
const GATEWAY = "https://md.gateway.test";
const KEYS = { alphavantage: "AVKEY1234567", marketstack: "MSKEY1234567890ABCDEF", finnhub: "FHKEY1234567890ABCDEF" };
const HEALTH = JSON.stringify({ schema: "md-gateway.health.v1", status: "ok", keyless: { enabled: true, reason: null } });
const quoteBody = close => JSON.stringify({ data: [{ symbol: "AAPL", exchange: "XNAS", price_currency: "USD", close, date: "2026-11-02T00:00:00+0000" }] });

function make(handler, { keys = {}, gatewayUrl = "", ...opts } = {}) {
  const clock = { now: NOW };
  const calls = [];
  const fetchImpl = async raw => { const url = new URL(String(raw)); calls.push(url.hostname + url.pathname); return handler(url, calls); };
  const md = createMarketData({ local: F.memory(), session: F.memory(), fetchImpl, now: () => clock.now, sleep: async () => {}, minSpacingMs: 0, gatewayUrl, reference: REFERENCE, ...opts });
  for (const id of Object.keys(keys)) md.setKey(id, keys[id]);
  return { md, calls, clock };
}
const failure = async promise => { try { await promise; } catch (error) { return error; } return assert.fail("an error was expected"); };

/* ---------------- plan limits ---------------- */
test("a plan limit below one is one request, and an unusable limit is the plan's own (MDD-02)", () => {
  const own = planOf("finnhub", "paid").limits.perMinute;
  for (const [given, used] of [[0.5, 1], [1.9, 1], [75.5, 75], ["150", 150], [0, own], [-3, own], [1e12, own], [Infinity, own], [NaN, own], ["abc", own], [null, own]]) {
    const plan = planOf("finnhub", "paid", { limit: given });
    assert.equal(plan.limits.perMinute, used, `limit ${given}`);
    assert.ok(plan.pacing.minSpacingMs > 0 && plan.pacing.minSpacingMs <= 60000 && plan.pacing.perMinute >= 1, `spacing for ${given}: ${plan.pacing.minSpacingMs}`);
  }
  const { md } = make(() => F.response(500, ""), { keys: { finnhub: KEYS.finnhub } });
  assert.equal(md.setPlan("finnhub", "paid", { limit: 0.5 }).limits.perMinute, 1);
});

/* ---------------- Alpha Vantage ---------------- */
test("an Alpha Vantage answer for another symbol is not used (MDW-05)", async () => {
  const listing = { avSymbol: "VEQT.TRT", unitScale: 1 };
  const quote = said => JSON.parse(F.avGlobalQuote(said, 410, "2026-11-02"));
  const series = (said, kind) => JSON.parse(kind === "weekly" ? F.avWeekly(said, [["2026-10-30", 410, 409]]) : F.avDaily(said, [["2026-11-02", 410]]));
  for (const other of ["MSFT", "VEQT", "VEQT.LON"]) {
    assert.throws(() => parseGlobalQuote(quote(other), "VEQT.TO", listing), e => e.kind === "ambiguous" && e.definitive && e.message.includes(other) && e.message.includes("VEQT.TRT"));
    for (const kind of ["daily", "weekly"]) assert.throws(() => parseSeries(series(other, kind), "VEQT.TO", listing, kind), e => e.kind === "ambiguous");
  }
  for (const same of ["VEQT.TRT", "veqt.trt", " VEQT.TRT "]) assert.equal(parseGlobalQuote(quote(same), "VEQT.TO", listing).price, 410);
  assert.equal(parseGlobalQuote(quote("BRK-B"), "BRK.B", { avSymbol: "BRK.B" }).price, 410, "class shares with the other separator");
  const unnamed = quote("AAPL"); delete unnamed["Global Quote"]["01. symbol"];
  assert.equal(parseGlobalQuote(unnamed, "AAPL", { avSymbol: "AAPL" }).price, 410, "nothing contradicts the request");
  // Through the service: the next source is asked, and the answer is not kept as Apple's.
  const { md } = make(url => (url.hostname.includes("alphavantage") ? F.response(200, F.avGlobalQuote("MSFT", 410, "2026-11-02")) : F.response(200, quoteBody(190.5))), { keys: { alphavantage: KEYS.alphavantage, marketstack: KEYS.marketstack } });
  await md.ready();
  const q = await md.priceInstrument(md.resolve("AAPL"));
  assert.deepEqual([q.providerId, q.nativePriceMajorUnits, q.fallbackFrom.map(a => [a.providerId, a.kind])], ["marketstack", 190.5, [["alphavantage", "ambiguous"]]]);
});

test("a figure Alpha Vantage leaves out is missing, not 0 (MDW-07)", () => {
  const parse = fields => {
    const body = JSON.parse(F.avGlobalQuote("AAPL", 101.5, "2026-11-02"));
    for (const [name, value] of Object.entries(fields)) { if (value === undefined) delete body["Global Quote"][name]; else body["Global Quote"][name] = value; }
    const q = parseGlobalQuote(body, "AAPL", { avSymbol: "AAPL" });
    return [q.previousClose, q.dayHigh, q.dayLow, q.volume, q.changePercent];
  };
  const names = ["08. previous close", "03. high", "04. low", "06. volume", "10. change percent"];
  for (const blank of [undefined, "", "  ", null, "None", "-"]) assert.deepEqual(parse(Object.fromEntries(names.map(n => [n, blank]))), [null, null, null, null, null], `${blank}`);
  assert.deepEqual(parse({ "08. previous close": "0.0000", "03. high": "-1", "04. low": "0" }).slice(0, 3), [null, null, null], "a price is never 0 or less");
  assert.deepEqual(parse({ "06. volume": "0", "10. change percent": "0.0000%" }).slice(3), [0, 0], "no trade and no change are real answers");
  assert.deepEqual(parse({ "06. volume": "-5", "10. change percent": "-1.2500%", "08. previous close": "102.78" }), [102.78, 101.5 * 1.01, 101.5 * 0.99, null, -1.25]);
});

/* ---------------- a source that only pauses ---------------- */
test("while Yahoo Finance pauses and nothing else can be asked, the failure is temporary (MDW-06)", async () => {
  const { md, clock, calls } = make(url => (url.pathname === "/v1/health" ? F.response(200, HEALTH)
    : F.response(429, JSON.stringify({ schema: "md-gateway.error.v1", error: { code: "upstream_rate_limited", message: "x", retryAfterSeconds: 300 } }))), { gatewayUrl: GATEWAY });
  await md.ready();
  const early = await failure(md.priceInstrument(md.resolve("AAPL")));
  assert.deepEqual([early.kind, early.definitive, early.retryable], ["unavailable", false, true], "still being checked");
  await md.keyless.check();
  assert.equal((await failure(md.priceInstrument(md.resolve("AAPL")))).kind, "rate_limited");
  const sent = calls.length;
  for (const ask of [() => md.priceInstrument(md.resolve("MSFT")), () => md.snapshotBySources("MSFT", { start: new Date(NOW - 30 * DAY), end: new Date(NOW) })]) {
    const paused = await failure(ask());
    assert.deepEqual([paused.kind, paused.quotaScope, paused.definitive, paused.retryable], ["rate_limited", "minute", false, true]);
    assert.match(paused.message, /Yahoo Finance: paused after a rate limit/);
    assert.match(paused.hint, /try again in about 5 minutes/);
    assert.ok(paused.retryAfterMs > 4 * 60000 && paused.retryAfterMs <= 5 * 60000);
  }
  assert.equal(calls.length, sent, "nothing was sent during the pause");
  clock.now += 6 * 60000;
  await failure(md.priceInstrument(md.resolve("MSFT")));
  assert.equal(calls.length, sent + 1, "afterwards it is asked again");
});

test("a lasting reason stays final, and a used-up allowance is no reason to retry today", async () => {
  const none = make(() => assert.fail("no request"));
  await none.md.ready();
  const off = await failure(none.md.priceInstrument(none.md.resolve("AAPL")));
  assert.deepEqual([off.kind, off.definitive, off.retryable], ["not_configured", true, false]);
  const limited = make(() => F.response(429, JSON.stringify({ error: { code: "usage_limit_reached", message: "Your monthly usage limit has been reached." } })), { keys: { marketstack: KEYS.marketstack } });
  await limited.md.ready();
  await failure(limited.md.priceInstrument(limited.md.resolve("AAPL")));
  const later = await failure(limited.md.priceInstrument(limited.md.resolve("MSFT")));
  assert.deepEqual([later.kind, later.quotaScope, later.definitive, later.retryable], ["rate_limited", "monthly", false, false]);
  assert.match(later.hint, /until the month ends/);
  // A pause ends before a day does: it decides what to say.
  const pause = { kind: "rate_limited", quotaScope: "minute", retryAfterMs: 90000 };
  const gap = S.temporaryGap([{ id: "marketstack", code: "rate_limited", temporary: { kind: "rate_limited", quotaScope: "monthly", retryAfterMs: null } }, { id: "yahoo", code: "paused", temporary: pause }, { id: "finnhub", code: "no_key" }]);
  assert.deepEqual([gap.quotaScope, gap.hint], ["minute", "Wait and try again in about 2 minutes, or use your own price."]);
  assert.equal(S.temporaryGap([{ id: "finnhub", code: "no_key" }, { id: "yahoo", code: "off" }]), null);
});

test("\"Check again\" forgets a reported limit only after a good answer (MDD-10)", async () => {
  let answer = () => F.response(429, JSON.stringify({ error: { code: "usage_limit_reached", message: "Your monthly usage limit has been reached." } }));
  const { md } = make(() => answer(), { keys: { marketstack: KEYS.marketstack } });
  await md.ready();
  await failure(md.priceInstrument(md.resolve("AAPL")));
  const recorded = () => md.providerStatus("marketstack").limitRecord?.scope ?? null;
  for (const bad of [() => { throw new TypeError("offline"); }, () => F.response(503, "down"), () => F.response(200, "[]")]) {
    answer = bad;
    assert.equal((await md.checkAgain("marketstack")).ok, false);
    assert.equal(recorded(), "monthly", "nobody has said that the allowance is back");
  }
  answer = () => F.response(200, quoteBody(190.5));
  assert.equal((await md.checkAgain("marketstack")).ok, true);
  assert.equal(recorded(), null);
  assert.equal((await md.priceInstrument(md.resolve("AAPL"))).nativePriceMajorUnits, 190.5);
});

test("a price found by a fresh request replaces an earlier \"no data\" for the same listing", async () => {
  let body = JSON.stringify({ data: [] });
  const { md } = make(() => F.response(200, body), { keys: { marketstack: KEYS.marketstack } });
  await md.ready();
  const identity = md.resolve("AAPL");
  assert.equal((await failure(md.priceInstrument(identity))).kind, "not_found");
  body = quoteBody(190.5);
  assert.equal((await failure(md.priceInstrument(identity))).kind, "not_found", "remembered for an hour, so that no request is wasted");
  assert.equal((await md.priceInstrument(identity, { useCache: false })).nativePriceMajorUnits, 190.5);
  assert.equal((await md.priceInstrument(identity)).nativePriceMajorUnits, 190.5, "and stays found");
});

/* ---------------- answers that end or continue the search ---------------- */
test("an answer no other source may replace stops the list (TSTB-07)", async () => {
  const { md, calls } = make(url => (url.hostname === "finnhub.io" ? F.response(200, "x".repeat(5 * 1024 * 1024)) : F.response(200, quoteBody(190.5))), { keys: { finnhub: KEYS.finnhub, marketstack: KEYS.marketstack } });
  await md.ready();
  md.sources.move("finnhub", 0);
  const error = await failure(md.priceInstrument(md.resolve("AAPL")));
  assert.deepEqual([error.kind, calls], ["too_large", ["finnhub.io/api/v1/quote"]], "Marketstack is not asked");
  assert.deepEqual(error.attempts.map(a => a.providerId), ["finnhub"]);
});

test("a malformed answer sends the question to the next source (MDD-07)", async () => {
  const identity = { mic: "XNAS", venueName: "Nasdaq", timeZone: "America/New_York" };
  for (const t of [1793631600000, 1e300]) assert.throws(() => ADAPTERS.finnhub.parse(JSON.stringify({ c: 190.5, t }), { symbol: "AAPL", identity }), e => e instanceof DataError && e.kind === "invalid", `time ${t}`);
  for (const answer of ['{"c": 190.5, "t": 1793631600000}', "[1, 2]", "7", "null", '"later"', "<html></html>", "", '{"c": {"v": 1}, "t": 1}']) {
    const { md } = make(url => F.response(200, url.hostname === "finnhub.io" ? answer : quoteBody(190.5)), { keys: { finnhub: KEYS.finnhub, marketstack: KEYS.marketstack } });
    await md.ready();
    md.sources.move("finnhub", 0);
    const q = await md.priceInstrument(md.resolve("AAPL"));
    assert.deepEqual([q.providerId, q.nativePriceMajorUnits, q.fallbackFrom.map(a => a.providerId)], ["marketstack", 190.5, ["finnhub"]], answer);
  }
  for (const answer of ["[1, 2]", "null", '{"data": 5}', '{"data": [null, "AAPL"]}', '{"data": ["AAPL"], "error": null}']) assert.throws(() => ADAPTERS.marketstack.parse(answer, { symbol: "AAPL", identity }), e => e instanceof DataError, answer);
});

/* ---------------- how long a wait is ---------------- */
test("a wait given only in the Retry-After header is kept (TSTB-08)", async () => {
  // The gateway: a 429 without its JSON body, from a proxy in between.
  const { md } = make(url => (url.pathname === "/v1/health" ? F.response(200, HEALTH) : F.response(429, JSON.stringify({ schema: "md-gateway.error.v1", error: { code: "upstream_rate_limited", message: "x" } }), { "retry-after": "1200" })), { gatewayUrl: GATEWAY });
  await md.ready();
  await md.keyless.check();
  const error = await failure(md.priceInstrument(md.resolve("AAPL")));
  assert.equal(error.attempts[0].kind, "rate_limited");
  assert.equal(md.keyless.pauseState().minutesLeft, 20);
  // The Bank of Canada: a wait of 1 second is kept and tried again; 30 seconds are more than this page waits.
  for (const [seconds, requests] of [["1", 2], ["30", 1]]) {
    let sent = 0;
    const started = performance.now();
    const latest = fetchRecentCadRates(["USD"], { fetchImpl: async () => { sent += 1; return sent === 1 ? F.response(429, "slow down", { "retry-after": seconds }) : F.response(200, F.bocJson([{ d: "2026-11-02", FXUSDCAD: 1.4 }])); } });
    if (requests === 2) {
      assert.equal((await latest).USD[0].cadPer, 1.4);
      assert.ok(performance.now() - started >= 990, "not before the second is over");
    } else assert.equal((await failure(latest)).retryAfterMs, 30000);
    assert.equal(sent, requests);
  }
});

test("a price older than four days is stale: at four days it is not, a millisecond later it is (TSTB-03)", () => {
  const at = Date.parse("2026-10-30T20:00:00Z");
  const status = ageMs => classifyFreshness("2026-10-30T20:00:00Z", at + ageMs).status;
  assert.deepEqual([status(4 * 24 * 3600 * 1000), status(4 * 24 * 3600 * 1000 + 1)], ["recent-close", "stale"]);
  assert.deepEqual([status(30 * 60 * 1000), status(30 * 60 * 1000 + 1)], ["intraday", "recent-close"]);
});
