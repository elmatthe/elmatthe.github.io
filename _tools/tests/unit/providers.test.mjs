// Multi-provider quote service: adapters against shared response fixtures, routing,
// request estimates, opt-in fallback, per-provider key isolation and redaction.
// Every response is mocked; no request leaves the process.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createMarketData, compareQuotes } from "../../../assets/js/market-data/index.js";
import { planOf, PROVIDERS, providersFor } from "../../../assets/js/market-data/catalog.js";
import { planSources, normalizePriority } from "../../../assets/js/market-data/sources.js";
import { ADAPTERS, normalizeCurrency } from "../../../assets/js/market-data/providers/quote-adapters.js";
import { createInstrumentResolver } from "../../../assets/js/market-data/instruments.js";
import { SAMPLE_PORTFOLIO } from "../../../assets/js/portfolio-rebalancer/sample.js";
import { assessValuation } from "../../../assets/js/portfolio-rebalancer/engine.js";
import * as F from "./fixtures.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..", "..");
const REFERENCE = JSON.parse(fs.readFileSync(path.join(root, "assets/data/instruments.v1.json"), "utf8"));
const FIXTURES = JSON.parse(fs.readFileSync(path.join(root, "_tools/tests/fixtures/providers/quote-responses.json"), "utf8"));
const resolver = createInstrumentResolver(REFERENCE);
const NOW = Date.parse("2026-11-03T15:00:00Z");
const noSleep = async () => {};
const KEYS = { alphavantage: "AVKEY1234567", marketstack: "MSKEY1234567890ABCDEF", finnhub: "FHKEY1234567890ABCDEF" };
const HOSTS = { alphavantage: "www.alphavantage.co", marketstack: "api.marketstack.com", finnhub: "finnhub.io", massive: "api.massive.com" };

function make(handler, { keys = KEYS, local = F.memory(), session = F.memory(), ...opts } = {}) {
  const calls = [];
  const fetchImpl = async (raw, init) => {
    const url = new URL(String(raw));
    calls.push({ url, headers: init?.headers || {} });
    return handler(url, init);
  };
  const md = createMarketData({ local, session, fetchImpl, now: () => NOW, sleep: noSleep, minSpacingMs: 0, reference: REFERENCE, ...opts });
  for (const [id, key] of Object.entries(keys)) md.setKey(id, key);
  return { md, calls, local, session };
}

test("browser offers exactly the qualified providers; Alpaca and Massive are not offered, with reasons", () => {
  assert.deepEqual(providersFor("browser"), ["alphavantage", "marketstack", "finnhub"]);
  assert.deepEqual(providersFor("desktop"), ["alphavantage", "marketstack", "finnhub", "alpaca"]);
  assert.equal(Object.keys(PROVIDERS).length, 5, "never more than five providers");
  assert.match(PROVIDERS.alpaca.unsupportedReason, /trading credentials|place trades/);
  assert.match(PROVIDERS.massive.unsupportedReason, /§1/);
  const { md } = make(() => F.response(500, "{}"), { keys: {} });
  assert.throws(() => md.setKey("alpaca", "X".repeat(20)), /not available/);
  assert.throws(() => md.setKey("massive", "X".repeat(20)), /not available/);
});

