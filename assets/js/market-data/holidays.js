// The scheduled holidays of the New York and Toronto exchanges.
//
// Every one follows from a rule the exchange publishes, so it needs no list to keep up to date and
// no service to ask (checked day by day against the exchanges' own calendars in
// _tools/tests/unit/one-day-continuity.test.mjs). Two limits: a closure decided at short notice,
// such as a day of mourning, is in no rule; and other exchanges are not known here, because the
// holidays of several of them are fixed each year by decree or by the lunar calendar.

const DAY = 86400000;
const iso = ms => new Date(ms).toISOString().slice(0, 10);
const at = (year, month, day) => Date.UTC(year, month - 1, day);
const weekday = ms => new Date(ms).getUTCDay(); // 0 is Sunday

// The nth given weekday of a month; n = -1 is the last one.
function nth(year, month, day, n) {
  if (n < 0) { const last = at(year, month + 1, 0); return last - ((weekday(last) - day + 7) % 7) * DAY; }
  const first = at(year, month, 1);
  return first + (((day - weekday(first) + 7) % 7) + 7 * (n - 1)) * DAY;
}

// Good Friday, two days before Easter Sunday (Gregorian calendar, Meeus/Jones/Butcher).
function goodFriday(year) {
  const a = year % 19, b = Math.floor(year / 100), c = year % 100;
  const h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30;
  const l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - (c % 4)) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const n = h + l - 7 * m + 114;
  return at(year, Math.floor(n / 31), (n % 31) + 1) - 2 * DAY;
}

const MON = 1, THU = 4, SAT = 6, SUN = 0;

// New York: a holiday on a Saturday is kept on the Friday before and one on a Sunday on the Monday
// after, except New Year's Day, which is not kept at all when it is a Saturday.
function newYork(year) {
  const kept = ms => (weekday(ms) === SAT ? ms - DAY : weekday(ms) === SUN ? ms + DAY : ms);
  return [
    ...(weekday(at(year, 1, 1)) === SAT ? [] : [kept(at(year, 1, 1))]), nth(year, 1, MON, 3), nth(year, 2, MON, 3), goodFriday(year), nth(year, 5, MON, -1),
    ...(year >= 2022 ? [kept(at(year, 6, 19))] : []), kept(at(year, 7, 4)), nth(year, 9, MON, 1), nth(year, 11, THU, 4), kept(at(year, 12, 25)),
  ];
}

// Toronto: a holiday at a weekend is kept on the next weekday that is not one already.
function toronto(year) {
  const days = [nth(year, 2, MON, 3), goodFriday(year), at(year, 5, 24) - ((weekday(at(year, 5, 24)) - MON + 7) % 7) * DAY, nth(year, 8, MON, 1), nth(year, 9, MON, 1), nth(year, 10, MON, 2)];
  for (let day of [at(year, 1, 1), at(year, 7, 1), at(year, 12, 25), at(year, 12, 26)]) {
    while ([SAT, SUN].includes(weekday(day)) || days.includes(day)) day += DAY;
    days.push(day);
  }
  return days;
}

const CALENDARS = Object.fromEntries([
  ...["US", "XNYS", "XNAS", "ARCX", "BATS", "XASE"].map(mic => [mic, newYork]),
  ...["XTSE", "XTSX", "NEOE"].map(mic => [mic, toronto]),
]);

// Whether "YYYY-MM-DD" is a scheduled holiday of the exchange; null when its calendar is not known here.
export function scheduledHoliday(mic, day) {
  const holidays = Object.hasOwn(CALENDARS, mic) ? CALENDARS[mic] : null;
  return holidays ? holidays(Number(day.slice(0, 4))).some(ms => iso(ms) === day) : null;
}

// The weekdays after `after` and before `before` that are not scheduled holidays as far as is known
// here: the days between two prices that need an explanation.
export function possibleSessions(mic, after, before) {
  const out = [];
  for (let ms = Date.parse(`${after}T00:00:00Z`) + DAY; ms < Date.parse(`${before}T00:00:00Z`); ms += DAY) {
    if (![SAT, SUN].includes(weekday(ms)) && !scheduledHoliday(mic, iso(ms))) out.push(iso(ms));
  }
  return out;
}
