// Browser test: the ordered market-data source list in the Portfolio Rebalancer and the
// Stock Comparison web apps, end to end in Chromium.
//
// Pages are opened with ?mdgateway=https://md.gateway.test: harness.js answers it with
// the REAL gateway Worker code whose upstream is the synthetic Yahoo fixtures; Alpha
// Vantage, Marketstack and Finnhub are mocked. Nothing real is contacted.
//
// Covers: drag-and-drop, Move up/down and keyboard reordering (Home/End, focus kept);
// the order persisting across reloads and shared by both tools; keys added (switched on
// below Yahoo Finance) and removed (switched off, position kept, Yahoo Finance back on);
// first-source success without calling later sources; one failure then success; two
// consecutive failures then the third source; complete failure with every reason and no
// fabricated price; a rejected key and an exhausted quota shown, not hidden, and not
// retried; a wrong currency refused and the next source used; stale prices withheld
// until accepted; no key, share count or target sent to the gateway; latest-price-only
// sources never asked for history; one comparison never mixing daily and weekly prices,
// and a mixed-source comparison said plainly with per-series provenance in exports;
// phone-width layout and touch-size controls.
"use strict";
const path = require("path");
const fs = require("fs");
const os = require("os");
const { SITE_URL, MD_GATEWAY, TEST_KEY, FH_KEY, MS_KEY, launch, mockMarketData, watchNetwork, checker } = require("./harness");

const { pathToFileURL } = require("url");
const { execFileSync } = require("child_process");
const Q = `?mdgateway=${encodeURIComponent(MD_GATEWAY)}`;
const RB = `${SITE_URL}/projects/portfolio-rebalancer/${Q}`;
const SD = `${SITE_URL}/projects/stock-data-dashboard-tool/${Q}`;
const OUT = fs.mkdtempSync(path.join(os.tmpdir(), "sources-test-"));

async function openRb(browser, mode, { context = null, calls = null, viewport = { width: 1280, height: 900 } } = {}) {
  context ||= await browser.newContext({ acceptDownloads: true, viewport });
  calls ||= await mockMarketData(context, mode);
  const page = await context.newPage();
  const net = watchNetwork(page);
  await page.goto(RB, { waitUntil: "networkidle" });
  await page.waitForSelector('#rb-app[data-ready="true"][data-fx-ready="true"]');
  await page.waitForFunction(() => document.querySelector("#rb-app").dataset.freeSource !== "checking");
  return { context, calls, page, net };
}
async function openSd(browser, mode, { context = null, calls = null } = {}) {
  context ||= await browser.newContext({ acceptDownloads: true, viewport: { width: 1280, height: 900 } });
  calls ||= await mockMarketData(context, mode);
  const page = await context.newPage();
  const net = watchNetwork(page);
  await page.goto(SD, { waitUntil: "networkidle" });
  await page.waitForSelector('#sdd-app[data-ready="true"]');
  await page.waitForFunction(() => document.querySelector("#sdd-app").dataset.freeSource !== "checking");
  return { context, calls, page, net };
}
const order = (page, list = "#rbSources") => page.$$eval(`${list} .ms-item`, n => n.map(i => i.dataset.source).join(","));
const item = (page, id, list = "#rbSources") => page.locator(`${list} .ms-item[data-source="${id}"]`);
async function saveKey(page, provider, key) {
  if ((await page.locator("#rbKeysPanel").getAttribute("open")) === null) await page.click("#rbKeysPanel > summary");
  const card = page.locator(`#rbProviders section[aria-label="${provider}"]`);
  await card.locator('input[type="password"]').fill(key);
  await card.locator('input[type="checkbox"]').check(); // remembered: tests open new tabs
  await card.locator('button[type="submit"]').click();
}
async function removeKey(page, provider) {
  if ((await page.locator("#rbKeysPanel").getAttribute("open")) === null) await page.click("#rbKeysPanel > summary");
  await page.locator(`#rbProviders section[aria-label="${provider}"]`).getByRole("button", { name: "Remove key" }).click();
}
async function holdings(page, lines) {
  const file = path.join(OUT, `h${Date.now()}${Math.random().toString(36).slice(2, 6)}.csv`);
  fs.writeFileSync(file, `ticker,shares,target_pct,account\r\n${lines.join("\r\n")}\r\n`);
  if ((await page.locator(".rb-csv").getAttribute("open")) === null) await page.locator(".rb-csv > summary").click();
  await page.setInputFiles("#rbImportHoldings", file);
  await page.waitForFunction(n => document.querySelectorAll("#rbRows .rb-row").length === n, lines.length);
}
const idle = async page => {
  await page.waitForTimeout(50);
  await page.waitForFunction(() => document.querySelector("#rb-app").getAttribute("aria-busy") === "false" && !document.querySelector('.rb-row[aria-busy="true"]') && !/fetching|getting prices/i.test(document.querySelector("#rbStatus").textContent), null, { timeout: 120000 });
};
const line = (page, i) => page.locator("#rbRows .rb-row").nth(i).locator(".rb-line").innerText();
const quotes = calls => calls.gateway.filter(c => /\/v1\/quote\?/.test(c.url));

