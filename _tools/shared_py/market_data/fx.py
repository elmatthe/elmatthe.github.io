"""Official exchange rates: Bank of Canada Valet, falling back to the ECB.

Mirrors assets/js/market-data/providers/boc.js and ecb.js. Rates are "CAD per one
unit" fixings (CAD = 1); every pair is derived from them. These are indicative
daily averages published once per business day, not executable quotes.
Terms: https://www.bankofcanada.ca/terms/ and the ECB's reuse conditions.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
from typing import Callable
from urllib.parse import urlencode

from .contract import is_iso_day, positive
from .errors import DataError

BOC_PROVIDER = "Bank of Canada"
BOC_BASE = "https://www.bankofcanada.ca/valet"
BOC_CURRENCIES = ["AUD", "BRL", "CHF", "CNY", "EUR", "GBP", "HKD", "IDR", "INR", "JPY", "KRW", "MXN", "MYR", "NOK", "NZD", "PEN",
                  "PLN", "SAR", "SEK", "SGD", "THB", "TRY", "TWD", "USD", "ZAR"]
ECB_PROVIDER = "European Central Bank"
ECB_BASE = "https://data-api.ecb.europa.eu/service/data/EXR"
ECB_CURRENCIES = ["AUD", "BRL", "CAD", "CHF", "CNY", "CZK", "DKK", "GBP", "HKD", "HUF", "IDR", "ILS", "INR", "ISK", "JPY", "KRW", "MXN",
                  "MYR", "NOK", "NZD", "PHP", "PLN", "RON", "SEK", "SGD", "THB", "TRY", "USD", "ZAR"]
# A latest fixing older than this is not used, as in fx.js and for history. The banks' longest
# closures (Easter, Christmas) last five days.
LATEST_MAX_AGE_DAYS = 7


def fixing(value: object, what: str, day: str, provider: str) -> float:
    """A published rate; anything but a finite positive number fails the bank's whole answer."""
    rate = positive(value)
    if rate is None:
        raise DataError(f"{provider} {what} had an invalid value on {day}", kind="invalid", provider=provider)
    return rate


def boc_url(codes: list[str], **period) -> str:
    return f"{BOC_BASE}/observations/{','.join(f'FX{c}CAD' for c in sorted(set(codes)) if c != 'CAD')}/json?{urlencode(period)}"


def boc_series(text: str, codes: list[str]) -> dict[str, list[tuple[str, float]]]:
    """{CODE: [(date, CAD per unit)]} ascending, from a Valet observations body (boc.js parseObservations)."""
    try:
        payload = json.loads(text)
    except ValueError:
        raise DataError("Bank of Canada response was not JSON", kind="invalid", provider=BOC_PROVIDER) from None
    observations = payload.get("observations") if isinstance(payload, dict) else None
    if not isinstance(observations, list):
        raise DataError("Bank of Canada response had no observations", kind="invalid", provider=BOC_PROVIDER)
    out: dict[str, list[tuple[str, float]]] = {c: [] for c in codes if c != "CAD"}
    for row in observations:
        if not isinstance(row, dict) or not is_iso_day(row.get("d")):
            continue
        for c, points in out.items():
            cell = row.get(f"FX{c}CAD")
            if isinstance(cell, dict) and cell.get("v") not in (None, ""):
                points.append((row["d"], fixing(cell["v"], f"FX{c}CAD", row["d"], BOC_PROVIDER)))
    return {c: sorted(points) for c, points in out.items()}


def ecb_url(codes: list[str], **period) -> str:
    series = sorted({c for c in codes if c != "EUR"} | {"CAD"})
    return f"{ECB_BASE}/D.{'+'.join(series)}.EUR.SP00.A?{urlencode({'format': 'csvdata', **period})}"


