// A daily price is a close only when the source was asked after that day's session (MDW-01).
//
// The data gateway keeps an answer for 12 hours and the browser keeps its own copy. An answer
// taken while the exchange trades holds the last trade so far as that day's bar, and it stays
// in both copies. The date of READING says nothing about it: the bar used to pass for a close
// as soon as the exchange's calendar moved on.
//
// The real browser layer talks to the real gateway code in this process; only the clock and
// Yahoo Finance are made up. Expected values are worked out from the closes listed here.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { testGateway } from "../fixtures/local-coordinator.mjs";
import { createMarketData } from "../../../assets/js/market-data/index.js";
import { memoryStorage } from "../../../assets/js/market-data/cache.js";
import { KEYLESS_VENUES, historyBucket } from "../../../assets/js/market-data/keyless.js";
import { SESSION_CLOSE, SETTLE_MINUTES, unfinishedFrom } from "../../../assets/js/market-data/sessions.js";

const REFERENCE = JSON.parse(fs.readFileSync(new URL("../../../assets/data/instruments.v1.json", import.meta.url), "utf8"));
const ORIGIN = "https://elmatthe.github.io";
const GATEWAY = "https://md.gateway.test";
const ON = { KEYLESS_SOURCE: "yahoo-chart", OWNER_ATTESTATION: "owner-confirms-yahoo-permission", ALLOWED_ORIGINS: ORIGIN };
const utc = text => Date.parse(text);

// One listing: its sessions as [date, opens (UTC), closes (UTC), close, price while trading].
const NEW_YORK = {
  symbol: "MSFT", meta: { exchangeName: "NMS", currency: "USD" },
  sessions: [["2026-11-09", 180], ["2026-11-10", 181], ["2026-11-11", 182], ["2026-11-12", 183], ["2026-11-13", 184], ["2026-11-16", 185], ["2026-11-17", 190, 200], ["2026-11-18", 191]]
    .map(([day, close, trading = close]) => [day, utc(`${day}T14:30:00Z`), utc(`${day}T21:00:00Z`), close, trading]),
};
const LONDON = { // quoted in pence
  symbol: "VOD.L", meta: { exchangeName: "LSE", currency: "GBp" },
  sessions: [["2026-11-13", 7000], ["2026-11-16", 7100], ["2026-11-17", 7200, 7900]].map(([day, close, trading = close]) => [day, utc(`${day}T08:00:00Z`), utc(`${day}T16:30:00Z`), close, trading]),
};
const TOKYO = {
  symbol: "7203.T", meta: { exchangeName: "JPX", currency: "JPY" },
  sessions: [["2026-11-13", 2800], ["2026-11-16", 2850], ["2026-11-17", 2900, 3100]].map(([day, close, trading = close]) => [day, utc(`${day}T00:00:00Z`), utc(`${day}T06:30:00Z`), close, trading]),
};

function world(listing, start, { env = ON } = {}) {
  let t = utc(start);
  const calls = { yahoo: 0, gateway: 0 };
  const upstream = async () => {
    calls.yahoo += 1;
    const bars = listing.sessions.filter(([, opens]) => opens <= t);
    const values = bars.map(([, , closes, close, trading]) => (t >= closes ? close : trading));
    const meta = { ...listing.meta, symbol: listing.symbol, instrumentType: "EQUITY", regularMarketPrice: values.at(-1), regularMarketTime: Math.floor(t / 1000) };
    return new Response(JSON.stringify({ chart: { error: null, result: [{ meta, timestamp: bars.map(([, opens]) => opens / 1000), indicators: { quote: [{ close: values }], adjclose: [{ adjclose: values }] } }] } }), { status: 200, headers: { "content-type": "application/json" } });
  };
  const newGateway = () => testGateway({ fetchImpl: upstream, now: () => t, limits: { upstreamMinSpacingMs: 0 }, sleep: async () => {} });
  let gateway = newGateway();
  let down = false;
  const browser = () => {
    const local = memoryStorage();
    const md = createMarketData({
      local, session: memoryStorage(), now: () => t, reference: REFERENCE, gatewayUrl: GATEWAY, minSpacingMs: 0, sleep: async () => {}, locks: null,
      fetchImpl: async (url, init = {}) => {
        if (!String(url).endsWith("/v1/health")) calls.gateway += 1;
        if (down && !String(url).endsWith("/v1/health")) throw new TypeError("Failed to fetch");
        return gateway.handle(new Request(String(url), { headers: { ...init.headers, Origin: ORIGIN, "CF-Connecting-IP": "198.51.100.1" } }), env);
      },
    });
    const read = async () => {
      if (!md.keyless.enabled()) await md.keyless.check();
      return md.keylessHistory(listing.symbol, { start: new Date(t - 20 * 86400000), end: new Date(t) });
    };
    const rows = async () => (await read()).history.observations.map(o => [o.date.toISOString().slice(0, 10), o.close]);
    return { local, read, rows, last: async () => (await rows()).at(-1) };
  };
  return { calls, browser, at: when => { t = utc(when); }, emptyGateway: () => { gateway = newGateway(); }, setDown: on => { down = on; } };
}
const total = rows => rows.at(-1)[1] / rows[0][1] - 1;
const latest = rows => rows.at(-1)[1] / rows.at(-2)[1] - 1;
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-12, `${actual} is not ${expected}`);

