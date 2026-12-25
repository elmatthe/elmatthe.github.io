// CPI web app: complete or partial. A dataset is complete only if nothing that was asked for
// failed; blanks the sources explain themselves (before a series begins, not published yet,
// month not over, no observation) do not make it partial. Mocked sources, no network; the
// expected months and counts are worked out by hand.
import test from "node:test";
import assert from "node:assert/strict";
import * as S from "../../../assets/js/cpi/schema.js";
import * as D from "../../../assets/js/cpi/dates.js";
import * as E from "../../../assets/js/cpi/engine.js";
import { createStatcanClient } from "../../../assets/js/cpi/statcan.js";
import { createFredClient } from "../../../assets/js/cpi/fred.js";

const TODAY = "2026-11-03";
const KEY = "abcdefghij0123456789abcdefghij01";
const noSleep = async () => {};

// Statistics Canada, published to 2026-09. locked / empty: first months of chunks that answer HTTP 409 / without observations.
const statcanFetch = ({ locked = [], empty = [] } = {}) => async url => {
  const u = new URL(url);
  const [from, to] = ["startRefPeriod", "endReferencePeriod"].map(k => u.searchParams.get(k).slice(0, 7));
  if (locked.includes(from)) return new Response("Conflict", { status: 409 });
  const points = v => (empty.includes(from) ? [] : D.monthRange(from, to)).filter(ym => ym >= S.STATCAN_SERIES.find(c => c.sourceId === v).firstMonth && ym <= "2026-09").map(ym => ({ refPer: `${ym}-01`, value: 100, frequencyCode: 6, scalarFactorCode: 0 }));
  return new Response(JSON.stringify(u.searchParams.get("vectorIds").split(",").map(v => ({ status: "SUCCESS", object: { responseStatusCode: 0, vectorId: Number(v), vectorDataPoint: points(v) } }))), { status: 200 });
};
// FRED through the gateway: monthly series to 2026-10, daily ones to 2026-11-02. down: ["SERIES start-date"] that answer 502.
const gatewayFetch = ({ down = [], keyRejected = false } = {}) => async (url, init) => {
  const { series_id: id, observation_start: from, observation_end: to } = JSON.parse(init.body);
  if (keyRejected) return new Response(JSON.stringify({ error: { code: "key_rejected" } }), { status: 401 });
  if (down.includes(`${id} ${from}`)) return new Response(JSON.stringify({ error: { code: "upstream_unavailable" } }), { status: 502 });
  const column = S.FRED_SERIES.find(c => c.sourceId === id);
  const observations = [];
  if (column.kind === "monthly") for (const ym of D.monthRange(from.slice(0, 7), to.slice(0, 7))) { if (ym <= "2026-10") observations.push({ date: `${ym}-01`, value: "1.00" }); }
  else for (let d = from; d <= to && d <= "2026-11-02"; d = D.addDays(d, 1)) if (d >= (column.firstMonth || "2016-11") && (id === "DFF" || new Date(`${d}T00:00:00Z`).getUTCDay() % 6)) observations.push({ date: d, value: "1.00" });
  return new Response(JSON.stringify({ schema: "cpi-data-gateway.observations.v1", series_id: id, observation_start: from, observation_end: to, count: observations.length, observations }), { status: 200 });
};
// What the page does with a fetch: both sources, the empty-history check, the dataset and its counts.
async function fetched(start, end, { statcan, fred, key = true } = {}) {
  const sc = await createStatcanClient({ fetchImpl: statcanFetch(statcan), sleep: noSleep, spacingMs: 0 }).fetchRange(start, end);
  const fr = key ? await createFredClient({ gatewayUrl: "https://gw.example.workers.dev", fetchImpl: gatewayFetch(fred), sleep: noSleep }).fetchRange(start, end, KEY, { today: TODAY }) : { series: Object.fromEntries(S.FRED_SERIES.map(c => [c.id, E.failedSeries("no_key", "")])) };
  const seriesById = { ...sc.series, ...fr.series };
  for (const c of S.SERIES) seriesById[c.id] = E.flagEmptyHistory(seriesById[c.id], c, start, end, { today: TODAY });
  const ds = E.buildDataset({ start, end, seriesById, today: TODAY });
  return { ds, stats: E.datasetStats(ds) };
}
const runs = stats => stats.failures.map(f => [f.col, f.start, f.end, f.months, f.reason]);
const cell = (ds, col, ym) => { const i = S.SERIES.findIndex(c => c.col === col); const row = ds.rows.find(r => r.date === `${ym}-01`); return [row.values[i], row.reasons[i]]; };

