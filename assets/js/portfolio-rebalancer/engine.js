// Portfolio Rebalancer calculation engine (no DOM, no network).
//
// Two modes and three invariants, kept identical to the desktop program's
// scripts/portfolio_rebalancer/core.py (checked by _tools/tests/test_engine_parity.py):
//   New Money  - buy-only; buys are scaled down to fit the new-money budget.
//   Rebalance  - sells fund buys; buys are scaled down to fit sell proceeds.
//   Cross-account funding - warns when buys in one account type are not covered
//   by sells in the same account type, or a ticker trades in several accounts.
// Trades within 0.01% of the pool are treated as Hold.
// Whether something can be paid for is decided in exact decimal arithmetic, never with a
// rounding allowance: any allowance that grows with the amount is real money for a large one.
//
// Valuation readiness (assessValuation) decides whether a plan may be shown at all:
// every holding that matters (shares > 0 or target > 0) needs a verified price in a
// confirmed currency, or a price the user explicitly supplied. Holdings with 0 shares
// and a 0% target are "not valued" and never block the plan.

export const HOLD_THRESHOLD_PCT = 0.0001;
export const MAX_ROWS = 50;
export const READINESS_SCHEMA = "md.valuation-readiness.v1";
// A number here keeps any 15 decimal digits exactly, so every cent of an amount below this and not
// of a larger one (9,999,999,999,999.99 has 15 digits).
export const AMOUNT_LIMIT = 1e13;

export const ACCOUNT_TYPES = ["", "TFSA", "RRSP", "RESP", "RRIF", "FHSA", "LIRA", "Margin", "Non-Registered", "Individual", "Crypto", "Other"];

// fxToUsd (US dollars per one unit) are BUILT-IN ESTIMATES kept only for the
// engine's legacy API (and its parity tests). The web app never plans with them:
// it requires official rates or rates the user typed. They are the Bank of Canada
// daily average rates for DEFAULT_FX_AS_OF converted to USD per unit.
export const DEFAULT_FX_AS_OF = "2026-10-30";
export const DEFAULT_FX_SOURCE = `Bank of Canada daily average rates for ${DEFAULT_FX_AS_OF} (built-in estimate)`;
// Keys are ISO 4217 codes. "JPN" and "CHY_CNH" are the keys used before 2026-11 and
// remain accepted as aliases of JPY and CNY; their labels are now the ISO codes.
export const CURRENCY_OPTIONS = {
  USD: { code: "USD", locale: "en-US", label: "USD", fxToUsd: 1.00 },
  CAD: { code: "CAD", locale: "en-CA", label: "CAD", fxToUsd: 0.716332 },
  EUR: { code: "EUR", locale: "de-DE", label: "EUR", fxToUsd: 1.116189 },
  GBP: { code: "GBP", locale: "en-GB", label: "GBP", fxToUsd: 1.33947 },
  JPY: { code: "JPY", locale: "ja-JP", label: "JPY", fxToUsd: 0.006354 },
  CNY: { code: "CNY", locale: "zh-CN", label: "CNY", fxToUsd: 0.150287 },
  JPN: { code: "JPY", locale: "ja-JP", label: "JPY", fxToUsd: 0.006354, alias: "JPY" },
  CHY_CNH: { code: "CNY", locale: "zh-CN", label: "CNY", fxToUsd: 0.150287, alias: "CNY" },
};
// Display locale for currencies without a built-in estimate (rates must be loaded).
const EXTRA_LOCALES = { HKD: "zh-HK", CHF: "de-CH", AUD: "en-AU", INR: "en-IN", SEK: "sv-SE", NOK: "nb-NO", NZD: "en-NZ", SGD: "en-SG", MXN: "es-MX", ZAR: "en-ZA", KRW: "ko-KR", BRL: "pt-BR", TWD: "zh-TW", PLN: "pl-PL", TRY: "tr-TR", SAR: "ar-SA", THB: "th-TH", IDR: "id-ID", MYR: "ms-MY", PEN: "es-PE" };
// Legacy key or ISO code (any case, CNH and RMB included) -> ISO code.
export function isoCurrency(key) {
  const k = String(key || "").trim();
  if (k === "JPN") return "JPY";
  if (["CHY_CNH", "CHY/CNH", "CHY", "CNH", "RMB"].includes(k.toUpperCase())) return "CNY";
  return /^[A-Za-z]{3}$/.test(k) ? k.toUpperCase() : null;
}
export const CURRENCY_CODE_TO_KEY = { USD: "USD", CAD: "CAD", JPY: "JPY", EUR: "EUR", GBP: "GBP", CNY: "CNY", CNH: "CNY" };

