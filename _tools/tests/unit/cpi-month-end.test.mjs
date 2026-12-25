// CPI web app: when a month-end value (DFF, SP500, T10Y2Y) is final (mocked gateway, no
// network, every value synthetic). A month being over is not enough: FRED must have a value
// for the month's last expected day (every calendar day for DFF, weekdays for the other two)
// or for a later one. The same cases as the desktop's files/tests/test_month_end.py; expected
// values are worked out by hand from the listed observations.
import test from "node:test";
import assert from "node:assert/strict";
import * as S from "../../../assets/js/cpi/schema.js";
import * as D from "../../../assets/js/cpi/dates.js";
import * as E from "../../../assets/js/cpi/engine.js";
import { createFredClient, planFredRequests } from "../../../assets/js/cpi/fred.js";
import { LIMITS } from "../../../_services/cpi-data-gateway/src/gateway.js";

const KEY = "abcdefghij0123456789abcdefghij01";
const COLUMN = Object.fromEntries(S.FRED_SERIES.map(c => [c.sourceId, c]));
const index = id => S.SERIES.findIndex(c => c.sourceId === id);

// The FRED client with a gateway answering from { series id: [[day, text]] }; the rest "1.0" every month.
function client(series, asked = {}) {
  const fetchImpl = async (url, init) => {
    const { series_id: id, observation_start: start, observation_end: end } = JSON.parse(init.body);
    (asked[id] ||= []).push([start, end]);
    const rows = series[id] || D.monthRange(start.slice(0, 7), end.slice(0, 7)).map(ym => [`${ym}-01`, "1.0"]);
    const observations = rows.filter(([d]) => d >= start && d <= end).map(([date, value]) => ({ date, value }));
    return new Response(JSON.stringify({ schema: "cpi-data-gateway.observations.v1", series_id: id, observation_start: start, observation_end: end, count: observations.length, observations }), { status: 200 });
  };
  return createFredClient({ gatewayUrl: "https://gw.example.workers.dev", fetchImpl, sleep: async () => {} });
}
async function dataset(series, start, end, today) {
  const { series: fred } = await client(series).fetchRange(start, end, KEY, { today });
  const none = Object.fromEntries(S.STATCAN_SERIES.map(c => [c.id, E.seriesResult({})]));
  return E.buildDataset({ start, end, seriesById: { ...none, ...fred }, today });
}
const cell = (ds, id, ym) => { const row = ds.rows.find(r => r.date === `${ym}-01`); return [row.values[index(id)], row.reasons[index(id)]]; };

