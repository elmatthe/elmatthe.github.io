// Browser test: what the user supplies in the Portfolio Rebalancer web app (exchange rates,
// holdings and price files, extreme prices) and the days of the official rates, also with rates
// that an earlier version of the page saved, with every amount checked against a value worked out
// here (RB-01, RB-02, RB-04, RB-07, WRB-09, MDW-03, MDW-04, P03-R1-02). Prices are the user's own; the
// banks are mocked with fixed rates (harness.js).
"use strict";
const path = require("path");
const fs = require("fs");
const os = require("os");
const { SITE_URL, launch, mockMarketData, watchNetwork, checker, disallowedRequests } = require("./harness");
const { cells, formulas } = require("../spreadsheet-cells.cjs");

const PAGE = `${SITE_URL}/projects/portfolio-rebalancer/?mdgateway=none`;
const OUT = fs.mkdtempSync(path.join(os.tmpdir(), "rebalancer-inputs-"));
const RATES = { USD: 1.4, EUR: 1.62 }; // CAD per unit

(async () => {
  const { check, done } = checker();
  const browser = await launch();
  const problems = [];
  const outside = [];

  // saved: what is in the browser's storage when the page is opened the first time, { name: text }.
  async function open(mode, { wait = true, viewport = { width: 1440, height: 900 }, at = null, saved = {} } = {}) {
    const context = await browser.newContext({ acceptDownloads: true, viewport });
    if (at) await context.clock.install({ time: at });
    await context.addInitScript(entries => { if (!localStorage.length) for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, v); }, saved);
    const asked = await mockMarketData(context, mode);
    const page = await context.newPage();
    const net = watchNetwork(page);
    problems.push(net.errors);
    outside.push(net.external);
    await page.goto(PAGE);
    await page.waitForSelector(`#rb-app[data-ready="true"]${wait ? '[data-fx-ready="true"]' : ""}`);
    return { context, page, asked };
  }
  const file = (name, text) => ({ name, mimeType: "text/csv", buffer: Buffer.from(text) });
  // Waits a few seconds at most: the check that follows says what is on the page then.
  const until = (page, fn, arg) => page.waitForFunction(fn, arg, { timeout: 5000 }).catch(() => {});
  const shows = (page, text) => until(page, t => document.querySelector("#rbResults").textContent.includes(t), text);
  const cellsOf = csv => csv.split(/\r?\n/).map(line => [...line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g)].map(m => (m[1] ?? m[2]).replaceAll('""', '"')));
  const results = page => page.locator("#rbResults").innerText();
  // Holdings [ticker, shares, target, price, currency], every price the user's own.
  async function hold(page, rows) {
    await page.setInputFiles("#rbImportHoldings", file("holdings.csv", ["ticker,shares,target_pct,account", ...rows.map(r => `${r[0]},${r[1]},${r[2]},`)].join("\n")));
    await page.waitForFunction(n => document.querySelectorAll("#rbRows .rb-row").length === n && /^Imported/.test(document.querySelector("#rbStatus").textContent), rows.length);
    await page.setInputFiles("#rbImportPrices", file("prices.csv", ["ticker,price,currency", ...rows.map(r => `${r[0]},${r[3]},${r[4]}`)].join("\n")));
    await page.waitForFunction(() => /^Applied/.test(document.querySelector("#rbStatus").textContent));
  }
  const tile = (page, label) => page.$$eval("#rbResults .pj-tile", (tiles, name) => tiles.filter(t => t.querySelector("span").textContent === name).map(t => t.querySelector("strong").textContent)[0] ?? null, label);
  const rates = page => page.$$eval("#rbFxRows li", items => Object.fromEntries(items.filter(li => li.querySelector("input")).map(li => [li.querySelector("input").dataset.code, [li.querySelector("input").value, li.querySelector(".rb-fx-src").textContent]])));
  async function typeRate(page, code, text) {
    await page.fill(`#rbFx-${code}`, text);
    await page.locator(`#rbFx-${code}`).press("Tab");
  }
  async function download(page, button) {
    const [d] = await Promise.all([page.waitForEvent("download"), page.click(button)]);
    const target = path.join(OUT, d.suggestedFilename());
    await d.saveAs(target);
    return fs.readFileSync(target, "utf8").replace(/^\uFEFF/, "");
  }

  /* ---------- a typed exchange rate and the reporting currency (RB-02) ---------- */
  {
    const mode = { fxRates: { ...RATES } };
    const { context, page } = await open(mode);
    // 100 x 100 in each currency; targets 35/40/25; 1,000 of new money.
    await hold(page, [["USX", 100, 35, 100, "USD"], ["EUX", 100, 40, 100, "EUR"], ["CAX", 100, 25, 100, "CAD"]]);
    await page.fill("#rbBudget", "1000");
    await page.click("#rbRun");
    // 14,000 + 16,200 + 10,000.
    check(await tile(page, "Current value") === "C$40,200.00", `CAD: three currencies at the official rates (${await tile(page, "Current value")})`);
    await page.click("#rbFxPanel > summary");
    await page.selectOption("#rbReporting", "USD");
    await shows(page, "US$");
    check(await tile(page, "Current value") === "US$28,714.29", `USD: 10,000 + 16,200/1.40 + 10,000/1.40 (${await tile(page, "Current value")})`);
    await typeRate(page, "CAD", "0.70");
    check(await tile(page, "Current value") === "US$28,571.43" && /Exchange rates you entered: CAD\./.test(await results(page)), `USD with 0.70 typed for CAD: 10,000 + 11,571.43 + 7,000, and the plan says so (${await tile(page, "Current value")})`);
    check(JSON.stringify((await rates(page)).CAD) === '["0.7","Entered by you"]' && /^Bank of Canada, /.test((await rates(page)).EUR[1]), `only the typed rate is the user's (${JSON.stringify(await rates(page))})`);

    await page.selectOption("#rbReporting", "CAD");
    check(await tile(page, "Current value") === "C$40,200.00", `back in CAD nothing is revalued (${await tile(page, "Current value")}; it was C$40,816.33)`);
    const back = await rates(page);
    check(back.USD[0] === "1.4" && back.EUR[0] === "1.62" && [back.USD, back.EUR].every(r => /^Bank of Canada, \d{4}-\d{2}-\d{2}$/.test(r[1])) && !/you entered/.test(await results(page)), `the official rates are shown as published (${JSON.stringify(back)})`);
    check(/Rates you entered while reporting in USD are kept for that currency and are not used here\./.test(await page.locator("#rbFxNote").innerText()), "the panel says where the typed rate went");
    const csv = await download(page, "#rbExportCsv");
    const cells = cellsOf(csv);
    const header = cells.find(r => r[0] === "Ticker (as entered)");
    const buys = ["USX", "EUX", "CAX"].map(t => Number(cells.find(r => r[0] === t && r.length > 20)[header.indexOf("Trade value (CAD)")]));
    check([420, 280, 300].every((v, i) => Math.abs(buys[i] - v) < 1e-6), `CSV: buys 420 / 280 / 300 (${buys.join(" / ")})`);
    const block = cells.slice(cells.findIndex(r => r[0] === "Currency" && r[1] === "CAD per unit") + 1).slice(0, 2);
    check(block.map(r => `${r[0]} ${r[1]}`).join() === "USD 1.4,EUR 1.62" || block.map(r => `${r[0]} ${r[1]}`).join() === "EUR 1.62,USD 1.4", `CSV: the rates used are the published ones (${JSON.stringify(block)})`);

    await page.selectOption("#rbReporting", "USD");
    check(await tile(page, "Current value") === "US$28,571.43" && (await rates(page)).CAD[1] === "Entered by you", "in USD again the typed rate applies, still labelled as the user's");
    await typeRate(page, "CAD", "");
    check(await tile(page, "Current value") === "US$28,714.29" && (await rates(page)).CAD[0] === "0.714286", `an emptied box goes back to the official rate (${JSON.stringify((await rates(page)).CAD)})`);
    await typeRate(page, "CAD", "0,70");
    check(await tile(page, "Current value") === "US$28,714.29" && (await rates(page)).CAD[0] === "0.714286", "text that is no number is not used, and the box shows the rate in use");

    await typeRate(page, "CAD", "0.70");
    mode.bocDown = mode.ecbDown = true;
    await page.evaluate(() => { for (const k of Object.keys(localStorage)) if (k.startsWith("md.fx")) localStorage.removeItem(k); });
    await page.click("#rbFxRefresh");
    await until(page, () => /unavailable right now/.test(document.querySelector("#rbFxNote").textContent));
    check(await tile(page, "Current value") === "US$28,571.43", "Reload official rates with both banks down: the rates in use stay");
    mode.bocDown = mode.ecbDown = false;
    mode.fxRates = { USD: 1.5, EUR: 1.62 };
    await page.click("#rbFxRefresh");
    await shows(page, "US$27,466.67");
    // 10,000 + 16,200/1.50 + 10,000/1.50.
    check(await tile(page, "Current value") === "US$27,466.67" && !/you entered/.test(await results(page)), `Reload official rates replaces the typed one (${await tile(page, "Current value")})`);
    for (const [width, height] of [[390, 844], [1440, 900]]) {
      await page.setViewportSize({ width, height });
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      check(wide <= 0, `${width}x${height}: no sideways scroll with the rates open (${wide})`);
    }
    await context.close();
  }

  /* ---------- no official rates (RB-07) ---------- */
  {
    const mode = { bocDown: true, ecbDown: true, fxRates: { ...RATES, KRW: 0.001 } };
    const { context, page } = await open(mode);
    await page.selectOption("#rbReporting", "USD");
    await hold(page, [["AAPL", 10, 50, 229.87, "USD"]]);
    await page.fill("#rbBudget", "1000");
    await page.click("#rbRun");
    check(await tile(page, "Current value") === "US$2,298.70", `a USD holding needs no rate in USD (${await tile(page, "Current value")}; it was withheld)`);
    await hold(page, [["AAPL", 10, 50, 229.87, "USD"], ["CAX", 100, 50, 100, "CAD"]]);
    check(/Plan withheld/.test(await results(page)) && /CAX: no exchange rate for CAD/.test(await results(page)), "a CAD holding without a rate is withheld, not valued at 1");
    await page.click("#rbFxPanel > summary");
    await typeRate(page, "CAD", "0.71");
    check(await tile(page, "Current value") === "US$9,398.70" && (await rates(page)).CAD.join() === "0.71,Entered by you", `a typed rate works without official ones: 2,298.70 + 7,100 (${await tile(page, "Current value")})`);

    // A currency that was never loaded is asked for once the banks answer again.
    await page.selectOption("#rbReporting", "CAD");
    await hold(page, [["KRX", 1000, 100, 1000, "KRW"]]);
    check(/KRX: no exchange rate for KRW/.test(await results(page)), "a currency outside the start-up list is withheld while the banks are down");
    mode.bocDown = mode.ecbDown = false;
    await page.click("#rbFxRefresh");
    await shows(page, "C$1,000.00");
    check(await tile(page, "Current value") === "C$1,000.00", `Reload official rates asks for every currency in use (${await tile(page, "Current value")})`);
    await context.close();
  }

  /* ---------- the plan on screen is always in the chosen currency ---------- */
  {
    let release;
    const { context, page } = await open({ fxRates: { ...RATES }, fxHold: new Promise(r => { release = r; }) }, { wait: false });
    await hold(page, [["CAX", 100, 100, 100, "CAD"]]);
    await page.fill("#rbBudget", "1000");
    await page.click("#rbRun");
    check(await tile(page, "Current value") === "C$10,000.00", "a CAD plan while rates are still loading");
    await page.selectOption("#rbReporting", "USD");
    check(/no exchange rate for CAD/.test(await results(page)) && await page.isDisabled("#rbExportCsv"), "another reporting currency at once replaces the CAD plan: withheld until its rate is there");
    release();
    await shows(page, "US$7,142.86");
    check(await tile(page, "Current value") === "US$7,142.86", `then the plan in USD (${await tile(page, "Current value")})`);
    await context.close();
  }

  /* ---------- holdings and price files (RB-04, WRB-09) ---------- */
  {
    const { context, page } = await open({ fxRates: { ...RATES } });
    const status = () => page.locator("#rbStatus").innerText();
    const table = () => page.$$eval("#rbRows .rb-row", rows => rows.map(r => [r.querySelector(".rb-ticker").value, r.querySelector(".rb-shares").value, r.querySelector(".rb-weight").value]));
    const send = async (input, name, lines) => {
      await page.evaluate(() => { document.querySelector("#rbStatus").textContent = ""; });
      await page.setInputFiles(input, file(name, lines.join("\r\n")));
      await until(page, () => document.querySelector("#rbStatus").textContent !== "");
      return status();
    };
    const HEAD = "ticker,shares,target_pct,account";
    const many = n => Array.from({ length: n }, (_, i) => `T${String(i + 1).padStart(2, "0")},1,${i < 50 ? 1 : 5},`);
    let said = await send("#rbImportHoldings", "fifty.csv", [HEAD, ...many(50)]);
    check((await table()).length === 50 && said === "Imported 50 holdings from fifty.csv. No prices were imported; press Get prices.", `50 holdings fit (${said})`);
    await send("#rbImportHoldings", "two.csv", [HEAD, "AAA,1,60,", "BBB,2,40,"]);
    const before = JSON.stringify(await table());
    said = await send("#rbImportHoldings", "sixty.csv", [HEAD, ...many(60)]);
    check(/^Import failed: The file has 60 holdings and at most 50 fit, so 10 cannot be imported \(T51, T52, T53, T54, T55 and 5 more\)\./.test(said) && /The holdings on screen were not changed\.$/.test(said), `60 holdings are refused with the reason (${said})`);
    said = await send("#rbImportHoldings", "51.csv", [HEAD, ...many(51)]);
    check(/so 1 cannot be imported \(T51\)/.test(said), "51 holdings are refused, naming the one that does not fit");
    said = await send("#rbImportHoldings", "shifted.csv", [HEAD, "VEQT.TO,1,234,50,TFSA"]);
    check(/Line 2 has 5 values for 4 columns, so they may be in the wrong places/.test(said), `an unquoted 1,234 is not read as 1 share and a 234 % target (${said.slice(0, 120)})`);
    check(JSON.stringify(await table()) === before, "a refused file leaves the table as it was");
    await page.check("#rbShowAccount");
    said = await send("#rbImportHoldings", "notes.csv", [HEAD, "VEQT.TO,10,60,tfsa", ",5,40,RRSP", "XQQ.TO,abc,40,Joint"]);
    check(said === "Imported 2 holdings from notes.csv. Left out: 1 row without a ticker (line 3). Account types not recognised and set to Unassigned: Joint (1 holding). Correct the shares or target of XQQ.TO (line 4): a number of 0 or more is needed. No prices were imported; press Get prices.", `whatever was not taken over is named (${said})`);
    check((await page.$$eval("#rbRows .rb-row select", all => all.map(s => s.value))).includes("TFSA"), "tfsa is the TFSA");
    for (const [width, height] of [[390, 844], [1440, 900]]) {
      await page.setViewportSize({ width, height });
      check(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `${width}x${height}: no sideways scroll with a long import message`);
    }
    // A price file: 1,234.56 without quotes was read as a price of 1.
    await send("#rbImportHoldings", "one.csv", [HEAD, "AAPL,10,100,"]);
    said = await send("#rbImportPrices", "prices.csv", ["ticker,currency,price", "AAPL,USD,1,234.56"]);
    check(/^Import failed: Line 2 has 4 values for 3 columns/.test(said) && !/user-supplied|My price/.test(await page.locator("#rbRows .rb-line").first().innerText()), `a price file with a misplaced value is refused, and nothing is applied (${said.slice(0, 110)})`);
    said = await send("#rbImportPrices", "prices.csv", ["ticker,currency,price", "AAPL,USD,1234.56"]);
    check(/^Applied 1 user-supplied price/.test(said), "the same price written plainly is applied");
    await context.close();
  }

  /* ---------- one fixing day for all rates, and a page that stays open for days (MDW-03, MDW-04) ---------- */
  {
    let now = Date.parse("2026-11-17T15:00:00Z"); // a Tuesday; Monday has a fixing of the dollar, 1.50, and none of the euro
    const monday = "2026-11-16";
    const mode = { now: () => now, fxRates: { USD: day => (day === monday ? 1.5 : 1.4), EUR: day => (day === monday ? null : 1.62) } };
    const { context, page } = await open(mode, { at: now });
    await page.selectOption("#rbReporting", "USD");
    await hold(page, [["USX", 100, 50, 100, "USD"], ["EUX", 100, 50, 100, "EUR"]]);
    await page.fill("#rbBudget", "1000");
    await page.click("#rbRun");
    await page.click("#rbFxPanel > summary");
    // Friday's rates: 10,000 + 16,200/1.40. Friday's euro over Monday's dollar would give 20,800.00.
    check(await tile(page, "Current value") === "US$21,571.43" && (await rates(page)).EUR[1] === "Bank of Canada, 2026-11-13", `both rates are of the last day that has both (${await tile(page, "Current value")}, ${JSON.stringify(await rates(page))})`);
    now += 12 * 86400000; // Sunday the 29th
    await context.clock.setSystemTime(new Date(now));
    await page.click("#rbRun");
    check(/Plan withheld/.test(await results(page)) && /EUX: no exchange rate for EUR/.test(await results(page)) && !/USX: no/.test(await results(page)), `twelve days later the rate on the page is not used any more (${(await results(page)).replace(/\s+/g, " ").slice(0, 140)})`);
    check((await rates(page)).EUR.join() === ",Not loaded yet" && /The rates of .*\bEUR\b.* loaded before are more than a week old and are not used any more; reload the official rates\./.test(await page.locator("#rbFxNote").innerText()),
      `and the panel says why, without the old rate (${JSON.stringify(await rates(page))}, ${(await page.locator("#rbFxNote").innerText()).slice(-150)})`);
    await page.click("#rbFxRefresh");
    await shows(page, "US$");
    check(await tile(page, "Current value") === "US$21,571.43" && (await rates(page)).EUR[1] === "Bank of Canada, 2026-11-27" && !/week old/.test(await page.locator("#rbFxNote").innerText()), `reloaded: Friday the 27th (${await tile(page, "Current value")}, ${JSON.stringify(await rates(page))})`);
    await context.close();
  }

  /* ---------- the page was updated: rates saved by the version before (P03-R1-02) ---------- */
  {
    const now = Date.parse("2026-12-25T12:00:00Z");
    // On Thursday the 24th the bank has the dollar and not the pound; on Wednesday both.
    const [wednesday, thursday] = ["2026-12-23", "2026-12-24"];
    const mode = { now: () => now, fxRates: { USD: day => (day === thursday ? 1.4 : 1.3), GBP: day => (day === thursday ? null : 1.8) } };
    // What the published version saved a second ago, in its format and under its name: the last day of each currency.
    const last = { AUD: 0.98, CHF: 1.6, CNY: 0.21, EUR: 1.62, HKD: 0.18, JPY: 0.0089, USD: 1.4 };
    const points = { CAD: { date: null, cadPer: 1 }, ...Object.fromEntries(Object.entries(last).map(([code, cadPer]) => [code, { date: thursday, cadPer }])), GBP: { date: wednesday, cadPer: 1.8 } };
    const value = { cadPer: points, provider: "Bank of Canada", attribution: "Source: Bank of Canada daily average exchange rates (indicative, published once per business day).", retrievedAt: new Date(now - 1000).toISOString(), failures: [] };
    const old = "md.fx.v1:latest:AUD,CHF,CNY,EUR,GBP,HKD,JPY,USD";
    const history = { "md.fx.v1:history:USD:2026-12-01:2026-12-24": JSON.stringify({ savedAt: now - 1000, value: { series: { USD: [{ date: thursday, cadPer: 1.4 }] }, provider: "Bank of Canada", attribution: "", retrievedAt: value.retrievedAt } }) };
    const { context, page, asked } = await open(mode, { at: now, saved: { [old]: JSON.stringify({ savedAt: now - 1000, value }), ...history, "another-tool": "kept" } });
    await page.selectOption("#rbReporting", "USD");
    await hold(page, [["USX", 100, 50, 100, "USD"], ["GBX", 100, 50, 100, "GBP"]]);
    await page.fill("#rbBudget", "1000");
    await page.click("#rbRun");
    await page.click("#rbFxPanel > summary");
    // Wednesday's rates: 10,000 + 18,000 / 1.30. Wednesday's pound over Thursday's dollar would give 22,857.14.
    const shown = async () => [await tile(page, "Current value"), ...(await rates(page)).GBP, await page.locator("#rbFxNote").innerText()];
    const first = await shown();
    check(first[0] === "US$23,846.15" && first[1] === "1.38462" && first[2] === `Bank of Canada, ${wednesday}`, `rates of two days saved by the version before are not used: the first load has one day for both (${first.slice(0, 3).join(", ")})`);
    check(asked.boc === 1 && !/different days|no recent day/.test(first[3]), `the bank was asked once and nothing else is claimed (${asked.boc} requests; ${first[3].slice(-90)})`);
    await Promise.all([page.waitForResponse(/bankofcanada/), page.click("#rbFxRefresh")]);
    await page.waitForTimeout(300);
    check(JSON.stringify(await shown()) === JSON.stringify(first) && asked.boc === 2, `Reload official rates changes nothing (${(await shown()).slice(0, 3).join(", ")}, ${asked.boc} requests)`);
    const names = await page.evaluate(() => Object.keys(localStorage));
    check(!names.includes(old) && [...Object.keys(history), "another-tool"].every(k => names.includes(k)), `only the replaced answer is gone from the browser (${names.join(" ")})`);
    await page.reload();
    await page.waitForSelector('#rb-app[data-ready="true"][data-fx-ready="true"]');
    check(asked.boc === 2, `opened again within the hour: the rates just saved, no request (${asked.boc})`);
    await context.close();
  }

  /* ---------- the files a spreadsheet opens: no text starts a formula, holdings read back (RB-09) ---------- */
  {
    const { context, page } = await open({ fxRates: { ...RATES } });
    const quoted = v => `"${v.replaceAll('"', '""')}"`;
    const tickers = ["X;=1+1", "=2+2", "Y\n=3+3\nZ", 'W",=4+4', "V\t-5+5", "BRK-B", "CNQ.TO"];
    const typed = [["+10", "33.333"], ["1e3", "+4"], ["10.50", "10"], ["3", ".5"], ["2", "10"], ["-0", "+4"], ["0.1234567890123", "38"]];
    const holdings = ["ticker,shares,target_pct,account", ...tickers.map((t, i) => `${quoted(t)},${typed[i].join()},TFSA`)].join("\n");
    await page.setInputFiles("#rbImportHoldings", file("held.csv", holdings));
    await until(page, () => /^Imported 7 holdings/.test(document.querySelector("#rbStatus").textContent));
    await page.click(".rb-csv > summary");
    const own = await download(page, "#rbExportHoldings");
    check(formulas(own).length === 0, `holdings file: no text starts a formula however the file is split (${formulas(own).slice(0, 2).join(" | ")})`);
    const numbers = csv => { const all = cells(csv); return tickers.map((_, i) => all.slice(5 + 4 * i, 7 + 4 * i)); };
    check(JSON.stringify(numbers(own)) === JSON.stringify(typed), `holdings file: shares and targets as typed, signs included (${JSON.stringify(numbers(own))})`);
    await page.setInputFiles("#rbImportHoldings", file("again.csv", own));
    await until(page, () => /from again\.csv/.test(document.querySelector("#rbStatus").textContent));
    const table = await page.$$eval("#rbRows .rb-row", rows => rows.map(r => [r.querySelector(".rb-shares").value, r.querySelector(".rb-weight").value]));
    check(JSON.stringify(table) === JSON.stringify(typed) && /^Imported 7 holdings from again\.csv\. No prices/.test(await page.locator("#rbStatus").innerText()), "the app reads its own holdings file back without a correction");
    const names = await page.$$eval("#rbRows .rb-ticker", all => all.length);
    await page.setInputFiles("#rbImportPrices", file("prices.csv", ["ticker,price,currency", ...(cells(own).filter((_, i) => i > 3 && i % 4 === 0).slice(0, names)).map(t => `${quoted(t)},100,CAD`)].join("\n")));
    await until(page, () => /^Applied 7/.test(document.querySelector("#rbStatus").textContent));
    await page.fill("#rbBudget", "1000");
    await page.click("#rbRun");
    const planFile = await download(page, "#rbExportCsv");
    check(/X;'=1\+1/i.test(planFile) && formulas(planFile).length === 0, `plan file: no text starts a formula however the file is split (${formulas(planFile).slice(0, 2).join(" | ")})`);
    await context.close();
  }

  /* ---------- whole shares and extreme prices (RB-01) ---------- */
  {
    const { context, page } = await open({ fxRates: { ...RATES } });
    await page.selectOption("#rbReporting", "USD");
    await page.selectOption("#rbMode", "rebalance");
    await page.selectOption("#rbRounding", "whole");
    // Under one share of BRKA would have to be sold, so nothing can be bought.
    await hold(page, [["BRKA", 2, 50, 745000, "USD"], ["VTI", 1000, 25, 290, "USD"], ["LOWP", 0, 25, 4, "USD"]]);
    await page.click("#rbRun");
    check(await tile(page, "Total buys") === "US$0.00" && await tile(page, "Total sells") === "US$0.00", `no whole share to sell, so nothing is bought (buys ${await tile(page, "Total buys")}, sells ${await tile(page, "Total sells")}; it was US$92,896.00 of buys)`);
    // 62.5 % of 40,000 is 25,000: 3 whole shares of 4,000 are sold; 12,000 buys 600,000 at 0.02.
    await hold(page, [["CSUX", 10, 62.5, 4000, "USD"], ["PENNY", 0, 37.5, 0.02, "USD"]]);
    check(await tile(page, "Total buys") === "US$12,000.00" && await tile(page, "Total sells") === "US$12,000.00" && /600,000 sh/.test(await results(page)), `sells of 12,000 pay for 600,000 shares at 0.02 (buys ${await tile(page, "Total buys")}, sells ${await tile(page, "Total sells")})`);
    await page.selectOption("#rbMode", "new_money");
    await page.fill("#rbBudget", "1000");
    await hold(page, [["TINY", 0, 100, "1e-14", "USD"]]);
    check(/Plan withheld\s+A price is too small to count whole shares; choose fractional shares\./.test(await results(page)), `a share count that cannot be exact is refused with the reason (${(await results(page)).replace(/\s+/g, " ").slice(0, 110)})`);
    // The review's case, in cents: 0.49 x 102,040,816,327 + 0.70 x 71,428,571,428 = 99,999,999,999.83 of 100,000,000,000.00.
    await page.fill("#rbBudget", "100000000000.00");
    await hold(page, [["TZERO", 0, 50, 0.49, "USD"], ["TONE", 0, 50, 0.70, "USD"]]);
    check(await tile(page, "Total buys") === "US$99,999,999,999.83" && await tile(page, "Budget not invested") === "US$0.17" && /102,040,816,327 sh/.test(await results(page)) && /71,428,571,428 sh/.test(await results(page)),
      `a hundred billion is not overspent by four cents (buys ${await tile(page, "Total buys")}, left ${await tile(page, "Budget not invested")})`);
    const large = cellsOf(await download(page, "#rbExportCsv"));
    const shares = Object.fromEntries(large.filter(r => ["TZERO", "TONE"].includes(r[0])).map(r => [r[0], r]));
    check(shares.TZERO?.includes("102040816327") && shares.TONE?.includes("71428571428") && large.some(r => r.includes("0.17")), "and the plan file says the same");
    await page.fill("#rbBudget", "10000000000000");
    await page.click("#rbRun");
    check(/Plan withheld\s+Amounts of 10,000,000,000,000 or more cannot be calculated to the cent\. Check the shares, prices, exchange rates and budget, or report in another currency\./.test(await results(page)) && await page.locator("#rbExportCsv").isDisabled(), "amounts whose cents cannot be exact are refused with the reason, and nothing can be exported");
    await context.close();
  }

  check(problems.flat().length === 0, `no console or page errors (${problems.flat().join("; ")})`);
  check(!outside.flatMap(disallowedRequests).length, "only allowed hosts contacted");
  await browser.close();
  process.exit(done() ? 1 : 0);
})().catch(error => { console.error(error); process.exit(1); });
