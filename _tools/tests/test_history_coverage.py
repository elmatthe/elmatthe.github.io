"""The desktop price history covers the period that was asked for, or says that it does not.

The desktop Stock tool has free start and end dates, while the data gateway serves ranges
counted back from today and Alpha Vantage's daily series is its latest 100 sessions. A
calendar year that ended long ago used to come back as its last few weeks, marked complete,
and no other source was asked (MDD-01: 27 of 262 sessions of 2024).

Every source is a fake that behaves as its documentation says. Expected dates come from the
weekday calendar below, never from the package under test.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "projects" / "portfolio-rebalancer-tool" / "scripts"))

from market_data import history as hist  # noqa: E402
from market_data.errors import DataError  # noqa: E402
from market_data.service import MarketData  # noqa: E402

NOW = dt.datetime(2026, 11, 24, 23, 30, tzinfo=dt.timezone.utc)
TODAY = dt.date(2026, 11, 24)  # a Tuesday
YESTERDAY = "2026-11-23"
RANGE_DAYS = {"1mo": 31, "3mo": 92, "6mo": 184, "1y": 366, "2y": 731, "5y": 1827}
MARKETSTACK_KEY, ALPHA_KEY = "MSKEY1234567890ABCDEF", "AVKEY1234567"


def weekdays(first: dt.date | str, last: dt.date | str) -> list[str]:
    day, last = (dt.date.fromisoformat(str(d)) for d in (first, last))
    out = []
    while day <= last:
        if day.weekday() < 5:
            out.append(day.isoformat())
        day += dt.timedelta(days=1)
    return out


class Sources:
    """Yahoo Finance through the gateway, Marketstack and Alpha Vantage. `closed` are days no
    source has a price for; `yahoo_from`, `yahoo_until` and `marketstack_from` cut a source, and
    `yahoo_only` leaves it these days. `yahoo_plain` are days for which Yahoo Finance gives a
    close but no adjusted close; `marketstack_plain` does that to all of Marketstack's days."""
    yahoo_only = None
    yahoo_plain = ()
    marketstack_plain = False

    def __init__(self, closed=(), yahoo_from="1900-01-01", yahoo_until="2999-01-01", marketstack_from="1900-01-01", yahoo_status=200, time_zone="America/New_York", mic="US"):
        self.closed, self.yahoo_from, self.yahoo_until = set(closed), yahoo_from, yahoo_until
        self.marketstack_from, self.yahoo_status, self.time_zone, self.mic = marketstack_from, yahoo_status, time_zone, mic
        self.asked: list[str] = []

    def http(self, url: str, headers: dict) -> tuple[int, str]:
        u = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/v1/health":
            return 200, json.dumps({"schema": "md-gateway.health.v1", "keyless": {"enabled": True}})
        if u.path == "/v1/history":
            self.asked.append(f"yahoo {q['range']}")
            if self.yahoo_status != 200:
                return self.yahoo_status, json.dumps({"schema": "md-gateway.error.v1", "error": {"code": "upstream_unavailable"}})
            days = [d for d in weekdays(TODAY - dt.timedelta(days=RANGE_DAYS[q["range"]]), TODAY) if self.yahoo_from <= d <= self.yahoo_until and d not in self.closed and (self.yahoo_only is None or d in self.yahoo_only)]
            return 200, json.dumps({
                "schema": "md-gateway.history.v1", "listing": {"symbol": q["symbol"], "mic": self.mic, "timeZone": self.time_zone}, "currency": "CNY" if self.mic == "XSHG" else "USD",
                "rawCurrency": "CNY" if self.mic == "XSHG" else "USD", "unitScale": 1, "quoteUnit": "major", "retrievedAt": NOW.isoformat(), "cache": {"status": "miss", "ageSeconds": 0},
                "frequency": "daily", "interval": "1d", "range": q["range"], "observations": [[d, 100.0, None if d in self.yahoo_plain else 99.0] for d in days], "adjustment": {"adjCloseAvailable": True}})
        if u.netloc == "api.marketstack.com":
            self.asked.append(f"marketstack {q['date_from']}..{q['date_to']}")
            days = [d for d in weekdays(q["date_from"], min(q["date_to"], TODAY.isoformat())) if d >= self.marketstack_from and d not in self.closed]
            rows = [{"symbol": q["symbols"], "exchange": "XNAS", "price_currency": "usd", "date": f"{d}T00:00:00+0000", "close": 50.0, "adj_close": None if self.marketstack_plain else 49.0} for d in days]
            page = rows[int(q["offset"]):int(q["offset"]) + 1000]
            return 200, json.dumps({"pagination": {"total": len(rows), "count": len(page)}, "data": page})
        if u.netloc == "www.alphavantage.co":
            self.asked.append(f"alphavantage {q['function']}")
            if q["function"] == "TIME_SERIES_DAILY":
                assert q["outputsize"] == "compact"
                days = weekdays(TODAY - dt.timedelta(days=400), TODAY)[-100:]
                return 200, json.dumps({"Time Series (Daily)": {d: {"4. close": "70.0"} for d in days}})
            if q["function"] == "TIME_SERIES_WEEKLY_ADJUSTED":
                fridays = [d for d in weekdays("2010-01-01", TODAY) if dt.date.fromisoformat(d).weekday() == 4]
                return 200, json.dumps({"Weekly Adjusted Time Series": {d: {"4. close": "70.0", "5. adjusted close": "69.0"} for d in fridays}})
        raise AssertionError(f"unexpected request: {u.netloc}{u.path}")


