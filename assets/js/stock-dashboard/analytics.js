// Dependency-free comparison analytics for the Stock Comparison & Analytics page.
//
// The site's client-side analytics engine:
//   * log returns between consecutive observations of one series. Each return is
//     keyed by its interval: the exact (previous date, current date) pair for daily
//     data, the (previous ISO week, current ISO week) pair for weekly data and the
//     (previous month, current month) pair for monthly data;
//   * pairwise correlations only over identical intervals, with observation counts,
//     and "unavailable" below three shared returns or at zero variance;
//   * P periods per year: 252 (daily), 52 (weekly) or 12 (monthly);
//     annualized return = exp(mean log return x P) - 1,
//     annualized volatility = sample stdev x sqrt(P);
//   * Sharpe ratio on the same log-return basis: (mean x P - ln(1 + rf)) / volatility;
//   * max drawdown from the running peak of the chosen price basis;
//   * OLS regression of excess log returns against a chosen benchmark.
// Annualized figures count one period per return, so a series without a price for every period
// gets none (or approximate ones, with one gap): see ../market-data/spacing.js.
// An observation for a period that may still be in progress (today's daily bar,
// this week's weekly bar on a weekday, this month's monthly bar) is excluded.
// Every series in one comparison must have the same frequency.

import { edgesOf, spacingNote, spacingOf } from "../market-data/spacing.js";
import { possibleSessions, scheduledHoliday } from "../market-data/holidays.js";

export const HORIZONS = ["1D", "1M", "3M", "6M", "9M", "YTD", "1Y", "3Y", "5Y"];
export const TRADING_DAYS = 252;
export const PERIODS_PER_YEAR = { daily: 252, weekly: 52, monthly: 12 };
export const MIN_CORRELATION_OBSERVATIONS = 3;
// |log return| above ln(1.8) in one period is flagged as a possible unadjusted
// split or data error (a 2:1 split shows as ln(0.5) = -0.69).
export const LARGE_MOVE_LOG = Math.log(1.8);
// Common split and reverse-split ratios (new shares per old share). On UNADJUSTED
// closes a split shows as a one-period price ratio of 1/ratio (3-for-2: 0.667).
export const SPLIT_RATIOS = [1.25, 4 / 3, 1.5, 2, 2.5, 3, 4, 5, 8, 10, 20];
export const SPLIT_TOLERANCE = 0.025;
// Below this span annualized figures are statistically unstable (a 3-month Sharpe
// ratio's 5-95% range is roughly -2 to 4.5 when the true value is 1).
export const SHORT_SAMPLE_MONTHS = 6;
// A return series whose standard deviation is below this is treated as constant (no
// variance): its Sharpe ratio, and correlations and betas against it, are not defined.
export const MIN_RETURN_STDEV = 1e-9;

const DAY_MS = 86400000;

export const isoDate = date => date.toISOString().slice(0, 10);
const finite = value => (typeof value === "number" && Number.isFinite(value) ? value : null);

// The same day of the month `months` earlier (later when negative), or that month's last day.
function monthsAgo(value, months) {
  const index = value.getUTCFullYear() * 12 + value.getUTCMonth() - months;
  const year = Math.floor(index / 12);
  const month = index - year * 12;
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return new Date(Date.UTC(year, month, Math.min(value.getUTCDate(), lastDay)));
}

// Returns { start, end } as Date objects in UTC. The start is a day, so that the same request
// gives the same window at any time of the day; windowStart says which price it begins with.
export function resolveHorizon(horizon, now = new Date()) {
  if (!HORIZONS.includes(horizon)) throw new Error("Unsupported comparison horizon.");
  const end = new Date(now.getTime());
  const today = monthsAgo(end, 0);
  let start;
  // Ten calendar days reliably spans weekends and ordinary exchange holidays; prepareHistory
  // later keeps the latest two completed prices and says whether they are the latest two sessions.
  if (horizon === "1D") start = new Date(today.getTime() - 10 * DAY_MS);
  else if (horizon === "YTD") start = new Date(Date.UTC(end.getUTCFullYear(), 0, 0)); // 31 December
  else if (horizon.endsWith("M")) start = monthsAgo(today, parseInt(horizon, 10));
  else start = monthsAgo(today, parseInt(horizon, 10) * 12);
  return { start, end };
}

