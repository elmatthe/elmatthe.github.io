// Minimal RFC 4180 CSV parser (quoted fields, escaped quotes, CRLF/LF) with limits.
// Used for the ECB's CSV feed and for price and holdings files a visitor imports. It never
// evaluates content; cells are plain strings. A damaged quote is an error, never repaired.

export const MAX_CSV_BYTES = 8 * 1024 * 1024;
export const MAX_CSV_ROWS = 200000;

// `lines`, when an array is given, receives the file's line number of each row (the last one
// of a row with a line break inside quotes).
export function parseCsv(text, { maxBytes = MAX_CSV_BYTES, maxRows = MAX_CSV_ROWS, lines = null } = {}) {
  const source = String(text ?? "").replace(/^﻿/, "");
  if (source.length > maxBytes) throw new Error(`The file is larger than ${Math.round(maxBytes / 1048576)} MB.`);
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  let closed = false; // the field was in quotes, and they are closed
  let line = 1;
  const endField = () => { row.push(field); field = ""; closed = false; };
  const endRow = () => {
    endField();
    if (row.length > 1 || row[0] !== "") { rows.push(row); lines?.push(line); }
    row = [];
  };
  for (let i = 0; i < source.length; i += 1) {
    const ch = source[i];
    if (quoted) {
      if (ch === "\n" || (ch === "\r" && source[i + 1] !== "\n")) line += 1;
      if (ch === '"') {
        if (source[i + 1] === '"') { field += '"'; i += 1; } else { quoted = false; closed = true; }
      } else field += ch;
      continue;
    }
    if (ch === '"' && field === "" && !closed) { quoted = true; continue; }
    if (ch === ",") { endField(); continue; }
    if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && source[i + 1] === "\n") i += 1;
      endRow();
      line += 1;
      if (rows.length > maxRows) throw new Error(`The file has more than ${maxRows.toLocaleString("en-US")} rows.`);
      continue;
    }
    if (closed && ch !== " " && ch !== "\t") throw new Error(`Line ${line} has text after a closing quote. A quote inside a value is written twice ("").`);
    field += ch;
  }
  if (quoted) throw new Error("The file has an unterminated quoted field.");
  endRow();
  return rows;
}

// Rows -> objects keyed by trimmed header names, with the file's line number of each (`lines`).
// `surplus` is the first row with something in a cell beyond the header ({ line, cells }):
// its values may be in the wrong columns, so a caller that reads a visitor's file refuses it.
export function csvRecords(text, options) {
  const lines = [];
  const rows = parseCsv(text, { ...options, lines });
  if (!rows.length) return { headers: [], records: [], lines: [], surplus: null };
  const headers = rows[0].map(h => h.trim());
  const extra = rows.findIndex(cells => cells.slice(headers.length).some(c => c.trim() !== ""));
  const records = rows.slice(1).map(cells => Object.fromEntries(headers.map((h, i) => [h, (cells[i] ?? "").trim()])));
  return { headers, records, lines: lines.slice(1), surplus: extra > 0 ? { line: lines[extra], cells: rows[extra].length } : null };
}

// A number as a program or a spreadsheet writes it, or the reason why a cell is not one. The
// same grammar as the desktop programs: a decimal point, and commas only as thousands
// separators that cannot be read otherwise. "1,234" can also be 1.234, and "12,50" is 12.5.
const PLAIN_NUMBER = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/;
const GROUPED_NUMBER = /^[+-]?[1-9]\d{0,2}(?:(?:,\d{3})+\.\d+|(?:,\d{3}){2,})$/;
export function readNumber(cell) {
  const text = String(cell).trim();
  if (!PLAIN_NUMBER.test(text) && !GROUPED_NUMBER.test(text)) {
    return { value: null, reason: /^[+-]?[1-9]\d{0,2},\d{3}$/.test(text) ? "can be read as two different numbers" : "is not a plain number" };
  }
  const value = Number(text.replaceAll(",", ""));
  return Number.isFinite(value) ? { value, reason: null } : { value: null, reason: "is not a finite number" };
}
// An empty cell, or a word spreadsheets write for one.
export const isMissingCell = cell => /^(?:n\/a|#n\/a|na|<na>|nan|null|none|)$/i.test(String(cell ?? "").trim());
