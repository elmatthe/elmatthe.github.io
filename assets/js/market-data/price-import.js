// Price files a visitor imports into the Stock Comparison tool (read locally; never
// uploaded). Same layouts as the desktop app's offline CSV mode:
//   1. one combined file:  Date, Ticker, Close, Adj Close, Currency
//   2. one file per ticker (ticker taken from the file name, e.g. XIU.TO.csv):
//      Date, Close[, Adj Close][, Currency]
// "Adjusted Close", "adj close" and "adj_close" are accepted for Adj Close.
// A file is read as written or refused with its line and the reason, never guessed at (the
// desktop app's rules):
//   dates    YYYY-MM-DD and a real calendar day (2026-02-30 is refused, 2024-02-29 accepted);
//   prices   positive, with a decimal point; a comma only as an unambiguous thousands separator
//            ("1,234.56"): "12,50" and "1,234" are refused, and so is a row with more cells than
//            the header, because its values may be in the wrong columns;
//   missing  an empty cell or N/A, NaN, null, None: left out, counted and said.

import { csvRecords, isMissingCell, readNumber } from "./csv.js";
import { normalizeSymbol } from "./symbols.js";
import { validateHistory, parseIsoDay } from "./contract.js";
import { MINOR_UNITS } from "./providers/alphavantage.js";

export const IMPORT_PROVIDER = "Your CSV file";
const ALIASES = { Date: ["date"], Ticker: ["ticker", "symbol"], Close: ["close"], "Adj Close": ["adj close", "adjusted close", "adj_close", "adjclose"], Currency: ["currency"] };
const NUMBER_HELP = 'Write it as a plain number, such as 1234.56 (or "1,234.56", in quotes).';
const DAY_MS = 86400000;

function column(headers, name, fileName) {
  const found = headers.filter(h => ALIASES[name].includes(h.toLowerCase()));
  if (found.length > 1) throw new Error(`${fileName} has more than one ${name} column. Keep one.`);
  return found[0] ?? null;
}

// Whether Close and Adj Close are the two halves of one number: 12,50 without quotes fills both
// columns, as 12 and 50. Then every value is a whole number and the second one has no steady
// relation to the first, while a real adjusted close moves with the close except on the few
// days of a split or dividend. Returns the first such row, or null.
function splitByDecimalCommas(observations) {
  const both = observations.filter(o => o.close !== null && o.adjClose !== null);
  if (both.length < 3 || !both.every(o => Number.isInteger(o.close) && Number.isInteger(o.adjClose))) return null;
  const jumps = both.slice(1).filter((o, i) => Math.abs((o.adjClose / o.close) / (both[i].adjClose / both[i].close) - 1) > 0.05).length;
  return jumps * 2 > both.length - 1 ? both[0] : null;
}

// Median spacing of the dates decides the frequency. A series that does not keep to it (a hole,
// two prices a week) is still read; its annualized figures are left out (see spacing.js).
export function detectFrequency(dates) {
  if (dates.length < 3) return "daily";
  const gaps = [];
  for (let i = 1; i < dates.length; i += 1) gaps.push((dates[i] - dates[i - 1]) / DAY_MS);
  gaps.sort((a, b) => a - b);
  const median = gaps[Math.floor(gaps.length / 2)];
  if (median <= 4) return "daily";
  if (median <= 10) return "weekly";
  if (median >= 25 && median <= 35) return "monthly";
  throw new Error(`dates are spaced about ${Math.round(median)} days apart; use daily, weekly or monthly prices.`);
}

function tickerFromFileName(name) {
  const base = String(name || "").replace(/^.*[\\/]/, "").replace(/\.csv$/i, "");
  return normalizeSymbol(base);
}