test("a bar fetched while its session trades is not a close, then or after midnight", async () => {
  const w = world(NEW_YORK, "2026-11-17T17:30:00Z"); // Tuesday 12:30 in New York, trading at 200
  const b = w.browser();
  assert.deepEqual(await b.last(), ["2026-11-16", 185]);
  w.at("2026-11-18T05:10:00Z"); // Wednesday 00:10 in New York; both saved copies still say 200
  const rows = await b.rows();
  assert.deepEqual(rows.at(-1), ["2026-11-16", 185], "Tuesday's 12:30 price is not Tuesday's close");
  near(total(rows), 185 / 180 - 1); // +2.7778 %; +11.1111 % with the running bar
  assert.equal(w.calls.yahoo, 1, "the gateway still answers with its saved copy");
});

test("a fresh browser that receives the gateway's saved copy does not get the running bar either, and gets the close once there is one", async () => {
  const w = world(NEW_YORK, "2026-11-17T14:35:00Z"); // visitor A, Tuesday 09:35
  await w.browser().last();
  w.at("2026-11-18T02:30:00Z"); // visitor B, 21:30: the copy is almost 12 hours old
  const b = w.browser();
  assert.deepEqual(await b.last(), ["2026-11-16", 185]);
  assert.equal(w.calls.yahoo, 1);
  w.at("2026-11-18T14:00:00Z"); // B again, Wednesday 09:00: 23.4 hours after the only request
  const rows = await b.rows();
  assert.deepEqual(rows.at(-1), ["2026-11-17", 190]);
  near(latest(rows), 190 / 185 - 1); // +2.7027 %
  near(total(rows), 190 / 180 - 1); // +5.5556 %
  assert.equal(w.calls.yahoo, 2, "a copy is reused for 12 hours from the time Yahoo Finance was asked, wherever it was saved");
});

test("the final close replaces the running bar as soon as the gateway has it", async () => {
  const w = world(NEW_YORK, "2026-11-17T17:30:00Z");
  const b = w.browser();
  await b.last();
  w.emptyGateway(); // the gateway's copy is gone (another data centre, a restart)
  w.at("2026-11-18T05:10:00Z");
  assert.deepEqual(await b.last(), ["2026-11-17", 190], "the browser's copy is known to end with an unfinished bar, so it is not reused");
  assert.equal(w.calls.yahoo, 2);
  const sent = w.calls.gateway;
  w.at("2026-11-18T15:00:00Z"); // Wednesday 10:00: nothing is unfinished in this copy
  assert.deepEqual(await b.last(), ["2026-11-17", 190]);
  assert.equal(w.calls.gateway, sent, "a copy with final closes only is reused");
});

test("asking again for an unfinished bar stays gentle, and a failure keeps the closes already known", async () => {
  const w = world(NEW_YORK, "2026-11-17T17:30:00Z");
  const b = w.browser();
  await b.last();
  w.at("2026-11-18T05:01:00Z");
  await b.last();
  assert.equal(w.calls.gateway, 2);
  for (const when of ["2026-11-18T05:02:00Z", "2026-11-18T05:06:00Z", "2026-11-18T05:10:59Z"]) { w.at(when); await b.last(); }
  assert.equal(w.calls.gateway, 2, "no more than one request in ten minutes");
  w.at("2026-11-18T05:11:00Z");
  await b.last();
  assert.equal(w.calls.gateway, 3);
  w.at("2026-11-18T05:22:00Z");
  w.setDown(true);
  assert.deepEqual(await b.last(), ["2026-11-16", 185], "the copy is still right up to Monday");
});

test("a bar fetched after its session is that day's close and is kept", async () => {
  const w = world(NEW_YORK, "2026-11-17T23:30:00Z"); // Tuesday 18:30, closed at 190
  const b = w.browser();
  assert.deepEqual(await b.last(), ["2026-11-16", 185], "today's bar is never shown, as before");
  w.at("2026-11-18T05:10:00Z");
  assert.deepEqual(await b.last(), ["2026-11-17", 190]);
  assert.equal(w.calls.gateway, 1, "from the saved copy, without a request");
});