// The day of the first price a window uses. A return is measured from the close before the window
// begins, as published one-year and year-to-date returns are: the last close on or before the
// start day. A closure can put that some days earlier; when it is older than closures explain, or
// there is none (a new listing, the oldest price a source gives), the window begins with the first
// price after its start.
export function windowStart(observations, horizon, range, frequency = "daily", mic = null) {
  const base = horizon === "1D" ? null : observations.filter(o => o.date <= range.start).pop();
  if (!base) return range.start;
  const day = isoDate(base.date);
  return edgesOf({ first: day, last: day, from: day, to: isoDate(range.start) }, frequency, mic).early ? range.start : base.date;
}

// Whether prices from `first` to `last` cover less than SHORT_SAMPLE_MONTHS, by more weekdays than
// a market closure explains.
function isShortSample(first, last, mic) {
  const due = new Date(monthsAgo(first, -SHORT_SAMPLE_MONTHS).getTime() - DAY_MS);
  const [from, until] = [isoDate(first), isoDate(last)];
  return edgesOf({ first: from, last: until, from, to: isoDate(due) }, "daily", mic).early;
}

// ISO-8601 week label (e.g. 2026-W44) of a UTC date.
export function isoWeek(date) {
  const d = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()));
  const day = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const week = Math.ceil(((d - yearStart) / DAY_MS + 1) / 7);
  return `${d.getUTCFullYear()}-W${String(week).padStart(2, "0")}`;
}
export const periodLabel = (date, frequency = "daily") =>
  frequency === "weekly" ? isoWeek(date) : frequency === "monthly" ? isoDate(date).slice(0, 7) : isoDate(date);

// An observation for a period that may still be trading is excluded so unfinished
// values stay out of returns: today's daily bar (same rule as the desktop tool),
// this ISO week's bar from Monday to Friday, and this month's monthly bar.
export function completedObservations(observations, now = new Date(), frequency = "daily") {
  if (frequency === "weekly") {
    const weekday = now.getUTCDay();
    if (weekday === 0 || weekday === 6) return observations.slice();
    const current = isoWeek(now);
    return observations.filter(item => isoWeek(item.date) !== current);
  }
  if (frequency === "monthly") {
    const month = isoDate(now).slice(0, 7);
    return observations.filter(item => isoDate(item.date).slice(0, 7) < month);
  }
  const today = isoDate(now);
  return observations.filter(item => isoDate(item.date) < today);
}

const listed = days => (days.length > 4 ? `${days.length} weekdays from ${days[0]} to ${days[days.length - 1]}` : [days.slice(0, -1).join(", "), days[days.length - 1]].filter(Boolean).join(" and "));
const notHolidays = days => (days.length === 1 ? "which is not a scheduled holiday of its exchange" : "which are not scheduled holidays of its exchange");

// Whether the two prices of a 1D return are the two latest sessions. `skipped` and `newer` are the
// weekdays without a price between them and after them, scheduled holidays aside.
//   confirmed    there are none.
//   not_latest   one session, but a later one has no price yet.
//   unconfirmed  the holidays of the exchange are not known here, so it cannot be told.
function sessionOf(ticker, [previous, latest], { known, skipped, newer }) {
  const missing = [...skipped, ...newer];
  if (!missing.length) return { status: "confirmed", missing, note: null };
  if (known) return { status: "not_latest", missing, note: `${ticker}: this 1D return is for ${previous} to ${latest}, not for the latest session: there is no price yet for ${listed(missing)}, ${notHolidays(missing)}.` };
  const doubt = [skipped.length ? "cover more than one session" : "", newer.length ? "not be the latest one" : ""].filter(Boolean).join(", or ");
  return { status: "unconfirmed", missing, note: `${ticker}: this 1D return (${previous} to ${latest}) is not confirmed: there is no price for ${listed(missing)}, and this page does not know whether its exchange was closed then. It may ${doubt}.` };
}

