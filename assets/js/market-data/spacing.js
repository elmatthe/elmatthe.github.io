// Whether a series has a price for every period its annualized figures count.
//
// An annualized figure multiplies by 252 trading days, 52 weeks or 12 months, so it is right only
// when the series has one price in each of them: every return counts as one period, whatever its
// length. Weekends and market closures are not gaps. A series with more missing periods than
// holidays can explain, or with several prices per period, is "uneven" and gets no annualized
// return, volatility or Sharpe ratio. One gap in an otherwise complete series leaves them
// approximate. Total return, drawdown, correlation and beta do not count periods and stay.
//
// The desktop programs use the same rule (_tools/shared_py/market_data/spacing.py; checked by
// _tools/tests/test_market_data_parity.py).

const DAY = 86400000;
const FIRST_MONDAY = 4; // 1970-01-05, in days since 1970-01-01

// Consecutive weekdays without a price that a market closure can explain; more is a gap. New York
// closed for four in September 2001; mainland China closes for up to seven around the Lunar New
// Year and National Day, and Tokyo closed for six in 2019.
const CLOSED_WEEKDAYS = 4;
const LONG_CLOSURES = { XSHG: 7, XSHE: 7, XTKS: 7 };
// Public holidays take up to 8% of a year's weekdays (Tokyo and Shanghai; about 4% in New York).
const HOLIDAY_SHARE = 0.08;
// Weekly and monthly prices have no holidays to allow for, only an odd one that is missing.
const MISSING_SHARE = 0.05;
// Weekdays from the start of a period to its first price, and from the last price to its end,
// beyond a closure: a weekly or monthly price is dated at the end of its week or month.
const EDGE = { daily: 0, weekly: 3, monthly: 22 };

export const closedWeekdays = mic => LONG_CLOSURES[mic] || CLOSED_WEEKDAYS;

function limitsOf(frequency, mic) {
  const closed = closedWeekdays(mic);
  if (frequency === "daily") return { run: closed, missing: closed + 1, extra: 1, share: HOLIDAY_SHARE };
  const wholeWeek = frequency === "weekly" && closed > 5 ? 1 : 0; // twice a year in mainland China
  return { run: wholeWeek, missing: 2 * wholeWeek, extra: 0, share: MISSING_SHARE };
}

const dayNumber = day => Math.round(Date.parse(`${day}T00:00:00Z`) / DAY);
// Weekdays up to and including a day (given in days since 1970-01-01).
function weekdaysUpTo(day) {
  const week = Math.floor((day - FIRST_MONDAY) / 7);
  return week * 5 + Math.min(day - FIRST_MONDAY - week * 7 + 1, 5);
}
function periodNumber(day, frequency) {
  if (frequency === "monthly") return Number(day.slice(0, 4)) * 12 + Number(day.slice(5, 7));
  return frequency === "weekly" ? Math.floor((dayNumber(day) - FIRST_MONDAY) / 7) : weekdaysUpTo(dayNumber(day));
}

// `pairs`: the first and last date ("YYYY-MM-DD") of each return, in order. Returns the periods
// from the first to the last price (`due`, the first one not counted), how many have no price
// (`missing`), how many returns span no new period (`extra`), the dates on either side of each
// `gap`, and whether the series is `uneven`.
export function spacingOf(pairs, frequency = "daily", mic = null) {
  const limit = limitsOf(frequency, mic);
  const out = { frequency, from: pairs[0]?.[0] ?? null, to: pairs[pairs.length - 1]?.[1] ?? null, prices: pairs.length + 1, due: 0, missing: 0, extra: 0, gaps: [] };
  for (const [from, to] of pairs) {
    const step = periodNumber(to, frequency) - periodNumber(from, frequency);
    out.due += step;
    if (step < 1) out.extra += 1;
    else out.missing += step - 1;
    if (step - 1 > limit.run) out.gaps.push([from, to]);
  }
  return { ...out, uneven: out.missing > limit.missing + limit.share * out.due || out.extra > limit.extra + limit.share * out.due };
}

const WORDS = {
  daily: { every: "a price for every trading day", one: "one price per trading day", periods: "weekdays", extra: "are on extra days (weekends)" },
  weekly: { every: "a price for every week", one: "one price per week", periods: "weeks", extra: "share a week with the one before" },
  monthly: { every: "a price for every month", one: "one price per month", periods: "months", extra: "share a month with the one before" },
};
const FIGURES = "annualized return, volatility and Sharpe ratio";

// What to say about a series' annualized figures; null when nothing needs saying.
export function spacingNote(ticker, spacing) {
  const between = `${spacing.gaps.slice(0, 3).map(([a, b]) => `between ${a} and ${b}`).join(" or ")}${spacing.gaps.length > 3 ? " (and in other places)" : ""}`;
  if (!spacing.uneven) return spacing.gaps.length ? `${ticker}: it has no prices ${between}, so its ${FIGURES} are only approximate.` : null;
  const word = WORDS[spacing.frequency];
  const limit = spacing.missing >= spacing.extra
    ? `${word.every}, but ${spacing.missing} of the ${spacing.due + 1} ${word.periods} from ${spacing.from} to ${spacing.to} have none${between ? ` (nothing ${between})` : ""}`
    : `${word.one}, but ${spacing.extra} of its ${spacing.prices} prices ${word.extra}`;
  return `${ticker}: ${FIGURES} are left out. They assume ${limit}. Total return and drawdown describe the prices there are.`;
}

// Whether prices from `first` to `last` start `late` or stop `early` in the period `from`-`to`
// (its last day is the last one a price is due for).
export function edgesOf({ first, last, from, to }, frequency = "daily", mic = null) {
  const allowed = closedWeekdays(mic) + EDGE[frequency];
  return {
    late: weekdaysUpTo(dayNumber(first) - 1) - weekdaysUpTo(dayNumber(from) - 1) > allowed,
    early: weekdaysUpTo(dayNumber(to)) - weekdaysUpTo(dayNumber(last)) > allowed,
  };
}