test("a copy taken before the session opened does not hide that session's close for a day", async () => {
  const w = world(NEW_YORK, "2026-11-17T13:00:00Z"); // another visitor, Tuesday 08:00: no bar of Tuesday yet
  await w.browser().last();
  w.at("2026-11-18T00:50:00Z"); // 19:50: this browser receives the copy, 11 hours 50 minutes old
  const b = w.browser();
  assert.deepEqual(await b.last(), ["2026-11-16", 185]);
  assert.equal(w.calls.yahoo, 1);
  w.at("2026-11-18T12:40:00Z"); // Wednesday 07:40: saved here less than 12 hours ago, but asked for almost 24
  assert.deepEqual(await b.last(), ["2026-11-17", 190]);
});

test("each exchange's own clock and unit: London in pence, Tokyo", async () => {
  const london = world(LONDON, "2026-11-17T13:00:00Z");
  const l = london.browser();
  await l.last();
  london.at("2026-11-17T23:59:00Z");
  assert.deepEqual(await l.last(), ["2026-11-16", 71]);
  london.at("2026-11-18T00:01:00Z"); // midnight in London is midnight UTC in November
  assert.deepEqual(await l.last(), ["2026-11-16", 71], "7100 pence; not the 79 pounds of Tuesday 13:00");
  const tokyo = world(TOKYO, "2026-11-17T04:00:00Z"); // 13:00 in Tokyo
  const j = tokyo.browser();
  await j.last();
  tokyo.at("2026-11-17T15:05:00Z"); // 00:05 on Wednesday in Tokyo, still Tuesday in UTC
  assert.deepEqual(await j.last(), ["2026-11-16", 2850]);
  tokyo.at("2026-11-17T16:01:00Z"); // 12 hours after the request
  assert.deepEqual(await j.last(), ["2026-11-17", 2900]);
});

test("the answer says which session was left out, and only when it is over", async () => {
  const w = world(NEW_YORK, "2026-11-17T17:30:00Z");
  const b = w.browser();
  assert.equal((await b.read()).provenance.unfinishedSession, null, "the session still trading is always left out");
  w.at("2026-11-18T05:10:00Z");
  const { provenance } = await b.read();
  assert.equal(provenance.unfinishedSession, "2026-11-17");
  assert.equal(provenance.retrievedAt, "2026-11-17T17:30:00.000Z", "the time Yahoo Finance was asked, not the time of reading");
});

test("a saved copy without a usable retrieval time is not trusted; a time after the copy was saved is not believed", async () => {
  const key = `md.keyless.v1.history:MSFT|${historyBucket({ start: new Date(0), end: new Date(20 * 86400000) })}`; // as last() asks
  for (const damage of [v => { delete v.retrievedAt; }, v => { v.retrievedAt = "soon"; }, v => { v.retrievedAt = null; }]) {
    const w = world(NEW_YORK, "2026-11-17T17:30:00Z");
    const b = w.browser();
    await b.last();
    const saved = JSON.parse(b.local.getItem(key));
    damage(saved.value);
    b.local.setItem(key, JSON.stringify(saved));
    w.at("2026-11-17T17:35:00Z");
    await b.last();
    assert.equal(w.calls.gateway, 2, "asked again, although the copy is five minutes old");
  }
  const w = world(NEW_YORK, "2026-11-17T17:30:00Z");
  const b = w.browser();
  await b.last();
  const saved = JSON.parse(b.local.getItem(key));
  saved.value.retrievedAt = "2026-11-18T04:00:00.000Z"; // after the close, but the copy was saved at 12:30
  b.local.setItem(key, JSON.stringify(saved));
  w.setDown(true);
  w.at("2026-11-18T05:10:00Z");
  assert.deepEqual(await b.last(), ["2026-11-16", 185]);
});

test("a visitor's clock that runs ahead does not turn the running bar into a close", async () => {
  const w = world(NEW_YORK, "2026-11-17T17:30:00Z");
  const real = utc("2026-11-17T17:30:00Z");
  const gateway = testGateway({ fetchImpl: async () => new Response(JSON.stringify({ chart: { error: null, result: [{ meta: { ...NEW_YORK.meta, symbol: "MSFT", instrumentType: "EQUITY", regularMarketPrice: 200, regularMarketTime: real / 1000 }, timestamp: NEW_YORK.sessions.slice(0, 7).map(s => s[1] / 1000), indicators: { quote: [{ close: [180, 181, 182, 183, 184, 185, 200] }] } }] } }), { status: 200 }), now: () => real, limits: { upstreamMinSpacingMs: 0 }, sleep: async () => {} });
  const md = createMarketData({ local: memoryStorage(), session: memoryStorage(), now: () => real + 26 * 3600000, reference: REFERENCE, gatewayUrl: GATEWAY, minSpacingMs: 0, sleep: async () => {}, locks: null, fetchImpl: async (url, init = {}) => gateway.handle(new Request(String(url), { headers: { ...init.headers, Origin: ORIGIN, "CF-Connecting-IP": "198.51.100.1" } }), ON) });
  await md.keyless.check();
  const { history } = await md.keylessHistory("MSFT", { start: new Date(real - 20 * 86400000), end: new Date(real) });
  assert.equal(history.observations.at(-1).date.toISOString().slice(0, 10), "2026-11-16");
  assert.equal(w.calls.yahoo, 0);
});

