"""Daily price history for the desktop Stock Comparison tool, by the user's source list.

Sources (same list, catalog and pacing as quotes):
  Yahoo Finance  through the site's data gateway (./gateway.py), no key: daily close
                 (split-adjusted) and adjusted close (splits and distributions), 1mo-5y.
  Alpha Vantage  TIME_SERIES_DAILY (compact: the latest ~100 sessions, AS TRADED) for
                 windows that start within the last 135 days, else TIME_SERIES_WEEKLY_ADJUSTED
                 (close and adjusted close). Daily adjusted closes are a premium feature.
  Marketstack    /v2/eod: daily close and adj_close, paged 1,000 rows per request (each
                 symbol per request counts against the monthly allowance).
  Alpaca         /v2/stocks/{symbol}/bars, 1Day bars, adjustment=all for adjusted closes
                 or raw; US listings only (IEX feed on the Basic plan).
Every series is checked for the symbol, exchange and currency it claims, and dates are
strict YYYY-MM-DD trading dates. Prices from before a listing's date belong to a different
security that used the same ticker and are removed (cut_to_listing). A source whose prices
do not cover the window is not accepted as an answer while another source can be asked; when
none covers it, the longest series is returned with the dates it covers (history_by_sources,
coverage_of). A price of a session that was still trading when its source was asked is not a close
and is left out (sessions.py). Nothing is filled in and two sources are never joined. Exchange-rate history
comes from the Bank of Canada, with the ECB as the fallback (official_fx_history).
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
from urllib.parse import quote as urlquote, urlencode

from . import alphavantage as av
from .adapters import _MINOR, date_in, normalize_currency
from .catalog import PROVIDERS, venue_matches
from . import sources as src
from .errors import DataError
from .fx import BOC_BASE, BOC_CURRENCIES, BOC_PROVIDER, ECB_BASE, ECB_CURRENCIES, ECB_PROVIDER
from .gateway import GATEWAY_ID, HISTORY_BUCKETS
from .sessions import closes_only

DAILY_WINDOW_DAYS = 135
HISTORY_PROVIDERS = ["yahoo", "alphavantage", "marketstack", "alpaca"]
# Consecutive weekdays without a price that a market closure can explain; more is a gap.
# New York closed for four in September 2001; mainland China closes for up to seven around
# the Lunar New Year and National Day, and Tokyo closed for six in 2019.
CLOSED_WEEKDAYS = 4
CLOSED_WEEKDAYS_BY_MIC = {"XSHG": 7, "XSHE": 7, "XTKS": 7}
# Weekdays without a price in all, beside one such closure and a day: public holidays take up to
# 8% of a year's weekdays (Tokyo and Shanghai; about 4% in New York). More are missing prices.
HOLIDAY_SHARE = 0.08
_FINENESS = {"daily": 0, "weekly": 1, "monthly": 2}
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def history_kind(start: str, end: str) -> str:
    """Which Alpha Vantage series reaches back to `start`; `end` is today, because the daily
    series is the latest ~100 sessions whenever the window ended (index.js historyKind)."""
    return "daily" if (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days <= DAILY_WINDOW_DAYS else "weekly"


def native_frequency(pid: str, start: str, today: str) -> str:
    """The series a source gives for a window that starts on `start`, before anything is fetched."""
    return history_kind(start, today) if pid == "alphavantage" else "daily"


def _today(md, identity: dict) -> str:
    """Today's date at the listing's exchange."""
    return date_in(md.now() * 1000, identity.get("timeZone"))


def _weekday_number(day: dt.date) -> int:
    """Weekdays before `day` since 0001-01-01, a Monday."""
    weeks, rest = divmod(day.toordinal() - 1, 7)
    return weeks * 5 + min(rest, 5)


def _weekdays(first: dt.date, last: dt.date) -> int:
    """Weekdays from `first` to `last`, both included; 0 when `last` is earlier."""
    return max(0, _weekday_number(last + dt.timedelta(days=1)) - _weekday_number(first))


def coverage_of(h: dict, identity: dict, start: str, end: str, today: str, adjusted: bool = False) -> dict:
    """How much of the window [start, end] a series covers.

    {"complete", "requestedFrom", "requestedTo", "from", "to", "gaps", "label", "note",
    "weekdays"}, the last one being the weekdays covered, for comparing two partial series.
    Only prices of the kind that will be used count: adjusted closes with `adjusted`, when the
    source has any. They are due from the start date (or the listing date on file, when later)
    to the end date (or yesterday, when earlier). Weekends and closures are not gaps: only more
    than CLOSED_WEEKDAYS consecutive weekdays without a price are (three more for weekly prices,
    so that one missing week is a gap), or more in all than HOLIDAY_SHARE allows. "gaps" lists
    the dates on either side of each hole inside the series. "label" is the short form for a
    table; "note" the full sentence."""
    day = dt.date.fromisoformat
    one = dt.timedelta(days=1)
    column = 2 if adjusted and h.get("hasAdjusted") else 1
    dates = [r[0] for r in h["observations"] if r[column] is not None]
    ticker, name = identity.get("displayTicker"), h.get("provider") or "the source"
    out = {"complete": False, "requestedFrom": start, "requestedTo": end, "from": None, "to": None, "gaps": [], "label": None, "note": None, "weekdays": 0}
    first_due = max(start, identity.get("listedFrom") or start)
    # Said only when it is the reason: prices are due from before the five years, and the answer
    # starts where they do.
    limit, reach = "", day(today) - dt.timedelta(days=HISTORY_BUCKETS[-1][1])
    if h.get("availableFrom") and first_due < h["availableFrom"] <= (reach + dt.timedelta(days=7)).isoformat() and day(first_due) < reach + dt.timedelta(days=3):
        limit = f" {name} gives at most five years of daily history here (from {h['availableFrom']})."
    if not dates:
        return {**out, "label": "No data", "note": f"{name} has no prices for {ticker} from {start} to {end}.{limit}"}
    weekly = h.get("frequency") == "weekly"
    allowed = CLOSED_WEEKDAYS_BY_MIC.get(identity.get("mic"), CLOSED_WEEKDAYS) + (3 if weekly else 0)
    last_due = min(day(end), day(today) - one)
    first, last = dates[0], dates[-1]
    before, after = _weekdays(day(first_due), day(first) - one), _weekdays(day(last) + one, last_due)
    late = before > (0 if limit else allowed)  # a limit of the source is not a closure
    early = after > allowed
    between = {(a, b): _weekdays(day(a) + one, day(b) - one) for a, b in zip(dates, dates[1:])}
    gaps = [pair for pair, n in between.items() if n > allowed]
    due = _weekdays(day(first_due), last_due)
    missing = sum(max(0, n - (4 if weekly else 0)) for n in (before, after, *between.values()))
    out.update({"from": first, "to": last, "gaps": gaps, "weekdays": max(0, due - missing)})
    if not (late or early or gaps or missing > allowed + 1 + HOLIDAY_SHARE * due):
        return {**out, "complete": True, "label": "Complete"}
    label = (f"{first} to {last}" if late and early else f"from {first}" if late else f"to {last}" if early else
             f"no prices {gaps[0][0]} to {gaps[0][1]}" if gaps else f"{missing} of {due} weekdays missing")
    holes = ""
    if gaps:
        holes = f" It has no prices between {' or between '.join(f'{a} and {b}' for a, b in gaps[:3])}{' (and other gaps)' if len(gaps) > 3 else ''}."
    elif not (late or early):
        holes = f" {missing} of the period's {due} weekdays have no price."
    return {**out, "label": f"Partial: {label}",
            "note": f"{ticker}: the selected period is {start} to {end}, but {name} covers {first} to {last}.{holes}{limit} Every figure for {ticker} describes only the prices it has."}


def history_by_sources(md, identity: dict, start: str, end: str, analysis_frequency: str | None = None, cancelled=lambda: False, adjusted: bool = False) -> dict:
    """History from the first source in the user's list that can give it (fetch_history's
    shape, plus "sourceId", "attempts" and "skipped"). With `analysis_frequency`, a source
    whose series would be coarser than it (Alpha Vantage's weekly closes for a Daily
    analysis) is skipped, so a comparison never silently mixes frequencies; finer series
    are resampled by the caller.

    The first source that covers the whole window is used. One that covers only part of it
    counts as a failed attempt ("incomplete") and the next one is asked; when none covers it,
    the partial series with the most prices is returned (the earlier source when equal).
    "coverage" (coverage_of) always says which dates the series covers, counting the adjusted
    closes with `adjusted`."""
    today = _today(md, identity)
    partial: list[tuple[str, dict]] = []

    def fetch(candidate: dict) -> dict:
        pid = candidate["id"]
        try:
            h = fetch_history(md, pid, identity, start, end, cancelled)
        except (ValueError, TypeError, KeyError, AttributeError):  # not the shape its documentation gives
            raise DataError(f"{src.source_name(pid)}'s answer could not be read.", kind="invalid", provider=src.source_name(pid)) from None
        h = {**h, "coverage": coverage_of(h, identity, start, end, today, adjusted)}
        if h["coverage"]["complete"]:
            return h
        if h["coverage"]["from"]:
            partial.append((pid, h))
        raise DataError(h["coverage"]["note"], kind="incomplete", definitive=True, provider=h.get("provider"))

    def require(pid: str):
        if not analysis_frequency:
            return None
        native = native_frequency(pid, start, today)
        if _FINENESS.get(native, 0) > _FINENESS.get(analysis_frequency.lower(), 0):
            return f"would give {native} prices for this period, and this comparison uses {analysis_frequency.lower()} prices"
        return None
    plan = md.route(identity, "history", require=require)
    try:
        h, attempts, used = md.try_sources(identity, "history", plan, fetch, "usable price history")
    except DataError as error:
        if not partial or error.kind in ("aborted", "key_changed"):
            raise
        used, h = max(partial, key=lambda x: x[1]["coverage"]["weekdays"])
        attempts = [a for a in error.attempts if a["providerId"] != used]
    return {**h, "sourceId": used, "sourceName": src.source_name(used), "attempts": attempts, "skipped": [x for x in plan["skipped"] if x["code"] != "off"]}


def cut_to_listing(h: dict, identity: dict | None, start: str) -> dict:
    """Removes prices dated before the listing's `listedFrom`: they belong to a different
    security that used the same ticker. Same rule and wording as the browser's cutToListing
    (assets/js/market-data/instruments.js). Returns `h` unchanged when no date is on file;
    otherwise a copy with "listing": {"listedFrom", "removed", "note"}. A series with only
    earlier prices is refused, so the next source in the list can be asked."""
    listed = (identity or {}).get("listedFrom")
    if not listed:
        return h
    ticker = identity.get("displayTicker")
    provider = h.get("provider")
    try:
        if not _DAY.match(str(listed)):
            raise ValueError
        dt.date.fromisoformat(listed)
    except ValueError:
        raise DataError(f"The instrument reference has an unreadable listing date for {ticker}; its price history was not used.", kind="invalid", definitive=True, provider=provider) from None
    rows = [r for r in h["observations"] if r[0] >= listed]
    removed = len(h["observations"]) - len(rows)
    if removed and not rows:
        raise DataError(f"{ticker} has been listed only since {listed}; {provider or 'the source'} returned only earlier prices, which belong to a different security, so they were not used.",
                        kind="not_found", definitive=True, provider=provider)
    note = f"{ticker}: listed only since {listed}; earlier history under this symbol belongs to a different security and is not used." if removed or start < listed else None
    return {**h, "observations": rows, "listing": {"listedFrom": listed, "removed": removed, "note": note}}


def fetch_history(md, pid: str, identity: dict, start: str, end: str, cancelled=lambda: False) -> dict:
    """{"observations": [(date, close, adjClose)], "currency", "basisNote", "frequency", "provider", "symbol"},
    without any price from outside the window, from before the listing's date or from a session
    (for weekly prices, a week) that was still trading when the source was asked."""
    h = _fetch_history(md, pid, identity, start, end, cancelled)
    rows = _within(h["observations"], start, end)
    if pid != GATEWAY_ID:  # asked just now; the gateway client knows when its copy was taken
        rows = closes_only(rows, h["frequency"], identity.get("mic"), identity.get("timeZone"), md.now())
    return cut_to_listing({**h, "observations": rows, "hasAdjusted": h["hasAdjusted"] and any(r[2] is not None for r in rows)}, identity, start)


def _fetch_history(md, pid: str, identity: dict, start: str, end: str, cancelled=lambda: False) -> dict:
    if pid not in HISTORY_PROVIDERS:
        raise DataError(f"{PROVIDERS.get(pid, {}).get('name', pid)} does not provide price history here.", kind="not_covered", definitive=True)
    if pid == GATEWAY_ID:
        return md.gateway.history(identity, start, end, cancelled)
    s = md._session(pid)
    name = PROVIDERS[pid]["name"]
    if not s:
        raise DataError(f"No {name} key is saved.", kind="not_configured", provider=name)
    symbol = PROVIDERS[pid]["symbolFor"](identity, s.plan)
    if not symbol:
        raise DataError(f"{name} has no symbol for {identity['displayTicker']} ({identity.get('venueName')}).", kind="not_covered", definitive=True, provider=name)
    if pid == "alphavantage":
        return _alpha_vantage(md, s, identity, symbol, start, end, cancelled)
    if pid == "marketstack":
        return _marketstack(md, s, identity, symbol, start, end, cancelled)
    return _alpaca(md, s, identity, symbol, start, end, cancelled)


def _within(rows: list[tuple], start: str, end: str) -> list[tuple]:
    return [r for r in rows if start <= r[0] <= end]


def _alpha_vantage(md, s, identity, symbol, start, end, cancelled) -> dict:
    listing = None
    if identity.get("currencyEvidence") != "curated_reference":
        listing = md._av_listing(s, symbol, cancelled)
        if not listing:
            raise DataError(f"Alpha Vantage's symbol search does not list {symbol}.", kind="not_found", definitive=True, provider=av.AV_PROVIDER)
    currency = (listing or {}).get("currency") or identity.get("currency")
    scale = (listing or {}).get("unitScale") or identity.get("unitScale", 1.0)
    kind = history_kind(start, _today(md, identity))
    params = {"function": "TIME_SERIES_DAILY", "symbol": symbol, "outputsize": "compact"} if kind == "daily" else {"function": "TIME_SERIES_WEEKLY_ADJUSTED", "symbol": symbol}
    rows = av.parse_series(md._av_call(s, params, identity["displayTicker"], cancelled), identity["displayTicker"], kind, scale)
    note = ("Alpha Vantage daily closes as traded (not adjusted for splits or dividends; daily adjusted closes are premium)."
            if kind == "daily" else "Alpha Vantage weekly closes and adjusted closes (splits and dividends, provider definition).")
    return {"observations": rows, "currency": currency, "basisNote": note, "frequency": kind, "provider": av.AV_PROVIDER,
            "symbol": symbol, "hasAdjusted": kind == "weekly", "currencyVerified": bool(currency)}


def _marketstack(md, s, identity, symbol, start, end, cancelled) -> dict:
    rows: list[tuple] = []  # (day, close, adjusted close, what the row says of its currency)
    offset = 0
    adapter_name = "Marketstack"
    for _page in range(10):  # at most 10,000 rows
        url = "https://api.marketstack.com/v2/eod?" + urlencode({"access_key": s.key, "symbols": symbol, "date_from": start, "date_to": end, "limit": 1000, "offset": offset, "sort": "ASC"})
        status, text = md._send(s, url, {}, cancelled)
        if status != 200:
            from .adapters import Marketstack
            error = md._redact(s, Marketstack().classify(status, text))
            if error.kind == "rate_limited" and error.quota_scope == "monthly":
                s.usage.mark_limit("monthly", error.notice)
            raise error
        try:
            body = json.loads(text)
        except ValueError:
            raise DataError("Marketstack response was not JSON.", kind="invalid", provider=adapter_name) from None
        data = body.get("data") or []
        for row in data:
            if str(row.get("symbol", "")).upper() != symbol.upper():
                continue
            if not venue_matches(identity["mic"], row.get("exchange")):
                raise DataError(f"Marketstack's {symbol} is listed on {row.get('exchange')}, not {identity.get('venueName')}; not used.", kind="ambiguous", definitive=True, provider=adapter_name)
            day = str(row.get("date") or "")[:10]
            close, adj = row.get("close"), row.get("adj_close")
            if _DAY.match(day):
                rows.append((day, float(close) if isinstance(close, (int, float)) and close > 0 else None,
                             float(adj) if isinstance(adj, (int, float)) and adj > 0 else None, normalize_currency(row.get("price_currency"))))
        total = (body.get("pagination") or {}).get("total", len(data))
        offset += len(data)
        if not data or offset >= total:
            break
    if not rows:
        raise DataError(f"Marketstack returned no end-of-day prices for {symbol} in this window.", kind="not_found", definitive=True, provider=adapter_name)
    currency, scale = _series_unit([unit for *_prices, unit in rows], symbol, adapter_name)
    curated = identity.get("currencyEvidence") == "curated_reference"
    if curated and currency and currency != identity.get("currency"):
        raise DataError(f"Marketstack reports {symbol} in {currency}, but this listing trades in {identity['currency']}; not used.", kind="currency_mismatch", definitive=True, provider=adapter_name)
    if curated and not currency:  # as for a quote: the listing on file says in which unit it is quoted
        currency, scale = identity.get("currency"), identity.get("unitScale", 1.0)
    rows = [(day, *(None if v is None else v * scale for v in prices)) for day, *prices in sorted({r[0]: r[:3] for r in rows}.values())]
    return {"observations": rows, "currency": currency,
            "basisNote": "Marketstack daily close (as traded) and adjusted close (splits and dividends, provider definition).", "frequency": "daily",
            "provider": adapter_name, "symbol": symbol, "hasAdjusted": True, "currencyVerified": bool(currency)}


def _series_unit(units: list[tuple], symbol: str, provider: str) -> tuple[str | None, float]:
    """The one currency and unit scale of a series, from what each row states (normalize_currency);
    (None, 1.0) when no row states one. A row that states none takes the series' own, except
    beside a currency quoted in both units (pence and pounds): its unit is unknown then."""
    stated = {(code, scale): raw for code, scale, raw in units if code}
    if not stated:
        return None, 1.0
    if len(stated) > 1:
        raise DataError(f"{provider} gives {symbol} in more than one currency or unit ({', '.join(sorted(stated.values()))}); the prices were not used.", kind="invalid", provider=provider)
    (code, scale), raw = next(iter(stated.items()))
    unknown = sum(1 for c, _scale, _raw in units if not c)
    if unknown and any(code == major for major, _factor in _MINOR.values()):
        raise DataError(f"{provider} does not state the currency of {unknown} of {len(units)} prices of {symbol}, and the others are in {raw}; the prices were not used.", kind="invalid", provider=provider)
    return code, scale


def _alpaca(md, s, identity, symbol, start, end, cancelled) -> dict:
    out: dict[str, list] = {}
    feed = s.plan.get("feed") or "iex"
    for adjustment in ("raw", "all"):
        token = None
        for _page in range(20):
            params = {"timeframe": "1Day", "start": start, "end": end, "adjustment": adjustment, "feed": feed, "limit": 10000}
            if token:
                params["page_token"] = token
            url = f"https://data.alpaca.markets/v2/stocks/{urlquote(symbol)}/bars?{urlencode(params)}"
            status, text = md._send(s, url, {"APCA-API-KEY-ID": s.key, "APCA-API-SECRET-KEY": s.secret or ""}, cancelled)
            if status != 200:
                from .adapters import Alpaca
                raise md._redact(s, Alpaca().classify(status, text))
            body = json.loads(text)
            for bar in body.get("bars") or []:
                stamp = str(bar.get("t") or "")
                try:
                    when = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                except ValueError:
                    continue
                day = date_in(when.timestamp() * 1000, identity.get("timeZone"))
                close = bar.get("c")
                if isinstance(close, (int, float)) and close > 0:
                    out.setdefault(day, [None, None])[0 if adjustment == "raw" else 1] = float(close)
            token = body.get("next_page_token")
            if not token:
                break
    if not out:
        raise DataError(f"Alpaca returned no daily bars for {symbol} in this window.", kind="not_found", definitive=True, provider="Alpaca")
    rows = [(d, v[0], v[1]) for d, v in sorted(out.items())]
    return {"observations": rows, "currency": "USD", "basisNote": f"Alpaca daily bars ({feed.upper()} feed{'; single exchange, not consolidated' if feed == 'iex' else ''}): raw close and split/dividend-adjusted close.",
            "frequency": "daily", "provider": "Alpaca", "symbol": symbol, "hasAdjusted": True, "currencyVerified": True}


def _fixing(value, what: str, day: str, provider: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = float("nan")
    if not (math.isfinite(number) and number > 0):
        raise DataError(f"{provider} {what} had an invalid value on {day}", kind="invalid", provider=provider)
    return number


def boc_history(md, codes: list[str], start: str, end: str) -> dict[str, list[tuple[str, float]]]:
    """{CODE: [(date, CAD per unit)]} from Bank of Canada daily averages (keyless).
    Mirrors boc.js parseObservations: an invalid value fails the whole answer."""
    wanted = sorted({c for c in codes if c and c != "CAD"})
    if not wanted:
        return {}
    missing = [c for c in wanted if c not in BOC_CURRENCIES]
    if missing:
        raise DataError(f"The Bank of Canada does not publish {', '.join(missing)}.", kind="not_found", definitive=True, provider=BOC_PROVIDER)
    url = f"{BOC_BASE}/observations/{','.join(f'FX{c}CAD' for c in wanted)}/json?{urlencode({'start_date': start, 'end_date': end})}"
    status, text = md.http(url, {"Accept": "application/json"})
    if status != 200:
        raise DataError(f"Bank of Canada HTTP {status}", kind="unavailable", provider=BOC_PROVIDER)
    try:
        payload = json.loads(text)
    except ValueError:
        raise DataError("Bank of Canada response was not JSON", kind="invalid", provider=BOC_PROVIDER) from None
    observations = payload.get("observations") if isinstance(payload, dict) else None
    if not isinstance(observations, list):
        raise DataError("Bank of Canada response had no observations", kind="invalid", provider=BOC_PROVIDER)
    out: dict[str, list[tuple[str, float]]] = {c: [] for c in wanted}
    for row in observations:
        day = str(row.get("d", "")) if isinstance(row, dict) else ""
        if not _DAY.match(day) or not start <= day <= end:  # never a fixing after the window
            continue
        for c in wanted:
            cell = row.get(f"FX{c}CAD")
            if not isinstance(cell, dict) or cell.get("v") in (None, ""):
                continue
            out[c].append((day, _fixing(cell["v"], f"FX{c}CAD", day, BOC_PROVIDER)))
    return {c: sorted(v) for c, v in out.items()}


def ecb_history(md, codes: list[str], start: str, end: str) -> dict[str, list[tuple[str, float]]]:
    """{CODE: [(date, CAD per unit)]} from ECB euro reference rates (keyless), converted as
    ecb.js toCadPer does: CAD per EUR is the CAD series; any other currency is
    (CAD per EUR) / (currency per EUR) on dates where both were published."""
    wanted = sorted({c for c in codes if c and c != "CAD"})
    if not wanted:
        return {}
    series = sorted({c for c in wanted if c != "EUR"} | {"CAD"})
    missing = [c for c in series if c not in ECB_CURRENCIES]
    if missing:
        raise DataError(f"{', '.join(missing)} is not published by the ECB.", kind="not_found", definitive=True, provider=ECB_PROVIDER)
    url = f"{ECB_BASE}/D.{'+'.join(series)}.EUR.SP00.A?{urlencode({'format': 'csvdata', 'startPeriod': start, 'endPeriod': end})}"
    status, text = md.http(url, {"Accept": "text/csv"})
    if status != 200:
        raise DataError(f"ECB HTTP {status}", kind="unavailable", provider=ECB_PROVIDER)
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not {"CURRENCY", "TIME_PERIOD", "OBS_VALUE"} <= set(reader.fieldnames or []):
        raise DataError("ECB response was not the expected CSV", kind="invalid", provider=ECB_PROVIDER)
    per_eur: dict[str, dict[str, float]] = {}
    for r in reader:
        if r.get("CURRENCY_DENOM") not in (None, "", "EUR"):
            continue
        day, raw = r.get("TIME_PERIOD") or "", r.get("OBS_VALUE") or ""
        if not _DAY.match(day) or raw in ("", "NaN") or not start <= day <= end:
            continue
        per_eur.setdefault(r.get("CURRENCY") or "", {})[day] = _fixing(raw, r.get("CURRENCY") or "", day, ECB_PROVIDER)
    cad = per_eur.get("CAD", {})
    out: dict[str, list[tuple[str, float]]] = {}
    for c in wanted:
        if c == "EUR":
            out[c] = sorted(cad.items())
        else:
            out[c] = sorted((d, cad[d] / v) for d, v in per_eur.get(c, {}).items() if d in cad)
    return out


FX_HISTORY_SOURCES = [
    (BOC_PROVIDER, lambda c: c in BOC_CURRENCIES, boc_history),
    (ECB_PROVIDER, lambda c: c == "EUR" or c in ECB_CURRENCIES, ecb_history),
]


def official_fx_history(md, codes: list[str], start: str, end: str) -> dict:
    """{"series": {CODE: [(date, CAD per unit)]}, "provider", "failures"} from the Bank of
    Canada, or from the ECB when the Bank of Canada does not publish one of the currencies
    or its answer fails. One source serves all currencies of a request, as in the browser's
    fx.js history(); nothing is mixed between sources or invented. Raises DataError
    ("unavailable") with every source's reason when neither can answer."""
    wanted = sorted({str(c).upper() for c in codes if c} - {"CAD"})
    if not wanted:
        return {"series": {}, "provider": None, "failures": []}
    failures: list[str] = []
    for name, supports, fetch in FX_HISTORY_SOURCES:
        unsupported = [c for c in wanted if not supports(c)]
        if unsupported:
            failures.append(f"{name}: does not publish {', '.join(unsupported)}")
            continue
        try:
            return {"series": fetch(md, wanted, start, end), "provider": name, "failures": failures}
        except DataError as error:
            failures.append(f"{name}: {error.message}")
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            failures.append(f"{name}: unexpected response ({type(error).__name__})")
    raise DataError(f"Official exchange rates could not be retrieved ({'; '.join(failures)}).", kind="unavailable")
