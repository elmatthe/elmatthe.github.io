// Holdings files in the Rebalancer: a file is taken over whole or refused, and whatever is left
// out or not recognised is named (RB-04, WRB-09). The desktop reads the same files with the same
// words (test_engine_parity.py).
import test from "node:test";
import assert from "node:assert/strict";
import { readHoldings } from "../../../assets/js/portfolio-rebalancer/holdings-file.js";

const HEAD = "ticker,shares,target_pct,account";
const file = (...lines) => lines.join("\r\n");
const many = (count, target = () => 2) => Array.from({ length: count }, (_, i) => `T${String(i + 1).padStart(2, "0")},1,${target(i)},`);
const values = out => out.rows.map(r => [r.ticker, r.shares, r.targetWeight, r.accountType]);

test("fifty holdings are imported, fifty-one are refused with the ones that do not fit (RB-04)", () => {
  const full = readHoldings(file(HEAD, ...many(50)));
  assert.equal(full.rows.length, 50);
  assert.equal(full.rows.at(-1).ticker, "T50");
  assert.deepEqual(full.notes, []);
  assert.throws(() => readHoldings(file(HEAD, ...many(51))), { message: "The file has 51 holdings and at most 50 fit, so 1 cannot be imported (T51). Combine or remove rows and import the file again." });
  // The audit's file: targets of 1 for the first 50 and 5 for the other 10 add up to 100; the first 50 alone, to 50.
  assert.throws(() => readHoldings(file(HEAD, ...many(60, i => (i < 50 ? 1 : 5)))), { message: "The file has 60 holdings and at most 50 fit, so 10 cannot be imported (T51, T52, T53, T54, T55 and 5 more). Combine or remove rows and import the file again." });
});

test("a row with more values than columns is refused: they may be in the wrong places", () => {
  assert.throws(() => readHoldings(file(HEAD, "XQQ.TO,10,50,RRSP", "VEQT.TO,1,234,50,TFSA")), { message: "Line 3 has 5 values for 4 columns, so they may be in the wrong places. Write numbers without a thousands separator and with a decimal point (1234.5)." });
  assert.deepEqual(values(readHoldings(file(`${HEAD},`, "XQQ.TO,10,50,RRSP,"))), [["XQQ.TO", "10", "50", "RRSP"]], "an empty last column is not a surplus value");
});

test("a row without a ticker is left out and named; empty rows are not", () => {
  const out = readHoldings(file(HEAD, "VEQT.TO,10,60,TFSA", ",5,40,RRSP", "", ",,,", "XQQ.TO,1,40,", ",,100,"));
  assert.deepEqual(values(out), [["VEQT.TO", "10", "60", "TFSA"], ["XQQ.TO", "1", "40", ""]]);
  assert.deepEqual(out.notes, ["Left out: 2 rows without a ticker (lines 3, 7)."]);
  assert.throws(() => readHoldings(file(HEAD, ",5,40,RRSP")), { message: "No holdings found in the file: no row has a ticker." });
  assert.throws(() => readHoldings(HEAD), { message: "No holdings found in the file: no row has a ticker." });
});

test("account types are matched whatever their case; others are named (WRB-09)", () => {
  const out = readHoldings(file(HEAD, "A,1,20,tfsa", "B,1,20,Rrsp", "C,1,20,NON REGISTERED", "D,1,20,Unassigned", "E,1,10,Spousal RRSP", "F,1,10,Spousal RRSP", "G,1,0,63"));
  assert.deepEqual(out.rows.map(r => r.accountType), ["TFSA", "RRSP", "Non-Registered", "", "", "", ""]);
  assert.deepEqual(out.notes, ["Account types not recognised and set to Unassigned: Spousal RRSP (2 holdings), 63 (1 holding)."]);
});

test("shares and targets are kept as written; those the plan cannot use are named", () => {
  const out = readHoldings(file(HEAD, 'A,"1,234",50,', "B,-5,20,", "C,,20,", "D,1.5,10,", "E,+10,-0,"));
  assert.deepEqual(values(out).map(r => r.slice(0, 3)), [["A", "1,234", "50"], ["B", "-5", "20"], ["C", "", "20"], ["D", "1.5", "10"], ["E", "+10", "-0"]]);
  assert.deepEqual(out.notes, ["Correct the shares or target of A (line 2), B (line 3), C (line 4): a number of 0 or more is needed."]);
});

test("columns are found by name, and a target column goes before a weight column", () => {
  assert.deepEqual(values(readHoldings(file("Symbol,Quantity,Weight,Target %,Account Type", "VEQT.TO,10,80,60,TFSA"))), [["VEQT.TO", "10", "60", "TFSA"]]);
  assert.deepEqual(values(readHoldings("\uFEFFTicker,Units,Weight\nVEQT.TO,10,100")), [["VEQT.TO", "10", "100", ""]], "a weight column alone is the target");
  assert.throws(() => readHoldings(file("ticker,shares,Shares,target_pct", "VEQT.TO,10,20,60")), { message: 'The file has more than one "shares" column. Keep one.' });
  assert.throws(() => readHoldings(file("ticker,shares", "VEQT.TO,10")), { message: "The file needs ticker, shares and target_pct columns." });
  assert.throws(() => readHoldings(file("ticker;shares;target_pct", "VEQT.TO;10;60")), { message: 'The file needs ticker, shares and target_pct columns. Its columns are separated by ";": save it as a comma-separated file.' });
});
