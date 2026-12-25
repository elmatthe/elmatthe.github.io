// Browser test: price files with holes, old prices, half-filled columns and splits in the Stock
// Comparison web app. Every figure shown is checked against a value worked out here, and every
// figure or security left out must be explained on the page and in the exports (SW-01, SW-02,
// SW-04, WSW-02). No market-data source is used.
"use strict";
const path = require("path");
const fs = require("fs");
const os = require("os");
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
  // The reference for the dates the table shows: they begin on or the day after the start requested.
  const start9 = Date.parse(/requested (\d{4}-\d{2}-\d{2})/.exec(await page.locator("#sddCompareMeta").innerText())[1]);
  const [first9, last9] = shown.FULL[9].split(" → ").map(day => index.get(day));
  const expected9 = Math.exp(Math.log(wave(last9) / wave(first9)) / (last9 - first9) * 252) - 1;
  check(last9 === YEAR.length - 1 && Math.abs(Date.parse(YEAR[first9]) - start9) <= 4 * DAY && shown.FULL[4] === `${(expected9 * 100).toFixed(2)}%` && shown.FULL[8] === String(last9 - first9) && !/—|≈/.test(shown.FULL.slice(3, 9).join(" ")),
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

  const disallowed = disallowedRequests(net.external);
  check(disallowed.length === 0 && calls.blocked.length === 0 && calls.av.length === 0, `no market-data request${disallowed.length ? ": " + disallowed.slice(0, 3).join(" ") : ""}`);
  check(net.errors.length === 0, `no JavaScript errors${net.errors.length ? ": " + net.errors.join(" | ") : ""}`);
  await browser.close();
  process.exit(done() ? 1 : 0);
})().catch(error => { console.error(error); process.exit(2); });