// Shapes one fetched/offline series for a horizon: completed periods only, from the price the
// window starts with (windowStart). 1D (daily data only) takes the two latest prices, which must be of two sessions
// in a row as far as is known here and as recent as the exchange's closures allow; `session` says
// whether they are shown to be the two latest sessions. A series that cannot be used has no
// observations and says why in `reason`.
export function prepareHistory(series, horizon, range, now = new Date()) {
  const frequency = series.frequency || "daily";
  const unusable = reason => ({ ...series, observations: [], warnings: [], reason: `${series.ticker}: ${reason}` });
  if (horizon === "1D" && frequency !== "daily") return unusable(`the 1D horizon needs daily prices; this series is ${frequency}.`);
  const completed = completedObservations(series.observations, now, frequency);
  const latest = completed.length ? isoDate(completed[completed.length - 1].date) : null;
  const yesterday = isoDate(new Date(now.getTime() - DAY_MS));
  const edges = first => edgesOf({ first, last: latest, from: isoDate(range.start), to: yesterday }, frequency, series.mic);
  const periods = frequency === "weekly" ? "weeks" : frequency === "monthly" ? "months" : "sessions";
  if (horizon === "1D") {
    if (latest && edges(latest).early) return unusable(`its latest price is from ${latest}. A 1D return needs the two latest sessions, so it is left out.`);
    if (completed.length < 2) return unusable(`fewer than two completed ${periods} in the 1D window.`);
    const observations = completed.slice(-2);
    const [previous] = observations.map(o => isoDate(o.date));
    if (spacingOf([[previous, latest]], frequency, series.mic).gaps.length) return unusable(`its two latest prices are from ${previous} and ${latest}, too far apart for a 1D return, so it is left out.`);
    const known = scheduledHoliday(series.mic, latest) !== null;
    const skipped = possibleSessions(series.mic, previous, latest);
    if (known && skipped.length) return unusable(`it has no price for ${listed(skipped)}, ${notHolidays(skipped)}, so ${previous} to ${latest} is more than one session. A 1D return needs two sessions in a row, so it is left out. Try again later, or choose another source or a longer horizon.`);
    const session = sessionOf(series.ticker, [previous, latest], { known, skipped, newer: possibleSessions(series.mic, latest, isoDate(now)) });
    return { ...series, observations, warnings: session.note ? [session.note] : [], reason: null, session };
  }
  const start = windowStart(completed, horizon, range, frequency, series.mic);
  const observations = completed.filter(item => item.date >= start);
  if (observations.length < 2) return unusable(`fewer than two completed ${periods} in the ${horizon} window${latest ? `; its latest price is from ${latest}` : ""}.`);
  const first = isoDate(observations[0].date);
  const { late, early } = edges(first);
  const missing = [late ? `first price ${first}` : "", early ? `last price ${latest}` : ""].filter(Boolean).join(", ");
  return { ...series, observations, warnings: missing ? [`${series.ticker}: requested history is only partially available (${missing}).`] : [], reason: null };
}

// What to say when 1D returns are not for the same day (one exchange was closed, or one price is
// late); null when they are.
export function sessionNote(histories) {
  const sessions = Object.values(histories).map(h => ({ ticker: h.ticker, days: h.observations.slice(-2).map(o => isoDate(o.date)).join(" to ") }));
  if (new Set(sessions.map(s => s.days)).size < 2) return null;
  return `The latest sessions are not the same, so these 1D returns are for different days: ${sessions.map(s => `${s.ticker} ${s.days}`).join("; ")}.`;
}

export function alignLogReturns(histories) {
  const result = {};
  for (const [ticker, history] of Object.entries(histories)) {
    const frequency = history.frequency || "daily";
    const rows = [];
    let previous = null;
    let previousDate = null;
    for (const item of history.observations) {
      const price = finite(item.price);
      if (!(price > 0)) continue; // never a zero or invalid price
      const currentDate = isoDate(item.date);
      if (previous) {
        rows.push({ interval: `${periodLabel(new Date(`${previousDate}T00:00:00Z`), frequency)}|${periodLabel(item.date, frequency)}`, previousDate, currentDate, value: Math.log(price / previous) });
      }
      previous = price;
      previousDate = currentDate;
    }
    result[ticker] = rows;
  }
  return result;
}

// Periods whose log return magnitude exceeds LARGE_MOVE_LOG.
export function largeMoves(returnRows, threshold = LARGE_MOVE_LOG) {
  return returnRows.filter(r => Math.abs(r.value) > threshold).map(r => ({ date: r.currentDate, change: Math.exp(r.value) - 1 }));
}

// The split or reverse split whose ratio a price ratio matches within SPLIT_TOLERANCE, such as
// "3-for-2 split" for 0.667 (-33.3%) or "5-for-4 split" for 0.8 (-20%); null for any other.
function splitOf(ratio) {
  for (const s of SPLIT_RATIOS) {
    const [n, d] = splitFraction(s);
    if (Math.abs(ratio * s - 1) <= SPLIT_TOLERANCE) return `${n}-for-${d} split`;
    if (Math.abs(ratio / s - 1) <= SPLIT_TOLERANCE) return `${d}-for-${n} reverse split`;
  }
  return null;
}