const FINAL_CASES = [
  // October 2026 ends on a Saturday: DFF has a value for it, the weekday series end on Friday 30.
  ["DFF", [["2026-10-28", "3.83"], ["2026-10-29", "3.83"]], "2026-10", "2026-11-02", null],
  ["DFF", [["2026-10-29", "3.83"], ["2026-10-30", "3.87"]], "2026-10", "2026-11-02", null], // Friday's value; Saturday's is not out
  ["DFF", [["2026-10-29", "3.83"], ["2026-10-30", "3.87"], ["2026-10-31", "3.87"]], "2026-10", "2026-11-03", 3.87],
  ["T10Y2Y", [["2026-10-28", "0.50"], ["2026-10-29", "0.52"]], "2026-10", "2026-11-02", null],
  ["T10Y2Y", [["2026-10-29", "0.52"], ["2026-10-30", "0.47"]], "2026-10", "2026-11-02", 0.47],
  ["SP500", [["2026-11-25", "6833.00"], ["2026-11-26", "."], ["2026-11-27", "6850.00"]], "2026-11", "2026-12-01", null],
  ["SP500", [["2026-11-27", "6850.00"], ["2026-11-30", "6795.50"]], "2026-11", "2026-12-01", 6795.5],
  // Time passing is no proof: six weeks later the source still stops before the month's end.
  ["SP500", [["2026-11-27", "6850.00"]], "2026-11", "2027-01-15", null],
  // March 2024 ends on Good Friday. "." says there is no value, which can also mean "not yet".
  ["SP500", [["2024-03-28", "5254.35"], ["2024-03-29", "."]], "2024-03", "2024-04-01", null],
  ["SP500", [["2024-03-28", "5254.35"], ["2024-03-29", "."], ["2024-04-01", "."]], "2024-03", "2024-04-02", null],
  ["SP500", [["2024-03-28", "5254.35"], ["2024-03-29", "."], ["2024-04-01", "5243.77"]], "2024-03", "2024-04-02", 5254.35],
  ["T10Y2Y", [["2021-05-27", "1.46"], ["2021-05-28", "1.44"], ["2021-06-01", "1.46"]], "2021-05", "2026-11-03", 1.44], // Memorial Day, no row
  ["DFF", [["2023-12-29", "5.32"], ["2023-12-30", "5.31"], ["2023-12-31", "."]], "2023-12", "2024-01-02", null],
  ["DFF", [["2023-12-29", "5.32"], ["2023-12-30", "5.31"], ["2023-12-31", "."], ["2024-01-01", "5.33"]], "2023-12", "2024-01-03", 5.31],
];
for (const [id, rows, ym, today, value] of FINAL_CASES) {
  test(`${id} ${ym} asked on ${today} with ${rows.at(-1).join(" ")} last: ${value === null ? "not final yet, blank with its reason" : value}`, async () => {
    const ds = await dataset({ [id]: [...rows].reverse() }, ym, ym, today); // the order of the answer does not matter
    assert.deepEqual(cell(ds, id, ym), value === null ? [null, "not_final"] : [value, null]);
    assert.equal(E.toCsv(ds).split("\r\n")[1].split(",")[index(id) + 1], value === null ? "" : E.pyFloat(value));
  });
}

test("the month the calendar is in keeps its own reason; earlier months and other columns are kept", async () => {
  const series = {
    DFF: [["2026-09-30", "4.08"], ["2026-10-29", "3.83"]],
    SP500: [["2026-09-30", "6650.10"], ["2026-10-30", "6731.42"], ["2026-11-02", "6740.00"]],
    T10Y2Y: [["2026-09-30", "0.55"], ["2026-10-30", "0.47"], ["2026-11-02", "0.48"]],
  };
  const ds = await dataset(series, "2026-09", "2026-11", "2026-11-02");
  assert.deepEqual(["2026-09", "2026-10", "2026-11"].map(ym => cell(ds, "DFF", ym)), [[4.08, null], [null, "not_final"], [null, "incomplete_month"]]);
  assert.deepEqual(["2026-09", "2026-10", "2026-11"].map(ym => cell(ds, "SP500", ym)), [[6650.1, null], [6731.42, null], [null, "incomplete_month"]]);
  assert.deepEqual(cell(ds, "FEDFUNDS", "2026-10"), [1, null]);
  assert.ok(E.REASONS.not_final && /last day/.test(D.INCOMPLETE_MONTH_NOTE));
});

test("later days are evidence, never values, and the requests stay inside the gateway's limits", async () => {
  const asked = {};
  const out = await client({ SP500: [["2024-01-31", "4845.65"], ["2024-02-29", "5096.27"], ["2024-03-01", "5137.08"]] }, asked).fetchRange("2024-01", "2024-02", KEY, { today: "2026-11-03" });
  assert.deepEqual(out.series.us_sp500_eom.values, { "2024-01": 4845.65, "2024-02": 5096.27 });
  assert.deepEqual(asked.SP500, [["2024-01-01", "2024-03-10"]], "ten days past the last month");
  assert.deepEqual(asked.GS10, [["2024-01-01", "2024-02-29"]], "monthly series: the months asked for");
  // The current month cannot be passed: the gateway refuses days after it.
  const current = planFredRequests("2026-10", "2026-11", { today: "2026-11-03" });
  assert.ok(current.every(p => p.end === "2026-11-30"));
  // Only the last window reaches past its months, so no day is asked for twice.
  const plan = planFredRequests("1954-07", "2024-06", { today: "2026-11-03" }).filter(p => p.column.sourceId === "DFF");
  assert.equal(plan.length, 7);
  plan.slice(1).forEach((p, i) => assert.equal(D.addDays(plan[i].end, 1), p.start));
  assert.equal(plan.at(-1).end, "2024-07-10");
  const days = p => (Date.parse(p.end) - Date.parse(p.start)) / 86400000;
  assert.ok(plan.every(p => days(p) <= LIMITS.maxDailySpanDays), `${days(plan.at(-1))} days in the longest window`);
});