const EXCHANGE_SUFFIX_HINTS = {
  USD: [""], CAD: [".TO", ".V", ".NE", ""], JPY: [".T", ""], JPN: [".T", ""],
  EUR: [".DE", ".AS", ".PA", ".MI", ".BR", ""], GBP: [".L", ""],
  CNY: [".SS", ".SZ", ""], CHY_CNH: [".SS", ".SZ", ""], HKD: [".HK", ""],
};
const SUFFIX_TO_CURRENCY_KEY = {
  ".TO": "CAD", ".V": "CAD", ".NE": "CAD", ".T": "JPY", ".DE": "EUR", ".AS": "EUR",
  ".PA": "EUR", ".MI": "EUR", ".BR": "EUR", ".L": "GBP",
  ".SS": "CNY", ".SZ": "CNY", ".HK": "HKD",
};
const PREFIX_TO_SUFFIX = { "TSE:": ".TO", "TSX:": ".TO", "LSE:": ".L", "JPX:": ".T" };
const CROSS_MARKET_SUFFIXES = [".TO", ".V", ".NE", ".L", ".T", ".DE", ".AS", ".PA", ".MI", ".BR", ".SS", ".SZ", ".HK", ""];

const has = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
const pushUnique = (items, value) => { if (!items.includes(value)) items.push(value); };

export function currencyMeta(key) {
  if (CURRENCY_OPTIONS[key]) return CURRENCY_OPTIONS[key];
  const code = isoCurrency(key);
  if (code && CURRENCY_OPTIONS[code]) return CURRENCY_OPTIONS[code];
  if (code) return { code, locale: EXTRA_LOCALES[code] || "en-US", label: code, fxToUsd: NaN };
  return CURRENCY_OPTIONS.USD;
}
export const fallbackFxToUsd = key => Number(currencyMeta(key).fxToUsd);

// Exchange-suffixed symbols to try for a ticker typed in a row of the given currency
// (Yahoo-style suffixes such as .TO; the data layer maps them to its provider).
export function buildTickerCandidates(ticker, currencyKey) {
  const clean = String(ticker || "").trim().toUpperCase();
  if (!clean) return [];
  for (const [prefix, preferredSuffix] of Object.entries(PREFIX_TO_SUFFIX)) {
    if (clean.startsWith(prefix)) {
      const stripped = clean.slice(prefix.length).trim();
      if (!stripped) return [];
      const inferredKey = SUFFIX_TO_CURRENCY_KEY[preferredSuffix] || currencyKey;
      const ordered = [preferredSuffix, ...(EXCHANGE_SUFFIX_HINTS[inferredKey] || [""]).filter(s => s !== preferredSuffix)];
      const out = [];
      ordered.forEach(suffix => pushUnique(out, suffix ? stripped + suffix : stripped));
      return out;
    }
  }
  if (clean.includes("=")) return [clean];
  if (clean.includes(".")) {
    const dot = clean.lastIndexOf(".");
    const stem = clean.slice(0, dot);
    const suffix = clean.slice(dot);
    if (stem && has(SUFFIX_TO_CURRENCY_KEY, suffix)) {
      const out = [clean];
      const inferredKey = SUFFIX_TO_CURRENCY_KEY[suffix] || currencyKey;
      [currencyKey, inferredKey].forEach(key => (EXCHANGE_SUFFIX_HINTS[key] || [""]).forEach(alt => pushUnique(out, alt ? stem + alt : stem)));
      return out;
    }
    return [clean];
  }
  const out = [];
  (EXCHANGE_SUFFIX_HINTS[currencyKey] || [""]).forEach(suffix => pushUnique(out, suffix ? clean + suffix : clean));
  return out;
}

export function buildTickerInputHint(tickerSymbol, currencyKey) {
  const cleaned = String(tickerSymbol || "").trim().toUpperCase();
  if (!cleaned) return "";
  const expectedKey = has(CURRENCY_OPTIONS, currencyKey) ? currencyKey : "USD";
  const expectedCode = CURRENCY_OPTIONS[expectedKey].code;
  for (const [prefix, suffix] of Object.entries(PREFIX_TO_SUFFIX)) {
    if (cleaned.startsWith(prefix)) {
      const base = cleaned.slice(prefix.length).trim();
      if (!base) return "";
      const suggestion = base + suffix;
      const mappedKey = SUFFIX_TO_CURRENCY_KEY[suffix] || expectedKey;
      if (mappedKey !== expectedKey) {
        return `'${prefix}' prefixes are not used here. Try '${suggestion}' (${CURRENCY_OPTIONS[mappedKey].code}) or switch row currency.`;
      }
      return `'${prefix}' prefix not supported. Try '${suggestion}'.`;
    }
  }
  if (cleaned.includes(".")) {
    const dotSuffix = `.${cleaned.split(".").pop()}`;
    const mapped = SUFFIX_TO_CURRENCY_KEY[dotSuffix];
    if (mapped && mapped !== expectedKey) return `'${dotSuffix}' implies ${CURRENCY_OPTIONS[mapped].code} but row is ${expectedCode} - check row currency.`;
    return "";
  }
  const candidate = buildTickerCandidates(cleaned, expectedKey).find(c => c !== cleaned);
  if (candidate) {
    if (isoCurrency(expectedKey) === "CNY") return "For CNY listings, use .SS or .SZ only for securities listed in Shanghai or Shenzhen. Check the exact symbol with your broker.";
    return `For a ${expectedCode} listing, try '${candidate}'. Check the exact symbol with your broker.`;
  }
  return "";
}

