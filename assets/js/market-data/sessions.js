// When a daily price is final.
//
// A daily bar is a close only if the source was asked after that day's session. Asked
// earlier, it holds the last trade so far, and a saved copy keeps that value for good: the
// calendar moving on does not turn it into a close. So the time the source was asked decides,
// at the exchange, never the time of reading.
//
// Regular trading ends at these local times (the exchanges' published hours, checked on
// 2026-12-25). The margin covers the closing auction (up to about ten minutes) and a source
// that is 15 to 30 minutes late. A half day ends earlier, which only makes this more cautious.
// The desktop programs use the same table (_tools/shared_py/market_data/sessions.py; checked
// by _tools/tests/test_market_data_parity.py).
export const SESSION_CLOSE = Object.freeze({
  US: "16:00", XTSE: "16:00", XTSX: "16:00", NEOE: "16:00", XLON: "16:30", XETR: "17:30", XPAR: "17:30", XAMS: "17:30", XSWX: "17:30",
  XTKS: "15:30", XSHG: "15:00", XSHE: "15:00", XHKG: "16:00", XASX: "16:00",
});
export const SETTLE_MINUTES = 120;

const DAY = 86400000;
const US_FAMILY = ["US", "XNYS", "XNAS", "ARCX", "BATS", "XASE"];

// { day: "YYYY-MM-DD", minutes } on the exchange's clock, or null without a usable time zone.
export function clockAt(at, timeZone) {
  if (!timeZone) return null;
  try {
    const parts = new Intl.DateTimeFormat("en-CA", { timeZone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).formatToParts(new Date(at));
    const part = type => parts.find(p => p.type === type).value;
    return { day: `${part("year")}-${part("month")}-${part("day")}`, minutes: Number(part("hour")) * 60 + Number(part("minute")) };
  } catch (_) { return null; }
}

// The first trading date whose price is NOT final in data retrieved at `at` (milliseconds):
// earlier dates are closes. Without a time zone the UTC date is used, which is never later than
// the date of a session trading at that moment on any exchange here.
export function unfinishedFrom(mic, timeZone, at) {
  const clock = clockAt(at, timeZone);
  if (!clock) return new Date(at).toISOString().slice(0, 10);
  const close = SESSION_CLOSE[US_FAMILY.includes(mic) ? "US" : mic];
  if (!close) return clock.day;
  const [h, m] = close.split(":").map(Number);
  return clock.minutes >= h * 60 + m + SETTLE_MINUTES ? new Date(Date.parse(`${clock.day}T00:00:00Z`) + DAY).toISOString().slice(0, 10) : clock.day;
}

// What to say when the latest session is missing because the saved copy was taken while it was
// trading; null when nothing was left out.
export function unfinishedNote(ticker, provider, session, retrievedAt) {
  if (!session) return null;
  const asked = new Date(retrievedAt).toISOString();
  return `${ticker}: the ${session} session was still trading when ${provider} was asked (${asked.slice(0, 10)} ${asked.slice(11, 16)} UTC), so its price then is not a close and is left out. The close is used once it can be fetched.`;
}