def market(sources: Sources, *, marketstack=False, alphavantage=False, yahoo=True) -> MarketData:
    md = MarketData(None, http=sources.http, now=NOW.timestamp, sleep=lambda s: None, pacing_override_ms=0, gateway_url="http://127.0.0.1:9")
    md.gateway.check()
    if marketstack:
        md.set_key("marketstack", MARKETSTACK_KEY)
    if alphavantage:
        md.set_key("alphavantage", ALPHA_KEY)
    if not yahoo:
        md.set_source_enabled("yahoo", False)
    return md


def get(md: MarketData, start: str, end: str, ticker="AAPL", frequency="Daily", **kw) -> dict:
    return hist.history_by_sources(md, md.resolve(ticker), start, end, analysis_frequency=frequency, **kw)


def days_of(h: dict) -> list[str]:
    return [row[0] for row in h["observations"]]


# ---------------------------------------------------------------- the range that is requested
def test_a_past_calendar_year_is_returned_whole():
    """The original defect: 27 sessions (2024-11-25 to 2024-12-31) of 262."""
    sources = Sources()
    h = get(market(sources), "2024-01-01", "2024-12-31")
    expected = weekdays("2024-01-01", "2024-12-31")
    assert len(expected) == 262
    assert days_of(h) == expected
    assert sources.asked == ["yahoo 5y"], "the range reaches back from today to the start date"
    assert h["coverage"]["complete"] is True and h["sourceId"] == "yahoo" and h["attempts"] == []


@pytest.mark.parametrize("start, end, requested", [
    ("2026-01-01", "2026-06-30", "1y"),  # ended five months ago: 27 of 129 sessions before
    ("2025-03-03", "2025-03-14", "2y"),  # two weeks, twenty months ago
    ("2023-01-01", "2023-12-31", "5y"),  # "no prices in the selected window" before
    ("2022-01-03", "2026-11-24", "5y"),  # a long window
    ("2025-01-01", "2026-11-24", "2y"),  # the program's default window: unchanged
    ("2026-11-02", "2026-11-24", "1mo"),
])
def test_every_window_inside_five_years_is_covered(start, end, requested):
    sources = Sources()
    h = get(market(sources), start, end)
    assert days_of(h) == weekdays(start, min(end, YESTERDAY)), "every completed session, and no session of today"
    assert sources.asked == [f"yahoo {requested}"] and h["coverage"]["complete"] is True


