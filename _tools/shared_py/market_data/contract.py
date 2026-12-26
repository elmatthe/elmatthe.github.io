"""The value checks every adapter shares; mirrors isIsoDay and isPositive in
assets/js/market-data/contract.js. A value that fails them is never used."""
from __future__ import annotations

import datetime as dt
import math
import re

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_NUMBER = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?")


def is_iso_day(text: object) -> bool:
    """A day of the calendar written YYYY-MM-DD; "2026-02-30" is none."""
    if not isinstance(text, str) or not _DAY.fullmatch(text):
        return False
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def number(value: object) -> float | None:
    """A finite number, given as one or as plain decimal text. float() alone would also read
    "1_000", "Infinity" and digits of other scripts."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    if isinstance(value, str) and not _NUMBER.fullmatch(value.strip()):
        return None
    try:
        n = float(value)
    except OverflowError:  # a whole number beyond what a float holds
        return None
    return n if math.isfinite(n) else None


def positive(value: object) -> float | None:
    n = number(value)
    return n if n is not None and n > 0 else None