test("adapters: every shared fixture produces the expected quote or error", async () => {
  for (const c of FIXTURES.cases) {
    const identity = resolver.resolve(c.ticker);
    if (c.provider === "massive") {
      // Implemented but deferred: exercised at adapter level only.
      const a = ADAPTERS.massive;
      if (c.expect.kind) {
        assert.throws(() => { if (c.status !== 200) throw a.classify(c.status, c.body); a.parse(c.body, { symbol: c.symbol, identity }); }, e => e.kind === c.expect.kind && (e.quotaScope ?? null) === (c.expect.quotaScope ?? null), c.name);
      } else {
        const raw = a.parse(c.body, { symbol: c.symbol, identity });
        assert.equal(raw.rawPrice, c.expect.price, c.name);
        assert.equal(raw.tradingDate, c.expect.tradingDate, c.name);
      }
      continue;
    }
    const { md } = make(url => (url.hostname === HOSTS[c.provider] ? F.response(c.status, c.body) : F.response(404, "{}")));
    const result = md.priceWith(c.provider, identity);
    if (c.expect.kind) {
      await assert.rejects(result, e => {
        assert.equal(e.kind, c.expect.kind, c.name);
        if (c.expect.quotaScope) assert.equal(e.quotaScope, c.expect.quotaScope, c.name);
        return true;
      }, c.name);
      if (c.expect.persist) {
        const status = md.providerStatus(c.provider);
        assert.equal(status.limitRecord?.scope, c.expect.quotaScope, `${c.name}: limit recorded`);
        await assert.rejects(md.priceWith(c.provider, resolver.resolve("VST")), e => e.quotaScope === c.expect.quotaScope && /Check again/.test(e.message), `${c.name}: no further requests`);
      }
    } else {
      const q = await result;
      assert.equal(q.schema, "md.quote.v1");
      assert.ok(Math.abs(q.nativePriceMajorUnits - c.expect.price) < 1e-9, `${c.name}: ${q.nativePriceMajorUnits}`);
      assert.equal(q.nativeCurrency, c.expect.currency, c.name);
      assert.equal(q.tradingDate, c.expect.tradingDate, c.name);
      if (c.expect.priceType) assert.equal(q.priceType, c.expect.priceType, c.name);
      if (c.expect.currencyEvidence) assert.equal(q.currencyEvidence, c.expect.currencyEvidence, c.name);
      if (c.expect.quoteUnit) assert.equal(q.quoteUnit, c.expect.quoteUnit, c.name);
      assert.equal(q.currencyVerified, true, c.name);
      assert.equal(q.canonicalId, identity.canonicalId);
    }
  }
});

test("Alpha Vantage: curated instruments cost one request (no search); YNVD.TO is never sent as a TSX symbol", async () => {
  const { md, calls } = make(url => {
    const fn = url.searchParams.get("function");
    if (fn === "GLOBAL_QUOTE") return F.response(200, F.avGlobalQuote(url.searchParams.get("symbol"), url.searchParams.get("symbol") === "VOD.LON" ? 7215 : 60.5, "2026-11-02"));
    return F.response(200, F.avSearch([]));
  }, { keys: { alphavantage: KEYS.alphavantage } });
  const veqt = await md.priceInstrument(resolver.resolve("VEQT.TO"));
  assert.deepEqual([veqt.providerSymbol, veqt.nativeCurrency, veqt.currencyEvidence], ["VEQT.TRT", "CAD", "curated_reference"]);
  assert.equal(calls.length, 1);
  const vod = await md.priceInstrument(resolver.resolve("VOD.L"));
  assert.equal(vod.nativePriceMajorUnits, 72.15, "pence converted to pounds");
  await assert.rejects(md.priceInstrument(resolver.resolve("YNVD.TO")), e => e.kind === "not_covered" && /Cboe Canada/.test(e.message));
  await assert.rejects(md.priceInstrument(resolver.resolve("7203.T")), e => e.kind === "not_covered");
  assert.ok(!calls.some(c => /YNVD/.test(String(c.url))), "no request for YNVD at all");
});

