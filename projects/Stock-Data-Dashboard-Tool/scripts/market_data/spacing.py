"""Whether a series has a price for every period its annualized figures count. Mirrors
assets/js/market-data/spacing.js (same rule and wording; checked by
_tools/tests/test_market_data_parity.py).

An annualized figure multiplies by 252 trading days, 52 weeks or 12 months, so it is right only
when the series has one price in each of them: every return counts as one period, whatever its
length. Weekends and market closures are not gaps. A series with more missing periods than
holidays can explain, or with several prices per period, is "uneven" and gets no annualized
return, volatility or Sharpe ratio. One gap in an otherwise complete series leaves them
approximate. Total return, drawdown, correlation and beta do not count periods and stay.
"""
from __future__ import annotations

import datetime as dt

# Consecutive weekdays without a price that a market closure can explain; more is a gap.
# New York closed for four in September 2001; mainland China closes for up to seven around
# the Lunar New Year and National Day, and Tokyo closed for six in 2019.
CLOSED_WEEKDAYS = 4
_LONG_CLOSURES = {"XSHG": 7, "XSHE": 7, "XTKS": 7}
# Public holidays take up to 8% of a year's weekdays (Tokyo and Shanghai; about 4% in New York).
HOLIDAY_SHARE = 0.08
# Weekly and monthly prices have no holidays to allow for, only an odd one that is missing.
MISSING_SHARE = 0.05
# Weekdays from the start of a period to its first price, and from the last price to its end,
# beyond a closure: a weekly or monthly price is dated at the end of its week or month.
EDGE = {"daily": 0, "weekly": 3, "monthly": 22}
_day = dt.date.fromisoformat


def closed_weekdays(mic: str | None) -> int:
    return _LONG_CLOSURES.get(mic or "", CLOSED_WEEKDAYS)


def _weekdays_up_to(day: int) -> int:
    """Weekdays from 0001-01-01, a Monday, up to and including the day with this ordinal."""
    weeks, rest = divmod(day - 1, 7)
    return weeks * 5 + min(rest + 1, 5)


def weekdays(first: dt.date, last: dt.date) -> int:
    """Weekdays from `first` to `last`, both included; 0 when `last` is earlier."""
    return max(0, _weekdays_up_to(last.toordinal()) - _weekdays_up_to(first.toordinal() - 1))


def _period_number(day: str, frequency: str) -> int:
    if frequency == "monthly":
        return int(day[:4]) * 12 + int(day[5:7])
    number = _day(day).toordinal()
    return (number - 1) // 7 if frequency == "weekly" else _weekdays_up_to(number)


def _limits(frequency: str, mic: str | None) -> tuple[int, int, int, float]:
    """(consecutive missing periods, missing in all, extra prices, share of both) that are normal."""
    closed = closed_weekdays(mic)
    if frequency == "daily":
        return closed, closed + 1, 1, HOLIDAY_SHARE
    whole_week = 1 if frequency == "weekly" and closed > 5 else 0  # twice a year in mainland China
    return whole_week, 2 * whole_week, 0, MISSING_SHARE


def spacing_of(pairs: list, frequency: str = "daily", mic: str | None = None) -> dict:
    """`pairs`: the first and last date ("YYYY-MM-DD") of each return, in order. Returns the
    periods from the first to the last price ("due", the first one not counted), how many have no
    price ("missing"), how many returns span no new period ("extra"), the dates on either side of
    each hole ("gaps"), and whether the series is "uneven"."""
    run, most, more, share = _limits(frequency, mic)
    due = missing = extra = 0
    gaps = []
    for start, end in pairs:
        step = _period_number(end, frequency) - _period_number(start, frequency)
        due += step
        if step < 1:
            extra += 1
        else:
            missing += step - 1
        if step - 1 > run:
            gaps.append([start, end])
    return {"frequency": frequency, "from": pairs[0][0] if pairs else None, "to": pairs[-1][1] if pairs else None, "prices": len(pairs) + 1, "due": due, "missing": missing, "extra": extra, "gaps": gaps,
            "uneven": missing > most + share * due or extra > more + share * due}


_WORDS = {
    "daily": ("a price for every trading day", "one price per trading day", "weekdays", "are on extra days (weekends)"),
    "weekly": ("a price for every week", "one price per week", "weeks", "share a week with the one before"),
    "monthly": ("a price for every month", "one price per month", "months", "share a month with the one before"),
}
_FIGURES = "annualized return, volatility and Sharpe ratio"


def spacing_note(ticker: str, spacing: dict) -> str | None:
    """What to say about a series' annualized figures; None when nothing needs saying."""
    gaps = spacing["gaps"]
    between = " or ".join(f"between {a} and {b}" for a, b in gaps[:3]) + (" (and in other places)" if len(gaps) > 3 else "")
    if not spacing["uneven"]:
        return f"{ticker}: it has no prices {between}, so its {_FIGURES} are only approximate." if gaps else None
    every, one, periods, extra = _WORDS[spacing["frequency"]]
    if spacing["missing"] >= spacing["extra"]:
        limit = f"{every}, but {spacing['missing']} of the {spacing['due'] + 1} {periods} from {spacing['from']} to {spacing['to']} have none{f' (nothing {between})' if between else ''}"
    else:
        limit = f"{one}, but {spacing['extra']} of its {spacing['prices']} prices {extra}"
    return f"{ticker}: {_FIGURES} are left out. They assume {limit}. Total return and drawdown describe the prices there are."


def edges_of(first: str, last: str, start: str, end: str, frequency: str = "daily", mic: str | None = None) -> dict:
    """Whether prices from `first` to `last` start "late" or stop "early" in the period
    `start`-`end` (its last day is the last one a price is due for)."""
    allowed = closed_weekdays(mic) + EDGE[frequency]
    one = dt.timedelta(days=1)
    return {"late": weekdays(_day(start), _day(first) - one) > allowed, "early": weekdays(_day(last) + one, _day(end)) > allowed}

