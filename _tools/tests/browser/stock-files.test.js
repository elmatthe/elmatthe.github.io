// Browser test: price files with holes, old prices, half-filled columns and splits in the Stock
// Comparison web app. Every figure shown is checked against a value worked out here, and every
// figure or security left out must be explained on the page and in the exports (SW-01, SW-02,
// SW-04, WSW-02). No market-data source is used.
"use strict";
const path = require("path");
const fs = require("fs");
const os = require("os");
const { execFileSync } = require("child_process");
const { SITE_URL, launch, mockMarketData, watchNetwork, checker, disallowedRequests } = require("./harness");

const PAGE = `${SITE_URL}/projects/stock-data-dashboard-tool/?mdgateway=none`;
const OUT = fs.mkdtempSync(path.join(os.tmpdir(), "stock-files-test-"));
const DAY = 86400000;

(async () => {
  const { check, done } = checker();
  const browser = await launch();
  const context = await browser.newContext({ acceptDownloads: true, viewport: { width: 1440, height: 900 } });
  const calls = await mockMarketData(context, {});
  const page = await context.newPage();
  const net = watchNetwork(page);
  const status = () => page.locator("#sddCompareStatus").innerText();
  const waitCompare = () => page.waitForFunction(() => !document.querySelector("#sddRunCompare").disabled && !/Loaded|Requesting|Reading|Generating|Normalizing/.test(document.querySelector("#sddCompareStatus").textContent), null, { timeout: 60000 });
  await page.goto(PAGE, { waitUntil: "networkidle" });
  await page.waitForSelector('#sdd-app[data-ready="true"]');

  await page.check('input[name="source"][value="csv"]');
  const weekdaysTo = (end, count) => { const out = []; for (let t = Math.floor(end / DAY) * DAY; out.length < count; t -= DAY) if (![0, 6].includes(new Date(t).getUTCDay())) out.unshift(new Date(t).toISOString().slice(0, 10)); return out; };
  const YEAR = weekdaysTo(Date.now() - DAY, 270);
  const wave = i => 100 * Math.exp(0.0004 * i + 0.012 * Math.sin(1.7 * i));
  const file = (ticker, days, price = wave, adjusted = null) => [`${ticker},Close${adjusted ? ",Adj Close" : ""},Currency`.replace(ticker, "Date"), ...days.map((day, i) => `${day},${price(i, day).toFixed(6)}${adjusted ? `,${adjusted(i, day).toFixed(6)}` : ""},USD`)].join("\n");
  const compareFiles = async (files, horizon, basis = "adjusted") => {
    await page.setInputFiles("#sddCsvFiles", Object.entries(files).map(([ticker, text]) => ({ name: `${ticker}.csv`, mimeType: "text/csv", buffer: Buffer.from(text) })));
    await page.waitForFunction(n => new RegExp(`Loaded ${n} tickers`).test(document.querySelector("#sddCompareStatus").textContent), Object.keys(files).length);
    await page.selectOption("#sddNormalize", "off");
    await page.selectOption("#sddBasis", basis);
    await page.selectOption("#sddHorizon", horizon);
    await page.click("#sddRunCompare");
    await waitCompare();
    return Object.fromEntries(await page.$$eval("#sddMetricsTable tbody tr", trs => trs.map(tr => [tr.children[0].textContent, [...tr.children].map(c => c.textContent)])));
  };
  const said = () => page.locator("#sddCompareWarnings").innerText();
  const notice = () => page.locator("#sddCompareNotice").innerText();
  const index = new Map(YEAR.map((day, i) => [day, i]));
  const from = YEAR.slice(-250);
  const hole = from.filter((_, i) => i < 60 || i >= 190), week = from.filter((_, i) => i < 120 || i >= 125);
  const same = (_, day) => wave(index.get(day));
  let shown = await compareFiles({ FULL: file("FULL", YEAR, same), HOLE: file("HOLE", hole, same), WEEK: file("WEEK", week, same) }, "9M");
  // The reference: from the last price on or before the start requested to yesterday's (SW-05).
  const baseOf = async () => { const start = /requested (\d{4}-\d{2}-\d{2})/.exec(await page.locator("#sddCompareMeta").innerText())[1]; return YEAR.filter(day => day <= start).length - 1; };
  const [first9, last9] = shown.FULL[9].split(" → ").map(day => index.get(day));
  const expected9 = Math.exp(Math.log(wave(last9) / wave(first9)) / (last9 - first9) * 252) - 1;
  check(last9 === YEAR.length - 1 && first9 === await baseOf() && shown.FULL[4] === `${(expected9 * 100).toFixed(2)}%` && shown.FULL[8] === String(last9 - first9) && !/—|≈/.test(shown.FULL.slice(3, 9).join(" ")),
    `a complete series keeps its figures (${shown.FULL.slice(3, 9).join(", ")}; reference ${(expected9 * 100).toFixed(2)}%)`);
  check(shown.HOLE.slice(4, 7).join() === "—,—,—" && /^-?[\d.]+%$/.test(shown.HOLE[3]) && /^-?[\d.]+%$/.test(shown.HOLE[7]), `six months without prices: no annualized figure, total return and drawdown stay (${shown.HOLE.slice(3, 9).join(", ")})`);
  check(shown.WEEK.slice(4, 7).every(v => v.startsWith("≈ ")), `one missing week: marked as approximate (${shown.WEEK.slice(3, 9).join(", ")})`);
  const holeText = await said();
  check(holeText.includes(`(nothing between ${hole[59]} and ${hole[60]})`) && holeText.includes(`WEEK: it has no prices between ${week[119]} and ${week[120]}, so its annualized return, volatility and Sharpe ratio are only approximate.`), "both are explained with their dates");
  check(await page.locator("#sddCorrelation td.sdd-corr-cell").count() === 9, "correlations over the shared intervals remain");
  for (const [width, height] of [[390, 844], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    await page.waitForTimeout(100);
    const m = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
    check(m[0] <= m[1], `${width}x${height}: the longer notes cause no horizontal scrolling (${m.join("/")})`);
  }
  await page.click("#sddTab-export");
  const [holeCsv] = await Promise.all([page.waitForEvent("download"), page.click("#sddExportMetrics")]);
  await holeCsv.saveAs(path.join(OUT, "hole.csv"));
  const holeLines = fs.readFileSync(path.join(OUT, "hole.csv"), "utf8").split(/\r?\n/);
  check(holeLines.find(l => l.startsWith("HOLE,")).split(",").slice(5, 8).join() === ",," && holeLines.filter(l => /^Note,/.test(l)).length === 2, "the metrics file leaves the cells empty and says why");
  await page.click("#sddTab-snapshot");
  await page.fill("#sddSnapshotTicker", "HOLE");
  await page.click("#sddSnapshotRun");
  await page.waitForFunction(() => /HOLE loaded/.test(document.querySelector("#sddSnapshotStatus").textContent));
  check(/1Y volatility\s*—/.test(await page.locator("#sddSnapshotMarket").innerText()) && /HOLE: annualized return, volatility and Sharpe ratio are left out/.test(await page.locator("#sddSnapshotSource").innerText()), "the snapshot leaves the volatility out too, with the reason");
  await page.click("#sddTab-compare");

  // Where each horizon starts, and that half a year of prices is not marked as less (SW-05).
  const yearEnd = `${new Date().getUTCFullYear() - 1}-12-31`;
  for (const [horizon, short] of [["6M", false], ["1M", true], ...(YEAR.at(-1) > yearEnd ? [["YTD", null]] : [])]) {
    shown = await compareFiles({ FULL: file("FULL", YEAR, same), REF: file("REF", YEAR, i => 50 + i % 7) }, horizon);
    const [first, last] = shown.FULL[9].split(" → ").map(day => index.get(day));
    const marked = shown.FULL.slice(4, 7).some(v => v.startsWith("≈ ")), warned = /from less than six months of data/.test(await said());
    check(first === await baseOf() && last === YEAR.length - 1 && shown.FULL[3] === `${((wave(last) / wave(first) - 1) * 100).toFixed(2)}%` && shown.FULL[8] === String(last - first) && (short === null || (marked === short && warned === short)),
      `${horizon}: from the last close on or before its start (${shown.FULL[9]}: ${shown.FULL[3]}, ${shown.FULL[8]} returns), ${marked ? "marked as" : "not called"} less than six months`);
    if (horizon === "YTD") check(YEAR[first] <= yearEnd && YEAR[first + 1] > yearEnd, `YTD starts from the last close of the year before (${YEAR[first]})`);
  }

  // A price that grows at a constant rate (SW-07).
  const growth = ["Date,Close,Currency", ...YEAR.map((day, i) => `${day},${100 * Math.exp(0.0004 * i)},USD`)].join("\n");
  shown = await compareFiles({ GEO: growth, FULL: file("FULL", YEAR, same) }, "9M");
  const growthText = await said();
  check(shown.GEO[6] === "—" && shown.GEO[5] === "0.00%" && !/^0\.00%$|—/.test(shown.GEO[3]) && shown.FULL[6] !== "—" && growthText.includes("GEO: its returns do not vary in this window, so its Sharpe ratio, and correlations and betas against it, are not defined.") && !/did not change/.test(growthText),
    `constant growth has no Sharpe ratio and is not called unchanged (${shown.GEO.slice(3, 9).join(", ")})`);

  // Three adjusted closes in 210 rows.
  shown = await compareFiles({ FULL: file("FULL", YEAR, same, same), THREE: file("THREE", from.slice(-210), same, same).split("\n").map((l, i) => (i === 0 || [1, 121, 210].includes(i) ? l : l.replace(/,[\d.]+,USD$/, ",,USD"))).join("\n") }, "9M");
  check(shown.THREE.slice(4, 7).join() === "—,—,—" && /THREE: \d+ of its \d+ prices in this period have no adjusted close \(/.test(await said()) && /choose "Close" as the price basis to use them/.test(await said()), `a mostly empty adjusted column gives no fantastic figure (${shown.THREE.slice(3, 9).join(", ")})`);

  // 1D: prices from different days, and one that is 300 days old.
  const two = YEAR.slice(-2), OLD = weekdaysTo(Date.now() - 300 * DAY, 60), LATE = YEAR.slice(0, -2);
  shown = await compareFiles({ NEW1: file("NEW1", YEAR), NEW2: file("NEW2", YEAR, i => 50 + i % 5), OLD: file("OLD", OLD) }, "1D");
  check(await status() === "Comparison complete: 2 securities, 1D, daily prices. 1 ticker skipped." && !shown.OLD, `1D: the security without a recent price is not compared (${await status()})`);
  check((await notice()).includes(`OLD: its latest price is from ${OLD.at(-1)}. A 1D return needs the two latest sessions, so it is left out.`), "1D: the notice gives the date of its last price");
  check(shown.NEW1[9] === `${two[0]} → ${two[1]}` && shown.NEW1[3] === `${((wave(YEAR.length - 1) / wave(YEAR.length - 2) - 1) * 100).toFixed(2)}%` && !/different days/.test(await said()), `1D: the return is of the dates shown (${shown.NEW1[9]})`);
  shown = await compareFiles({ NEW1: file("NEW1", YEAR), LATE: file("LATE", LATE) }, "1D");
  check(shown.LATE[9] === `${LATE.at(-2)} → ${LATE.at(-1)}` && (await said()).includes(`these 1D returns are for different days: NEW1 ${two[0]} to ${two[1]}; LATE ${LATE.at(-2)} to ${LATE.at(-1)}.`), "1D: returns of different days are named");

  // One of two left, and none left.
  shown = await compareFiles({ NEW1: file("NEW1", YEAR), OLD: file("OLD", OLD) }, "1D");
  check(await status() === "Only NEW1 could be analysed, so there is nothing to compare it with (1D, daily prices). 1 ticker skipped." && Object.keys(shown).join() === "NEW1" && await page.locator("#sddCompareResult").isVisible(), `one security left keeps its results (${await status()})`);
  const halved = file("X", YEAR, i => (100 + i % 3) * (i >= 200 ? 0.5 : 1));
  shown = await compareFiles({ NEW1: file("NEW1", YEAR), NEW2: file("NEW2", YEAR, i => 50 + i % 4), HALF: halved }, "1Y");
  check(await status() === "Comparison complete: 2 securities, 1Y, daily prices. 1 ticker skipped." && /HALF was left out: its closes move by a split-like ratio \(-\d\d\.\d% on /.test(await notice()) && /name the column "Adj Close" in the file/.test(await notice()), "a split-like fall in a file excludes only that security, and says how to include it");
  await compareFiles({ HALF: halved, HALF2: halved }, "1Y");
  check(await status() === "None of the 2 tickers can be analysed for this period." && await page.locator("#sddCompareStatus").getAttribute("data-tone") === "error" && await page.locator("#sddCompareResult").isHidden() && await page.locator("#sddExportXlsx").isDisabled(), `nothing usable is said plainly, with no old result left (${await status()})`);
  check(/HALF was left out: /.test(await notice()) && /HALF2 was left out: /.test(await notice()), "with every reason");
  const crash = i => (100 + i % 3) * (i >= 200 ? 0.8 : 1);
  shown = await compareFiles({ NEW1: file("NEW1", YEAR), FALL: file("FALL", YEAR, crash, i => crash(i) * 0.99), SPLIT2: file("SPLIT2", YEAR, i => (100 + i % 3) * (i >= 200 ? 0.5 : 1), i => (100 + i % 3) * 0.5) }, "1Y", "close");
  check(Boolean(shown.FALL) && !shown.SPLIT2 && (await notice()).includes(`SPLIT2 was left out: its adjusted closes show a 2-for-1 split on ${YEAR[200]} (or a payout of that size), for which its closes are not adjusted`), "with both columns, a 20% fall stays and a real split is recognised");

  // 1D at a pinned moment, Wednesday 2026-11-25 15:00 UTC (WSW-02). By hand: 19, 20, 23 and 24 November
  // are sessions in New York; Tokyo was closed on Monday 23, which the page cannot know.
  const pinned = await browser.newContext({ acceptDownloads: true, viewport: { width: 1440, height: 900 } });
  const pinnedCalls = await mockMarketData(pinned, {});
  await pinned.clock.install({ time: new Date("2026-11-25T15:00:00Z") });
  const p2 = await pinned.newPage();
  const net2 = watchNetwork(p2);
  await p2.goto(PAGE, { waitUntil: "networkidle" });
  await p2.waitForSelector('#sdd-app[data-ready="true"]');
  await p2.check('input[name="source"][value="csv"]');
  const NOV = weekdaysTo(Date.parse("2026-11-24T00:00:00Z"), 60), but = (...days) => NOV.filter(day => !days.includes(day));
  const steps = { "2026-11-18": 100, "2026-11-19": 102, "2026-11-20": 104, "2026-11-23": 110, "2026-11-24": 121 };
  const at = (_, day) => steps[day] ?? 99;
  const compare1D = async files => {
    await p2.setInputFiles("#sddCsvFiles", Object.entries(files).map(([ticker, days]) => ({ name: `${ticker}.csv`, mimeType: "text/csv", buffer: Buffer.from(file(ticker, days, at)) })));
    await p2.waitForFunction(n => new RegExp(`Loaded ${n} tickers`).test(document.querySelector("#sddCompareStatus").textContent), Object.keys(files).length);
    await p2.selectOption("#sddNormalize", "off");
    await p2.selectOption("#sddHorizon", "1D");
    await p2.click("#sddRunCompare");
    await p2.waitForFunction(() => !document.querySelector("#sddRunCompare").disabled && !/Loaded|Reading/.test(document.querySelector("#sddCompareStatus").textContent), null, { timeout: 60000 });
    return Object.fromEntries(await p2.$$eval("#sddMetricsTable tbody tr", trs => trs.map(tr => [tr.children[0].textContent, [...tr.children].map(c => c.textContent)])));
  };
  const text2 = id => p2.locator(id).innerText();

  // One month at that moment starts on Sunday 2026-10-25, so with the close of Friday the 23rd (SW-05).
  const rateRequests = [];
  p2.on("request", r => { const u = new URL(r.url()); if (u.hostname === "www.bankofcanada.ca") rateRequests.push(u.searchParams.get("start_date")); });
  const compare1M = async (files, { basis = "adjusted", normalize = "off" } = {}) => {
    await p2.setInputFiles("#sddCsvFiles", Object.entries(files).map(([ticker, text]) => ({ name: `${ticker}.csv`, mimeType: "text/csv", buffer: Buffer.from(text) })));
    await p2.waitForFunction(n => new RegExp(`Loaded ${n} tickers`).test(document.querySelector("#sddCompareStatus").textContent), Object.keys(files).length);
    await p2.selectOption("#sddBasis", basis);
    await p2.selectOption("#sddNormalize", normalize);
    await p2.selectOption("#sddHorizon", "1M");
    await p2.click("#sddRunCompare");
    await p2.waitForFunction(() => !document.querySelector("#sddRunCompare").disabled && !/Loaded|Reading|Normalizing/.test(document.querySelector("#sddCompareStatus").textContent), null, { timeout: 60000 });
    return Object.fromEntries(await p2.$$eval("#sddMetricsTable tbody tr", trs => trs.map(tr => [tr.children[0].textContent, [...tr.children].map(c => c.textContent)])));
  };
  const month = i => 80 + 3 * Math.sin(i), at1M = day => month(NOV.indexOf(day));
  const splitAfterBase = file("SPLIT0", NOV, (i, day) => month(i) * (day <= "2026-10-23" ? 2 : 1), month);
  shown = await compare1M({ GOOD: file("GOOD", NOV, month), REF: file("REF", NOV, i => 50 + i % 7), SPLIT0: splitAfterBase }, { basis: "close" });
  check(shown.GOOD[9] === "2026-10-23 → 2026-11-24" && shown.GOOD[3] === `${((at1M("2026-11-24") / at1M("2026-10-23") - 1) * 100).toFixed(2)}%` && shown.GOOD[8] === "22", `1M from the Friday before its start (${shown.GOOD[9]}: ${shown.GOOD[3]}, ${shown.GOOD[8]} returns)`);
  check(!shown.SPLIT0 && (await text2("#sddCompareNotice")).includes("SPLIT0 was left out: its adjusted closes show a 2-for-1 split on 2026-10-26"), "a split on the first session after that close is seen");
  shown = await compare1M({ GOOD: file("GOOD", NOV, month), REF: file("REF", NOV, i => 50 + i % 7) }, { normalize: "CAD" });
  check(shown.GOOD[9] === "2026-10-23 → 2026-11-24" && /^CAD/.test(shown.GOOD[1]) && rateRequests.length > 0 && rateRequests.every(day => day === "2026-09-27"), `converted to CAD from the same day; the exchange rates are asked for from four weeks before the start (${shown.GOOD[9]}, ${rateRequests})`);
  const TWELVE = weekdaysTo(Date.parse("2026-11-24T00:00:00Z"), 270).filter(day => day !== "2025-11-25"), start1Y = TWELVE.indexOf("2025-11-24"); // no price on the start day
  await compare1M({ LONG: file("LONG", TWELVE, wave), REF: file("REF", TWELVE, i => 50 + i % 7) });
  await p2.click("#sddTab-snapshot");
  await p2.fill("#sddSnapshotTicker", "LONG");
  await p2.click("#sddSnapshotRun");
  await p2.waitForFunction(() => /LONG loaded/.test(document.querySelector("#sddSnapshotStatus").textContent));
  const year1 = `${((wave(TWELVE.length - 1) / wave(start1Y) - 1) * 100).toFixed(2)}%`;
  check(new RegExp(`1Y total return\\s*${year1.replace(".", "\\.")}`).test(await text2("#sddSnapshotMarket")), `the snapshot's year starts with the last close before its start day too (${year1})`);
  await p2.click("#sddTab-compare");
  await p2.selectOption("#sddBasis", "adjusted");

  shown = await compare1D({ GOOD: NOV, TEST: but("2026-11-19", "2026-11-20", "2026-11-24"), BEHIND: but("2026-11-24"), "7203.T": but("2026-11-23") });
  check(!shown.TEST && (await text2("#sddCompareNotice")).includes("TEST: it has no price for 2026-11-19 and 2026-11-20, which are not scheduled holidays of its exchange, so 2026-11-18 to 2026-11-23 is more than one session."), "1D: +10% over three sessions is not shown as a 1D return, and the notice says why");
  check(shown.GOOD[3] === "10.00%" && shown.GOOD[9] === "2026-11-23 → 2026-11-24", `1D: the others keep theirs, without a mark (${shown.GOOD[3]}, ${shown.GOOD[9]})`);
  check(shown.BEHIND[3] === "5.77% (not the latest session)" && shown.BEHIND[9] === "2026-11-20 → 2026-11-23", `1D: one session, but not the latest: marked beside the figure (${shown.BEHIND[3]})`);
  check(shown["7203.T"][3] === "16.35% (not confirmed)" && shown["7203.T"][9] === "2026-11-20 → 2026-11-24", `1D: a day the page cannot explain: marked beside the figure (${shown["7203.T"][3]})`);
  const status2 = await text2("#sddCompareStatus");
  check(status2 === "Comparison complete: 3 securities, 1D, daily prices. Not confirmed as the return of the latest session: BEHIND, 7203.T. 1 ticker skipped." && await p2.locator("#sddCompareStatus").getAttribute("data-tone") === "warn", `1D: the status names them (${status2})`);
  const tiles2 = (await text2("#sddTiles")).replace(/\s+/g, " ");
  check(/Best total return, confirmed sessions only GOOD 10\.00%/i.test(tiles2), `1D: the doubtful 16.35% is not the best return (${tiles2.slice(0, 190)})`);
  const behindNote = "BEHIND: this 1D return is for 2026-11-20 to 2026-11-23, not for the latest session: there is no price yet for 2026-11-24, which is not a scheduled holiday of its exchange.";
  const tokyoNote = "7203.T: this 1D return (2026-11-20 to 2026-11-24) is not confirmed: there is no price for 2026-11-23, and this page does not know whether its exchange was closed then. It may cover more than one session.";
  const said2 = await text2("#sddCompareWarnings");
  check([behindNote, tokyoNote].every(note => said2.split(note).length === 2), "1D: each is explained once under the table");
  for (const width of [360, 390, 1440]) {
    await p2.setViewportSize({ width, height: 900 });
    await p2.waitForTimeout(100);
    // The result only: with wider fonts (Linux) the CSV file field of the form above it is wider than 360 px.
    const m = await p2.evaluate(() => [Math.ceil(Math.max(...["#sddCompareStatus", "#sddCompareNotice", "#sddCompareResult"].flatMap(id => [document.querySelector(id), ...document.querySelectorAll(`${id} *:not(#sddCorrelation *)`)])
      .map(n => n.getBoundingClientRect()).filter(box => box.width && box.height).map(box => box.right))), document.documentElement.clientWidth]);
    check(m[0] <= m[1] && await p2.getByText("16.35% (not confirmed)").isVisible(), `${width}px: the marked result fits without horizontal scrolling (${m.join("/")})`);
  }
  await p2.click("#sddTab-export");
  const saved = {};
  for (const [button, name] of [["#sddExportMetrics", "oneday.csv"], ["#sddExportXlsx", "oneday.xlsx"], ["#sddExportJson", "oneday.json"]]) {
    const [download] = await Promise.all([p2.waitForEvent("download"), p2.click(button)]);
    saved[name] = path.join(process.env.PR46_KEEP || OUT, name);
    await download.saveAs(saved[name]);
  }
  const csv2 = fs.readFileSync(saved["oneday.csv"], "utf8");
  check(csv2.includes(`Note,${behindNote.replace(/^/, '"')}"`) && csv2.includes("7203.T: this 1D return (2026-11-20 to 2026-11-24) is not confirmed") && /^#provenance,TEST,not used,.*TEST: it has no price for 2026-11-19 and 2026-11-20/m.test(csv2), "1D: the metrics file carries both marks and the reason for the one left out");
  const json2 = JSON.parse(fs.readFileSync(saved["oneday.json"], "utf8")).comparison;
  check(json2.metrics.map(m => [m.ticker, m.session.status].join()).join(" ") === "GOOD,confirmed BEHIND,not_latest 7203.T,unconfirmed" && json2.warnings.includes(tokyoNote), "1D: so does the JSON file, figure by figure");
  const summary2 = JSON.parse(execFileSync(process.env.PYTHON || "python3", ["-c", "import json,sys,openpyxl;w=openpyxl.load_workbook(sys.argv[1]);print(json.dumps([[c for c in r if c is not None] for r in w['Executive Summary'].iter_rows(values_only=True)]))", saved["oneday.xlsx"]], { encoding: "utf8" }));
  check(summary2.some(r => r[0] === "7203.T" && Math.abs(r[4] - (121 / 104 - 1)) < 1e-12) && [behindNote, tokyoNote].every(note => summary2.some(r => r[0] === "Note" && r[1] === note)), "1D: and the workbook, on the sheet with the figures");
  await p2.click("#sddTab-compare");
  shown = await compare1D({ GOOD: NOV, GOOD2: NOV });
  check(Object.values(shown).every(r => r[3] === "10.00%") && !/confirmed|latest session/i.test(await text2("#sddCompareWarnings") + await text2("#sddCompareStatus") + await text2("#sddTiles")), "1D: two confirmed returns carry no word of doubt");
  check(net2.errors.length === 0 && disallowedRequests(net2.external).length === 0 && pinnedCalls.blocked.length === 0, `1D: no JavaScript error, no market-data request${net2.errors.length ? ": " + net2.errors.join(" | ") : ""}`);

  const disallowed = disallowedRequests(net.external);
  check(disallowed.length === 0 && calls.blocked.length === 0 && calls.av.length === 0, `no market-data request${disallowed.length ? ": " + disallowed.slice(0, 3).join(" ") : ""}`);
  check(net.errors.length === 0, `no JavaScript errors${net.errors.length ? ": " + net.errors.join(" | ") : ""}`);
  await browser.close();
  process.exit(done() ? 1 : 0);
})().catch(error => { console.error(error); process.exit(2); });