// One-period moves on unadjusted closes that match a split or reverse-split ratio.
export function splitLikeMoves(returnRows) {
  return returnRows.map(r => ({ date: r.currentDate, change: Math.exp(r.value) - 1, split: splitOf(Math.exp(r.value)) })).filter(move => move.split);
}

// What the source says about a history's closes: true when they are already adjusted for splits
// (Yahoo Finance), false when they are as traded (Alpha Vantage), null when nothing is known (a
// file).
export function closesSplitAdjusted(history) {
  const says = history.adjustment?.close || "";
  if (/as traded|not adjusted for splits/i.test(says)) return false;
  return /adjusted for splits/i.test(says) ? true : null;
}

// The splits a history itself shows since `since`, as [{ previousDate, date, split }]: adjusted
// close divided by close jumps by the ratio on the day of a split and hardly moves on any other,
// whatever the price does. null when it shows none and some price has only one of the two, so
// that nothing is proven either way.
export function provenSplits(history, since = null) {
  const rows = history.observations.filter(o => !since || o.date >= since);
  const both = rows.filter(o => o.close !== null && o.adjClose !== null);
  const splits = both.slice(1).map((o, i) => ({ previousDate: isoDate(both[i].date), date: isoDate(o.date), split: splitOf((both[i].adjClose / both[i].close) / (o.adjClose / o.close)) })).filter(s => s.split);
  return splits.length || (both.length && both.length === rows.length) ? splits : null;
}

// Why a series of plain closes is left out of a comparison: a split it is not adjusted for would
// misstate its return, volatility and drawdown by the split ratio. null when it can stay.
// Closes the source has adjusted for splits (`splitAdjusted`) always stay: a jump between them
// and the adjusted closes is a payout, such as a large special dividend. Otherwise a series' own
// adjusted closes decide where it has them (`splits`, from provenSplits), and without them the
// move alone is taken as a split only in daily closes: 20% in a week or a month is a price move.
function splitReason(history, rows) {
  if ((history.priceBasis || "close") !== "close" || history.splitAdjusted === true) return null;
  if (history.splits) {
    const [first, last] = [rows[0]?.previousDate, rows[rows.length - 1]?.currentDate];
    const within = history.splits.filter(s => s.previousDate >= first && s.date <= last);
    if (!within.length) return null;
    return `its adjusted closes show ${within.slice(0, 2).map(s => `a ${s.split} on ${s.date}`).join(" and ")} (or a payout of that size), for which its closes are not adjusted; its return, volatility and drawdown would be misstated. Choose "Adjusted close" as the price basis.`;
  }
  if ((history.frequency || "daily") !== "daily") return null;
  const moves = splitLikeMoves(rows.filter(r => !spacingOf([[r.previousDate, r.currentDate]], "daily", history.mic).gaps.length));
  if (!moves.length) return null;
  const shown = `move by a split-like ratio (${moves.slice(0, 2).map(m => `${(m.change * 100).toFixed(1)}% on ${m.date}, like a ${m.split}`).join("; ")})`;
  return history.splitAdjusted === false
    ? `its unadjusted closes ${shown}; its return, volatility and drawdown would be misstated. Use a longer horizon (weekly adjusted closes) or a CSV of adjusted prices.`
    : `its closes ${shown}, and nothing says whether they are already adjusted for splits; its return, volatility and drawdown would be misstated if they are not. If they are, name the column "Adj Close" in the file.`;
}
const splitFraction = s => ({ 1.25: [5, 4], 1.5: [3, 2], 2.5: [5, 2] }[s] || (Math.abs(s - 4 / 3) < 1e-9 ? [4, 3] : [s, 1]));

const stdev = values => {
  if (values.length < 2) return null;
  const m = values.reduce((a, v) => a + v, 0) / values.length;
  return Math.sqrt(values.reduce((a, v) => a + (v - m) ** 2, 0) / (values.length - 1));
};
export const hasVariance = values => { const sd = stdev(values); return sd !== null && sd > MIN_RETURN_STDEV; };