export function extractBareTicker(tickerSymbol) {
  let base = String(tickerSymbol || "").trim().toUpperCase();
  if (!base) return "";
  const prefix = Object.keys(PREFIX_TO_SUFFIX).find(p => base.startsWith(p));
  if (prefix) base = base.slice(prefix.length).trim();
  if (base.includes(".")) {
    const stem = base.slice(0, base.lastIndexOf("."));
    if (stem) return stem;
  }
  return base;
}

export function buildCrossMarketCandidates(tickerSymbol, attempted = []) {
  const bare = extractBareTicker(tickerSymbol);
  if (!bare) return [];
  const tried = new Set(attempted.map(c => String(c).trim().toUpperCase()));
  const out = [];
  CROSS_MARKET_SUFFIXES.forEach(suffix => {
    const candidate = suffix ? bare + suffix : bare;
    if (!tried.has(candidate)) pushUnique(out, candidate);
  });
  return out;
}

// Number parsing shared with the desktop app (core.parse_number): blank, whitespace,
// "nan", "inf", 1e999 and anything that is not a plain decimal number are rejected
// rather than read as 0. Returns a finite number or null.
export function parseNumber(value) {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  const text = String(value ?? "").trim();
  if (!text || !/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(text)) return null;
  const n = Number(text);
  return Number.isFinite(n) ? n : null;
}

// Validates raw row values. `requirePrice` is false when live prices may fill gaps.
// Shares and target weight are required (a blank target is an error, never 0%).
export function validatePositions(rows, { requirePrice }) {
  if (!rows.length) throw new Error("Add at least one security row.");
  const positions = rows.map((row, idx) => {
    const n = idx + 1;
    const ticker = String(row.ticker || "").trim().toUpperCase();
    const shares = parseNumber(row.shares);
    const blankPrice = row.price === "" || row.price === null || row.price === undefined;
    const price = blankPrice ? null : parseNumber(row.price);
    const targetWeight = parseNumber(row.targetWeight);
    if (!ticker) throw new Error(`Row ${n}: ticker is required.`);
    if (!/^[A-Z0-9^][A-Z0-9.:=^-]{0,19}$/.test(ticker)) throw new Error(`Row ${n}: "${ticker.slice(0, 20)}" is not a valid ticker symbol.`);
    if (shares === null || shares < 0) throw new Error(`Row ${n}: shares/units must be a number of 0 or more.`);
    if (!blankPrice && price === null) throw new Error(`Row ${n}: price must be a number.`);
    if (requirePrice && (price === null || price <= 0)) throw new Error(`Row ${n}: price must be greater than 0.`);
    if (!requirePrice && price !== null && price <= 0) throw new Error(`Row ${n}: manual price must be greater than 0 when provided.`);
    if (targetWeight === null || targetWeight < 0) throw new Error(`Row ${n}: target weight must be a number of 0 or more.`);
    if (!isoCurrency(row.currencyKey) || (!has(CURRENCY_OPTIONS, row.currencyKey) && !/^[A-Z]{3}$/.test(row.currencyKey))) throw new Error(`Row ${n}: row currency is invalid.`);
    return {
      rowIndex: idx, ticker, shares, price, currencyKey: row.currencyKey,
      currencyLabel: currencyMeta(row.currencyKey).label, targetWeight, accountType: row.accountType || "",
    };
  });
  if (!positions.some(p => p.targetWeight > 0)) throw new Error("At least one target weight must be greater than 0.");
  return positions;
}

// Non-fatal input checks: the same ticker listed twice in the same account usually
// means a duplicated row (each row is still valued and traded separately).
export function duplicateWarnings(positions) {
  const seen = new Map();
  const warnings = [];
  positions.forEach(p => {
    const key = `${p.ticker}|${p.accountType || ""}`;
    if (seen.has(key)) warnings.push(`${p.ticker}${p.accountType ? ` (${p.accountType})` : ""} is listed in rows ${seen.get(key) + 1} and ${p.rowIndex + 1}; each row is treated as a separate holding.`);
    else seen.set(key, p.rowIndex);
  });
  return warnings;
}

// Target weights are normalized (10/10/20 means 25/25/50). Says so when they do not
// add up to 100, so a typo is not silently rescaled (same text as core.weight_warnings).
export function weightWarnings(positions) {
  const total = positions.reduce((sum, p) => sum + p.targetWeight, 0);
  if (!(total > 0) || Math.abs(total - 100) < 0.005) return [];
  return [`Target weights add up to ${total.toFixed(2)}%, not 100%; each target is divided by ${(total / 100).toFixed(4)} so that they add up to 100%.`];
}