test("everything arrived: complete, although many cells are blank for reasons of their own", async () => {
  const { ds, stats } = await fetched("1913-01", "2026-11");
  assert.equal(E.coverageLabel(stats), "complete");
  assert.deepEqual([stats.failures, stats.failedCells], [[], 0]);
  assert.ok(stats.blankByReason.before_start > 10000 && stats.blankByReason.not_published === 20 && stats.blankByReason.incomplete_month === 3);
  assert.deepEqual(Object.keys(stats.blankByReason).sort(), ["before_start", "incomplete_month", "not_published"]);
  assert.deepEqual(cell(ds, "M", "1954-07"), [1, null]);
});

test("one locked Statistics Canada chunk: every series has data, but the dataset is partial", async () => {
  const { ds, stats } = await fetched("1913-01", "2026-11", { statcan: { locked: ["1993-01"] } });
  assert.equal(stats.populatedSeries.length, 18);
  assert.equal(E.coverageLabel(stats), "partial");
  assert.deepEqual(runs(stats), ["B", "C", "D", "E", "F"].map(c => [c, "1993-01", "2002-12", 120, "source_unavailable"]));
  assert.equal(stats.failedCells, 600);
  assert.equal(E.describeFailures(stats.failures), "columns B–F for 1993-01 to 2002-12 (Source temporarily unavailable)");
  assert.deepEqual([cell(ds, "B", "1992-12"), cell(ds, "B", "1993-01"), cell(ds, "B", "2003-01")], [[100, null], [null, "source_unavailable"], [100, null]], "the rest is kept");
  const csv = E.toCsv(ds).split("\r\n");
  assert.ok(csv.slice(0, -1).every(line => line.split(",").length === 19));
  assert.match(csv.find(line => line.startsWith("1995-06-01")), /^1995-06-01,,,,,,1\.0,/, "blank, never invented");
});

test("two failed daily windows: only their months are named", async () => {
  const { stats } = await fetched("1913-01", "2026-11", { fred: { down: ["DFF 1994-07-01", "T10Y2Y 2016-06-01"] } });
  assert.equal(E.coverageLabel(stats), "partial");
  assert.deepEqual(runs(stats), [["M", "1994-07", "2004-06", 120, "source_unavailable"], ["O", "2016-06", "2026-05", 120, "source_unavailable"]]);
  assert.equal(E.describeFailures(stats.failures), "column M for 1994-07 to 2004-06 (Source temporarily unavailable); column O for 2016-06 to 2026-05 (Source temporarily unavailable)");
});

test("a failed series: months before it begins and the current month would be blank anyway", async () => {
  const { ds, stats } = await fetched("1950-01", "2026-11", { fred: { down: ["GS10 1953-04-01", "DFF 2024-07-01"] } });
  assert.deepEqual(runs(stats), [["M", "2024-07", "2026-10", 28, "source_unavailable"], ["P", "1953-04", "2026-11", 884, "source_unavailable"]]);
  assert.deepEqual([cell(ds, "P", "1953-03"), cell(ds, "M", "2026-11")], [[null, "before_start"], [null, "incomplete_month"]]);
  assert.equal(E.coverageLabel(stats), "partial");
});

test("Canadian only: without a key nothing failed; a locked chunk or a rejected key is said", async () => {
  const quiet = await fetched("1993-01", "2010-12", { key: false });
  assert.deepEqual([E.coverageLabel(quiet.stats), quiet.stats.failedCells], ["canadian_only", 0]);
  const locked = await fetched("1993-01", "2010-12", { key: false, statcan: { locked: ["1993-01"] } });
  assert.deepEqual([E.coverageLabel(locked.stats), locked.stats.failedCells], ["canadian_only", 600]);
  const rejected = await fetched("2024-01", "2024-06", { fred: { keyRejected: true } });
  assert.deepEqual([E.coverageLabel(rejected.stats), rejected.stats.failedCells], ["canadian_only", 13 * 6]);
  assert.equal(E.describeFailures(rejected.stats.failures), "columns G–S for 2024-01 to 2024-06 (FRED key rejected)");
});