test("routing of the 14-row sample by the source order, and the request estimate before any fetch", () => {
  const ids = SAMPLE_PORTFOLIO.rows.map(r => resolver.resolve(r.ticker));
  const plans = { alphavantage: planOf("alphavantage"), marketstack: planOf("marketstack"), finnhub: planOf("finnhub") };
  // Finnhub before Alpha Vantage (and Yahoo Finance unavailable): US listings to Finnhub,
  // the others to Alpha Vantage, which Finnhub's free plan does not cover.
  const priority = { order: ["yahoo", "finnhub", "alphavantage", "marketstack"], enabled: { yahoo: true, finnhub: true, alphavantage: true, marketstack: false } };
  const state = { yahoo: { available: false, code: "not_configured", reason: "not available on this site yet" } };
  const first = (identity, pr) => planSources(identity, "quote", { priority: pr, state, plans }).candidates[0]?.id || null;
  const byTicker = pr => Object.fromEntries(ids.map(i => [i.displayTicker, first(i, pr)]));
  assert.deepEqual(byTicker(priority), {
    "VEQT.TO": "alphavantage", "CNQ.TO": "alphavantage", "XQQ.TO": "alphavantage", "HEWB.TO": "alphavantage", AAPL: "finnhub", "VFV.TO": "alphavantage",
    SPCX: "finnhub", CBRS: "finnhub", "YNVD.NE": null, VST: "finnhub", "7203.T": null, "SAP.DE": "alphavantage", "VOD.L": "alphavantage", "600519.SS": "alphavantage",
  });
  // The same keys in the other order: Alpha Vantage covers US listings too, so it is used for them.
  const avFirst = byTicker({ ...priority, order: ["yahoo", "alphavantage", "finnhub", "marketstack"] });
  assert.equal(avFirst.AAPL, "alphavantage");
  const msOnly = byTicker({ order: ["yahoo", "alphavantage", "marketstack", "finnhub"], enabled: { yahoo: true, alphavantage: false, marketstack: true, finnhub: false } });
  assert.equal(msOnly["YNVD.NE"], null, "YNVD is not in Marketstack's ticker list");
  assert.equal(msOnly["7203.T"], "marketstack");
  const { md } = make(() => F.response(500, "{}"), { keys: { alphavantage: KEYS.alphavantage, finnhub: KEYS.finnhub } });
  md.sources.move("finnhub", 1);
  assert.deepEqual(md.sources.order(), ["yahoo", "finnhub", "alphavantage", "marketstack"]);
  // All fourteen holdings are active: one estimate covers them, before any fetch.
  const est = md.estimate(ids);
  assert.equal(est.perProvider.alphavantage.requests, 8, "five TSX + Xetra, London, Shanghai, all curated: one GLOBAL_QUOTE each, no search");
  assert.equal(est.perProvider.finnhub.requests, 4);
  assert.deepEqual(est.uncovered.map(u => u.displayTicker), ["YNVD.NE", "7203.T"]);
  assert.equal(est.perProvider.alphavantage.remaining, 25);
  const avOnly = make(() => F.response(500, "{}"), { keys: { alphavantage: KEYS.alphavantage } }).md.estimate(ids);
  assert.equal(avOnly.perProvider.alphavantage.requests, 12, "Alpha Vantage only: 12 requests, within 25");
  const ms = make(() => F.response(500, "{}"), { keys: { marketstack: KEYS.marketstack } }).md.estimate(ids);
  assert.equal(ms.perProvider.marketstack.requests, 13, "Marketstack: one per symbol, YNVD excluded");
  assert.equal(ms.perProvider.marketstack.remaining, 100);
  assert.deepEqual(normalizePriority(null, {}).order, ["yahoo", "alphavantage", "marketstack", "finnhub"]);
});

test("fallback follows the list and says which source failed first; a source switched off is never asked", async () => {
  const handler = url => {
    if (url.hostname === HOSTS.finnhub) return F.response(429, JSON.stringify({ error: "API limit reached." }));
    if (url.hostname === HOSTS.alphavantage) return F.response(200, F.avGlobalQuote("AAPL", 230, "2026-11-02"));
    return F.response(404, "{}");
  };
  const { md, calls } = make(handler, { keys: { alphavantage: KEYS.alphavantage, finnhub: KEYS.finnhub } });
  md.sources.move("finnhub", 1);
  const q = await md.priceInstrument(resolver.resolve("AAPL"), { useCache: false });
  assert.equal(q.provider, "Alpha Vantage");
  assert.equal(q.fallbackFrom[0].provider, "Finnhub");
  assert.equal(q.fallbackFrom[0].kind, "rate_limited");
  assert.ok(q.skippedSources.some(x => x.id === "yahoo" && /not available on this site yet/.test(x.reason)), "the unavailable first source is listed as skipped");
  // Only Finnhub switched on: it is the only source asked, and its failure is reported as such.
  md.sources.setEnabled("alphavantage", false);
  const before = calls.filter(c => c.url.hostname === HOSTS.alphavantage).length;
  await assert.rejects(md.priceInstrument(resolver.resolve("AAPL"), { useCache: false }), e => e.kind === "rate_limited" && /Finnhub: rate-limited/.test(e.message) && e.attempts.length === 1);
  assert.equal(calls.filter(c => c.url.hostname === HOSTS.alphavantage).length, before, "a source switched off is never asked");
});