# ---------------------------------------------------------------- fallback
def test_a_source_that_covers_only_part_is_followed_by_the_next_one():
    sources = Sources()
    h = get(market(sources, marketstack=True), "2019-01-01", "2019-12-31")
    assert h["sourceId"] == "marketstack" and days_of(h) == weekdays("2019-01-01", "2019-12-31")
    assert [(a["providerId"], a["kind"]) for a in h["attempts"]] == [("yahoo", "incomplete")]
    part = Sources()
    h = get(market(part, marketstack=True), "2021-01-04", "2026-11-20")
    assert h["sourceId"] == "marketstack" and h["coverage"]["complete"] is True, "Yahoo Finance starts on 2021-11-23"
    assert part.asked == ["yahoo 5y", "marketstack 2021-01-04..2026-11-20", "marketstack 2021-01-04..2026-11-20"], "in list order, one source after the other (two pages)"
    assert "2021-11-23 to 2026-11-20" in h["attempts"][0]["message"]
    assert {row[1] for row in h["observations"]} == {50.0}, "one source only; two series are never joined"


def test_list_order_decides_when_the_first_source_covers_the_window():
    sources = Sources()
    h = get(market(sources, marketstack=True), "2024-01-01", "2024-12-31")
    assert h["sourceId"] == "yahoo" and sources.asked == ["yahoo 5y"], "no other source is asked"
    md = market(sources := Sources(), marketstack=True)
    md.move_source("marketstack", 0)
    assert get(md, "2024-01-01", "2024-12-31")["sourceId"] == "marketstack" and sources.asked == ["marketstack 2024-01-01..2024-12-31"]


def test_a_partial_answer_is_kept_when_later_sources_fail_or_have_less():
    sources = Sources(marketstack_from="2026-01-02")
    h = get(market(sources, marketstack=True), "2019-01-01", "2026-11-24")
    assert h["sourceId"] == "yahoo" and days_of(h)[0] == "2021-11-23", "the longer of two partial series"
    assert [a["providerId"] for a in h["attempts"]] == ["marketstack"]
    sources = Sources(yahoo_until="2026-03-31", marketstack_from="2025-01-01")
    h = get(market(sources, marketstack=True), "2024-01-01", "2026-11-24")
    assert h["sourceId"] == "yahoo", "2024-01-01 to 2026-03-31 is longer than 2025-01-01 to 2026-11-24"


def test_an_unavailable_source_still_falls_back_and_a_switched_off_one_is_never_asked():
    sources = Sources(yahoo_status=503)
    h = get(market(sources, marketstack=True), "2024-01-01", "2024-12-31")
    assert h["sourceId"] == "marketstack" and h["attempts"][0]["kind"] == "unavailable"
    sources = Sources()
    md = market(sources, marketstack=True)
    md.set_source_enabled("marketstack", False)
    h = get(md, "2019-01-01", "2026-11-24")
    assert h["coverage"]["complete"] is False and sources.asked == ["yahoo 5y"]


# ---------------------------------------------------------------- incomplete coverage is stated
def test_a_start_before_the_five_years_is_stated_with_the_dates_covered():
    h = get(market(Sources()), "2019-01-01", "2026-11-24")
    first = "2021-11-23"
    assert days_of(h) == weekdays(first, YESTERDAY)
    c = h["coverage"]
    assert (c["complete"], c["from"], c["to"]) == (False, first, YESTERDAY)
    assert c["label"] == f"Partial: from {first}"
    for part in ("AAPL", "2019-01-01", "2026-11-24", first, YESTERDAY, "Yahoo Finance", "five years"):
        assert part in c["note"], part


def test_a_window_before_everything_available_is_refused_with_the_reason():
    with pytest.raises(DataError) as e:
        get(market(Sources()), "2015-01-01", "2015-12-31")
    assert e.value.kind == "incomplete"
    assert "Yahoo Finance: does not cover the selected period" in e.value.message
    detail = e.value.attempts[0]["message"]
    assert "2015-01-01" in detail and "2015-12-31" in detail and "2021-11-23" in detail and "five years" in detail