export function pairReturns(left, right) {
  const b = new Map(right.map(row => [row.interval, row.value]));
  const x = [];
  const y = [];
  const intervals = left.map(row => row.interval).filter(key => b.has(key)).sort();
  const a = new Map(left.map(row => [row.interval, row.value]));
  for (const key of intervals) { x.push(a.get(key)); y.push(b.get(key)); }
  return { x, y };
}

const mean = values => values.reduce((sum, v) => sum + v, 0) / values.length;

export function pearson(x, y) {
  if (x.length < MIN_CORRELATION_OBSERVATIONS) return null;
  if (!hasVariance(x) || !hasVariance(y)) return null; // a constant series has no correlation
  const mx = mean(x);
  const my = mean(y);
  let sxy = 0;
  let sxx = 0;
  let syy = 0;
  for (let i = 0; i < x.length; i += 1) {
    const dx = x[i] - mx;
    const dy = y[i] - my;
    sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
  }
  const denominator = Math.sqrt(sxx * syy);
  return denominator ? finite(sxy / denominator) : null;
}

export function correlationMatrix(returns) {
  const tickers = Object.keys(returns);
  const matrix = {};
  const counts = {};
  for (const left of tickers) {
    matrix[left] = {};
    counts[left] = {};
    for (const right of tickers) {
      const { x, y } = pairReturns(returns[left], returns[right]);
      counts[left][right] = x.length;
      matrix[left][right] = pearson(x, y);
    }
  }
  return { matrix, counts };
}

export function comparisonMetrics(histories, returns, riskFreeAnnual = 0, periodsPerYear = TRADING_DAYS) {
  return Object.entries(histories).map(([ticker, history]) => {
    const prices = history.observations.map(item => item.price).filter(p => finite(p) > 0);
    const values = returns[ticker].map(row => row.value);
    const total = prices.length > 1 && prices[0] > 0 ? prices[prices.length - 1] / prices[0] - 1 : null;
    const m = values.length ? mean(values) : null;
    const variance = values.length > 1 ? values.reduce((sum, v) => sum + (v - m) ** 2, 0) / (values.length - 1) : null;
    const annual = m !== null ? Math.exp(m * periodsPerYear) - 1 : null;
    const volatility = variance !== null ? Math.sqrt(variance * periodsPerYear) : null;
    let maxDrawdown = prices.length ? 0 : null;
    let peak = prices.length ? prices[0] : null;
    for (const price of prices) {
      peak = Math.max(peak, price);
      maxDrawdown = Math.min(maxDrawdown, price / peak - 1);
    }
    // Continuous-compounding Sharpe on the same log-return basis. Returns that differ only by
    // rounding have no risk to divide by.
    const sharpe = hasVariance(values) ? (m * periodsPerYear - Math.log(1 + riskFreeAnnual)) / volatility : null;
    const first = history.observations[0]?.date;
    const last = history.observations[history.observations.length - 1]?.date;
    const spanDays = first && last ? (last - first) / DAY_MS : 0;
    // One return cannot be annualized meaningfully (a -2% day is not "-99.6% a year").
    const onePeriod = values.length < 2;
    const spacing = spacingOf(returns[ticker].map(row => [row.previousDate, row.currentDate]), history.frequency || "daily", history.mic);
    const shortSample = !first || isShortSample(first, last, history.mic);
    return {
      ticker,
      currency: history.currency || null,
      nativeCurrency: history.nativeCurrency || history.currency || null,
      priceBasis: history.priceBasis || null,
      frequency: history.frequency || "daily",
      priceObservations: prices.length,
      returnObservations: values.length,
      actualStart: history.observations.length ? isoDate(history.observations[0].date) : null,
      actualEnd: history.observations.length ? isoDate(history.observations[history.observations.length - 1].date) : null,
      totalReturn: finite(total),
      annualizedReturn: onePeriod || spacing.uneven ? null : finite(annual),
      annualizedVolatility: spacing.uneven ? null : finite(volatility),
      sharpe: onePeriod || spacing.uneven ? null : finite(sharpe),
      maxDrawdown: finite(maxDrawdown),
      spanDays: Math.round(spanDays),
      // Annualized figures from under six months of data are shown with a caveat.
      shortSample,
      uneven: spacing.uneven,
      approximate: !spacing.uneven && (shortSample || spacing.gaps.length > 0),
      // 1D only: whether this is shown to be the return of the latest session (prepareHistory).
      session: history.session || null,
      note: [history.session?.note, spacingNote(ticker, spacing)].filter(Boolean).join(" ") || null,
    };
  });
}