test("a well-formed answer that leaves out ten years is a failure of the source, not a gap in the series", async () => {
  const { ds, stats } = await fetched("1913-01", "2026-11", { statcan: { empty: ["1993-01"] } });
  assert.equal(E.coverageLabel(stats), "partial");
  assert.deepEqual(runs(stats), ["B", "C", "D", "E", "F"].map(c => [c, "1993-01", "2002-12", 120, "provider_error"]));
  assert.equal(ds.series.ca_cpi_headline_nsa.status, "partial");
  assert.match(ds.series.ca_cpi_headline_nsa.message, /returned no observations .* between 1993-01 and 2002-12, where the series is published/);
});

test("short gaps, explicit blanks and unpublished months stay what they are", () => {
  const column = S.byId.us_unemployment_sa;
  const months = D.monthRange("2020-01", "2026-08");
  const without = (from, to) => Object.fromEntries(months.filter(ym => ym < from || ym > to).map(ym => [ym, 4]));
  const flag = (values, flags = {}, end = "2026-11") => E.flagEmptyHistory(E.seriesResult({ values, flags }), column, "2020-01", end, { today: TODAY });
  assert.equal(flag(without("2025-10", "2025-10"), { "2025-10": "missing" }).status, "ok", "October 2025 was not published");
  assert.equal(flag(without("2022-01", "2022-11")).status, "ok", "eleven months");
  const year = flag(without("2022-01", "2022-12"));
  assert.deepEqual([year.status, year.failedRanges.map(r => [r.start, r.end, r.reason])], ["partial", [["2022-01", "2022-12", "provider_error"]]]);
  assert.equal(flag(without("2022-01", "2022-12"), Object.fromEntries(D.monthRange("2022-01", "2022-12").map(ym => [ym, "restricted"]))).status, "ok", "the source says so itself");
  // At the end of the history the last three months may simply not be out yet.
  assert.equal(flag(without("2025-10", "2026-12")).status, "ok", "eleven months to August 2026");
  assert.deepEqual(flag(without("2025-09", "2026-12")).failedRanges.map(r => [r.start, r.end]), [["2025-09", "2026-08"]]);
  // What had failed already keeps its own reason.
  const locked = E.flagEmptyHistory(E.seriesResult({ status: "partial", values: without("2022-01", "2023-12"), failedRanges: [{ start: "2022-01", end: "2023-12", reason: "source_unavailable", message: "x" }] }), column, "2020-01", "2026-11", { today: TODAY });
  assert.deepEqual(locked.failedRanges.map(r => r.reason), ["source_unavailable"]);
});

test("a series that was never delivered counts as not fetched; long lists are shortened", () => {
  const ds = E.buildDataset({ start: "2024-01", end: "2024-01", seriesById: Object.fromEntries(S.SERIES.filter(c => c.col !== "C").map(c => [c.id, E.seriesResult({ values: { "2024-01": 1 } })])), today: TODAY });
  const stats = E.datasetStats(ds);
  assert.equal(E.coverageLabel(stats), "partial");
  assert.equal(E.describeFailures(stats.failures), "column C for 2024-01 (Not fetched (cancelled))");
  const many = ["B", "D", "M", "N", "O"].map((col, i) => ({ col, start: `202${i}-01`, end: `202${i}-12`, months: 12, reason: "source_unavailable" }));
  assert.match(E.describeFailures(many), /^column B for 2020-01 to 2020-12 \(.*\); column D .*; column M for 2022-01 to 2022-12 \([^)]*\); and 2 more$/);
  assert.equal(E.describeFailures(["B", "C", "M", "O"].map(col => ({ col, start: "2020-01", end: "2020-12", months: 12, reason: "provider_error" }))), "columns B, C, M, O for 2020-01 to 2020-12 (Provider error)");
});