def test_a_window_that_has_not_started_is_refused():
    with pytest.raises(DataError) as e:
        get(market(Sources()), "2027-01-01", "2027-06-30")
    assert "does not cover the selected period" in e.value.message


def test_prices_that_stop_early_or_have_a_hole_are_not_complete():
    ended = get(market(Sources(yahoo_until="2024-06-28")), "2024-01-01", "2024-12-31")
    assert ended["coverage"]["complete"] is False and ended["coverage"]["label"] == "Partial: to 2024-06-28"
    hole = weekdays("2024-03-04", "2024-04-12")
    h = get(market(Sources(closed=hole)), "2024-01-01", "2024-12-31")
    assert h["coverage"]["complete"] is False
    assert h["coverage"]["gaps"] == [("2024-03-01", "2024-04-15")]
    assert "between 2024-03-01 and 2024-04-15" in h["coverage"]["note"]
    assert not set(days_of(h)) & set(hole), "nothing is filled in"


# ---------------------------------------------------------------- what is not a gap
def test_holidays_and_weekends_are_not_gaps():
    # New Year's Day is a Monday; Christmas and Boxing Day in London; a weekend at each end.
    for start, end, closed in [("2024-01-01", "2024-12-31", ["2024-01-01", "2024-12-25", "2024-12-26"]), ("2024-06-01", "2024-06-30", []),
                               ("2025-09-11", "2025-12-31", ["2025-09-11", "2025-09-12", "2025-09-15", "2025-09-16"])]:  # the longest US closure (September 2001) took four weekdays
        h = get(market(Sources(closed=closed)), start, end)
        assert h["coverage"]["complete"] is True, (start, end)
        assert days_of(h) == [d for d in weekdays(start, end) if d not in closed]


def test_a_closed_week_in_shanghai_is_a_holiday_there_and_a_gap_in_new_york():
    golden_week = weekdays("2025-10-01", "2025-10-08")
    assert len(golden_week) == 6
    shanghai = get(market(Sources(closed=golden_week, time_zone="Asia/Shanghai", mic="XSHG")), "2025-10-01", "2025-12-31", ticker="600519.SS")
    assert days_of(shanghai)[0] == "2025-10-09" and shanghai["coverage"]["complete"] is True
    assert get(market(Sources(closed=golden_week)), "2025-10-01", "2025-12-31")["coverage"]["complete"] is False


def test_a_listing_date_on_file_is_when_coverage_starts():
    # SPCX has a listing date in the instrument reference; earlier prices are another security's.
    md = market(Sources())
    listed = md.resolve("SPCX")["listedFrom"]
    assert "2026-01-01" < listed < YESTERDAY
    h = get(md, "2026-01-01", "2026-11-24", ticker="SPCX")
    assert days_of(h) == weekdays(listed, YESTERDAY)
    assert h["coverage"]["complete"] is True, "everything that exists was returned"
    assert f"listed only since {listed}" in h["listing"]["note"]


def test_a_listing_without_a_date_on_file_is_reported_as_later_prices_not_as_complete():
    sources = Sources(yahoo_from="2025-06-02", marketstack_from="2025-06-02")
    h = get(market(sources, marketstack=True), "2024-01-01", "2026-11-24")
    assert h["sourceId"] == "yahoo" and h["coverage"]["label"] == "Partial: from 2025-06-02"
    assert "five years" not in h["coverage"]["note"], "the limit is not the reason here"
    assert sources.asked[1].startswith("marketstack"), "another source may know earlier prices"


def test_the_session_still_trading_does_not_make_a_window_incomplete():
    h = get(market(Sources()), "2026-11-02", TODAY.isoformat())
    assert days_of(h)[-1] == YESTERDAY and h["coverage"]["complete"] is True


