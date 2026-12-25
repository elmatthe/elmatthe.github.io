"""A daily price is a close only when the source was asked after that day's session (MDW-01).

The desktop twin of unit/bar-finality.test.mjs. The gateway client keeps an answer for 12
hours, and the gateway itself keeps one for all its clients: a price taken while the exchange
trades used to pass for the close once the exchange's date had moved on. The sources with a
personal key had no rule at all: at 12:30 in New York the running price was today's "close".

Every source is made up here. Expected values are worked out from CLOSES, never from the
package under test.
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
from market_data.sessions import unfinished_note  # noqa: E402
from market_data.service import MarketData  # noqa: E402

UTC = dt.timezone.utc
CLOSES = {"2026-11-09": 180.0, "2026-11-10": 181.0, "2026-11-11": 182.0, "2026-11-12": 183.0, "2026-11-13": 184.0, "2026-11-16": 185.0, "2026-11-17": 190.0}
TRADING = 200.0  # Tuesday 2026-11-17 while New York trades (14:30 to 21:00 UTC)
KEYS = {"alphavantage": ("AVKEY1234567", None), "marketstack": ("MSKEY1234567890ABCDEF", None), "alpaca": ("PKMADEUP1234567890AB", "MADEUPSECRET1234567890MADEUPSECRET123456")}


def at(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text).replace(tzinfo=UTC)


class Market:
    """Yahoo Finance through a gateway that keeps its answer for 12 hours, and three sources
    with a key. `minutes_open` moves the session of another exchange."""

    def __init__(self, when: str, *, opens="14:30", closes="21:00", zone="America/New_York", mic="US", currency="USD", unit=1.0) -> None:
        self.t = at(when)
        self.opens, self.closes, self.zone, self.mic, self.currency, self.unit = opens, closes, zone, mic, currency, unit
        self.saved: tuple[dt.datetime, list] | None = None
        self.asked: list[str] = []
        self.source_requests = 0
        self.down = False
        self.retrieved = lambda t: t.isoformat()

    def prices(self) -> dict[str, float]:
        out = {}
        for day, close in CLOSES.items():
            if self.t >= at(f"{day}T{self.opens}"):
                out[day] = close if day != "2026-11-17" or self.t >= at(f"{day}T{self.closes}") else TRADING
        return out

    def http(self, url: str, headers: dict) -> tuple[int, str]:
        u = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/v1/health":
            return 200, json.dumps({"schema": "md-gateway.health.v1", "keyless": {"enabled": True}})
        if self.down:
            raise DataError("no network", kind="network")
        self.asked.append(u.netloc + u.path)
        if u.path == "/v1/history":
            if self.saved is None or self.t - self.saved[0] > dt.timedelta(hours=12):
                self.source_requests += 1
                self.saved = (self.t, [[d, round(c * self.unit, 6), round(c * self.unit, 6)] for d, c in self.prices().items()])
            taken, rows = self.saved
            age = int((self.t - taken).total_seconds())
            minor = self.unit != 1
            return 200, json.dumps({
                "schema": "md-gateway.history.v1", "listing": {"symbol": q["symbol"], "mic": self.mic, "timeZone": self.zone}, "currency": self.currency,
                "rawCurrency": "GBp" if minor else self.currency, "unitScale": self.unit, "quoteUnit": "minor" if minor else "major",
                "retrievedAt": self.retrieved(taken), "cache": {"status": "hit" if age else "miss", "ageSeconds": age}, "frequency": "daily", "interval": "1d",
                "range": q["range"], "observations": rows, "adjustment": {"adjCloseAvailable": True}})
        days = self.prices()
        if u.netloc == "api.marketstack.com":
            rows = [{"symbol": q["symbols"], "exchange": "XNAS", "price_currency": "usd", "date": f"{d}T00:00:00+0000", "close": c, "adj_close": c} for d, c in days.items() if q["date_from"] <= d <= q["date_to"]]
            return 200, json.dumps({"pagination": {"total": len(rows), "count": len(rows)}, "data": rows})
        if u.netloc == "data.alpaca.markets":
            return 200, json.dumps({"bars": [{"t": f"{d}T05:00:00Z", "c": c} for d, c in days.items() if q["start"] <= d <= q["end"]], "next_page_token": None})
        if q.get("function") == "TIME_SERIES_DAILY":
            return 200, json.dumps({"Time Series (Daily)": {d: {"4. close": str(c)} for d, c in days.items()}})
        if q.get("function") == "TIME_SERIES_WEEKLY_ADJUSTED":  # the last row is the week so far
            weeks = {"2026-11-06": 179.0, "2026-11-13": 184.0, max(days): days[max(days)]}
            return 200, json.dumps({"Weekly Adjusted Time Series": {d: {"4. close": str(c), "5. adjusted close": str(c)} for d, c in weeks.items()}})
        raise AssertionError(url)


def client(market: Market, source: str = "yahoo") -> MarketData:
    md = MarketData(None, http=market.http, now=lambda: market.t.timestamp(), sleep=lambda s: None, pacing_override_ms=0, gateway_url="http://127.0.0.1:9")
    md.gateway.check()
    if source != "yahoo":
        key, secret = KEYS[source]
        md.set_key(source, key, **({"secret": secret} if secret else {}))
        md.set_source_enabled("yahoo", False)
    return md


def rows(md: MarketData, ticker="AAPL", start="2026-11-09", end="2026-11-20", frequency="Daily") -> list[tuple[str, float]]:
    h = hist.history_by_sources(md, md.resolve(ticker), start, end, analysis_frequency=frequency)
    return [(d, c) for d, c, _a in h["observations"]]


# ---------------------------------------------------------------- Yahoo Finance, two saved copies
def test_a_price_fetched_while_the_session_trades_is_not_a_close_then_or_after_midnight():
    m = Market("2026-11-17T17:30")  # Tuesday 12:30 in New York
    md = client(m)
    assert rows(md)[-1] == ("2026-11-16", 185.0)
    m.t = at("2026-11-18T05:10")  # Wednesday 00:10 in New York
    got = rows(md)
    assert got[-1] == ("2026-11-16", 185.0), "Tuesday's 12:30 price is not Tuesday's close"
    assert got[-1][1] / got[0][1] - 1 == pytest.approx(185 / 180 - 1, abs=1e-12)  # +2.7778 %, not +11.1111 %
    assert m.source_requests == 1


def test_a_fresh_program_that_receives_the_gateways_copy_gets_the_close_once_there_is_one():
    m = Market("2026-11-17T14:35")  # another client, Tuesday 09:35
    rows(client(m))
    m.t = at("2026-11-18T02:30")
    md = client(m)
    assert rows(md)[-1] == ("2026-11-16", 185.0) and m.source_requests == 1
    m.t = at("2026-11-18T14:00")  # Wednesday 09:00, 11.5 hours after this program's request
    got = rows(md)
    assert got[-1] == ("2026-11-17", 190.0) and m.source_requests == 2, "12 hours count from the time Yahoo Finance was asked"
    assert got[-1][1] / got[-2][1] - 1 == pytest.approx(190 / 185 - 1, abs=1e-12)  # +2.7027 %
    assert got[-1][1] / got[0][1] - 1 == pytest.approx(190 / 180 - 1, abs=1e-12)  # +5.5556 %


def test_a_copy_taken_before_the_session_opened_does_not_hide_that_sessions_close_for_a_day():
    m = Market("2026-11-17T13:00")  # another client, Tuesday 08:00: no price of Tuesday yet
    rows(client(m))
    m.t = at("2026-11-18T00:50")  # this program receives the copy, 11 hours 50 minutes old
    md = client(m)
    assert rows(md)[-1] == ("2026-11-16", 185.0) and m.source_requests == 1
    m.t = at("2026-11-18T12:40")  # received less than 12 hours ago, but asked for almost 24
    assert rows(md)[-1] == ("2026-11-17", 190.0)


def test_the_close_replaces_the_running_price_as_soon_as_the_gateway_has_it_and_asking_stays_gentle():
    m = Market("2026-11-17T17:30")
    md = client(m)
    rows(md)
    m.t = at("2026-11-18T05:01")
    assert rows(md)[-1] == ("2026-11-16", 185.0) and len(m.asked) == 2
    for when in ("2026-11-18T05:02", "2026-11-18T05:06", "2026-11-18T05:10:59"):
        m.t = at(when)
        rows(md)
    assert len(m.asked) == 2, "no more than one request in ten minutes"
    m.saved = None  # the gateway's copy is gone
    m.t = at("2026-11-18T05:12")
    assert rows(md)[-1] == ("2026-11-17", 190.0) and len(m.asked) == 3
    m.t = at("2026-11-18T15:00")
    assert rows(md)[-1] == ("2026-11-17", 190.0) and len(m.asked) == 3, "a copy with final closes only is reused"


def test_a_failed_second_request_keeps_the_closes_already_known():
    m = Market("2026-11-17T17:30")
    md = client(m)
    rows(md)
    m.t, m.down = at("2026-11-18T05:10"), True
    assert rows(md)[-1] == ("2026-11-16", 185.0)


def test_a_price_fetched_after_the_session_is_that_days_close_and_is_kept():
    m = Market("2026-11-17T23:30")  # Tuesday 18:30
    md = client(m)
    assert rows(md)[-1] == ("2026-11-16", 185.0), "today's bar is left out, as before"
    m.t = at("2026-11-18T05:10")
    assert rows(md)[-1] == ("2026-11-17", 190.0) and len(m.asked) == 1


def test_each_exchanges_own_clock_and_unit():
    m = Market("2026-11-17T13:00", opens="08:00", closes="16:30", zone="Europe/London", mic="XLON", currency="GBP", unit=0.01)
    md = client(m)
    rows(md, "VOD.L")
    m.t = at("2026-11-18T00:01")
    assert rows(md, "VOD.L")[-1] == ("2026-11-16", 1.85), "185 pence, not the 2 pounds of Tuesday 13:00"
    m = Market("2026-11-17T04:00", opens="00:00", closes="06:30", zone="Asia/Tokyo", mic="XTKS", currency="JPY")
    md = client(m)
    rows(md, "7203.T")
    m.t = at("2026-11-17T15:05")  # Wednesday 00:05 in Tokyo, still Tuesday in UTC
    assert rows(md, "7203.T")[-1] == ("2026-11-16", 185.0)


def test_the_answer_names_the_session_that_was_left_out_once_it_is_over():
    m = Market("2026-11-17T17:30")
    md = client(m)
    ask = lambda: hist.history_by_sources(md, md.resolve("AAPL"), "2026-11-09", "2026-11-20")  # noqa: E731
    assert ask()["unfinishedSession"] is None
    m.t = at("2026-11-18T05:10")
    h = ask()
    assert h["unfinishedSession"] == "2026-11-17" and h["coverage"]["complete"] is True
    assert unfinished_note("AAPL", h["provider"], h["unfinishedSession"], h["retrievedAt"]) == ("AAPL: the 2026-11-17 session was still trading when Yahoo Finance was asked (2026-11-17 17:30 UTC), so its price then is not a close and is left out. "
                                               "The close is used once it can be fetched.")
    earlier = hist.history_by_sources(md, md.resolve("AAPL"), "2026-11-09", "2026-11-13")
    assert earlier["unfinishedSession"] is None, "a period that ended before that session is not affected"


def test_a_retrieval_time_after_the_answer_arrived_is_not_believed():
    m = Market("2026-11-17T17:30")
    m.retrieved = lambda t: (t + dt.timedelta(hours=9)).isoformat()  # says 21:30 in New York
    md = client(m)
    rows(md)
    m.t = at("2026-11-18T05:10")
    m.down = True
    assert rows(md)[-1] == ("2026-11-16", 185.0)


def test_a_clock_that_runs_ahead_does_not_turn_the_running_price_into_a_close():
    m = Market("2026-11-17T17:30")
    md = client(m)
    md.gateway.now = lambda: (m.t + dt.timedelta(hours=26)).timestamp()
    assert rows(md)[-1] == ("2026-11-16", 185.0)


# ---------------------------------------------------------------- sources with a personal key
@pytest.mark.parametrize("source", ["alphavantage", "marketstack", "alpaca"])
def test_a_source_with_a_key_never_gives_the_running_price_as_a_close(source):
    m = Market("2026-11-17T17:30")
    md = client(m, source)
    got = rows(md)
    assert got[-1] == ("2026-11-16", 185.0), "at 12:30 in New York, 200 is not a close"
    assert got[-1][1] / got[0][1] - 1 == pytest.approx(185 / 180 - 1, abs=1e-12)
    m.t = at("2026-11-17T21:05")  # 16:05: the closing auction and the source's delay are not over
    assert rows(md)[-1] == ("2026-11-16", 185.0)
    for when in ("2026-11-17T23:30", "2026-11-18T05:10", "2026-11-18T13:00"):  # 18:30, 00:10, 08:00
        m.t = at(when)
        assert rows(md)[-1] == ("2026-11-17", 190.0), "a completed close is not lost"


@pytest.mark.parametrize("when", ["2026-11-17T17:30", "2026-11-18T13:00"])
def test_the_week_still_trading_is_not_a_weekly_price(when):
    """Tuesday 12:30, and Wednesday 08:00, when Tuesday is final and the week is not."""
    got = rows(client(Market(when), "alphavantage"), start="2026-01-01", frequency="Weekly")
    assert got[-1] == ("2026-11-13", 184.0)


@pytest.mark.parametrize("when, last", [("2026-11-13T20:30", "2026-11-06"), ("2026-11-13T23:30", "2026-11-13"), ("2026-11-14T15:00", "2026-11-13")])
def test_a_week_is_final_after_its_last_session(when, last):
    got = rows(client(Market(when), "alphavantage"), start="2026-01-01", end="2026-11-20", frequency="Weekly")
    assert got[-1][0] == last
