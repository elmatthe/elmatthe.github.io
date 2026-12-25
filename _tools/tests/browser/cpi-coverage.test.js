// Browser test: CPI Web Scraper web app, what the page says when part of a dataset is missing
// (mocked sources, no network, no real key):
//   1. part of the history fails, then the sources recover and are asked again without a reload;
//   2. an answer of an unexpected shape is not kept;
//   3. a second fetch replaces the one that is running;
//   4. month-end values (DFF, S&P 500, 10Y-2Y) around the end of a month, in New York time.
"use strict";
const path = require("path");
const fs = require("fs");
const os = require("os");
const { SITE_URL, CPI_KEY, CPI_GATEWAY, launch, mockCpiSources, watchNetwork, checker } = require("./harness");

const PAGE = `${SITE_URL}/projects/cpi-webscraper/`;
const OUT = fs.mkdtempSync(path.join(os.tmpdir(), "cpi-coverage-"));
const [YEAR, MONTH] = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit" }).formatToParts(new Date()).filter(p => p.type !== "literal").map(p => Number(p.value));

// at: the browser's clock (a mode.now function gives the mocked sources the same time).
async function open(browser, mode = {}, { gateway = false, width = 1440, height = 900, timezoneId, at } = {}) {
  const context = await browser.newContext({ acceptDownloads: true, viewport: { width, height }, ...(timezoneId ? { timezoneId } : {}) });
  if (at) await context.clock.install({ time: new Date(at) });
  const calls = await mockCpiSources(context, mode);
  const page = await context.newPage();
  const net = watchNetwork(page);
  await page.goto(gateway ? `${PAGE}?gateway=${encodeURIComponent(CPI_GATEWAY)}` : PAGE, { waitUntil: "networkidle" });
  await page.waitForSelector('#cpi-app[data-ready="true"]');
  return { context, page, calls, net };
}
const idle = page => page.waitForFunction(() => document.querySelector("#cpi-app").getAttribute("aria-busy") === "false" && !/^Fetching/.test(document.querySelector("#cpiStatus").textContent), null, { timeout: 60000 });
async function range(page, y, m, y2, m2) {
  await page.check('input[name="cpiMode"][value="range"]');
  for (const [id, value] of [["#cpiYear", y], ["#cpiMonth", m], ["#cpiYear2", y2], ["#cpiMonth2", m2]]) await page.fill(id, String(value));
}
async function fetchNow(page) { await page.click("#cpiFetch"); await idle(page); }
async function csvOf(page, name) {
  const [file] = await Promise.all([page.waitForEvent("download"), page.click("#cpiCsv")]);
  const target = path.join(OUT, name);
  await file.saveAs(target);
  return { text: fs.readFileSync(target, "utf8") };
}
const tableRows = page => page.$$eval("#cpiPanel tbody tr", rows => rows.map(r => [...r.children].map(c => c.textContent.trim())));