# ---------------------------------------------------------------- Alpha Vantage's latest 100 sessions
def test_alpha_vantage_daily_is_used_only_when_its_latest_sessions_reach_the_start():
    sources = Sources()
    h = get(market(sources, alphavantage=True, yahoo=False), "2026-07-20", "2026-11-23")
    assert h["frequency"] == "daily" and days_of(h) == weekdays("2026-07-20", "2026-11-23")
    # Four months that ended three months ago: 39 of 87 sessions before.
    with pytest.raises(DataError) as e:
        get(market(sources := Sources(), alphavantage=True, yahoo=False), "2026-05-01", "2026-08-31")
    assert sources.asked == [], "no request is spent on a series that cannot answer"
    assert e.value.skipped and any(x["id"] == "alphavantage" and "weekly prices" in x["reason"] for x in e.value.skipped)


def test_alpha_vantage_weekly_covers_the_same_past_window_for_a_weekly_analysis():
    sources = Sources()
    h = get(market(sources, alphavantage=True, yahoo=False), "2026-05-01", "2026-08-31", frequency="Weekly")
    assert sources.asked == ["alphavantage TIME_SERIES_WEEKLY_ADJUSTED"] and h["frequency"] == "weekly"
    assert (days_of(h)[0], days_of(h)[-1]) == ("2026-05-01", "2026-08-28") and h["coverage"]["complete"] is True


@pytest.mark.parametrize("raw, currency, scale", [("GBp", "GBP", 0.01), ("GBX", "GBP", 0.01), ("GBx", "GBP", 0.01), ("GBP", "GBP", 1.0), ("ZAc", "ZAR", 0.01), ("ILA", "ILS", 0.01), ("usd", "USD", 1.0)])
def test_a_provider_currency_in_pence_is_never_taken_for_pounds(raw, currency, scale):
    """"GBp" upper-cased is "GBP": the entry has to be found before any change of case, or a
    London price is 100 times too high (TSTB-05)."""
    from market_data.adapters import Marketstack, normalize_currency
    assert normalize_currency(raw) == (currency, scale, raw)
    identity = MarketData(None, http=Sources().http, gateway_url="").resolve("VOD.L")
    body = json.dumps({"data": [{"symbol": "VOD.XLON", "exchange": "XLON", "price_currency": raw, "date": "2026-11-20T00:00:00+0000", "close": 7212.5}]})
    quote = Marketstack().parse(body, "VOD.XLON", identity)
    assert (quote["rawPrice"], quote["currency"], quote["unitScale"]) == (7212.5, currency, scale)


def test_marketstack_history_in_pence_is_scaled_to_pounds():
    class London(Sources):
        def http(self, url, headers):
            status, text = super().http(url, headers)
            return status, text.replace('"XNAS"', '"XLON"').replace('"usd"', '"GBp"')
    h = get(market(London(), marketstack=True, yahoo=False), "2026-01-02", "2026-11-20", ticker="VOD.L")
    assert h["currency"] == "GBP" and {(c, a) for _d, c, a in h["observations"]} == {(0.5, 0.49)}


def test_rows_outside_the_window_are_never_returned():
    class Generous(Sources):
        def http(self, url, headers):
            return super().http(url.replace("date_from=2024-03-01", "date_from=2024-01-01").replace("date_to=2024-03-29", "date_to=2024-06-28"), headers)
    md = market(Generous(), marketstack=True)
    md.move_source("marketstack", 0)
    assert days_of(get(md, "2024-03-01", "2024-03-29")) == weekdays("2024-03-01", "2024-03-29")


# ---------------------------------------------------------------- many small holes
def test_many_small_holes_are_not_forgiven_one_by_one():
    """No hole is longer than a holiday could be, but only 2 of 10 sessions are there."""
    sources = Sources()
    sources.yahoo_only = {"2024-06-07", "2024-06-10"}
    h = get(market(sources, marketstack=True), "2024-06-03", "2024-06-14")
    assert h["sourceId"] == "marketstack" and len(days_of(h)) == 10
    alone = get(market(sources), "2024-06-03", "2024-06-14")["coverage"]
    assert (alone["complete"], alone["label"]) == (False, "Partial: 8 of 10 weekdays missing")
    sources.yahoo_only = {d for d in weekdays("2024-01-01", "2024-12-31") if dt.date.fromisoformat(d).weekday() == 1}
    tuesdays = get(market(sources), "2024-01-01", "2024-12-31")["coverage"]
    assert (tuesdays["complete"], tuesdays["label"]) == (False, "Partial: 209 of 262 weekdays missing")
    assert "209" in tuesdays["note"]


