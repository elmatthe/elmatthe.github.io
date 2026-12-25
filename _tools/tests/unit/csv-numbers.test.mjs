// Price cells of an imported file are read exactly as written or refused with their line,
// never guessed at (MDW-02). The accepted and refused forms are the desktop program's
// (projects/Stock-Data-Dashboard-Tool/files/tests/test_offline_csv_validation.py uses the
// same lists), so one file gives the same prices, or a refusal, in both.
import test from "node:test";
import assert from "node:assert/strict";
import { parsePriceCsv } from "../../../assets/js/market-data/price-import.js";
import { csvRecords, parseCsv } from "../../../assets/js/market-data/csv.js";

const closes = (text, file = "AAA.csv", ticker = "AAA") => parsePriceCsv(text, file).histories[ticker].observations.map(o => o.close);
const refusal = (text, file = "AAA.csv") => {
  let message = null;
  try { parsePriceCsv(text, file); } catch (error) { message = error.message; }
  assert.ok(message, `accepted: ${JSON.stringify(text)}`);
  return message;
};

test("accepted number forms", () => {
  for (const [cell, value] of [["100", 100], ["+100.5", 100.5], [" 100.50 ", 100.5], [".5", 0.5], ["12.", 12], ["1e3", 1000], ['"1,234.56"', 1234.56], ['"1,234.50"', 1234.5], ['"1,234,567"', 1234567], ['"12,345,678.9"', 12345678.9]]) {
    assert.deepEqual(closes(`Date,Close\n2024-01-12,${cell}\n`), [value], cell);
  }
});

test("any other form is refused with file, line, column, content and what to write instead", () => {
  const cells = ["abc", "$101.50", "101.50 USD", '"12,50"', '"12,5"', '"12,65"', '"1.234,56"', '"1,234"', '"12,34,567.0"', '"1,23,456"', '"1,2345.6"', "0x10", "0b11", "1_000", "1 234.5", "(5.00)", "5%", "inf", "-inf", "Infinity", "1e999", "0", "-5", "-0.0", "0.0", "١٠٠", "TRUE", "-", "--5"];
  for (const cell of cells) {
    const message = refusal(`Date,Close\n2024-01-12,100\n2024-01-15,${cell}\n2024-01-16,102\n`);
    assert.match(message, /^AAA\.csv line 3: Close /, cell);
    assert.ok(message.includes(cell.replaceAll('"', "")), message);
    assert.match(message, /1234\.56/, "says how to write it");
  }
  assert.match(refusal('Date,Close\n2024-01-12,"1,234"\n'), /can be read as two different numbers/);
  assert.match(refusal("Date,Close\n2024-01-12,0\n"), /positive/);
  assert.match(refusal("Date,Close,Adj Close\n2024-01-12,100,x\n"), /Adj Close "x"/, "the column that is not used is checked too");
});

test("the audit's files: a decimal comma is never read as another price", () => {
  // Read before as 1250, 12, 1.23456, 125, 1265 and 16.
  assert.match(refusal('Date,Close\n2026-01-02,"12,50"\n', "XIU.TO.csv"), /^XIU\.TO\.csv line 2: Close "12,50"/);
  assert.match(refusal("Date,Close\n2026-01-02,12,50\n", "XIU.TO.csv"), /^XIU\.TO\.csv line 2: 3 cells for 2 columns/);
  assert.match(refusal('Date,Close\n2026-01-02,"1.234,56"\n', "XIU.TO.csv"), /line 2: Close "1\.234,56"/);
  // One row in another form stops the file: 12.5, 1260, 12.7 was accepted.
  assert.match(refusal('Date,Close\n2026-01-02,12.50\n2026-01-05,"12,60"\n2026-01-06,12.70\n', "XIU.TO.csv"), /line 3: Close "12,60"/);
});

test("a row with more cells than the header is refused, wherever the comma was; empty cells at the end are not", () => {
  const surplus = [["Date,Close,Adj Close", "2024-01-12,1,234.56,1,234.56", 5], ["Date,Close,Volume", "2024-01-12,1,234.56,900", 4], ["Date,Ticker,Close,Currency", "2024-01-12,AAA,12,50,CAD", 5]];
  for (const [header, row, cells] of surplus) {
    const message = refusal(`${header}\n2024-01-11,${header.includes("Ticker") ? "AAA,1,CAD" : "1,1"}\n${row}\n`);
    assert.match(message, new RegExp(`^AAA\\.csv line 3: ${cells} cells for ${header.split(",").length} columns`));
    assert.match(message, /quotes/);
  }
  assert.deepEqual(closes("Date,Close,\n2024-01-12,100,\n2024-01-15,101,,,\n"), [100, 101]);
});

test("a decimal comma without quotes that fills Close and Adj Close is recognised", () => {
  // 12,50 / 12,60 / 12,70: close 12 with adjusted closes 50, 60 and 70.
  const message = refusal("Date,Close,Adj Close\n2026-01-02,12,50\n2026-01-05,12,60\n2026-01-06,12,70\n", "XIU.TO.csv");
  assert.match(message, /^XIU\.TO\.csv: XIU\.TO: Close and Adj Close look like the two halves of one number/);
  assert.match(message, /12 and 50/);
  assert.ok(refusal("Date,Ticker,Close,Adj Close,Currency\n2026-01-02,AAA,12,5,CAD\n2026-01-05,AAA,12,6,CAD\n2026-01-06,AAA,12,7,CAD\n2026-01-07,AAA,13,1,CAD\n", "p.csv"));
  // Whole prices with a real adjustment (Tokyo, one dividend), and a fund that pays 8 % a month.
  const yen = "Date,Close,Adj Close\n2026-01-28,2850,2810\n2026-01-29,2900,2859\n2026-01-30,2880,2880\n2026-02-02,2895,2895\n";
  assert.deepEqual(closes(yen, "7203.T.csv", "7203.T"), [2850, 2900, 2880, 2895]);
  const payer = "Date,Close,Adj Close\n2026-01-30,20.10,12.05\n2026-02-27,19.05,12.41\n2026-03-31,18.20,12.90\n2026-04-30,17.44,13.41\n";
  assert.deepEqual(closes(payer), [20.1, 19.05, 18.2, 17.44]);
  assert.deepEqual(closes("Date,Close,Adj Close\n2026-01-02,12,50\n2026-01-05,13,60\n"), [12, 13], "two rows prove nothing");
});