export const fxToReporting = (currencyKey, reportingKey, fxToUsdMap) =>
  (has(fxToUsdMap, currencyKey) ? Number(fxToUsdMap[currencyKey]) : fallbackFxToUsd(currencyKey)) /
  (has(fxToUsdMap, reportingKey) ? Number(fxToUsdMap[reportingKey]) : fallbackFxToUsd(reportingKey));

// Key of a rate the user typed: reporting units per 1 unit of `code`.
export const fxPair = (code, reporting) => `${code}>${reporting}`;

// The rate that values `code` in `reporting` and where it comes from, or null if there is none.
//   official: { CODE: { cadPer, label } } with CAD = 1, as published; never rewritten.
//   typed: { "CODE>REPORTING": { rate } }, used for that pair only: a rate typed while
//   reporting in one currency must not change a plan in another.
export function fxQuote(official, typed, code, reporting) {
  const usable = v => typeof v === "number" && v > 0 && Number.isFinite(v);
  if (!code || !reporting) return null;
  if (code === reporting) return { rate: 1, kind: "same", label: "reporting currency" };
  const own = typed[fxPair(code, reporting)];
  if (usable(own?.rate)) return { rate: own.rate, kind: "manual", label: "Entered by you" };
  const from = official[code];
  const to = official[reporting];
  if (!usable(from?.cadPer) || !usable(to?.cadPer)) return null;
  // CAD is the base, not a source; a cross rate names both of its sources unless they are the same.
  const sides = [[code, from.label || ""], [reporting, to.label || ""]].filter(([c]) => c !== "CAD");
  const label = sides.every(([, l]) => l === sides[0][1]) ? sides[0][1] : sides.map(([c, l]) => `${c}: ${l}`).join("; ");
  return { rate: from.cadPer / to.cadPer, kind: "official", label };
}

export function attachFxValues(positions, fxToUsdMap, reportingKey) {
  return positions.map(p => {
    if (p.price === null || !(p.price > 0)) throw new Error(`${p.ticker}: price must be greater than 0.`);
    const fx = fxToReporting(p.currencyKey, reportingKey, fxToUsdMap);
    if (!(fx > 0) || !Number.isFinite(fx)) throw new Error(`${p.ticker}: no exchange rate from ${currencyMeta(p.currencyKey).code} to ${currencyMeta(reportingKey).code}.`);
    const currentValueLocal = p.shares * p.price;
    return {
      rowIndex: p.rowIndex, ticker: p.ticker, shares: p.shares, price: p.price,
      currencyKey: p.currencyKey, currencyLabel: currencyMeta(p.currencyKey).label,
      targetWeight: p.targetWeight, accountType: p.accountType || "",
      fxToReporting: fx, currentValueLocal, currentValue: currentValueLocal * fx,
    };
  });
}

