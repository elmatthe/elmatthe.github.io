// How a spreadsheet may read a CSV file, for tests of the files the web apps write. The files
// are written with commas, but the reader decides: ";" is the list separator in much of Europe,
// and a tab when a file is pasted or imported as text. Excel's text import also ends the row at
// a line break inside quotes, and then a comma inside a text starts a new cell too.
"use strict";

const READINGS = [",", ";", "\t", ",;\t"].flatMap(separators => [[separators, true], [separators, false]]);

// The cells of a CSV text, in order. A quote counts only at the start of a cell.
// quotedBreaks: a line break between quotes belongs to the cell; if not, it ends the row.
function cells(text, separators = ",", quotedBreaks = true) {
  const out = [];
  let cell = "";
  let start = true;
  const end = () => { out.push(cell); cell = ""; start = true; };
  for (let i = 0; i < text.length; i += 1) {
    if (start && text[i] === '"') {
      i += 1;
      while (i < text.length && !(text[i] === '"' && text[i + 1] !== '"') && (quotedBreaks || !"\r\n".includes(text[i]))) { cell += text[i]; i += text[i] === '"' ? 2 : 1; }
      start = false;
      if ("\r\n".includes(text[i] ?? "x")) i -= 1; // the row ends next
    } else if (separators.includes(text[i]) || "\r\n".includes(text[i])) {
      end();
      if (text[i] === "\r" && text[i + 1] === "\n") i += 1;
    } else { cell += text[i]; start = false; }
  }
  end();
  return out;
}

// Cells that would be calculated in some reading of the file (a signed number is no formula).
const formulas = csv => READINGS.flatMap(reading => cells(csv, ...reading).filter(c => /^[=+\-@\uff1d\uff0b\uff0d\uff20]/.test(c) && !Number.isFinite(Number(c)) && !/^[+-]?[\d.,]+%?$/.test(c)).map(c => `${JSON.stringify(reading)} ${c}`));

module.exports = { READINGS, cells, formulas };