test("missing prices: an empty cell and the words spreadsheets use for one are left out, counted and named", () => {
  for (const blank of ["", " ", "N/A", "#N/A", "na", "<NA>", "NaN", "nan", "null", "None"]) {
    const { histories, warnings } = parsePriceCsv(`Date,Close,Currency\n2024-01-12,100,USD\n2024-01-15,${blank},USD\n2024-01-16,102,USD\n`, "AAA.csv");
    assert.deepEqual(histories.AAA.observations.map(o => o.close), [100, 102], blank);
    assert.deepEqual(warnings, ["AAA: 1 of 3 rows has no price (2024-01-15). It is left out and nothing is filled in."], blank);
  }
  const days = Array.from({ length: 8 }, (_, i) => `2024-01-${String(i + 1).padStart(2, "0")}`);
  const { warnings } = parsePriceCsv(`Date,Close,Currency\n${days.map((d, i) => `${d},${i % 7 ? "" : 5},USD`).join("\n")}\n`, "AAA.csv");
  assert.deepEqual(warnings, ["AAA: 6 of 8 rows have no price (2024-01-02, 2024-01-03, 2024-01-04, 2024-01-05, 2024-01-06, …). They are left out and nothing is filled in."]);
  // A ticker may really be called NA.
  assert.deepEqual(Object.keys(parsePriceCsv("Date,Ticker,Close\n2024-01-12,NA,100\n", "p.csv").histories), ["NA"]);
});

test("a price or date column given twice is refused; a semicolon file says what to change", () => {
  assert.match(refusal("Date,Close,Adj Close,Adjusted Close\n2024-01-12,1,1,2\n"), /more than one Adj Close column/);
  assert.match(refusal("Date,Close,close\n2024-01-12,1,2\n"), /more than one Close column/);
  assert.match(refusal("Date;Close\n2024-01-12;12,50\n"), /missing a Date column.*separated by ";".*comma/);
});

test("line numbers are those of the file, with empty lines and line breaks inside quotes", () => {
  const text = "Date,Close,Note\n\n2024-01-12,100\n,,\n2024-01-15,101,\"two\nlines\"\n2024-01-16,x,\n";
  assert.match(refusal(text), /^AAA\.csv line 7:/);
  assert.match(refusal(text.replaceAll("\n", "\r\n")), /^AAA\.csv line 7:/);
  assert.deepEqual(closes(text.replace(",x,", ",102,")), [100, 101, 102]);
});

test("text after a closing quote is a damaged row, not part of the number", () => {
  assert.throws(() => parseCsv('a,b\n"12"34,5\n'), /^Error: Line 2 has text after a closing quote/); // read before as 1234
  assert.match(refusal('Date,Close\n2024-01-12,"12"50\n'), /^AAA\.csv: Line 2 has text after a closing quote/);
  assert.match(refusal('Date,Close\n2024-01-12,"12\n'), /^AAA\.csv: The file has an unterminated quoted field/);
  assert.deepEqual(parseCsv('a,b\n"12" ,"x""y"\n'), [["a", "b"], ["12 ", 'x"y']]);
});

test("a priced row that names no currency beside pence or pounds is refused: its unit is unknown", () => {
  for (const rows of ["2024-01-12,41200,GBp\n2024-01-16,414,", "2024-01-12,412,GBP\n2024-01-16,41400,", "2024-01-12,41200,ZAc\n2024-01-16,414,"]) {
    assert.match(refusal(`Date,Close,Currency\n${rows}\n`), /1 row with a price names no currency/, rows);
  }
  assert.deepEqual(closes("Date,Close,Currency\n2024-01-12,41200,GBp\n2024-01-15,,\n2024-01-16,41400,GBp\n"), [412, 414], "a row without a price needs no unit");
  const { histories, warnings } = parsePriceCsv("Date,Close,Currency\n2024-01-12,100,USD\n2024-01-15,101,\n2024-01-16,102,N/A\n", "AAA.csv");
  assert.equal(histories.AAA.currency, "USD");
  assert.deepEqual(warnings, ["AAA: 2 of 3 rows with a price name no currency; they were taken as USD, like the others."]);
  assert.match(refusal("Date,Close,Currency\n2024-01-12,412,Gbp\n"), /currency "Gbp"/, "pence or pounds");
});

test("csvRecords names the first row with a surplus cell and leaves the decision to its caller", () => {
  const { records, lines, surplus } = csvRecords("a,b\n1,2\n\n3,4,5\n6,7,,\n");
  assert.deepEqual(records, [{ a: "1", b: "2" }, { a: "3", b: "4" }, { a: "6", b: "7" }]);
  assert.deepEqual(lines, [2, 4, 5]);
  assert.deepEqual(surplus, { line: 4, cells: 3 });
  assert.equal(csvRecords("a,b\n1,2\n6,7,,\n").surplus, null);
});