/* ---------- Student-t two-tailed p-value (regularized incomplete beta) ---------- */
function betacf(a, b, x) {
  const fpmin = 1e-30;
  const qab = a + b;
  const qap = a + 1;
  const qam = a - 1;
  let c = 1;
  let d = 1 - qab * x / qap;
  if (Math.abs(d) < fpmin) d = fpmin;
  d = 1 / d;
  let h = d;
  for (let m = 1; m <= 200; m += 1) {
    const m2 = 2 * m;
    let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
    d = 1 + aa * d; if (Math.abs(d) < fpmin) d = fpmin;
    c = 1 + aa / c; if (Math.abs(c) < fpmin) c = fpmin;
    d = 1 / d; h *= d * c;
    aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
    d = 1 + aa * d; if (Math.abs(d) < fpmin) d = fpmin;
    c = 1 + aa / c; if (Math.abs(c) < fpmin) c = fpmin;
    d = 1 / d;
    const del = d * c;
    h *= del;
    if (Math.abs(del - 1) < 3e-7) break;
  }
  return h;
}
function gammaln(x) {
  const cof = [76.18009172947146, -86.50532032941677, 24.01409824083091,
    -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
  let y = x;
  let tmp = x + 5.5;
  tmp -= (x + 0.5) * Math.log(tmp);
  let ser = 1.000000000190015;
  for (let j = 0; j < 6; j += 1) { y += 1; ser += cof[j] / y; }
  return -tmp + Math.log(2.5066282746310005 * ser / x);
}
function betai(a, b, x) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const bt = Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b) + a * Math.log(x) + b * Math.log(1 - x));
  if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
  return 1 - bt * betacf(b, a, 1 - x) / b;
}
export function tTwoTailedP(t, df) {
  if (!Number.isFinite(t) || df <= 0) return null;
  return betai(df / 2, 0.5, df / (df + t * t));
}

// OLS of excess log returns (y on benchmark x) over exact shared intervals. `mic` is their
// exchange when both are listed on the same one.
export function regression(yReturns, xReturns, riskFreeAnnual = 0, periodsPerYear = TRADING_DAYS, mic = null) {
  const rfPer = Math.log(1 + riskFreeAnnual) / periodsPerYear;
  const { x: ys0, y: xs0 } = pairReturns(yReturns, xReturns);
  const ys = ys0.map(v => v - rfPer);
  const xs = xs0.map(v => v - rfPer);
  const n = xs.length;
  const empty = { alpha: null, alphaAnnualized: null, beta: null, r2: null, t: null, p: null, n };
  if (n < 3) return empty;
  const mx = mean(xs);
  const my = mean(ys);
  let sxx = 0;
  let sxy = 0;
  for (let i = 0; i < n; i += 1) { sxx += (xs[i] - mx) ** 2; sxy += (xs[i] - mx) * (ys[i] - my); }
  if (!hasVariance(xs)) return { ...empty, note: "The benchmark's returns have no variance, so beta and alpha are not defined." };
  if (!sxx) return empty;
  const beta = sxy / sxx;
  const alpha = my - beta * mx;
  let ssRes = 0;
  let ssTot = 0;
  for (let i = 0; i < n; i += 1) {
    ssRes += (ys[i] - (alpha + beta * xs[i])) ** 2;
    ssTot += (ys[i] - my) ** 2;
  }
  const r2 = ssTot ? 1 - ssRes / ssTot : null;
  const se = Math.sqrt(ssRes / (n - 2) / sxx);
  const t = se ? beta / se : null;
  // Alpha is annualized like a return, so the intervals must be one period each.
  const shared = new Set(xReturns.map(row => row.interval));
  const frequency = Object.keys(PERIODS_PER_YEAR).find(name => PERIODS_PER_YEAR[name] === periodsPerYear) || "daily";
  const { uneven } = spacingOf(yReturns.filter(row => shared.has(row.interval)).map(row => [row.previousDate, row.currentDate]), frequency, mic);
  return {
    alpha: finite(alpha), alphaAnnualized: uneven ? null : finite(alpha * periodsPerYear), beta: finite(beta),
    r2: finite(r2), t: finite(t), p: t === null ? null : finite(tTwoTailedP(t, n - 2)), n,
    ...(uneven ? { note: "Alpha is not annualized for series without a price for every period; beta and R² are not affected." } : {}),
  };
}