// Exact decimals: { n, k } is n / 10^k with a BigInt n. A number stands for the decimal it is shown
// as (0.7, not the binary fraction nearest to it).
const tenTo = k => 10n ** BigInt(k);
function exactly(x) {
  const [, whole, fraction = "", power = "0"] = /^(\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(String(x));
  const k = fraction.length - Number(power);
  return k < 0 ? { n: BigInt(whole + fraction) * tenTo(-k), k: 0 } : { n: BigInt(whole + fraction), k };
}
const times = (a, b) => ({ n: a.n * b.n, k: a.k + b.k });
const atScale = ({ n, k }, scale) => n * tenTo(scale - k);
const toNumber = (n, scale) => Number(`${n}e-${scale}`);

// What the Buy (or Sell) rows add up to: exactly in `total`, rounded once in `value`.
function tradeTotal(results, action) {
  const values = results.filter(r => r.action === action).map(r => exactly(Math.abs(r.tradeValue)));
  const scale = Math.max(0, ...values.map(v => v.k));
  const n = values.reduce((s, v) => s + atScale(v, scale), 0n);
  return { total: { n, k: scale }, value: toNumber(n, scale) };
}
// How much more `a` is than `b` (both exact): 0 when it is not more, never 0 when it is.
function excessOf(a, b) {
  const scale = Math.max(a.k, b.k);
  const over = atScale(a, scale) - atScale(b, scale);
  return over > 0n ? Math.max(toNumber(over, scale), Number.MIN_VALUE) : 0;
}

// Local values use the row's stored rate, never a value divided by the scale (the desktop
// crashed on scale 0: RB-01).
function setBuy(r, tradeValue) {
  r.tradeValue = tradeValue;
  r.tradeValueLocal = r.fxToReporting ? r.tradeValue / r.fxToReporting : 0;
  r.tradeShares = r.price ? r.tradeValueLocal / r.price : 0;
  r.postTradeShares = r.shares + r.tradeShares;
}

// Scales every Buy down so that together they cost no more than `cash` (exact), which they exceed.
// Scaling rounds each of them; what that leaves over comes off the largest. Returns their total.
function scaleBuys(results, scale, cash) {
  const buys = results.filter(r => r.action === "Buy");
  buys.forEach(r => setBuy(r, r.tradeValue * scale));
  const largest = buys.reduce((a, b) => (b.tradeValue > a.tradeValue ? b : a));
  for (;;) {
    const { total, value } = tradeTotal(results, "Buy");
    const over = excessOf(total, cash);
    if (!over) return value;
    setBuy(largest, Math.min(largest.tradeValue - over, largest.tradeValue * (1 - 2 ** -53))); // at least the next lower number
  }
}

// Turns every Buy into a Hold with no trade (nothing can fund it).
function holdBuys(results) {
  results.forEach(r => {
    if (r.action !== "Buy") return;
    Object.assign(r, { action: "Hold", tradeValue: 0, tradeValueLocal: 0, tradeShares: 0, postTradeShares: r.shares });
  });
}

// What has to be said about the funding of the trades that are shown: the fractional ones, or whole
// shares (applyWholeShares). `summary` is the fractional plan's; trades: [{ ticker, accountType, value }]
// with value > 0 for a buy and < 0 for a sell.
function fundingWarnings(summary, trades, { totalBuys, totalSells }, money) {
  const { mode, budget, buysNeeded } = summary;
  const warnings = [];
  if (mode === "rebalance" && buysNeeded > 0 && !(totalSells > 0)) {
    const why = summary.totalSells > 0 ? "No whole share is sold (each sell is less than one share)" : "No sells are needed (every overweight holding is within the 0.01% hold band)";
    warnings.push(`${why}, so the ${money(buysNeeded)} of buys cannot be funded in Rebalance mode and are shown as Hold. Use New Money mode to invest new cash.`);
  } else if (buysNeeded > (mode === "new_money" ? budget : summary.totalSells) + 0.01) {
    const limit = mode === "new_money" ? `the new-money budget of ${money(budget)}` : `sell proceeds of ${money(totalSells)}`;
    warnings.push(`Buy recommendations scaled down by ${((1 - totalBuys / buysNeeded) * 100).toFixed(1)}% to stay within ${limit} (raw need was ${money(buysNeeded)}; scaled to ${money(totalBuys)}).`);
  }
  // Invariant 3: cross-account funding.
  if (!trades.some(t => t.accountType)) return warnings;
  if (mode === "rebalance") {
    const sells = {};
    const buys = {};
    trades.forEach(({ accountType, value }) => {
      const at = accountType || "Unspecified";
      if (value < 0) sells[at] = (sells[at] || 0) - value;
      if (value > 0) buys[at] = (buys[at] || 0) + value;
    });
    Object.entries(buys).forEach(([at, buyAmt]) => {
      const sellAmt = sells[at] || 0;
      if (buyAmt > sellAmt + 0.01) {
        warnings.push(`${at}: recommended buys total ${money(buyAmt)} but same-account sells only total ${money(sellAmt)}. The gap of ${money(buyAmt - sellAmt)} must come from existing cash or new contributions — proceeds from other account types cannot be transferred without triggering a withdrawal/contribution event.`);
      }
    });
  }
  const tickerAccounts = {};
  trades.forEach(({ ticker, accountType, value }) => {
    if (value !== 0 && accountType) (tickerAccounts[ticker] ||= new Set()).add(accountType);
  });
  Object.entries(tickerAccounts).forEach(([ticker, accounts]) => {
    if (accounts.size > 1) {
      warnings.push(mode === "rebalance"
        ? `${ticker} appears in multiple account types (${[...accounts].sort().join(", ")}) — sells from one account can’t fund buys in another.`
        : `${ticker} is bought in multiple account types (${[...accounts].sort().join(", ")}) — make sure each account has the cash for its part.`);
    }
  });
  return warnings;
}

// Returns { summary, results, warnings }. `money` formats reporting-currency amounts.
// Default amount format matches the desktop's f"${value:,.2f}" exactly.
const usd = v => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export function calculateRebalancePlan(enriched, mode, budget, { money = usd } = {}) {
  const totalCurrent = enriched.reduce((sum, p) => sum + p.currentValue, 0);
  const totalWeight = enriched.reduce((sum, p) => sum + p.targetWeight, 0);
  let pool;
  if (mode === "new_money") {
    if (!(budget > 0)) throw new Error("New money budget must be greater than 0.");
    pool = totalCurrent + budget;
  } else {
    pool = totalCurrent;
  }
  if (!(pool > 0)) throw new Error("Portfolio value must be greater than 0.");
  if (!(totalWeight > 0)) throw new Error("At least one target weight must be greater than 0.");
  if (totalWeight === Infinity) throw new Error("Target weights are too large. Check the target percentages.");
  if (!(pool < AMOUNT_LIMIT)) throw new Error("Amounts of 10,000,000,000,000 or more cannot be calculated to the cent. Check the shares, prices, exchange rates and budget, or report in another currency.");
  const threshold = pool * HOLD_THRESHOLD_PCT;

  const results = enriched.map(p => {
    const targetWeightNorm = p.targetWeight / totalWeight;
    const targetValue = targetWeightNorm * pool;
    let tradeValue = targetValue - p.currentValue;
    const base = {
      rowIndex: p.rowIndex, ticker: p.ticker, currencyKey: p.currencyKey, currencyLabel: p.currencyLabel, shares: p.shares, price: p.price,
      currentValue: p.currentValue, targetWeightNorm, targetValue, accountType: p.accountType, fxToReporting: p.fxToReporting,
    };
    if (mode === "new_money" && tradeValue <= 0) {
      return { ...base, tradeValue: 0, tradeValueLocal: 0, tradeShares: 0, action: "Hold", postTradeShares: p.shares };
    }
    let action = "Hold";
    if (tradeValue > threshold) action = "Buy";
    else if (tradeValue < -threshold) action = "Sell";
    if (Math.abs(tradeValue) <= threshold) tradeValue = 0;
    const tradeValueLocal = tradeValue !== 0 ? tradeValue / p.fxToReporting : 0;
    const tradeShares = tradeValue !== 0 ? tradeValueLocal / p.price : 0;
    return { ...base, tradeValue, tradeValueLocal, tradeShares, action, postTradeShares: p.shares + tradeShares };
  });
  const endless = results.find(r => !Number.isFinite(r.tradeValueLocal) || !Number.isFinite(r.postTradeShares));
  if (endless) throw new Error(`${endless.ticker}: the price or exchange rate is too small to work out a number of shares. Check them.`);

  const buys = tradeTotal(results, "Buy");
  const sells = tradeTotal(results, "Sell");
  const buysNeeded = buys.value;
  let totalBuys = buysNeeded;
  const totalSells = sells.value;

  // Invariant 1: new-money budget cap. Any excess is scaled away, however small (a holding
  // overweight by $0.009 used to leave $100.009 of buys on a $100 budget, and one overweight
  // by $50 that much on a budget of $100 billion); the warning is kept for excesses over a cent.
  if (mode === "new_money" && excessOf(buys.total, exactly(budget))) {
    totalBuys = scaleBuys(results, budget / buysNeeded, exactly(budget));
  }
  // Invariant 2: rebalance is self-funding. With no sell proceeds at all (every
  // overweight holding is inside the hold band) nothing can be bought (RB-01).
  if (mode === "rebalance" && excessOf(buys.total, sells.total)) {
    if (totalSells > 0) totalBuys = scaleBuys(results, totalSells / buysNeeded, sells.total);
    else {
      holdBuys(results);
      totalBuys = 0;
    }
  }

  // Cash the plan leaves unspent: the unused budget (New Money) or sell proceeds not
  // reinvested, for example when the only remaining buy is inside the hold band.
  const cashLeft = mode === "new_money" ? Math.max(0, budget - totalBuys) : Math.max(0, totalSells - totalBuys);
  const summary = { totalCurrent, pool, totalBuys, totalSells, mode, budget: mode === "new_money" ? budget : 0, cashLeft, buysNeeded };
  const trades = results.map(r => ({ ticker: r.ticker, accountType: r.accountType, value: r.tradeValue }));
  return { summary, results, warnings: fundingWarnings(summary, trades, summary, money) };
}

// The smallest level above `low` for which ok(level) holds. It must hold for `high` and not for `low`.
function lowestLevel(low, high, ok) {
  for (;;) {
    const mid = low + (high - low) / 2;
    if (!(mid > low && mid < high)) return high;
    if (ok(mid)) high = mid; else low = mid;
  }
}

// Whole-share alternative to a fractional plan (identical in core.apply_whole_shares):
//   1. Sells and buys are rounded DOWN to whole shares (never sell or buy more than
//      the fractional plan says).
//   2. If rounding makes buys cost more than the cash available (the budget in New
//      Money, whole-share sell proceeds in Rebalance), one share at a time is removed
//      from the largest buy until they fit.
//   3. Leftover cash then buys one more share at a time of the holding that is
//      furthest below its target, among the plan's Buy rows, while a share fits.
// A cheap share beside an expensive one can take millions of such steps, so most of them are
// made together, with the same result. Rules 2 and 3 always take the largest size that is left
// (what a buy is worth; how far a holding is below its target), so every step above some size
// comes before every step below it. Rule 2 goes straight to the smallest size at which the buys
// still cost too much, rule 3 to the smallest at which all its candidates still fit; steps of
// one share finish from there.
// What a share costs and what is left are exact decimals, so a share is bought only if it is paid
// for in full. The one thing not known exactly is an exchange rate, which is itself a rounded
// quotient: what is bought counts at the lowest rate that rounds to the one given and what is sold
// at the highest (2^-52 of the amount either way), so that 42 CAD at 1.40 still are 30 USD. That is
// always less than one share, and less than a cent for the largest amounts accepted. A price in the
// reporting currency has no such margin.
// Returns new result rows (whole* fields added), { totalBuys, totalSells, cashLeft } and the warnings
// for these trades: the fractional plan's have other amounts, and may be about another account.
export function applyWholeShares(plan, { money = usd } = {}) {
  const { mode, budget } = plan.summary;
  const EPS = 1e-9; // of a share: 3.9999999999 shares to trade are 4
  const rows = plan.results.map(r => {
    const unitReporting = r.price * r.fxToReporting;
    let whole = 0;
    if (r.action === "Buy") whole = Math.floor(r.tradeShares + EPS);
    if (r.action === "Sell") whole = -Math.min(Math.floor(-r.tradeShares + EPS), Math.floor(r.shares));
    return { ...r, unitReporting, wholeShares: whole };
  });
  const roughCash = mode === "new_money" ? budget : rows.reduce((s, r) => s + (r.wholeShares < 0 ? -r.wholeShares * r.unitReporting : 0), 0);
  if (rows.some(r => r.action === "Buy" && !(Math.max(r.wholeShares, roughCash / r.unitReporting) < 2 ** 51))) {
    throw new Error("A price is too small to count whole shares; choose fractional shares.");
  }
  // Exact, all in units of 10^-scale: the cost of one share of each row, also at the lowest and the
  // highest rate that rounds to the row's.
  const priced = rows.map(r => {
    const cost = times(exactly(r.price), exactly(r.fxToReporting));
    const at = parts => (r.fxToReporting === 1 ? cost : times(cost, { n: BigInt(parts) * 5n ** 52n, k: 52 })); // parts / 2^52
    return [cost, at(2 ** 52 - 1), at(2 ** 52 + 1)];
  });
  const given = exactly(budget);
  const scale = Math.max(given.k, ...priced.flat().map(c => c.k));
  rows.forEach((r, i) => { [r.cost, r.lowest, r.highest] = priced[i].map(c => atScale(c, scale)); });
  const total = (side, cost) => rows.reduce((s, r) => (r.wholeShares * side > 0 ? s + BigInt(r.wholeShares * side) * r[cost] : s), 0n);
  const cash = mode === "new_money" ? atScale(given, scale) : total(-1, "highest");
  const left = () => cash - total(1, "lowest");
  const close = Math.max(EPS, 2 ** -50 * plan.summary.pool); // rounding of a target and of the value compared with it
  const largest = (list, size) => list.sort((x, y) => size(y) - size(x) || x.rowIndex - y.rowIndex)[0];

  // Rule 2.
  const buys = rows.filter(r => r.wholeShares > 0);
  const worth = r => r.wholeShares * r.unitReporting;
  if (left() < 0n) {
    const start = buys.map(r => r.wholeShares);
    // Each buy as it is once every share is gone that was removed from a buy worth more than `level`.
    const cutTo = level => buys.forEach((r, i) => {
      let n = Math.min(start[i], Math.floor(level / r.unitReporting));
      while (n > 0 && n * r.unitReporting > level) n -= 1;
      while (n < start[i] && (n + 1) * r.unitReporting <= level) n += 1;
      r.wholeShares = n;
    });
    cutTo(lowestLevel(0, Math.max(...buys.map(worth)), level => { cutTo(level); return left() < 0n; }));
    while (left() < 0n) largest(buys.filter(r => r.wholeShares > 0), worth).wholeShares -= 1;
  }

  // Rule 3.
  const shortOf = (r, n) => r.targetValue - (r.currentValue + n * r.unitReporting);
  const short = r => shortOf(r, r.wholeShares);
  const candidates = () => { const room = left(); return rows.filter(r => r.action === "Buy" && r.lowest <= room && short(r) > close); };
  for (let open = candidates(); open.length; open = candidates()) {
    const start = open.map(r => r.wholeShares);
    const most = open.map(r => r.wholeShares + Number(left() / r.lowest) + 1); // one more than can fit
    const widest = open.reduce((w, r) => (r.lowest > w ? r.lowest : w), 0n);
    // Each candidate as it is once it is no more than `level` below its target.
    const fillTo = level => open.forEach((r, i) => {
      let n = Math.min(most[i], Math.max(start[i], Math.ceil((r.targetValue - r.currentValue - level) / r.unitReporting)));
      while (n < most[i] && shortOf(r, n) > level) n += 1;
      while (n > start[i] && shortOf(r, n - 1) <= level) n -= 1;
      r.wholeShares = n;
    });
    const allFit = level => { fillTo(level); return widest <= left(); };
    fillTo(allFit(close) ? close : lowestLevel(close, Math.max(...open.map((r, i) => shortOf(r, start[i]))), allFit));
    for (let i = 0; i <= open.length; i += 1) {
      const next = largest(candidates(), short);
      if (!next) break;
      next.wholeShares += 1;
    }
  }
  if (left() < 0n) throw new Error("The whole-share plan would cost more than the cash available; choose fractional shares.");

  const bought = total(1, "cost");
  const sold = total(-1, "cost");
  const unspent = (mode === "new_money" ? cash : sold) - bought;
  const results = rows.map(({ unitReporting, cost, lowest, highest, ...r }) => ({
    ...r,
    wholeAction: r.wholeShares > 0 ? "Buy" : r.wholeShares < 0 ? "Sell" : "Hold",
    wholeTradeValueLocal: r.wholeShares * r.price,
    wholeTradeValue: r.wholeShares * unitReporting,
    wholePostTradeShares: r.shares + r.wholeShares,
  }));
  const totals = { totalBuys: toNumber(bought, scale), totalSells: toNumber(sold, scale), cashLeft: toNumber(unspent > 0n ? unspent : 0n, scale) };
  const trades = results.map(r => ({ ticker: r.ticker, accountType: r.accountType, value: r.wholeTradeValue }));
  return { results, ...totals, warnings: fundingWarnings(plan.summary, trades, totals, money) };
}

// ---------------------------------------------------------------- valuation readiness
// Each row: { rowId, ticker, shares, targetWeight, price, currency, fxAvailable,
//   source: { kind: "provider" | "manual" | "csv" | null, currencyVerified, freshness:
//   "current" | "stale" | "too_old" | "unknown", tradingDate, provider }, status, problem }
//   and `missed` (sessions since tradingDate, or null)
// Options: { acceptedStale }, the `stale` list of an earlier call that the user was shown and accepted.
// It covers those prices as they were: this holding, source, date, age and price. Any other older
// price is asked about again.
// Returns md.valuation-readiness.v1: the plan may be shown only when `ready`.
export function assessValuation(rows, { acceptedStale = [] } = {}) {
  const out = { schema: READINESS_SCHEMA, ready: false, required: 0, priced: [], unpriced: [], stale: [], manualOverrides: [], notValued: [], fxMissing: [], blockedReason: null };
  for (const row of rows) {
    const shares = parseNumber(row.shares);
    const target = parseNumber(row.targetWeight);
    const ref = { rowId: row.rowId, ticker: row.ticker };
    if (shares === 0 && target === 0) { out.notValued.push({ ...ref, reason: "0 shares and a 0% target: not part of the plan" }); continue; }
    out.required += 1;
    const src = row.source || {};
    const price = parseNumber(row.price);
    let reason = null;
    // Negative shares or targets would be normalized into sells beyond the holding.
    if (shares === null || target === null || shares < 0 || target < 0) reason = "shares and target must be numbers of 0 or more";
    else if (!(price > 0)) reason = row.problem || "no price yet";
    else if (!row.currency) reason = "quote currency unknown";
    else if (src.kind === "provider" && !src.currencyVerified) reason = "the provider did not confirm the quote currency";
    else if (!["provider", "manual", "csv"].includes(src.kind)) reason = "price source unknown";
    else if (src.freshness === "too_old") reason = `price is too old (${src.tradingDate || "date unknown"})`;
    else if (!row.fxAvailable) { out.fxMissing.push({ ...ref, currency: row.currency }); reason = `no exchange rate for ${row.currency}`; }
    if (reason) { out.unpriced.push({ ...ref, reason }); continue; }
    if (src.kind === "manual" || src.kind === "csv") out.manualOverrides.push({ ...ref, kind: src.kind });
    if (src.freshness === "stale" || src.freshness === "unknown") {
      out.stale.push({ ...ref, tradingDate: src.tradingDate || null, freshness: src.freshness, missed: src.missed ?? null, provider: src.provider || null, price, currency: row.currency });
    }
    out.priced.push(ref);
  }
  const accepted = s => acceptedStale.some(a => Object.keys(s).every(k => a[k] === s[k]));
  if (!out.required) out.blockedReason = "Add at least one holding with shares or a target weight.";
  else if (out.unpriced.length) out.blockedReason = `${out.unpriced.length} of ${out.required} holding${out.required === 1 ? "" : "s"} ${out.unpriced.length === 1 ? "has" : "have"} no usable price.`;
  else if (!out.stale.every(accepted)) out.blockedReason = `${out.stale.length} price${out.stale.length === 1 ? " is" : "s are"} older than the latest trading session. Review and accept them, or refresh.`;
  out.ready = !out.blockedReason;
  return out;
}