test("keys: each goes only to its own provider host and appears in no result, error or other storage value", async () => {
  const handler = url => {
    if (url.hostname === HOSTS.alphavantage) return F.response(200, JSON.stringify({ Information: `We have detected your API key as ${KEYS.alphavantage} and our standard API rate limit is 25 requests per day.` }));
    if (url.hostname === HOSTS.marketstack) return F.response(200, JSON.stringify({ data: [{ close: 101, price_currency: "USD", symbol: "AAPL", exchange: "XNAS", date: "2026-11-02T00:00:00+0000" }] }));
    if (url.hostname === HOSTS.finnhub) return F.response(401, JSON.stringify({ error: `Invalid API key ${KEYS.finnhub}` }));
    return F.response(404, "{}");
  };
  const { md, calls, local, session } = make(handler);
  const outputs = [];
  outputs.push(await md.priceWith("marketstack", resolver.resolve("AAPL")));
  outputs.push(await md.priceWith("alphavantage", resolver.resolve("AAPL")).catch(e => e.toContract()));
  outputs.push(await md.priceWith("finnhub", resolver.resolve("AAPL")).catch(e => e.toContract()));
  outputs.push(md.providers(), md.estimate([resolver.resolve("AAPL")]));
  const text = JSON.stringify(outputs);
  for (const key of Object.values(KEYS)) assert.ok(!text.includes(key), `a key leaked into results: ${key.slice(0, 4)}…`);
  for (const c of calls) {
    const s = String(c.url) + JSON.stringify(c.headers);
    for (const [id, key] of Object.entries(KEYS)) if (s.includes(key)) assert.equal(c.url.hostname, HOSTS[id], `${id} key sent to ${c.url.hostname}`);
  }
  for (const store of [local, session]) {
    for (let i = 0; i < store.length; i += 1) {
      const name = store.key(i);
      if (name.startsWith("md.key.v2.")) continue;
      for (const key of Object.values(KEYS)) assert.ok(!name.includes(key) && !String(store.getItem(name)).includes(key), `${name} holds a key`);
    }
  }
  assert.ok(text.includes("[redacted]"), "a provider notice that echoed the key is kept, redacted");
});

test("a key change for one provider retires only that provider's work and caches", async () => {
  let release;
  const gate = new Promise(r => { release = r; });
  const handler = async url => {
    if (url.hostname === HOSTS.marketstack) { await gate; return F.response(200, JSON.stringify({ data: [{ close: 101, price_currency: "USD", symbol: "AAPL", exchange: "XNAS", date: "2026-11-02T00:00:00+0000" }] })); }
    if (url.hostname === HOSTS.finnhub) return F.response(200, JSON.stringify({ c: 100, t: 1793653200 }));
    return F.response(404, "{}");
  };
  const { md } = make(handler);
  const pending = md.priceWith("marketstack", resolver.resolve("AAPL"));
  md.setKey("marketstack", "MSKEYNEW000000000000");
  release();
  await assert.rejects(pending, e => e.kind === "key_changed" || e.kind === "aborted");
  const fh = await md.priceWith("finnhub", resolver.resolve("AAPL"));
  assert.equal(fh.nativePriceMajorUnits, 100, "Finnhub unaffected");
});

test("cross-check compares only the same listing, session, currency and price type", () => {
  const base = { canonicalId: "XNAS:AAPL", nativeCurrency: "USD", priceType: "eod_close", tradingDate: "2026-11-02", nativePriceMajorUnits: 100 };
  assert.equal(compareQuotes(base, { ...base, nativePriceMajorUnits: 100.05 }).label, "Consistent");
  assert.equal(compareQuotes(base, { ...base, nativePriceMajorUnits: 100.6 }).label, "Minor difference");
  const big = compareQuotes(base, { ...base, nativePriceMajorUnits: 1.0 });
  assert.equal(big.label, "Investigate");
  assert.match(big.causes[0], /factor of 100/);
  assert.match(compareQuotes(base, { ...base, tradingDate: "2026-10-30" }).reason, /different sessions/);
  assert.match(compareQuotes(base, { ...base, priceType: "last_trade" }).reason, /different price types/);
  assert.match(compareQuotes(base, { ...base, canonicalId: "XTSE:AAPL" }).reason, /different instruments/);
  assert.equal(compareQuotes(base, { ...base, priceType: "latest_trading_day" }).comparable, true, "two closes of the same session");
});

