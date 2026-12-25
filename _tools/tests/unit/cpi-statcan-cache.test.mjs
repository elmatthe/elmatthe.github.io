// CPI web app: what of Statistics Canada is kept in the page, and how requests are counted
// (mocked fetch, no network). Only an answer that passed every check is kept; after a rejected
// one the next fetch asks the source itself, past the browser's own cache (the service allows
// browsers to keep its answers for 30 minutes, good or bad).
import test from "node:test";
import assert from "node:assert/strict";
import * as D from "../../../assets/js/cpi/dates.js";
import { createStatcanClient } from "../../../assets/js/cpi/statcan.js";

const healthy = url => url.searchParams.get("vectorIds").split(",").map(v => ({
  status: "SUCCESS",
  object: { responseStatusCode: 0, vectorId: Number(v), vectorDataPoint: D.monthRange(url.searchParams.get("startRefPeriod").slice(0, 7), url.searchParams.get("endReferencePeriod").slice(0, 7))
    .map(ym => ({ refPer: `${ym}-01`, value: 158.3, frequencyCode: 6, scalarFactorCode: 0, symbolCode: 0, securityLevelCode: 0 })) },
}));
// answers: what to send for the 1st, 2nd, ... request (a function of the URL); healthy once they run out.
function source(answers = [], clock = { ms: Date.parse("2026-11-03T15:00:00Z") }) {
  const sent = [];
  const fetchImpl = async (url, init = {}) => {
    const u = new URL(url);
    const answer = answers[sent.length];
    sent.push({ start: u.searchParams.get("startRefPeriod").slice(0, 7), cache: init.cache || "default" });
    const body = answer ? answer(u) : JSON.stringify(healthy(u));
    if (init.signal?.aborted) throw new DOMException("The operation was aborted.", "AbortError"); // as a browser does
    return body instanceof Response ? body : new Response(body, { status: 200 });
  };
  const client = createStatcanClient({ fetchImpl, sleep: async () => {}, spacingMs: 0, now: () => clock.ms });
  return { client, sent, clock };
}
const headline = out => out.series.ca_cpi_headline_nsa;

const UNUSABLE = {
  "an object instead of the list": () => JSON.stringify({ message: "maintenance" }),
  "an empty list": () => "[]",
  "another vector": u => { const b = healthy(u); b[0].object.vectorId = 1; return JSON.stringify(b); },
  "no data points field": u => { const b = healthy(u); delete b[0].object.vectorDataPoint; return JSON.stringify(b); },
  "a page instead of data, with status 200": () => "<html>maintenance</html>",
};
for (const [name, answer] of Object.entries(UNUSABLE)) {
  test(`an unusable answer (${name}) is not kept: the next fetch asks the source and succeeds`, async () => {
    const { client, sent } = source([answer]);
    const first = await client.fetchRange("2024-01", "2024-03");
    assert.equal(headline(first).status, "provider_error");
    assert.deepEqual(headline(first).values, {});
    assert.deepEqual([first.requests, first.cached, sent.length], [1, 0, 1], "one request, counted once");
    const second = await client.fetchRange("2024-01", "2024-03");
    assert.equal(headline(second).status, "ok");
    assert.deepEqual(headline(second).values, { "2024-01": 158.3, "2024-02": 158.3, "2024-03": 158.3 });
    assert.deepEqual([second.requests, second.cached], [1, 0]);
    assert.deepEqual(sent.map(s => s.cache), ["default", "reload"], "past the browser's copy of the unusable answer");
    // The good answer is kept as before, and later requests use the browser normally again.
    const third = await client.fetchRange("2024-01", "2024-03");
    assert.deepEqual([third.requests, third.cached, sent.length], [0, 1, 2]);
    assert.deepEqual(headline(third).values, headline(second).values);
  });
}

test("a well-formed answer without any observation of a series is not kept either", async () => {
  const { client, sent } = source([u => { const b = healthy(u); b[0].object.vectorDataPoint = []; return JSON.stringify(b); }]);
  assert.deepEqual(headline(await client.fetchRange("2024-01", "2024-03")).values, {});
  assert.equal(Object.keys(headline(await client.fetchRange("2024-01", "2024-03")).values).length, 3);
  assert.equal(sent.length, 2);
});

test("a long range: only the part that failed is asked for again", async () => {
  const { client, sent } = source([null, () => "[]", null]);
  const first = await client.fetchRange("1995-01", "2024-12");
  assert.equal(headline(first).status, "partial");
  assert.deepEqual(headline(first).failedRanges.map(r => [r.start, r.end, r.reason]), [["2005-01", "2014-12", "provider_error"]]);
  assert.equal(Object.keys(headline(first).values).length, 240, "the other two chunks are kept");
  assert.deepEqual([first.requests, first.cached], [3, 0]);
  const second = await client.fetchRange("1995-01", "2024-12");
  assert.equal(headline(second).status, "ok");
  assert.equal(Object.keys(headline(second).values).length, 360);
  assert.deepEqual([second.requests, second.cached], [1, 2]);
  assert.deepEqual(sent.map(s => s.start), ["1995-01", "2005-01", "2015-01", "2005-01"]);
});

test("every request is counted, also the repeated ones", async () => {
  const locked = () => new Response("Conflict", { status: 409 });
  const recovers = source([locked, locked]);
  const out = await recovers.client.fetchRange("2024-01", "2024-03");
  assert.equal(headline(out).status, "ok");
  assert.deepEqual([out.requests, recovers.sent.length], [3, 3]);
  const stays = source([locked, locked, locked]);
  const failed = await stays.client.fetchRange("2024-01", "2024-03");
  assert.equal(headline(failed).status, "source_unavailable");
  assert.deepEqual([failed.requests, stays.sent.length], [3, 3]);
  assert.equal(headline(await stays.client.fetchRange("2024-01", "2024-03")).status, "ok", "an outage is not kept");
});

test("a reused answer keeps the time it was retrieved, and is dropped after 30 minutes", async () => {
  const { client, sent, clock } = source();
  const first = await client.fetchRange("2024-01", "2024-03");
  assert.equal(first.retrievedAt, "2026-11-03T15:00:00.000Z");
  clock.ms += 29 * 60000;
  const reused = await client.fetchRange("2024-01", "2024-03");
  assert.deepEqual([reused.requests, reused.cached, reused.retrievedAt, headline(reused).source.retrievedAt], [0, 1, first.retrievedAt, first.retrievedAt]);
  clock.ms += 2 * 60000;
  const fresh = await client.fetchRange("2024-01", "2024-03");
  assert.deepEqual([fresh.requests, sent.length, fresh.retrievedAt], [1, 2, "2026-11-03T15:31:00.000Z"]);
});

test("a cancelled fetch keeps nothing and does not disturb the next one", async () => {
  const controller = new AbortController();
  const { client, sent } = source([u => { controller.abort(); return JSON.stringify(healthy(u)); }]);
  await assert.rejects(client.fetchRange("2024-01", "2024-03", { signal: controller.signal }), error => error.kind === "aborted");
  assert.equal(client.cacheSize, 0);
  const out = await client.fetchRange("2024-01", "2024-03");
  assert.deepEqual([headline(out).status, out.requests, sent.length], ["ok", 1, 2]);
});
