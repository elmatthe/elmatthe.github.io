// Reads a holdings file (CSV: ticker, shares, target and, optionally, account type). A file is
// taken over whole or refused: with part of a portfolio, the plan would scale the targets that
// are left to 100%. Whatever is left out or not recognised is named. The desktop follows the
// same rules in the same words (holdings_file.py; test_engine_parity.py).
import { csvRecords } from "../market-data/csv.js";
import { ACCOUNT_TYPES, MAX_ROWS, parseNumber } from "./engine.js";

// In order of preference: a file can have a (current) weight column beside the target.
const TICKER = ["ticker", "symbol"];
const SHARES = ["shares", "quantity", "units", "qty"];
const TARGET = ["target_pct", "target", "target%", "targetweight", "target_weight", "weight"];
const ACCOUNT = ["account", "account_type", "accounttype"];

const letters = text => text.toLowerCase().replace(/[^a-z]/g, "");
const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const named = items => items.slice(0, 5).join(", ") + (items.length > 5 ? ` and ${items.length - 5} more` : "");

// Why a row with more values than columns is not read (csvRecords' `surplus`).
export const shiftedRow = (surplus, headers) => `Line ${surplus.line} has ${surplus.cells} values for ${headers.length} columns, so they may be in the wrong places. Write numbers without a thousands separator and with a decimal point (1234.5).`;

// { rows: [{ ticker, shares, targetWeight, accountType }], notes: [sentence, ...] }
export function readHoldings(text) {
  const { headers, records, lines, surplus } = csvRecords(text);
  const column = names => {
    for (const name of names) {
      const hits = headers.filter(h => h.toLowerCase().replace(/[^a-z_%]/g, "") === name);
      if (hits.length > 1) throw new Error(`The file has more than one "${name}" column. Keep one.`);
      if (hits.length) return hits[0];
    }
    return null;
  };
  const [ticker, shares, target, account] = [TICKER, SHARES, TARGET, ACCOUNT].map(column);
  if (ticker === null || shares === null || target === null) {
    const separator = headers.length === 1 ? /[;\t|]/.exec(headers[0])?.[0] : null;
    throw new Error(`The file needs ticker, shares and target_pct columns.${separator ? ` Its columns are separated by ${separator === "\t" ? "tabs" : `"${separator}"`}: save it as a comma-separated file.` : ""}`);
  }
  if (surplus) throw new Error(shiftedRow(surplus, headers));

  const rows = [];
  const nameless = []; // lines
  const unusable = [];
  const unknown = new Map(); // account type as written -> holdings
  records.forEach((r, i) => {
    if (!r[ticker]) {
      if (Object.values(r).some(Boolean)) nameless.push(lines[i]);
      return;
    }
    // Kept as written: the table marks them, and there is no plan until they are corrected.
    if (![r[shares], r[target]].every(v => parseNumber(v) >= 0 && parseNumber(v) !== null)) unusable.push(`${r[ticker]} (line ${lines[i]})`);
    const written = account === null ? "" : r[account];
    let type = "";
    if (written && letters(written) !== "unassigned") {
      type = ACCOUNT_TYPES.find(t => t && letters(t) === letters(written)) || "";
      if (!type) unknown.set(written, (unknown.get(written) || 0) + 1);
    }
    rows.push({ ticker: r[ticker], shares: r[shares], targetWeight: r[target], accountType: type });
  });
  if (!rows.length) throw new Error("No holdings found in the file: no row has a ticker.");
  if (rows.length > MAX_ROWS) throw new Error(`The file has ${rows.length} holdings and at most ${MAX_ROWS} fit, so ${rows.length - MAX_ROWS} cannot be imported (${named(rows.slice(MAX_ROWS).map(r => r.ticker))}). Combine or remove rows and import the file again.`);

  const notes = [];
  if (nameless.length) notes.push(`Left out: ${count(nameless.length, "row")} without a ticker (${nameless.length === 1 ? "line" : "lines"} ${named(nameless)}).`);
  if (unknown.size) notes.push(`Account types not recognised and set to Unassigned: ${named([...unknown].map(([type, n]) => `${type} (${count(n, "holding")})`))}.`);
  if (unusable.length) notes.push(`Correct the shares or target of ${named(unusable)}: a number of 0 or more is needed.`);
  return { rows, notes };
}