(async () => {
  const { check, done } = checker();
  const browser = await launch();

  /* ---------- 1. reordering: drag, Move buttons, keyboard; persistence; shared by both tools ---------- */
  {
    const { context, calls, page, net } = await openRb(browser, {});
    check(await order(page) === "yahoo,alphavantage,marketstack,finnhub", "fresh browser: Yahoo Finance first");
    // Both entries on screen (a drag that scrolls the page mid-way lands elsewhere).
    await page.locator("#rbSourcesH").evaluate(n => n.scrollIntoView({ block: "start", behavior: "instant" }));
    await page.waitForTimeout(100);
    await item(page, "finnhub").dragTo(item(page, "yahoo"), { targetPosition: { x: 20, y: 4 } });
    check(await order(page) === "finnhub,yahoo,alphavantage,marketstack", `drag and drop moves Finnhub above Yahoo Finance (${await order(page)})`);
    check(/Finnhub moved to position 1 of 4/.test(await page.locator("#rbSrcLive").innerText()), "the drop is announced");
    await item(page, "finnhub").locator('[data-dir="down"]').click();
    check(await order(page) === "yahoo,finnhub,alphavantage,marketstack", "Move down");
    check(await page.evaluate(() => document.activeElement?.closest(".ms-item")?.dataset.source === "finnhub" && document.activeElement.dataset.dir === "down"), "focus stays on the moved entry's button");
    await item(page, "marketstack").locator(".ms-handle").focus();
    await page.keyboard.press("Home");
    check(await order(page) === "marketstack,yahoo,finnhub,alphavantage", "Home moves an entry to the top");
    await page.keyboard.press("End");
    check(await order(page) === "yahoo,finnhub,alphavantage,marketstack", "End moves it to the bottom");
    await page.keyboard.press("ArrowDown");
    check(/already at position 4 of 4/.test(await page.locator("#rbSrcLive").innerText()), "moving past the end is announced, nothing changes");
    check(await item(page, "yahoo").locator('[data-dir="up"]').isDisabled() && await item(page, "marketstack").locator('[data-dir="down"]').isDisabled(), "the first entry cannot move up, the last cannot move down");
    // Persistence across a reload, and the Stock page shows the same list.
    const again = await openRb(browser, {}, { context, calls });
    check(await order(again.page) === "yahoo,finnhub,alphavantage,marketstack", "the order survives a reload");
    const sd = await openSd(browser, {}, { context, calls });
    check(await order(sd.page, "#sddSources") === "yahoo,finnhub,alphavantage,marketstack", "the Stock page uses the same list");
    check(/1\. Yahoo Finance · 2\. Finnhub \(off\)/.test(await sd.page.locator("#sddSourceOrder").innerText()), "the Stock compare form shows that order");
    check(net.errors.length === 0, `no page errors (${net.errors.join("; ")})`);
    await context.close();
  }

  /* ---------- 2. keys added and removed ---------- */
  {
    const { context, page } = await openRb(browser, {});
    await saveKey(page, "Marketstack", MS_KEY);
    check(await order(page) === "yahoo,alphavantage,marketstack,finnhub" && await item(page, "marketstack").getAttribute("data-status") === "on", "a new key switches its provider on in place, below Yahoo Finance");
    check(/Marketstack is switched on at position 3 of 4, after Yahoo Finance/.test(await page.locator("#rbStatus").innerText()), "the change is explained");
    await item(page, "yahoo").locator("input[role='switch']").uncheck();
    check(await item(page, "yahoo").getAttribute("data-status") === "off", "Yahoo Finance can be switched off while another source is on");
    await removeKey(page, "Marketstack");
    const status = await page.locator("#rbStatus").innerText();
    check(/Marketstack is switched off because its key was removed; it keeps position 3/.test(status) && /Yahoo Finance was switched back on because no other source in your list can be used/.test(status), `removing the last key keeps the order and switches Yahoo Finance back on (${status.slice(0, 220)})`);
    check(await order(page) === "yahoo,alphavantage,marketstack,finnhub" && await item(page, "yahoo").getAttribute("data-status") === "on", "deterministic order after the removal");
    await item(page, "yahoo").locator("input[role='switch']").click(); // refused: uncheck() would insist
    check(await item(page, "yahoo").locator("input[role='switch']").isChecked() && /Yahoo Finance stays on: it is the only source in your list that can be used/.test(await page.locator("#rbSrcLive").innerText()), "the last usable source cannot be switched off");
    await context.close();
  }

  /* ---------- 3. fallback: first success, one failure, two failures, complete failure ---------- */
  {
    const mode = { yahoo: { downFor: ["AAPL"] }, avLimit: 0 };
    const { context, calls, page, net } = await openRb(browser, mode);
    await saveKey(page, "Alpha Vantage", TEST_KEY);
    await saveKey(page, "Finnhub", FH_KEY);
    await holdings(page, ["MSFT,1,40,", "AAPL,1,30,", "VEQT.TO,1,30,"]);
    await page.click("#rbPriceAll");
    await idle(page);
    check(/Verified[\s\S]*Yahoo Finance · [\s\S]*/.test(await line(page, 0)) && !/used because/.test(await line(page, 0)), "MSFT: the first source succeeds");
    const aapl = await line(page, 1);
    check(/Verified[\s\S]*Finnhub · last price[\s\S]*used because Yahoo Finance: unavailable; Alpha Vantage: daily limit reached/.test(aapl), `AAPL: two consecutive failures, the third source answers, both reasons shown (${aapl})`);
    check(await page.locator("#rbRows .rb-row").nth(1).getAttribute("data-tone") === "warn", "a quota failure keeps the holding flagged");
    const veqt = await line(page, 2);
    check(/Verified[\s\S]*Yahoo Finance · /.test(veqt), `VEQT.TO priced by Yahoo Finance (${veqt})`);
    check(calls.av.length === 1, `Alpha Vantage was asked once; its daily limit then skips it (${calls.av.length})`);
    check(JSON.stringify(calls.fh) === JSON.stringify(["AAPL"]), `Finnhub was asked only for the holding the first two could not price (${calls.fh.join(",")})`);
    check(/1 priced by another source after the first one failed: AAPL \(Yahoo Finance: unavailable; Alpha Vantage: daily limit reached\)/.test(await page.locator("#rbStatus").innerText()), "the batch status names the fallback");
    // No key, holding or target was sent to the gateway.
    check(!calls.gateway.some(c => [TEST_KEY, FH_KEY].some(k => c.url.includes(k) || JSON.stringify(c.headers).includes(k))), "no personal key reaches the gateway");
    check(quotes(calls).every(c => [...new URL(c.url).searchParams.keys()].join() === "symbol") && !calls.gateway.some(c => /shares|target|account|TFSA/i.test(c.url)), "the gateway receives only symbols");
    // Complete failure: Finnhub's key is rejected too. Nothing is invented.
    await saveKey(page, "Finnhub", "WRONGFHKEY1234567890X");
    await page.locator("#rbRows .rb-row").nth(1).getByRole("button", { name: /Get price|Retry|Refresh price/ }).click();
    await idle(page);
    const failed = await line(page, 1);
    check(/No source in your list could give a usable price \(Yahoo Finance: unavailable; Finnhub: rejected the key; Alpha Vantage: daily limit reached\)|No source in your list could give a usable price \(Yahoo Finance: unavailable; Finnhub: rejected the key\)/.test(failed) && !/US\$\d/.test(failed), `complete failure: every reason, no price (${failed})`);
    check(await page.locator("#rbRows .rb-row").nth(1).getAttribute("data-tone") === "error", "the holding is marked as failed");
    await page.click("#rbRun");
    check(/Plan withheld[\s\S]*AAPL/.test(await page.locator("#rbResults").innerText()), "no plan with an unpriced holding");
    await page.locator("#rbRows .rb-row").nth(1).locator("details summary").click();
    const details = await page.locator("#rbRows .rb-row").nth(1).locator("details dl").innerText();
    check(/Sources tried[\s\S]*Yahoo Finance: Yahoo Finance is unavailable right now[\s\S]*Finnhub: [^\n]*(rejected|Invalid)/i.test(details), `the details keep each source's own answer (${details.replace(/\s+/g, " ").slice(0, 220)})`);
    const fhBefore = calls.fh.length;
    await page.locator("#rbRows .rb-row").nth(1).getByRole("button", { name: /Retry|Get price/ }).click();
    await idle(page);
    check(calls.fh.length === fhBefore, "a rejected key is not retried in a loop");
    check(net.errors.length === 0, `no page errors (${net.errors.join("; ")})`);
    await context.close();
  }

  /* ---------- 4. a wrong currency is refused and the next source is used ---------- */
  {
    const { context, page } = await openRb(browser, {});
    await saveKey(page, "Alpha Vantage", TEST_KEY);
    await holdings(page, ["BADCUR.DE,1,100,"]);
    await page.click("#rbPriceAll");
    await idle(page);
    const text = await line(page, 0);
    check(/Alpha Vantage[\s\S]*used because Yahoo Finance: could not confirm the currency/.test(text) && !/Yahoo Finance · /.test(text), `Yahoo Finance's wrong-currency answer is not used; Alpha Vantage prices it (${text})`);
    await context.close();
  }

  /* ---------- 5. stale data is never presented as current, on a Monday or a Tuesday ---------- */
  // The browser's clock and the synthetic source agree on a recent Monday or Tuesday, 17:00 UTC.
  // The stale price is two weekday sessions old. (It was "two calendar days old", which on a
  // Monday is Friday's close: current, so this case failed every Monday. The same chain is
  // checked on every day of the week in unit/price-freshness-calendar.test.mjs.)
  const recentWeekday = weekday => {
    let t = Math.floor(Date.now() / 86400000) * 86400000 - 86400000 + 17 * 3600000; // yesterday, 17:00 UTC
    while (new Date(t).getUTCDay() !== weekday) t -= 86400000;
    return t;
  };
  const onDay = async (at, mode) => {
    const context = await browser.newContext({ acceptDownloads: true, viewport: { width: 1280, height: 900 } });
    await context.clock.install({ time: at }); // time then runs on from there
    const offset = at - Date.now();
    return openRb(browser, { ...mode, now: () => Date.now() + offset }, { context });
  };
  for (const [weekday, day] of [[1, "Monday"], [2, "Tuesday"]]) {
    const { context, page } = await onDay(recentWeekday(weekday), { yahoo: { staleSessions: 2 } });
    await holdings(page, ["AAPL,1,50,", "VEQT.TO,1,50,"]);
    await page.click("#rbPriceAll");
    await idle(page);
    check(/Check date|older than the latest session/.test(await line(page, 0)), `${day}: a price two sessions old is flagged (${await line(page, 0)})`);
    await page.click("#rbRun");
    check(/Plan withheld/.test(await page.locator("#rbResults").innerText()) && await page.locator("#rbAcceptStale").count() === 1, `${day}: the plan waits until older prices are accepted`);
    await page.click("#rbAcceptStale"); // the banner is rebuilt with the plan, so check() could not confirm it
    check(/Plan uses older prices you accepted/.test(await page.locator("#rbResults").innerText()), `${day}: accepted older prices are labelled in the plan`);
    // The same prices in a changed plan are accepted; the older price of another holding is a new question.
    await page.locator("#rbRows .rb-row").nth(0).locator(".rb-shares").fill("3");
    check(/Plan uses older prices you accepted/.test(await page.locator("#rbResults").innerText()), `${day}: the accepted prices also serve a changed plan`);
    await page.locator("#rbRows .rb-row").nth(1).locator(".rb-ticker").fill("CNQ.TO");
    await page.locator("#rbRows .rb-row").nth(1).locator(".rb-ticker").press("Enter"); // priced at once
    await idle(page);
    const again = await page.locator("#rbResults").innerText();
    check(/Plan withheld/.test(again) && /AAPL: price from[\s\S]*CNQ\.TO: price from/.test(again) && await page.locator("#rbAcceptStale").isChecked() === false, `${day}: another holding's older price is asked about (${again.replace(/\s+/g, " ").slice(0, 160)})`);
    await context.close();
  }
  {
    // The weekend is not staleness: on a Monday, Friday's close is the latest session.
    const { context, page } = await onDay(recentWeekday(1), {});
    await holdings(page, ["AAPL,1,50,", "VEQT.TO,1,50,"]);
    await page.click("#rbPriceAll");
    await idle(page);
    check(!/Check date|older than the latest session/.test(await line(page, 0)), `Monday: Friday's close is current, not flagged (${await line(page, 0)})`);
    await page.click("#rbRun");
    check(!/Plan withheld/.test(await page.locator("#rbResults").innerText()) && await page.locator("#rbAcceptStale").count() === 0, "Monday: the plan does not wait for Friday's close");
    await context.close();
  }

  /* ---------- 6. phone width: the list fits, controls are touch-sized ---------- */
  {
    const { context, page } = await openRb(browser, {}, { viewport: { width: 360, height: 800 } });
    const m = await page.evaluate(() => {
      const doc = document.documentElement;
      const list = document.querySelector("#rbSources");
      const over = [...list.querySelectorAll("*")].filter(n => n.getBoundingClientRect().right > doc.clientWidth + 1).length;
      const sizes = [...list.querySelectorAll(".ms-move, .ms-handle")].map(b => Math.min(b.getBoundingClientRect().width, b.getBoundingClientRect().height));
      return { scroll: doc.scrollWidth, client: doc.clientWidth, over, minTouch: Math.min(...sizes) };
    });
    check(m.scroll <= m.client && m.over === 0, `360 px: no horizontal scroll in the source list (${m.scroll}/${m.client}, ${m.over} overflowing)`);
    check(m.minTouch >= 44, `touch targets at least 44 px (${m.minTouch})`);
    await context.close();
  }

  /* ---------- 7. Stock: history only from history sources; no silent mixing of frequencies ---------- */
  {
    const mode = {};
    const rb = await openRb(browser, mode);
    await saveKey(rb.page, "Alpha Vantage", TEST_KEY);
    await saveKey(rb.page, "Finnhub", FH_KEY);
    await item(rb.page, "alphavantage").locator(".ms-handle").focus();
    await rb.page.keyboard.press("Home"); // Alpha Vantage first
    const { context, calls, page, net } = await openSd(browser, mode, { context: rb.context, calls: rb.calls });
    check(/Alpha Vantage/.test(await page.locator("#sddPipelineState").innerText()), "the Stock page follows the shared order");
    check(/Not used on this page: Finnhub provides latest prices only, not price history/.test(await item(page, "finnhub", "#sddSources").innerText()), "Finnhub is shown as latest prices only");
    const set = async list => {
      while ((await page.locator("#sddTickerList .sdd-ticker-row").count()) < list.length) await page.click("#sddAddTicker");
      while ((await page.locator("#sddTickerList .sdd-ticker-row").count()) > list.length) await page.locator('#sddTickerList [data-action="remove"]').last().click();
      for (const [i, t] of list.entries()) await page.locator("#sddTickerList input").nth(i).fill(t);
    };
    const run = async () => {
      await page.click("#sddRunCompare");
      await page.waitForFunction(() => /Comparison complete|could not|failed|not available/i.test(document.querySelector("#sddCompareStatus").textContent) && !document.querySelector("#sddRunCompare").disabled, null, { timeout: 120000 });
      return page.locator("#sddCompareStatus").innerText();
    };
    // 1Y: Alpha Vantage gives weekly prices; Tokyo (not covered by it) is NOT filled in with Yahoo Finance's daily series.
    await set(["AAPL", "MSFT", "7203.T"]);
    await page.selectOption("#sddHorizon", "1Y");
    const weekly = await run();
    const notice = await page.locator("#sddCompareNotice").innerText();
    check(/Comparison complete: 2 securities, 1Y, weekly prices/.test(weekly) && /7203\.T: [\s\S]*Yahoo Finance: would give daily prices for this period, and this comparison uses weekly prices/.test(notice), `1Y with Alpha Vantage first: weekly only; Yahoo Finance's daily series is not mixed in (${notice.replace(/\s+/g, " ").slice(0, 200)})`);
    check(calls.fh.length === 0, "Finnhub is never asked for history");
    // 3M: both sources give daily prices; the mixed-source comparison is said plainly and recorded per series.
    await page.selectOption("#sddHorizon", "3M");
    const daily = await run();
    const warnings = await page.locator("#sddCompareWarnings").innerText();
    check(/Comparison complete: 3 securities, 3M, daily prices/.test(daily) && /This comparison combines sources: Alpha Vantage \(your key\) for AAPL, MSFT; Yahoo Finance \(no key\) for 7203\.T/.test(warnings), `3M: daily from both, mixing stated (${warnings.slice(0, 200)})`);
    check(/7203\.T: Yahoo Finance \(no key\) was used because|7203\.T · Yahoo Finance/.test(warnings + await page.locator("#sddCompareSources").innerText()), "the per-series source is shown");
    await page.click("#sddTab-export");
    const [file] = await Promise.all([page.waitForEvent("download"), page.click("#sddExportJson")]);
    const json = JSON.parse(fs.readFileSync(await file.path(), "utf8"));
    const prov = Object.fromEntries(json.comparison.provenance.map(p => [p.ticker, p]));
    check(prov.AAPL.sourceId === "alphavantage" && prov["7203.T"].sourceId === "yahoo" && prov["7203.T"].skipped.some(s => /Alpha Vantage: does not cover Tokyo/.test(s)), "JSON export: source and skipped sources per series");
    check(/^1\. Alpha Vantage; 2\. Yahoo Finance/.test(json.comparison.sourceOrder), "JSON export: the source order");
    check(/Several sources \(Alpha Vantage \(your key\), Yahoo Finance \(no key\)\)/.test(json.comparison.source), "the comparison's source says several sources");
    check(!JSON.stringify(json).includes(TEST_KEY) && !JSON.stringify(json).includes(FH_KEY), "no key in the export");
    check(net.errors.length === 0, `no page errors (${net.errors.join("; ")})`);
    await context.close();
  }

  /* ---------- 8. Stock CSVs: source, request-time order, failures and skips, per ticker ---------- */
  {
    const mode = { yahoo: { downFor: ["MSFT"] } }; // one Yahoo Finance failure for one ticker
    const rb = await openRb(browser, mode);
    await saveKey(rb.page, "Alpha Vantage", TEST_KEY);
    await saveKey(rb.page, "Finnhub", FH_KEY); // on, but latest prices only: skipped for history
    const { context, page, net } = await openSd(browser, mode, { context: rb.context, calls: rb.calls });
    while ((await page.locator("#sddTickerList .sdd-ticker-row").count()) < 3) await page.click("#sddAddTicker");
    for (const [i, t] of ["AAPL", "MSFT", "ZZZQ"].entries()) await page.locator("#sddTickerList input").nth(i).fill(t);
    await page.selectOption("#sddHorizon", "3M");
    await page.click("#sddRunCompare");
    await page.waitForFunction(() => /Comparison complete|could not|failed/i.test(document.querySelector("#sddCompareStatus").textContent) && !document.querySelector("#sddRunCompare").disabled, null, { timeout: 120000 });
    const finished = await page.locator("#sddCompareStatus").innerText();
    check(/Comparison complete: 2 securities, 3M, daily prices\. 1 ticker skipped/.test(finished), `CSV run: two used, one failed (${finished})`);
    await page.click("#sddTab-export");
    const { parseCsv } = await import(pathToFileURL(path.resolve(__dirname, "../../../assets/js/market-data/csv.js")).href);
    const get = async selector => {
      const [file] = await Promise.all([page.waitForEvent("download"), page.click(selector)]);
      return { name: file.suggestedFilename(), text: fs.readFileSync(await file.path(), "utf8") };
    };
    const ORDER = "1. Yahoo Finance; 2. Alpha Vantage; 3. Marketstack (off); 4. Finnhub";
    const parsed = {};
    for (const [kind, selector] of [["metrics", "#sddExportMetrics"], ["correlation", "#sddExportCorrelation"], ["prices", "#sddExportPrices"]]) {
      const { name, text } = await get(selector);
      check(new RegExp(`^stock-comparison-${kind}-.*\\.csv$`).test(name), `CSV ${kind}: file name (${name})`);
      check(text.endsWith("\r\n") && !/(^|[^\r])\n/.test(text), `CSV ${kind}: CRLF line endings throughout`);
      check(![TEST_KEY, FH_KEY].some(k => text.includes(k)), `CSV ${kind}: no key`);
      const rows = parseCsv(text);
      const firstMark = rows.findIndex(r => r[0] === "#provenance");
      check(firstMark > 0 && rows.slice(firstMark).every(r => r[0] === "#provenance"), `CSV ${kind}: one marked section, last`);
      const section = rows.slice(firstMark);
      const header = section.find(r => r[1] === "Ticker");
      check(section.some(r => r[1] === "Source order at the request (first tried first)" && r[2] === ORDER), `CSV ${kind}: the source order at the request`);
      const by = Object.fromEntries(section.filter(r => r !== header && r.length === header.length).map(r => [r[1], Object.fromEntries(header.slice(1).map((h, i) => [h, r[i + 1]]))]));
      check(by.AAPL?.Status === "used" && /^Yahoo Finance/.test(by.AAPL["Source used"]) && by.AAPL["Sources tried first"] === "" && /Finnhub: /.test(by.AAPL["Sources skipped"]) && by.AAPL["Source order at the request"] === ORDER, `CSV ${kind}: AAPL from the first source, Finnhub skipped`);
      check(by.MSFT?.Status === "used" && /^Alpha Vantage/.test(by.MSFT["Source used"]) && /^Yahoo Finance: /.test(by.MSFT["Sources tried first"]) && /Finnhub: /.test(by.MSFT["Sources skipped"]) && by.MSFT["Retrieved at (UTC)"] !== "", `CSV ${kind}: MSFT after Yahoo Finance's failure, with the reason`);
      check(by.ZZZQ?.Status === "not used" && by.ZZZQ["Source used"] === "" && /ZZZQ/.test(by.ZZZQ["Reason not used"]) && /Yahoo Finance: /.test(by.ZZZQ["Sources tried first"]), `CSV ${kind}: ZZZQ not used, with what was tried and why`);
      const core = rows.slice(0, firstMark);
      if (kind === "prices") check(core.slice(1).length > 40 && core.slice(1).every(r => /^\d{4}-\d{2}-\d{2}$/.test(r[0]) && Number(r[2]) > 0 && Number.isFinite(Number(r[2]))), `CSV prices: every core row has a date and a positive number (${core.length - 1} rows)`);
      if (kind === "correlation") check(core[0].join() === "Ticker,AAPL,MSFT" && Number(core[1][1]) === 1 && Number(core[2][2]) === 1 && core.some(r => r[0] === "Shared returns"), "CSV correlation: the matrix and counts are intact");
      if (kind === "metrics") check(core[0][0] === "Ticker" && core[0].at(-1) === "Native currency" && Number.isFinite(Number(core[1][4])), "CSV metrics: the table is intact");
      parsed[kind] = by;
    }
    const json = JSON.parse((await get("#sddExportJson")).text);
    check(json.comparison.sourceOrder === ORDER && json.comparison.sourceAudit.map(a => `${a.ticker}:${a.status}`).join() === "AAPL:used,MSFT:used,ZZZQ:not used", "JSON: the same record as the CSVs");
    check(JSON.stringify(json.comparison.sourceAudit.find(a => a.ticker === "MSFT").triedFirst.join("; ")) === JSON.stringify(parsed.metrics.MSFT["Sources tried first"]), "JSON and CSV give the same reasons");
    const xlsx = (await get("#sddExportXlsx"));
    check(/^stock-comparison-.*\.xlsx$/.test(xlsx.name), "XLSX: file name");
    try {
      const [file] = await Promise.all([page.waitForEvent("download"), page.click("#sddExportXlsx")]);
      const workbook = path.join(OUT, "provenance.xlsx"); // openpyxl goes by the file's extension
      await file.saveAs(workbook);
      const out = execFileSync(process.env.PYTHON || "python3", ["-c",
        "import sys,openpyxl;ws=openpyxl.load_workbook(sys.argv[1])['Read Me & Sources'];cells=[str(c.value) for r in ws.iter_rows() for c in r if c.value is not None];print('Tickers not used' in cells, 'ZZZQ' in cells, sys.argv[2] in cells, any(c.startswith('Yahoo Finance: ') for c in cells))",
        workbook, ORDER], { encoding: "utf8" }).trim();
      check(out === "True True True True", `XLSX: tickers not used, order and reasons (${out})`);
    } catch (error) { check(false, `XLSX validation: ${String(error.message).slice(0, 160)}`); }
    // Reordering afterwards does not rewrite the record of what was requested.
    await page.click("#sddTab-settings");
    await item(page, "alphavantage", "#sddSources").locator(".ms-handle").focus();
    await page.keyboard.press("Home");
    await page.click("#sddTab-export");
    const again = parseCsv((await get("#sddExportMetrics")).text).filter(r => r[0] === "#provenance");
    check(again.some(r => r[2] === ORDER) && !again.some(r => /^1\. Alpha Vantage/.test(r[2] || "")), "after a reorder the CSV still states the order at the request");
    check(net.errors.length === 0, `no page errors (${net.errors.join("; ")})`);
    await context.close();
  }

  /* ---------- 9. Rebalancer export: the order at the request, kept with the prices ---------- */
  {
    const mode = {};
    const { context, page, net } = await openRb(browser, mode);
    await saveKey(page, "Finnhub", FH_KEY);
    await holdings(page, ["MSFT,1,50,", "AAPL,1,50,"]);
    await page.click("#rbPriceAll");
    await idle(page);
    await page.click("#rbRun");
    await page.waitForSelector("#rbResults .pj-tile");
    const csv = async () => {
      const [file] = await Promise.all([page.waitForEvent("download"), page.click("#rbExportCsv")]);
      return fs.readFileSync(await file.path(), "utf8");
    };
    const ORDER = /Source order \(first tried first\),1\. Yahoo Finance; 2\. Alpha Vantage \(off\); 3\. Marketstack \(off\); 4\. Finnhub/;
    const before = await csv();
    check(ORDER.test(before), "Rebalancer CSV: the source order the prices were requested under");
    check(/Source order at the request/.test(before), "Rebalancer CSV: per holding as well");
    await item(page, "finnhub").locator(".ms-handle").focus();
    await page.keyboard.press("Home");
    const plan = await page.locator("#rbRun");
    await plan.click();
    await page.waitForSelector("#rbResults .pj-tile");
    const after = await csv();
    check(ORDER.test(after) && !/Source order \(first tried first\),1\. Finnhub/.test(after), "a reorder after pricing does not rewrite which order those prices were requested under");
    check(net.errors.length === 0, `no page errors (${net.errors.join("; ")})`);
    await context.close();
  }

  await browser.close();
  process.exit(done() ? 1 : 0);
})().catch(error => { console.error(error); process.exit(1); });