(async () => {
  const { check, done } = checker();
  const browser = await launch();

  /* ---------- 1. part of the history fails, then the sources recover (no reload) ---------- */
  {
    const mode = { statcanLocked: ["1993-01"], fredFail: ["DFF 1994-07-01"] };
    const { context, page, calls, net } = await open(browser, mode, { gateway: true });
    const text = async id => (await page.locator(id).innerText()).replace(/\s+/g, " ");
    await page.fill("#cpiKey", CPI_KEY);
    await range(page, 1913, 1, YEAR, MONTH);
    await fetchNow(page);
    const status = await text("#cpiStatus");
    check(/18 of 18 series have data, partially populated dataset\. 720 values could not be fetched: columns B–F for 1993-01 to 2002-12 \(Source temporarily unavailable\); column M for 1994-07 to 2004-06/.test(status), `failed parts: the dataset is not called complete, and the missing months are named (${status})`);
    check(await page.locator("#cpiStatus").getAttribute("data-tone") === "warn", "failed parts: the status is a warning");
    check(/Partially populated/.test(await text("#cpiTiles")) && /Values not fetched 720/i.test(await text("#cpiTiles")), `failed parts: the tiles say so (${await text("#cpiTiles")})`);
    check(/720 values are blank because a request failed/.test(await text("#cpiQuality")), "failed parts: a data-quality note says that a request failed");
    check(/B Headline CPI - Unadjusted CDN: 1993-01 to 2002-12 not fetched/.test(await text("#cpiSourceStatus")) && /M Monthly Fed Fund Rate - EOP US: 1994-07 to 2004-06 not fetched/.test(await text("#cpiSourceStatus")), "failed parts: the source status names the months of each series");
    const jump = async ym => { await page.fill("#cpiJumpTo", ym); await page.locator("#cpiJumpTo").press("Enter"); return (await tableRows(page)).find(r => r[0] === `${ym}-01`); };
    check((await jump("1995-06")).slice(1).every(v => v === "Unavailable") && (await jump("1992-12")).slice(1).every(v => /^\d/.test(v)), "failed parts: only their months are blank");
    const holed = await csvOf(page, "partial.csv");
    const line = ym => holed.text.split("\r\n").find(l => l.startsWith(`${ym}-01,`)).split(",");
    check(holed.text.split("\r\n")[0].split(",").length === 19 && line("1995-06").length === 19 && line("1995-06").slice(1, 6).every(v => v === "") && line("1995-06")[6] !== "" && line("1995-06")[12] === "" && line("2004-07")[12] !== "", "failed parts: the CSV keeps its nineteen columns, the valid values and empty cells");
    check(/720 of its values are blank because a request failed/.test(await text("#cpiStatus")) && await page.locator("#cpiStatus").getAttribute("data-tone") === "warn", "failed parts: the download message repeats what is missing");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(80);
    check(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth) && await page.locator("#cpiStatus").isVisible(), "failed parts at 390x844: readable without horizontal scrolling");
    await page.setViewportSize({ width: 1440, height: 900 });
    const sent = calls.statcan.length;
    mode.statcanLocked = []; mode.fredFail = [];
    await fetchNow(page);
    check(/18 of 18 series have data, complete dataset\. Download CSV/.test(await text("#cpiStatus")) && await page.locator("#cpiStatus").getAttribute("data-tone") === "ok", `after the sources recover: complete (${await text("#cpiStatus")})`);
    check(calls.statcan.length === sent + 1 && /1 request and 11 answers reused/.test(await text("#cpiSourceStatus")), `after the sources recover: only the missing part is asked for (${calls.statcan.length - sent})`);
    check(!/Values not fetched/i.test(await text("#cpiTiles")) && !/request failed/.test(await text("#cpiQuality")), "after the sources recover: no warning is left");
    check(net.errors.length === 0, `no console errors (${net.errors.join("; ")})`);
    await context.close();
  }

  /* ---------- 2. an answer of an unexpected shape is not kept ---------- */
  {
    const { context, page, calls } = await open(browser, { statcanUnusable: 1 });
    await page.fill("#cpiYear", "2024");
    await page.fill("#cpiMonth", "3");
    await fetchNow(page);
    check((await tableRows(page))[0].slice(1).every(v => v === "Source error") && /5 values could not be fetched: columns B–F for 2024-03 \(Provider error\)/.test(await page.locator("#cpiStatus").innerText()), `unusable answer: nothing is shown as a value (${await page.locator("#cpiStatus").innerText()})`);
    check(/ 1 request ·/.test(await page.locator("#cpiSourceStatus").innerText()) && calls.statcan.length === 1, "unusable answer: one request, counted once");
    await fetchNow(page);
    check((await tableRows(page))[0].slice(1).every(v => /^\d+\.\d$/.test(v)) && calls.statcan.length === 2, `unusable answer: the next fetch asks again and succeeds (${calls.statcan.length} requests)`);
    await fetchNow(page);
    check(calls.statcan.length === 2 && /0 requests and 1 answer reused/.test(await page.locator("#cpiSourceStatus").innerText()), "the good answer is reused as before");
    await context.close();
  }

  /* ---------- 3. a second fetch replaces the one that is running ---------- */
  {
    let release;
    const hold = () => new Promise(r => { release = r; });
    const mode = { statcanHold: hold() };
    const { context, page } = await open(browser, mode);
    await range(page, 2024, 1, 2024, 6);
    await page.click("#cpiFetch");
    await page.waitForFunction(() => document.querySelector("#cpi-app").getAttribute("aria-busy") === "true");
    await page.fill("#cpiYear", "2023");
    await page.locator("#cpiYear").press("Enter");
    await page.waitForTimeout(300);
    const running = await page.locator("#cpiStatus").innerText();
    check(/^Fetching 2023-01 to 2024-06/.test(running) && await page.locator("#cpi-app").getAttribute("aria-busy") === "true" && await page.locator("#cpiCancel").isEnabled(), `the replaced fetch does not say "Cancelled" over the running one (${running})`);
    release();
    await idle(page);
    check(/Fetched 18 months \(2023-01 to 2024-06\)/.test(await page.locator("#cpiStatus").innerText()) && (await page.locator("#cpiPageText").innerText()).includes("18 months"), "only the second fetch is shown");
    // Clear stops a running fetch, which then has nothing more to say.
    mode.statcanHold = hold();
    await range(page, 2022, 1, 2022, 6);
    await page.click("#cpiFetch");
    await page.waitForFunction(() => document.querySelector("#cpi-app").getAttribute("aria-busy") === "true");
    await page.click("#cpiClear");
    release();
    await page.waitForTimeout(300);
    const cleared = await page.locator("#cpiStatus").innerText();
    check(/^Cleared\./.test(cleared) && await page.locator("#cpi-app").getAttribute("aria-busy") !== "true" && await page.locator("#cpiResults").isHidden(), `a fetch stopped by Clear does not say "Cancelled" over it (${cleared})`);
    await context.close();
  }

  /* ---------- 4. month-end values around the end of a month ---------- */
  {
    // Monday 2 November 2026, 10:00 in New York: FRED has DFF and 10Y-2Y to Thursday 29, the index to Friday 30.
    let time = Date.parse("2026-11-02T15:00:00Z");
    const mode = { now: () => time, fredDailyTo: { DFF: "2026-10-29", T10Y2Y: "2026-10-29", SP500: "2026-10-30" } };
    const { context, page } = await open(browser, mode, { gateway: true, at: time });
    check(await page.inputValue("#cpiYear") === "2026" && await page.inputValue("#cpiMonth") === "10", "the form starts with the last finished month");
    await page.fill("#cpiKey", CPI_KEY);
    await fetchNow(page);
    await page.click("#cpiTab-rates");
    const rates = (await tableRows(page))[0];
    check(/^\d/.test(rates[1]) && rates[2] === "Not final yet" && rates[3] === "Not final yet" && /^\d/.test(rates[4]), `just after the month: fed funds and the spread wait for the month's end (${rates.join(" | ")})`);
    await page.click("#cpiTab-other");
    check(/^\d/.test((await tableRows(page))[0][2]), "just after the month: the index has its last trading day");
    const early = (await csvOf(page, "early.csv")).text.split("\r\n")[1].split(",");
    check(early[12] === "" && early[13] !== "" && early[14] === "" && early.length === 19, `just after the month: blank in the CSV too (${early.slice(12, 15).join("|")})`);
    check(/last day/.test(await page.locator("#cpiReasons").evaluate(n => n.textContent)), "the reason is explained");
    time = Date.parse("2026-11-04T15:00:00Z");
    mode.fredDailyTo = {};
    await context.clock.setSystemTime(new Date(time));
    await fetchNow(page);
    await page.click("#cpiTab-rates");
    const settled = (await tableRows(page))[0];
    check([1, 2, 3, 4, 5].every(i => /^-?\d/.test(settled[i])), `two days later: every value is there (${settled.join(" | ")})`);
    await context.close();
  }
  {
    // The last day of October has no value in FRED, and November's first days do (CPI-02): Saturday 31 for DFF,
    // Friday 30 for the index. Neither Friday's rate nor Thursday's index is the end of the month.
    const time = Date.parse("2026-11-04T15:00:00Z");
    const mode = { now: () => time, fredLacks: { DFF: ["2026-10-31"], SP500: ["2026-10-30"] } };
    const { context, page } = await open(browser, mode, { gateway: true, at: time });
    await page.fill("#cpiKey", CPI_KEY);
    await fetchNow(page);
    await page.click("#cpiTab-rates");
    const rates = (await tableRows(page))[0];
    check(/^\d/.test(rates[1]) && rates[2] === "Last day missing" && /^-?\d/.test(rates[3]), `last day missing: no earlier rate is shown as month-end, the spread keeps its value (${rates.join(" | ")})`);
    await page.click("#cpiTab-other");
    check((await tableRows(page))[0][2] === "Last day missing", "last day missing: nor an earlier index");
    const why = await page.locator("#cpiReasons").evaluate(n => n.textContent);
    check(/FRED has later values but none for the last day of the month, and no US market holiday explains it/.test(why) && /Last day missing \(2 on all pages\)/.test(why) && !/Not final yet \(/.test(why), "last day missing: both cells are counted and explained as that, none as a delay");
    const gaps = (await csvOf(page, "lacking.csv")).text.split("\r\n")[1].split(",");
    check(gaps[12] === "" && gaps[13] === "" && gaps[14] !== "" && gaps.length === 19, `last day missing: blank in the CSV too (${gaps.slice(12, 15).join("|")})`);
    mode.fredLacks = {};
    await fetchNow(page);
    check(/^\d/.test((await tableRows(page))[0][2]), "once the source has it, the value is there");
    await context.close();
  }
  {
    // 1 December 05:00 in Tokyo is 30 November 15:00 in New York: November is not over there.
    const time = Date.parse("2026-11-30T20:00:00Z");
    const { context, page } = await open(browser, { now: () => time }, { gateway: true, at: time, timezoneId: "Asia/Tokyo", width: 390, height: 844 });
    check(await page.inputValue("#cpiMonth") === "10", "in Tokyo on 1 December: the last finished month is October");
    await page.fill("#cpiKey", CPI_KEY);
    await page.fill("#cpiMonth", "11");
    await fetchNow(page);
    await page.click("#cpiTab-other");
    check((await tableRows(page))[0][2] === "Month not over", `in Tokyo on 1 December: no value for November's end before New York has closed (${(await tableRows(page))[0].join(" | ")})`);
    await context.close();
  }
  {
    // A fetch that starts on 30 November at 23:59:30 in New York and gets its answers after midnight.
    const start = Date.parse("2026-12-01T04:59:30Z");
    let release;
    const mode = { now: () => start, fredDailyTo: { DFF: "2026-11-27", SP500: "2026-11-27", T10Y2Y: "2026-11-27" }, statcanHold: new Promise(r => { release = r; }) };
    const { context, page } = await open(browser, mode, { gateway: true, at: start, timezoneId: "America/New_York" });
    await page.fill("#cpiKey", CPI_KEY);
    await page.fill("#cpiMonth", "11");
    await page.click("#cpiFetch");
    await page.waitForFunction(() => document.querySelector("#cpi-app").getAttribute("aria-busy") === "true");
    await context.clock.setSystemTime(new Date(start + 3600000));
    release();
    await idle(page);
    await page.click("#cpiTab-rates");
    const row = (await tableRows(page))[0];
    check(row[2] === "Month not over" && row[3] === "Month not over", `a fetch across midnight keeps the date it started with (${row.join(" | ")})`);
    await context.close();
  }

  await browser.close();
  process.exit(done() ? 1 : 0);
})().catch(error => { console.error(error); process.exit(1); });