def test_a_whole_year_of_public_holidays_is_not_a_hole():
    # 2024 without its closures: 17 weekdays in Tokyo, 20 in Shanghai.
    tokyo = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-08", "2024-02-12", "2024-02-23", "2024-03-20", "2024-04-29", "2024-05-03", "2024-05-06", "2024-07-15",
             "2024-08-12", "2024-09-16", "2024-09-23", "2024-10-14", "2024-11-04", "2024-12-31"]
    shanghai = ["2024-01-01", *weekdays("2024-02-09", "2024-02-16"), "2024-04-04", "2024-04-05", "2024-05-01", "2024-05-02", "2024-05-03", "2024-06-10", "2024-09-16", "2024-09-17",
                *weekdays("2024-10-01", "2024-10-07")]
    for closed, zone, mic, ticker in ((tokyo, "Asia/Tokyo", "XTKS", "7203.T"), (shanghai, "Asia/Shanghai", "XSHG", "600519.SS")):
        identity = market(Sources()).resolve(ticker)
        days = [d for d in weekdays("2024-01-01", "2024-12-31") if d not in closed]
        c = hist.coverage_of({"observations": [(d, 1.0, 1.0) for d in days], "frequency": "daily"}, identity, "2024-01-01", "2024-12-31", TODAY.isoformat())
        assert identity["mic"] == mic and c["complete"] is True, (ticker, c)


@pytest.mark.parametrize("mic, longest", [("XNAS", 4), ("XLON", 4), ("XSHG", 7), ("XSHE", 7), ("XTKS", 7)])
def test_the_longest_closure_each_market_is_allowed(mic, longest):
    def complete(missing: int) -> bool:
        days = weekdays("2024-01-01", "2024-12-31")
        days = days[:100] + days[100 + missing:]
        return hist.coverage_of({"observations": [(d, 1.0, 1.0) for d in days], "frequency": "daily"}, {"mic": mic}, "2024-01-01", "2024-12-31", TODAY.isoformat())["complete"]
    assert complete(longest) is True and complete(longest + 1) is False


def test_one_missing_weekly_price_is_a_gap_and_a_holiday_friday_is_not():
    fridays = [d for d in weekdays("2024-01-01", "2024-12-31") if dt.date.fromisoformat(d).weekday() == 4]

    def coverage(days):
        return hist.coverage_of({"observations": [(d, 1.0, 1.0) for d in days], "frequency": "weekly"}, {"mic": "XNAS"}, "2024-01-01", "2024-12-31", TODAY.isoformat())
    assert coverage(fridays)["complete"] is True
    assert coverage(["2024-03-28" if d == "2024-03-29" else d for d in fridays])["complete"] is True, "Good Friday: the week ends on Thursday"
    assert coverage([d for d in fridays if d != "2024-06-14"])["gaps"] == [("2024-06-07", "2024-06-21")]


def test_the_five_year_limit_is_partial_from_its_first_missing_day():
    """2021-11-18 to 12-01, when Yahoo Finance starts on 2021-11-23: three sessions short."""
    h = get(market(Sources(), marketstack=True), "2021-11-18", "2021-12-01")
    assert h["sourceId"] == "marketstack" and len(days_of(h)) == 10
    assert get(market(Sources()), "2021-11-18", "2021-12-01")["coverage"]["label"] == "Partial: from 2021-11-23"


