// CSV files whose text a spreadsheet may split in its own way (spreadsheet-cells.cjs): in none
// of these readings may a text start a formula. The desktop tools follow the same rule
// (test_spreadsheet_text.py). Harmless arithmetic only.
import test from "node:test";
import assert from "node:assert/strict";
import { toCsv, sanitizeText } from "../../../assets/js/shared/export-files.js";
import { buildCsvRows } from "../../../assets/js/stock-dashboard/export.js";
import { cells, formulas } from "../spreadsheet-cells.cjs";

const INNER = { // text: what the CSV file holds instead
  "x;=1+1": "x;'=1+1", "x;+1+1;y": "x;'+1+1;y", "x;-1+1;y": "x;'-1+1;y", "x;@SUM(1,1);y": "x;'@SUM(1,1);y", "x;\uff1d1+1": "x;'\uff1d1+1",
  "x\t=1+1": "x\t'=1+1", "x\n=1+1\ny": "x\n'=1+1\ny", "x\r=1+1\ry": "x\r'=1+1\ry", "x\r\n=1+1\r\ny": "x\r\n'=1+1\r\ny",
  'x;"=1+1;y': "x;'\"=1+1;y", 'x\n"=1+1\ny': "x\n'\"=1+1\ny", "a, b;=1+1;c": "a, b;'=1+1;c", "a;\t=1+1;;=2+2;c": "a;\t'=1+1;;'=2+2;c", "=1+1;=2+2": "'=1+1;'=2+2",
  "x\ny,=1+1,z": "x\ny,'=1+1,z", 'x\r\n",=1+1,y': "x\r\n\",'=1+1,y", 'x\n",""-1+1,y': "x\n\",'\"\"-1+1,y", "x;\u0001=1+1": "x;'=1+1",
};
const ORDINARY = ["Close; 5 gaps", "Down; -5% in March", "a, b; c", "2024-01-02;2024-01-03", "beta = 1.2", "BRK-B", "RY.TO", "S&P 500; TSX", "https://example.invalid/?a=1&b=2",
  'He said "x"; y', "line one\nline two", "AAPL: Yahoo Finance; close | MSFT: Yahoo Finance; close", "10 prices, -5% in all", "\u00c9nergie \u2013 S\u00e3o", "EURUSD=X", "^GSPC"];
test("text is marked wherever a separator or a line break inside it could start a formula, and nowhere else", () => {
  for (const [text, held] of Object.entries(INNER)) assert.equal(cells(toCsv([[text, 1]]))[0], held, JSON.stringify(text));
  for (const text of ORDINARY) assert.equal(cells(toCsv([[text, 1]]))[0], text, JSON.stringify(text));
  assert.equal(toCsv([["a", -0.25, null, undefined, 1e-7, 1234567.891]]), "a,-0.25,,,1e-7,1234567.891\r\n", "numbers are what they were");
});

test("no reading of a CSV file finds a formula in a text", () => {
  let seed = 20261125;
  const pick = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n; };
  const alphabet = "=+-@;;\t\r\n\"\"',, x1\uff1d\u0001";
  const random = Array.from({ length: 3000 }, () => Array.from({ length: 1 + pick(12) }, () => alphabet[pick(alphabet.length)]).join(""));
  for (const texts of [Object.keys(INNER), random]) {
    const csv = toCsv(texts.map((text, i) => [text, texts[texts.length - 1 - i], -i]));
    assert.deepEqual(formulas(csv), []);
  }
});

test("the Stock CSV exports: tickers, notes and sources", () => {
  const texts = Object.keys(INNER);
  const day = new Date("2026-10-30T00:00:00Z");
  const grid = value => Object.fromEntries(texts.map(t => [t, Object.fromEntries(texts.map(u => [u, value]))]));
  const comparison = {
    tickers: texts, horizon: "3M", riskFree: 0, normalizedTo: null, excludedForCurrency: [], fxSources: {}, basis: "adjusted", frequency: "daily", periodsPerYear: 252, liveNote: texts[0], notes: texts, sourceOrder: texts[1],
    requestedStart: "2026-08-01", requestedEnd: "2026-11-01", completedAt: "2026-11-03T15:00:00.000Z", source: texts[2], warnings: [], failures: [],
    series: texts.map(ticker => ({ ticker, currency: ticker, nativeCurrency: ticker, priceBasis: "close", frequency: "daily", observations: [{ date: day, price: 10 }] })),
    metrics: texts.map(ticker => ({ ticker, currency: ticker, nativeCurrency: ticker, priceBasis: "close", frequency: "daily", totalReturn: -0.05, annualizedReturn: -0.1, annualizedVolatility: 0.2, sharpe: -0.5, maxDrawdown: -0.3, returnObservations: 1, actualStart: "2026-10-29", actualEnd: "2026-10-30" })),
    matrix: grid(-0.25), counts: grid(1),
    provenance: texts.map(ticker => ({ ticker, source: ticker, via: ticker, retrievedAt: "", cached: false, basis: "", triedFirst: texts, skipped: texts, sourceOrder: ticker })),
    sourceAudit: texts.map(ticker => ({ ticker, status: "used", source: ticker, sourceOrder: ticker, triedFirst: texts, skipped: texts, retrievedAt: "", cached: "no", reason: ticker })),
  };
  for (const kind of ["metrics", "correlation", "prices"]) {
    const csv = toCsv(buildCsvRows(kind, comparison));
    assert.deepEqual(formulas(csv), [], kind);
  }
  assert.ok(toCsv(buildCsvRows("metrics", comparison)).includes(",-0.05,-0.1,0.2,-0.5,-0.3,1,"), "signed results stay numbers");
});

test("a column of numbers as typed keeps their signs; anything else in it is text", () => {
  const typed = ["+10", "-5", "+1e3", "-1.5E3", "+2.5%", "+1,234.5", "-.5", "10", "", "-0"];
  assert.deepEqual(typed.map(t => cells(toCsv([["XIU.TO", t]], { numberColumns: [1] }))[1]), typed);
  for (const text of ["=1+1", "+1+1", "-2+3", "1;=1+1", "+1\n=2", "@x", "-A1", "+", "1\t-1+1"]) {
    assert.deepEqual(formulas(toCsv([["XIU.TO", text]], { numberColumns: [1] })), [], JSON.stringify(text));
  }
  assert.equal(toCsv([["+10", "x"]], { numberColumns: [1] }), "'+10,x\r\n", "only the named column");
});

test("a workbook has no separators: its text is marked at the first character only", () => {
  assert.equal(sanitizeText("x;=1+1"), "x;=1+1");
  assert.equal(sanitizeText("=1+1"), "'=1+1");
});