def ecb_series(text: str, codes: list[str]) -> dict[str, list[tuple[str, float]]]:
    """{CODE: [(date, CAD per unit)]} ascending, from the ECB's CSV of units per euro, converted as
    ecb.js toCadPer does: CAD per EUR is the CAD series; any other currency is (CAD per EUR) /
    (currency per EUR) on dates where both were published."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not {"CURRENCY", "TIME_PERIOD", "OBS_VALUE"} <= set(reader.fieldnames or []):
        raise DataError("ECB response was not the expected CSV", kind="invalid", provider=ECB_PROVIDER)
    per_eur: dict[str, dict[str, float]] = {}
    for r in reader:
        if r.get("CURRENCY_DENOM") not in (None, "", "EUR"):
            continue
        day, raw, code = r.get("TIME_PERIOD"), r.get("OBS_VALUE") or "", r.get("CURRENCY") or ""
        if is_iso_day(day) and raw not in ("", "NaN"):
            per_eur.setdefault(code, {})[day] = fixing(raw, code, day, ECB_PROVIDER)
    cad = per_eur.get("CAD", {})
    return {c: sorted(cad.items()) if c == "EUR" else sorted((d, cad[d] / v) for d, v in per_eur.get(c, {}).items() if d in cad)
            for c in codes if c != "CAD"}


SOURCES = [
    {"name": BOC_PROVIDER, "supports": lambda c: c in BOC_CURRENCIES, "url": lambda codes: boc_url(codes, recent=5), "accept": "application/json", "series": boc_series,
     "attribution": "Source: Bank of Canada daily average exchange rates (indicative, published once per business day)."},
    {"name": ECB_PROVIDER, "supports": lambda c: c == "EUR" or c in ECB_CURRENCIES, "url": lambda codes: ecb_url(codes, lastNObservations=5), "accept": "text/csv", "series": ecb_series,
     "attribution": "Source: European Central Bank euro reference rates; non-euro crosses are derived."},
]


def _latest_problem(point: tuple[str, float] | None, today: str) -> str | None:
    """Why a bank's latest fixing is not used, or None."""
    if point is None:
        return "has no recent rate"
    if point[0] > today:
        return f"gives a rate dated {point[0]}, after today"
    if (dt.date.fromisoformat(today) - dt.date.fromisoformat(point[0])).days > LATEST_MAX_AGE_DAYS:
        return f"has no rate since {point[0]}"
    return None


def latest_cad_rates(codes: list[str], get: Callable[[str, dict], tuple[int, str]], today: str | None = None) -> dict:
    """The latest usable official rate of every currency: {"cadPer": {CODE: {"date", "cadPer",
    "provider"}}, "provider", "attribution", "mixed", "missing": {CODE: why}, "failures"}.

    One bank gives all of them, because the two fix theirs at different times of the day and a rate
    between two currencies divides one fixing by another. Two are used ("mixed") only when neither
    has every currency. Same rules and wording as fx.js. get(url, headers) -> (status, text): the
    caller's HTTP function. today: YYYY-MM-DD, UTC.
    """
    today = today or dt.datetime.now(dt.timezone.utc).date().isoformat()
    wanted = sorted({c.upper() for c in codes if c} - {"CAD"})
    failures: list[str] = []
    missing: dict[str, list[str]] = {c: [] for c in wanted}
    answers: dict[str, dict[str, dict]] = {}  # bank -> its usable rates

    def ask(source: dict, wanted_here: list[str]) -> bool:
        name, series, failed = source["name"], {}, None
        try:
            status, text = get(source["url"](wanted_here), {"Accept": source["accept"]})
            if status != 200:
                raise DataError(f"HTTP {status}", provider=name)
            series = source["series"](text, wanted_here)
        except DataError as error:
            failed = error.message
            failures.append(f"{name}: {failed}")
        usable = {}
        for code in wanted_here:
            point = (series.get(code) or [None])[-1]
            problem = failed or _latest_problem(point, today)
            if not problem:
                usable[code] = {"date": point[0], "cadPer": point[1], "provider": name}
                continue
            missing[code].append(f"{name}: {problem}")
            if not failed:
                failures.append(f"{name}: {problem} for {code}")
        answers[name] = usable
        return len(usable) == len(wanted_here)

    published = [c for c in wanted if any(s["supports"](c) for s in SOURCES)]
    complete = next((s["name"] for s in SOURCES if published and all(map(s["supports"], published)) and ask(s, published)), None)
    for source in SOURCES:
        lacks = [c for c in wanted if not source["supports"](c)]
        if lacks:
            failures.append(f"{source['name']}: does not publish {', '.join(lacks)}")
        for code in lacks:
            missing[code].append(f"{source['name']}: does not publish {code}")
        some = [c for c in published if source["supports"](c)]
        if not complete and some and source["name"] not in answers:
            ask(source, some)
    order = [complete] if complete else [s["name"] for s in SOURCES if s["name"] in answers]
    rates: dict[str, dict] = {"CAD": {"date": None, "cadPer": 1.0}}
    for code in wanted:
        name = next((n for n in order if code in answers[n]), None)
        if name:
            rates[code] = answers[name][code]
    used = [s for s in SOURCES if any(r.get("provider") == s["name"] for r in rates.values())]
    if wanted and not used:
        raise DataError(f"Official exchange rates could not be retrieved ({'; '.join(failures)}).", kind="unavailable")
    return {"cadPer": rates, "provider": " and ".join(s["name"] for s in used) or None, "attribution": " ".join(s["attribution"] for s in used) or None,
            "mixed": len(used) > 1, "missing": {c: "; ".join(why) for c, why in missing.items() if c not in rates}, "failures": failures}