test("random histories cut at random days: every value shown is the one of the complete history", async () => {
  let seed = 20261225;
  const random = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  let checked = 0;
  let blank = 0;
  for (let round = 0; round < 120; round += 1) {
    const id = ["DFF", "SP500", "T10Y2Y"][Math.floor(random() * 3)];
    const first = `${2017 + Math.floor(random() * 9)}-${String(1 + Math.floor(random() * 12)).padStart(2, "0")}-01`;
    const rows = [];
    for (let i = 0; i < 110; i += 1) {
      const d = D.addDays(first, i);
      if (id !== "DFF" && new Date(`${d}T00:00:00Z`).getUTCDay() % 6 === 0) continue;
      rows.push([d, random() < 0.06 ? null : Math.round(100 + 800 * random()) / 100]);
    }
    const months = [...new Set(rows.map(([d]) => d.slice(0, 7)))].slice(0, 3);
    const cut = D.addDays(first, 20 + Math.floor(random() * 90));
    const end = months[Math.floor(random() * 3)];
    const { series } = await client({ [id]: rows.filter(([d]) => d <= cut).map(([d, v]) => [d, v === null ? "." : String(v)]) }).fetchRange(months[0], end, KEY, { today: "2028-01-10" });
    const { values, flags } = series[COLUMN[id].id];
    for (const ym of months.filter(m => m <= end)) {
      const inMonth = rows.filter(([d]) => d.startsWith(ym));
      if (ym in values) {
        checked += 1;
        assert.equal(values[ym], inMonth.filter(([, v]) => v !== null).at(-1)[1], `${id} ${ym} cut at ${cut}`); // reference: plain search in the complete history
      } else {
        blank += 1;
        const last = rows.filter(([d, v]) => d <= cut && v !== null).at(-1)?.[0] || first;
        assert.ok(last < inMonth.at(-1)[0], `${id} ${ym} cut at ${cut}: a month the source has reached the end of must have its value`);
        if (last.startsWith(ym)) assert.equal(flags[ym], "not_final");
      }
    }
  }
  assert.ok(checked > 120 && blank > 40, `${checked} values, ${blank} blanks`);
});

test("the date is New York's, whatever the visitor's time zone", () => {
  const at = iso => D.easternDate(new Date(iso));
  assert.equal(at("2026-11-30T20:00:00Z"), "2026-11-30", "1 December 05:00 in Tokyo is 15:00 in New York, before the close");
  assert.equal(at("2026-12-01T04:59:00Z"), "2026-11-30");
  assert.equal(at("2026-12-01T05:00:00Z"), "2026-12-01");
  assert.equal(at("2026-07-01T03:59:00Z"), "2026-06-30", "daylight saving time: midnight is 04:00 UTC");
  assert.equal(at("2026-07-01T04:00:00Z"), "2026-07-01");
  assert.equal(D.currentMonth(new Date("2026-12-01T04:59:00Z")), "2026-11");
  assert.equal(D.currentMonth("2026-12-01"), "2026-12");
  assert.throws(() => D.parseMonths("single", "2026", "12", "", "", { today: new Date("2026-12-01T04:59:00Z") }), /New York/);
});