// Parses one CSV file. Returns { histories: { TICKER: history }, warnings }.
export function parsePriceCsv(text, fileName = "prices.csv") {
  let table;
  try { table = csvRecords(text); } catch (error) { throw new Error(`${fileName}: ${error.message}`); }
  const { headers, records, lines, surplus } = table;
  const [dateCol, closeCol, adjCol, tickerCol, currencyCol] = ["Date", "Close", "Adj Close", "Ticker", "Currency"].map(name => column(headers, name, fileName));
  if (!dateCol) {
    const separator = headers.length === 1 ? /[;\t|]/.exec(headers[0])?.[0] : null;
    throw new Error(`${fileName}: missing a Date column.${separator ? ` Its columns are separated by "${separator === "\t" ? "tab" : separator}"; save it as a comma-separated file with a decimal point in the prices.` : ""}`);
  }
  if (!closeCol && !adjCol) throw new Error(`${fileName}: missing a Close or Adj Close column.`);
  if (surplus) throw new Error(`${fileName} line ${surplus.line}: ${surplus.cells} cells for ${headers.length} columns. A price with a comma in it must be in quotes ("1,234.56"), and a decimal comma (12,50) must be a point (12.50).`);
  const fallbackTicker = tickerCol ? null : tickerFromFileName(fileName);
  const groups = new Map();
  records.forEach((r, i) => {
    const line = lines[i];
    if (!Object.values(r).some(v => v !== "")) return;
    const ticker = tickerCol ? normalizeSymbol(r[tickerCol]) : fallbackTicker;
    const day = r[dateCol].trim();
    const date = parseIsoDay(day);
    if (!date) {
      const reason = /^\d{4}-\d{2}-\d{2}$/.test(day) ? "is not a real calendar date" : "is not in YYYY-MM-DD format";
      throw new Error(`${fileName} line ${line}: date "${day.slice(0, 20)}" ${reason}.`);
    }
    const value = name => {
      if (!name || isMissingCell(r[name])) return null;
      const { value: n, reason } = readNumber(r[name]);
      if (reason || n <= 0) throw new Error(`${fileName} line ${line}: ${name} "${r[name].slice(0, 20)}" ${reason || "must be a positive number"}. ${NUMBER_HELP}`);
      return n;
    };
    const close = value(closeCol);
    const adjClose = value(adjCol);
    // Minor-unit codes (GBp/GBX pence, ZAc, ILA) are kept as written and converted below;
    // upper-casing "GBp" first would silently relabel pence as pounds.
    const rawCode = currencyCol && !isMissingCell(r[currencyCol]) ? r[currencyCol] : "";
    const currency = MINOR_UNITS[rawCode] ? rawCode : rawCode.toUpperCase();
    const unclear = currency === "GBP" && !["GBP", "gbp"].includes(rawCode); // "Gbp": pounds or pence
    if (currency && !MINOR_UNITS[currency] && (unclear || !/^[A-Z]{3}$/.test(currency))) throw new Error(`${fileName} line ${line}: currency "${rawCode.slice(0, 10)}" is not a 3-letter code such as USD (GBP for pounds, GBp for pence).`);
    if (!groups.has(ticker)) groups.set(ticker, { rows: new Map(), currencies: new Set(), unpriced: [], unlabelled: 0 });
    const group = groups.get(ticker);
    if (group.rows.has(day) || group.unpriced.includes(day)) throw new Error(`${fileName} line ${line}: ${ticker} has more than one row for ${day}.`);
    if (currency) group.currencies.add(currency);
    if (close === null && adjClose === null) { group.unpriced.push(day); return; }
    if (!currency) group.unlabelled += 1;
    group.rows.set(day, { date, close, adjClose });
  });
  if (![...groups.values()].some(g => g.rows.size)) throw new Error(`${fileName}: no price rows found.`);
  const histories = {};
  const warnings = [];
  for (const [ticker, group] of groups) {
    if (group.currencies.size > 1) throw new Error(`${fileName}: ${ticker} lists more than one currency (${[...group.currencies].join(", ")}).`);
    const listed = days => `${days.slice(0, 5).join(", ")}${days.length > 5 ? ", …" : ""}`;
    const count = group.rows.size + group.unpriced.length;
    if (!group.rows.size) { warnings.push(`${ticker}: none of its ${count} rows has a price, so it is not used.`); continue; }
    if (group.unpriced.length) {
      const one = group.unpriced.length === 1;
      warnings.push(`${ticker}: ${group.unpriced.length} of ${count} rows ${one ? "has" : "have"} no price (${listed([...group.unpriced].sort())}). ${one ? "It is" : "They are"} left out and nothing is filled in.`);
    }
    const observations = [...group.rows.values()].sort((a, b) => a.date - b.date);
    const split = splitByDecimalCommas(observations);
    if (split) throw new Error(`${fileName}: ${ticker}: Close and Adj Close look like the two halves of one number (${split.close} and ${split.adjClose} on ${split.date.toISOString().slice(0, 10)}): a decimal comma without quotes fills two columns. Write prices with a decimal point.`);
    let frequency;
    try { frequency = detectFrequency(observations.map(o => o.date)); }
    catch (error) { throw new Error(`${fileName}: ${ticker} ${error.message}`); }
    const rawCurrency = [...group.currencies][0] || null;
    const minor = rawCurrency ? MINOR_UNITS[rawCurrency] : null;
    const currency = minor ? minor[0] : rawCurrency;
    const unitScale = minor ? minor[1] : 1;
    if (rawCurrency && group.unlabelled) {
      const one = group.unlabelled === 1;
      const rows = `${group.unlabelled} row${one ? "" : "s"} with a price name${one ? "s" : ""} no currency`;
      if (Object.values(MINOR_UNITS).some(([major]) => major === currency)) throw new Error(`${fileName}: ${ticker}: ${rows}, and the others are in ${rawCurrency}, so it is unknown whether ${one ? "it is" : "they are"} in ${currency} or in 1/100 ${currency}. Fill in the Currency column.`);
      warnings.push(`${ticker}: ${group.unlabelled} of ${observations.length} rows with a price name${one ? "s" : ""} no currency; ${one ? "it was" : "they were"} taken as ${currency}, like the others.`);
    }
    if (minor) {
      observations.forEach(o => { if (o.close !== null) o.close *= unitScale; if (o.adjClose !== null) o.adjClose *= unitScale; });
      warnings.push(`${ticker}: prices in ${rawCurrency} (1/100 ${currency}) were converted to ${currency}.`);
    }
    if (!currency) warnings.push(`${ticker}: the file gives no currency; it cannot be converted to another currency.`);
    const hasAdj = observations.some(o => o.adjClose !== null);
    histories[ticker] = validateHistory({
      requestedSymbol: ticker, symbol: ticker, name: null, instrumentType: null, exchange: null, timezone: null,
      currency, rawCurrency, unitScale, frequency, observations,
      adjustment: { adjCloseAvailable: hasAdj, adjClose: "Adjusted close as supplied in your file.", close: "Close as supplied in your file." },
      market: {}, provider: IMPORT_PROVIDER, fileName: String(fileName).slice(0, 120),
    }, IMPORT_PROVIDER);
  }
  return { histories, warnings };
}