test("paid plans change pacing and budgets but never mean unlimited", () => {
  const ms = planOf("marketstack", "basic");
  assert.equal(ms.limits.perMonth, 10000);
  const av = planOf("alphavantage", "premium", { limit: 150 });
  assert.equal(av.limits.perMinute, 150);
  assert.ok(av.pacing.minSpacingMs >= 400);
  const fh = planOf("finnhub", "paid", { limit: 150, international: true });
  assert.equal(fh.international, true);
  // International Finnhub quotes carry no currency: only curated identities qualify.
  assert.equal(PROVIDERS.finnhub.symbolFor(resolver.resolve("VEQT.TO"), fh), "VEQT.TO");
  assert.equal(PROVIDERS.finnhub.symbolFor(resolver.resolve("RY.TO"), fh), null);
  for (const id of Object.keys(PROVIDERS)) for (const p of PROVIDERS[id].plans) assert.ok(!/unlimited/i.test(p.label), `${id}/${p.id}`);
});

test("a provider currency in pence is never taken for pounds", () => {
  // "GBp" upper-cased is "GBP": it has to be found before any change of case (TSTB-05).
  for (const [raw, currency, unitScale] of [["GBp", "GBP", 0.01], ["GBX", "GBP", 0.01], ["GBP", "GBP", 1], ["ZAc", "ZAR", 0.01], ["ILA", "ILS", 0.01], ["usd", "USD", 1]]) {
    const n = normalizeCurrency(raw);
    assert.equal(n.currency, currency, raw);
    assert.equal(n.unitScale, unitScale, raw);
  }
});

/* ---------------- a currency the provider does not state (TSTB-06) ---------------- */
// ../test_provider_currency.py checks the desktop package with the same cells and quotes.
const UNSTATED = [undefined, null, "", "  ", "XX", "DOLLAR", "US$", "$", "840", 840, "U S", "n/a", "€"];
const withoutCurrency = raw => url => F.response(200, JSON.stringify({ data: [{ symbol: url.searchParams.get("symbols"), exchange: withoutCurrency.exchange, close: 72.4, date: "2026-11-02T00:00:00+0000", ...(raw === undefined ? {} : { price_currency: raw }) }] }));

test("a missing or invalid provider currency stays unknown: it never becomes US dollars or any other currency", () => {
  const identity = resolver.resolve("RY.TO");
  for (const raw of UNSTATED) {
    const n = normalizeCurrency(raw);
    assert.equal(n.currency, null, String(raw));
    assert.equal(n.unitScale, 1, String(raw));
    const row = { symbol: "RY.XTSE", exchange: "XTSE", close: 190.5, date: "2026-11-02T00:00:00+0000", price_currency: raw };
    const q = ADAPTERS.marketstack.parse(JSON.stringify({ data: [row] }), { symbol: "RY.XTSE", identity });
    assert.deepEqual([q.currency, q.currencySource, q.unitScale, q.rawPrice], [null, null, 1, 190.5], String(raw));
  }
});

test("a price whose currency nobody stated is marked unconfirmed and holds the plan back; only a curated listing supplies it", async () => {
  for (const raw of [undefined, "XX", "US$"]) {
    for (const [ticker, exchange, venueDefault] of [["RY.TO", "XTSE", "CAD"], ["ZZTOP", "XNAS", "USD"]]) {
      withoutCurrency.exchange = exchange;
      const { md } = make(withoutCurrency(raw));
      const q = await md.priceWith("marketstack", resolver.resolve(ticker));
      assert.equal(q.currencyVerified, false, `${ticker} ${raw}`);
      assert.equal(q.currencyEvidence, "venue_default_unconfirmed");
      assert.equal(q.nativeCurrency, venueDefault, "what the exchange suffix suggests, shown as unconfirmed");
      assert.deepEqual(q.notes, ["Marketstack did not state the currency."]);
      const v = assessValuation([{ rowId: "r", ticker, shares: 10, targetWeight: 100, price: q.nativePriceMajorUnits, currency: q.nativeCurrency, fxAvailable: true, source: { kind: "provider", currencyVerified: q.currencyVerified, freshness: "current" } }]);
      assert.equal(v.ready, false);
      assert.match(JSON.stringify(v), /did not confirm the quote currency/);
    }
    withoutCurrency.exchange = "XLON"; // quoted in pence, according to the curated listing
    const { md } = make(withoutCurrency(raw));
    const q = await md.priceWith("marketstack", resolver.resolve("VOD.L"));
    assert.deepEqual([q.nativeCurrency, q.currencyVerified, q.currencyEvidence, q.quoteUnit], ["GBP", true, "curated_reference", "minor"]);
    assert.ok(Math.abs(q.nativePriceMajorUnits - 0.724) < 1e-12);
  }
});
