"""When a daily price is final. Mirrors assets/js/market-data/sessions.js (same table and rule;
checked by _tools/tests/test_market_data_parity.py).

A daily bar is a close only if the source was asked after that day's session. Asked earlier, it
holds the last trade so far, and a saved copy keeps that value for good: the calendar moving on
does not turn it into a close. So the time the source was asked decides, at the exchange, never
the time of reading.
"""
from __future__ import annotations

import datetime as dt

# Regular trading ends at these local times (the exchanges' published hours, checked on
# 2026-12-25). The margin covers the closing auction (up to about ten minutes) and a source that
# is 15 to 30 minutes late. A half day ends earlier, which only makes this more cautious.
SESSION_CLOSE = {"US": "16:00", "XTSE": "16:00", "XTSX": "16:00", "NEOE": "16:00", "XLON": "16:30", "XETR": "17:30", "XPAR": "17:30", "XAMS": "17:30",
                 "XSWX": "17:30", "XTKS": "15:30", "XSHG": "15:00", "XSHE": "15:00", "XHKG": "16:00", "XASX": "16:00"}
SETTLE_MINUTES = 120
_US_FAMILY = ("US", "XNYS", "XNAS", "ARCX", "BATS", "XASE")


def unfinished_from(mic: str | None, time_zone: str | None, epoch_s: float) -> str:
    """The first trading date whose price is NOT final in data retrieved at `epoch_s`: earlier
    dates are closes. Without a time zone the UTC date is used, which is never later than the
    date of a session trading at that moment on any exchange here."""
    try:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(time_zone or "")
    except Exception:  # noqa: BLE001 - no time zone, or no tz database
        return dt.datetime.fromtimestamp(epoch_s, dt.timezone.utc).date().isoformat()
    clock = dt.datetime.fromtimestamp(epoch_s, zone)
    close = SESSION_CLOSE.get("US" if mic in _US_FAMILY else mic or "")
    if close:
        hours, minutes = map(int, close.split(":"))
        if clock.hour * 60 + clock.minute >= hours * 60 + minutes + SETTLE_MINUTES:
            return (clock.date() + dt.timedelta(days=1)).isoformat()
    return clock.date().isoformat()


def unfinished_note(ticker: str, provider: str, session: str | None, retrieved_at: str) -> str | None:
    """What to say when the latest session is missing because the saved copy was taken while it
    was trading; None when nothing was left out."""
    if not session:
        return None
    asked = dt.datetime.fromisoformat(retrieved_at.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    return (f"{ticker}: the {session} session was still trading when {provider} was asked ({asked:%Y-%m-%d %H:%M} UTC), so its price then is not a close and is left out. "
            "The close is used once it can be fetched.")


def closes_only(rows: list[tuple], frequency: str, mic: str | None, time_zone: str | None, epoch_s: float) -> list[tuple]:
    """`rows` ((date, ...), ascending) without a price that was not final at `epoch_s`: the
    session still trading, or, for weekly prices, the week it belongs to."""
    first = unfinished_from(mic, time_zone, epoch_s)
    day = dt.date.fromisoformat(first)
    if frequency == "weekly" and day.weekday() < 5:
        first = (day - dt.timedelta(days=day.weekday())).isoformat()
    return [r for r in rows if r[0] < first]