/* ---------------- the rule itself ---------------- */
test("unfinishedFrom: the first trading date whose price is not final, from the exchange's clock and closing time", () => {
  const cases = [
    // New York closes at 16:00 (21:00 UTC in winter, 20:00 in summer); final from 18:00.
    ["US", "America/New_York", "2026-11-17T14:29:00Z", "2026-11-17"],
    ["US", "America/New_York", "2026-11-17T21:00:00Z", "2026-11-17"],
    ["US", "America/New_York", "2026-11-17T22:59:59Z", "2026-11-17"],
    ["US", "America/New_York", "2026-11-17T23:00:00Z", "2026-11-18"],
    ["US", "America/New_York", "2026-11-18T04:59:00Z", "2026-11-18"], // 23:59 on Tuesday
    ["US", "America/New_York", "2026-11-18T05:00:00Z", "2026-11-18"], // midnight
    ["US", "America/New_York", "2026-07-14T21:59:00Z", "2026-07-14"],
    ["US", "America/New_York", "2026-07-14T22:00:00Z", "2026-07-15"],
    // The week the clocks change: New York on 1 November 2026, London on 25 October.
    ["US", "America/New_York", "2026-10-30T22:00:00Z", "2026-10-31"],
    ["US", "America/New_York", "2026-11-02T22:00:00Z", "2026-11-02"],
    ["XLON", "Europe/London", "2026-10-23T17:30:00Z", "2026-10-24"],
    ["XLON", "Europe/London", "2026-10-26T17:30:00Z", "2026-10-26"],
    ["XLON", "Europe/London", "2026-10-26T18:30:00Z", "2026-10-27"],
    ["XETR", "Europe/Berlin", "2026-11-17T18:29:00Z", "2026-11-17"],
    ["XETR", "Europe/Berlin", "2026-11-17T18:30:00Z", "2026-11-18"],
    // Exchanges ahead of UTC: the date is theirs, not UTC's.
    ["XTKS", "Asia/Tokyo", "2026-11-17T08:29:00Z", "2026-11-17"],
    ["XTKS", "Asia/Tokyo", "2026-11-17T08:30:00Z", "2026-11-18"],
    ["XTKS", "Asia/Tokyo", "2026-11-17T23:30:00Z", "2026-11-18"], // 08:30 on Wednesday
    ["XSHG", "Asia/Shanghai", "2026-11-17T09:00:00Z", "2026-11-18"],
    ["XHKG", "Asia/Hong_Kong", "2026-11-17T09:59:00Z", "2026-11-17"],
    ["XASX", "Australia/Sydney", "2026-11-16T23:30:00Z", "2026-11-17"], // 10:30 in Sydney (summer time)
    ["XASX", "Australia/Sydney", "2026-11-17T07:00:00Z", "2026-11-18"], // 18:00
    ["XASX", "Australia/Sydney", "2026-07-14T07:59:00Z", "2026-07-14"], // 17:59 (winter)
    // Weekends: Friday is final, and nothing is added for a day without a session.
    ["US", "America/New_York", "2026-11-14T15:00:00Z", "2026-11-14"],
    ["US", "America/New_York", "2026-12-31T23:00:00Z", "2027-01-01"],
    // An exchange without a closing time on file: only earlier dates are final.
    ["XFRA", "Europe/Berlin", "2026-11-17T22:30:00Z", "2026-11-17"],
    // No usable time zone: the UTC date, which no listed session ever starts after.
    ["US", "Not/AZone", "2026-11-17T23:30:00Z", "2026-11-17"],
    ["XTKS", null, "2026-11-17T01:00:00Z", "2026-11-17"],
  ];
  for (const [mic, zone, at, expected] of cases) assert.equal(unfinishedFrom(mic, zone, utc(at)), expected, `${mic} ${zone} ${at}`);
});

test("every exchange the gateway serves has a closing time, and the margin never runs past midnight", () => {
  assert.deepEqual(Object.keys(SESSION_CLOSE).sort(), Object.keys(KEYLESS_VENUES).sort());
  for (const [mic, time] of Object.entries(SESSION_CLOSE)) {
    assert.match(time, /^1[5-7]:[0-5]\d$/, mic);
    const [h, m] = time.split(":").map(Number);
    assert.ok(h * 60 + m + SETTLE_MINUTES < 24 * 60, mic);
  }
});