export function diversificationFlags(tickers, matrix, { high = 0.85, low = 0.3 } = {}) {
  const flags = { high: [], low: [] };
  tickers.forEach((left, i) => tickers.slice(i + 1).forEach(right => {
    const value = matrix[left]?.[right];
    if (value === null || value === undefined) return;
    if (value >= high) flags.high.push({ left, right, value });
    else if (value <= low) flags.low.push({ left, right, value });
  }));
  return flags;
}

// Chart transforms keyed by ISO date.
export function indexedSeries(observations) {
  const base = observations.length ? observations[0].price : null;
  return observations.map(item => ({ date: isoDate(item.date), value: base ? item.price / base * 100 : null }));
}
export function drawdownSeries(observations) {
  let peak = -Infinity;
  return observations.map(item => {
    peak = Math.max(peak, item.price);
    return { date: isoDate(item.date), value: peak > 0 ? item.price / peak - 1 : null };
  });
}

// Full comparison run over already-prepared histories. Mirrors ComparisonService._execute.
export function runComparison(histories, { riskFreeAnnual = 0, excludeSplitLike = true } = {}) {
  const frequencies = [...new Set(Object.values(histories).map(h => h.frequency || "daily"))];
  if (frequencies.length > 1) throw new Error(`Every series must have the same frequency; got ${frequencies.join(" and ")}.`);
  const frequency = frequencies[0] || "daily";
  const periodsPerYear = PERIODS_PER_YEAR[frequency];
  let returns = alignLogReturns(histories);
  const excluded = [];
  if (excludeSplitLike) {
    for (const [ticker, rows] of Object.entries(returns)) {
      const reason = splitReason(histories[ticker], rows);
      if (reason) excluded.push({ ticker, reason });
    }
    // Everything below describes only the series that stay.
    const stays = ([ticker]) => !excluded.some(e => e.ticker === ticker);
    histories = Object.fromEntries(Object.entries(histories).filter(stays));
    returns = Object.fromEntries(Object.entries(returns).filter(stays));
  }
  const list = Object.values(histories);
  const currencies = [...new Set(list.map(h => h.currency).filter(Boolean))].sort();
  // A series without a currency counts as its own, unknown currency: it cannot be
  // assumed to match the others.
  const currencyLabels = [...currencies, ...(list.some(h => !h.currency) ? ["unknown"] : [])];
  const bases = [...new Set(list.map(h => h.priceBasis).filter(Boolean))];
  const warnings = [];
  if (currencyLabels.length > 1) {
    warnings.push(`Mixed currencies (${currencyLabels.join(", ")}): each series is measured in its own currency, so returns, rankings, correlations and betas include exchange-rate moves; choose "Normalize to currency" to compare in one currency.`);
  }
  if (bases.length > 1) {
    warnings.push("Some series use adjusted closes (dividends included) and others plain closes (price only), so their returns are not directly comparable.");
  }
  excluded.forEach(e => warnings.push(`${e.ticker} was left out: ${e.reason}`));
  for (const [ticker, rows] of Object.entries(returns)) {
    const moves = largeMoves(rows);
    if (moves.length) warnings.push(`${ticker}: ${moves.length} unusually large one-period move${moves.length === 1 ? "" : "s"} (${moves.slice(0, 3).map(m => `${m.date} ${(m.change * 100).toFixed(0)}%`).join(", ")}): possibly an unadjusted split or a data error. Check before relying on the results.`);
    if (rows.length >= 2 && !hasVariance(rows.map(r => r.value))) warnings.push(`${ticker}: its returns do not vary in this window, so its Sharpe ratio, and correlations and betas against it, are not defined.`);
  }
  const { matrix, counts } = correlationMatrix(returns);
  const metrics = comparisonMetrics(histories, returns, riskFreeAnnual, periodsPerYear);
  const notes = metrics.map(m => m.note).filter(Boolean);
  warnings.push(...notes);
  if (metrics.some(m => m.shortSample && m.annualizedVolatility !== null)) warnings.push("Annualized return, volatility and Sharpe ratio from less than six months of data are statistically unstable; they are marked ≈ and should not be compared with longer windows.");
  return { returns, matrix, counts, metrics, currencies, mixedCurrencies: currencyLabels.length > 1, mixedBases: bases.length > 1, warnings, notes, frequency, periodsPerYear, excluded };
}