# ---------------------------------------------------------------- the price that is used
def test_coverage_counts_prices_of_the_kind_that_is_used():
    """Closes on every day, adjusted closes missing for months: 104 of 251 returns, "Complete"."""
    sources = Sources()
    sources.yahoo_plain = weekdays("2024-03-01", "2024-09-30")
    h = get(market(sources, marketstack=True), "2024-01-01", "2024-12-31", adjusted=True)
    assert h["sourceId"] == "marketstack" and h["coverage"]["complete"] is True
    alone = get(market(sources), "2024-01-01", "2024-12-31", adjusted=True)
    assert alone["coverage"]["gaps"] == [("2024-02-29", "2024-10-01")]
    plain = get(market(sources, marketstack=True), "2024-01-01", "2024-12-31", adjusted=False)
    assert plain["sourceId"] == "yahoo" and plain["coverage"]["complete"] is True, "nothing is missing from the closes"


def test_a_source_without_any_adjusted_close_says_so():
    sources = Sources()
    sources.marketstack_plain = True
    h = get(market(sources, marketstack=True, yahoo=False), "2024-01-01", "2024-12-31", adjusted=True)
    assert h["hasAdjusted"] is False and h["coverage"]["complete"] is True, "its closes are used, and the program says they are not adjusted"


# ---------------------------------------------------------------- choosing between partial series
def test_the_partial_series_with_the_most_prices_is_kept():
    sources = Sources(yahoo_until="2024-02-29", marketstack_from="2024-03-01")
    h = get(market(sources, marketstack=True), "2024-01-01", "2024-12-31")
    assert h["sourceId"] == "marketstack" and h["coverage"]["label"] == "Partial: from 2024-03-01", "not simply the first one"
    sources = Sources(marketstack_from="2024-07-01")
    sources.yahoo_only = {"2024-01-01", "2024-12-31"}
    assert get(market(sources, marketstack=True), "2024-01-01", "2024-12-31")["sourceId"] == "marketstack", "two prices a year apart cover two days"


@pytest.mark.parametrize("answer", ["<html>busy</html>", "[1, 2]", '{"bars": [1, 2]}', '{"bars": 5}'])
def test_an_unreadable_later_answer_does_not_lose_the_partial_series(answer):
    class Broken(Sources):
        def http(self, url, headers):
            return (200, answer) if "alpaca.markets" in url else super().http(url, headers)
    md = market(Broken(yahoo_until="2024-06-28"))
    md.set_key("alpaca", "PKMADEUP1234567890AB", secret="MADEUPSECRET1234567890MADEUPSECRET123456")
    h = get(md, "2024-01-01", "2024-12-31")
    assert h["sourceId"] == "yahoo" and h["coverage"]["label"] == "Partial: to 2024-06-28"
    assert [a["providerId"] for a in h["attempts"]] == ["alpaca"]


def test_a_cancelled_or_changed_request_never_returns_the_partial_series():
    class Cancelling(Sources):
        def http(self, url, headers):
            if "marketstack" in url:
                raise DataError("cancelled", kind="aborted")
            return super().http(url, headers)
    with pytest.raises(DataError) as e:
        get(market(Cancelling(yahoo_until="2024-06-28"), marketstack=True), "2024-01-01", "2024-12-31")
    assert e.value.kind == "aborted"


# ---------------------------------------------------------------- the clock and the saved copy
def test_a_saved_short_range_never_answers_for_a_longer_one():
    md = market(sources := Sources())
    assert get(md, "2026-11-02", "2026-11-20")["coverage"]["complete"] is True
    assert get(md, "2024-01-01", "2024-12-31")["coverage"]["complete"] is True and sources.asked == ["yahoo 1mo", "yahoo 5y"]
    get(md, "2024-01-01", "2024-06-28")
    assert sources.asked == ["yahoo 1mo", "yahoo 5y"], "the same range is not requested twice"


def test_the_range_keeps_days_in_hand_and_counts_from_the_exchanges_own_date():
    sources = Sources()
    for start in ("2026-10-26", "2026-10-27"):  # 29 and 28 days before today, and one month is 31
        get(market(sources), start, "2026-11-20")
    assert sources.asked == ["yahoo 3mo", "yahoo 1mo"]
    # 23:30 UTC on 24 November is already the 25th in Tokyo.
    tokyo = market(Sources()).resolve("7203.T")
    assert hist._today(market(Sources()), tokyo) == "2026-11-25"
