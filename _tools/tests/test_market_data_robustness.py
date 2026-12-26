"""Damaged settings and answers in the desktop market-data package: saved keys and choices are
never lost without a word, one malformed answer never stops the source list, and a limit the
provider reported is forgotten only when it answers again (MDD-02, 03, 06, 07, 09, 10; the
desktop half of MDW-05 and MDW-06; TSTB-07). Every key here is made up.
"""
from __future__ import annotations

import csv
import datetime as dt
import http.server
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "projects" / "portfolio-rebalancer-tool" / "scripts"))

from market_data import alphavantage as av  # noqa: E402
from market_data import catalog as cat  # noqa: E402
from market_data import history as hist  # noqa: E402
from market_data.adapters import ADAPTERS  # noqa: E402
from market_data.errors import DataError, reading  # noqa: E402
from market_data.freshness import freshness_of  # noqa: E402
from market_data.service import MarketData, default_http  # noqa: E402

NOW = 1793718000.0  # 2026-11-03 15:00 UTC
AV, MS, FH, ALPACA = "AVKEY1234567", "MSKEY1234567890ABCDEF", "FHKEY1234567890ABCDEF", "ALPACAKEYID000000001"
SECRET = "SECRETSECRETSECRETSECRET"
KEYS = {"alphavantage": {"key": AV}, "finnhub": {"key": FH}, "alpaca": {"key": ALPACA, "secret": SECRET}}


def market(http=None, runtime=None, gateway_url: str = "", now=lambda: NOW) -> MarketData:
    def none(url: str, headers: dict):
        raise AssertionError(f"no request expected: {urlsplit(url).hostname}")
    return MarketData(runtime, http=http or none, now=now, sleep=lambda s: None, pacing_override_ms=0, gateway_url=gateway_url)


def kind_of(call) -> str:
    with pytest.raises(DataError) as e:
        call()
    return e.value.kind


# ---------------------------------------------------------------- plan limits (MDD-02)
LIMITS = [(0.5, 1), (1, 1), (1.9, 1), (75.5, 75), ("150", 150), (0, None), (-3, None), (1e12, None), (10**400, None), (float("inf"), None), (float("nan"), None), ("abc", None), ([5], None), (None, None)]


@pytest.mark.parametrize("given,used", LIMITS, ids=lambda v: str(v)[:12])
def test_a_plan_limit_is_a_whole_number_of_at_least_one_or_the_plans_own(given, used):
    own = cat.plan_of("finnhub", "paid")["limits"]["perMinute"]
    plan = cat.plan_of("finnhub", "paid", {"limit": given})
    assert plan["limits"]["perMinute"] == (own if used is None else used)
    assert plan["pacing"]["perMinute"] >= 1 and 0 < plan["pacing"]["minSpacingMs"] <= 60000
    assert cat.plan_of("marketstack", "custom", {"limit": given})["limits"]["perMonth"] >= 1


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required")
def test_plan_limits_are_the_same_in_the_browser():
    cases = [{"op": "plan", "id": pid, "planId": plan, "overrides": {"limit": given}} for given, _ in LIMITS if isinstance(given, str) or isinstance(given, (int, float)) and abs(given) < 1e15
             for pid, plan in (("finnhub", "paid"), ("marketstack", "custom"), ("alphavantage", "premium"))]
    result = subprocess.run(["node", str(Path(__file__).with_name("js_engines.mjs"))], input=json.dumps({"tool": "market-data", "cases": cases}), capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    for case, browser in zip(cases, json.loads(result.stdout), strict=True):
        assert cat.plan_of(case["id"], case["planId"], case["overrides"]) == browser, case


@pytest.mark.parametrize("entry", [{"id": "paid", "limit": 0.5}, {"id": "paid", "limit": 10**400}, {"id": ["paid"]}, "paid", 5, ["paid", 5], None])
def test_a_damaged_plan_in_the_settings_file_stops_nothing(tmp_path, entry):
    (tmp_path / "market-data-settings.json").write_text(json.dumps({"plans": {"finnhub": entry, "marketstack": {"id": "basic"}}, "sources": {"v": 1, "order": ["finnhub"], "enabled": {"finnhub": True}}}), encoding="utf-8")
    (tmp_path / "keys.json").write_text(json.dumps(KEYS), encoding="utf-8")
    md = market(runtime=tmp_path)
    identity = md.resolve("AAPL")
    assert md.route(identity)["candidates"]
    assert md.estimate([identity])["total"] >= 1 and md.status("finnhub")["plan"]["limits"]["perMinute"] >= 1
    assert md.plan_for("marketstack")["id"] == "basic", "the other choices are kept"


def test_a_limit_below_one_is_saved_as_it_is_used(tmp_path):
    md = market(runtime=tmp_path)
    assert md.set_plan("finnhub", "paid", 0.5)["limits"]["perMinute"] == 1
    assert json.loads((tmp_path / "market-data-settings.json").read_text(encoding="utf-8"))["plans"]["finnhub"] == {"id": "paid", "limit": 1}
    assert md.set_plan("finnhub", "paid", -4) == cat.plan_of("finnhub", "paid"), "no usable limit: the plan's own"
    assert market(runtime=tmp_path).route(md.resolve("AAPL")) is not None


# ---------------------------------------------------------------- saved keys and choices (MDD-03)
def saved(path: Path) -> list[bytes]:
    return [p.read_bytes() for p in sorted(path.parent.glob(path.stem + "*"))]


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_a_keys_file_saved_by_an_editor_is_read(tmp_path, encoding):
    (tmp_path / "keys.json").write_text(json.dumps(KEYS), encoding=encoding)
    md = market(runtime=tmp_path)
    assert md.configured() == ["alphavantage", "finnhub", "alpaca"] and md.take_notes() == []


@pytest.mark.parametrize("damaged", [json.dumps(KEYS)[:-9].encode(), b"", b"\x00\xff\xfe\x01", b'["not", "an", "object"]', b"[" * 100000], ids=["cut off", "empty", "not text", "a list", "nested too deeply"])
def test_an_unreadable_keys_file_is_reported_and_kept(tmp_path, damaged):
    path = tmp_path / "keys.json"
    path.write_bytes(damaged)
    md = market(runtime=tmp_path)
    notes = " ".join(md.take_notes())
    assert md.configured() == [] and "keys.json" in notes and "could not be read" in notes
    assert not any(k in notes for k in (AV, FH, ALPACA, SECRET))
    assert saved(path) == [damaged], "starting changes nothing: a file that was only locked is read the next time"
    md.set_key("finnhub", FH)  # for this session only
    assert damaged in saved(path), "the damaged file is still there"
    md.set_key("finnhub", FH, remember=True)
    assert damaged in saved(path) and json.loads(path.read_text(encoding="utf-8")) == {"finnhub": {"key": FH}}
    assert "keys.damaged-1.json" in " ".join(md.take_notes())
    assert market(runtime=tmp_path).configured() == ["finnhub"]
    md.forget_all_keys()
    assert list(tmp_path.glob("keys*")) == [], "forgetting all keys forgets the damaged copy as well"


def test_one_unusable_entry_is_named_and_the_others_are_used(tmp_path):
    path = tmp_path / "keys.json"
    path.write_text(json.dumps({**KEYS, "finnhub": {"key": "short"}, "alpaca": "text"}), encoding="utf-8")
    before = path.read_bytes()
    md = market(runtime=tmp_path)
    notes = " ".join(md.take_notes())
    assert md.configured() == ["alphavantage"] and "Finnhub" in notes and "Alpaca" in notes and "short" not in notes
    md.set_key("marketstack", MS, remember=True)
    assert before in saved(path) and set(json.loads(path.read_text(encoding="utf-8"))) == {"alphavantage", "marketstack"}


def test_two_damaged_files_are_both_kept(tmp_path):
    path = tmp_path / "keys.json"
    for damaged in (b"{one", b"{two"):
        path.write_bytes(damaged)
        market(runtime=tmp_path).set_key("finnhub", FH, remember=True)
    assert {b"{one", b"{two"} <= set(saved(path))


def test_unreadable_choices_are_reported_and_kept(tmp_path):
    path = tmp_path / "market-data-settings.json"
    good = market(runtime=tmp_path)
    good.set_key("finnhub", FH, remember=True)
    good.move_source("finnhub", 0)
    damaged = path.read_bytes()[:-20]
    path.write_bytes(damaged)
    md = market(runtime=tmp_path)
    assert "market-data-settings.json" in " ".join(md.take_notes()) and md.configured() == ["finnhub"]
    assert saved(path) == [damaged]
    md.move_source("finnhub", 0)
    assert damaged in saved(path) and market(runtime=tmp_path).priority["order"][0] == "finnhub"


def test_an_interrupted_save_leaves_the_previous_file(tmp_path, monkeypatch):
    from market_data import service
    md = market(runtime=tmp_path)
    md.set_key("finnhub", FH, remember=True)
    before = (tmp_path / "keys.json").read_bytes()

    def interrupted(*_):
        raise OSError("the disk is full")
    monkeypatch.setattr(service.os, "replace", interrupted)
    assert md.set_key("marketstack", MS, remember=True) == "session", "usable until the program closes, and not called saved"
    assert "keys.json could not be saved" in " ".join(md.take_notes()) and md.configured() == ["marketstack", "finnhub"]
    assert (tmp_path / "keys.json").read_bytes() == before and [p.name for p in tmp_path.glob("keys*")] == ["keys.json"]


def test_an_unreadable_keys_file_does_not_rewrite_the_users_list(tmp_path):
    md = market(runtime=tmp_path)
    md.set_key("finnhub", FH, remember=True)
    md.set_source_enabled("yahoo", False)
    before = (tmp_path / "market-data-settings.json").read_bytes()
    keys = (tmp_path / "keys.json").read_bytes()
    (tmp_path / "keys.json").write_bytes(keys[:-3])
    assert market(runtime=tmp_path).priority["enabled"]["yahoo"], "without a key something must be on"
    assert (tmp_path / "market-data-settings.json").read_bytes() == before, "but that is not saved as the user's choice"
    (tmp_path / "keys.json").write_bytes(keys)
    assert not market(runtime=tmp_path).priority["enabled"]["yahoo"]


# ---------------------------------------------------------------- days and numbers (MDD-06)
@pytest.mark.parametrize("day", ["2026-02-30", "2026-13-01", "2026-00-10", "2026-1-05", "٢٠٢٦-٠١-٠٥", "", None])
def test_a_day_that_does_not_exist_is_never_a_trading_date(day):
    assert freshness_of(day, NOW) == ("unknown", None)
    identity = market().resolve("AAPL")
    body = json.dumps({"data": [{"symbol": "AAPL", "exchange": "XNAS", "price_currency": "USD", "close": 190.5, "date": f"{day}T00:00:00+0000" if day else day}]})
    assert kind_of(lambda: ADAPTERS["marketstack"].parse(body, "AAPL", identity)) == "invalid"
    assert av.parse_global_quote({"Global Quote": {"01. symbol": "AAPL", "05. price": "190.5", "07. latest trading day": day}}, "AAPL", "AAPL") == (190.5, None)
    if day:
        series = {"Time Series (Daily)": {day: {"4. close": "9.99"}, "2026-11-02": {"4. close": "10"}}}
        assert av.parse_series(series, "AAPL", "AAPL", "daily") == [("2026-11-02", 10.0, None)]


@pytest.mark.parametrize("text", ["1_000", "Infinity", "1e999", "nan", "٥٠", "1,000.5", "0x10", True, [5], None, "-4", "0"])
def test_only_a_plain_positive_number_is_a_price(text):
    identity = market().resolve("AAPL")
    body = json.dumps({"data": [{"symbol": "AAPL", "exchange": "XNAS", "price_currency": "USD", "close": text, "date": "2026-11-02"}]})
    assert kind_of(lambda: ADAPTERS["marketstack"].parse(body, "AAPL", identity)) == "invalid"
    assert kind_of(lambda: av.parse_global_quote({"Global Quote": {"05. price": text}}, "AAPL", "AAPL")) == "invalid"


# ---------------------------------------------------------------- malformed answers (MDD-07)
def test_an_answer_cut_off_on_the_way_is_a_network_failure():
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):  # noqa: N802
            if self.path == "/not-http":
                self.wfile.write(b"\x16\x03\x01 this is no HTTP answer\r\n\r\n")
            else:
                self.send_response(500 if self.path == "/error" else 200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                self.wfile.write(b"40\r\n{\"c\": 1")  # 64 bytes announced, 7 sent
            self.close_connection = True

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=lambda: server.serve_forever(poll_interval=0.02), daemon=True).start()
    try:
        for path in ("/cut", "/error", "/not-http"):
            assert kind_of(lambda: default_http(f"http://127.0.0.1:{server.server_address[1]}{path}", {}, timeout=5)) == "network", path
    finally:
        server.shutdown()
        server.server_close()


QUOTE = json.dumps({"data": [{"symbol": "AAPL", "exchange": "XNAS", "price_currency": "USD", "close": 190.5, "date": "2026-11-02T00:00:00+0000"}]})
MALFORMED = {"a time in milliseconds": '{"c": 190.5, "t": 1793631600000}', "a time beyond the calendar": '{"c": 190.5, "t": 1e300}', "a list": "[1, 2]", "a number": "7", "null": "null",
             "text": '"later"', "a web page": "<html></html>", "an empty body": "", "a nested price": '{"c": {"v": 1}, "t": 1}'}


@pytest.mark.parametrize("answer", MALFORMED.values(), ids=MALFORMED)
def test_a_malformed_quote_sends_the_question_to_the_next_source(answer):
    asked = []

    def http(url: str, headers: dict) -> tuple[int, str]:
        asked.append(urlsplit(url).hostname)
        return 200, answer if "finnhub" in url else QUOTE
    md = market(http)
    md.set_key("finnhub", FH)
    md.set_key("marketstack", MS)
    md.move_source("finnhub", 0)
    quote = md.price_instrument(md.resolve("AAPL"))
    assert (quote["providerId"], quote["nativePriceMajorUnits"]) == ("marketstack", 190.5) and asked == ["finnhub.io", "api.marketstack.com"]
    assert [a["providerId"] for a in quote["fallbackFrom"]] == ["finnhub"]


@pytest.mark.parametrize("pid", ["finnhub", "marketstack", "alpaca"])
@pytest.mark.parametrize("answer", ["[1, 2]", "7", "null", '"later"', "<html></html>", '{"data": 5, "bars": 5, "trade": 5}', '{"data": ["AAPL"], "bars": ["x"], "trade": []}', '{"data": [null], "bars": [null]}'])
def test_no_malformed_answer_escapes_as_anything_but_a_data_error(pid, answer):
    md = market(lambda url, headers: (200, answer))
    md.set_key(pid, {"finnhub": FH, "marketstack": MS, "alpaca": ALPACA}[pid], secret=SECRET if pid == "alpaca" else None)
    identity = md.resolve("AAPL")
    assert kind_of(lambda: md.price_with(pid, identity)) in ("invalid", "not_found")
    if pid != "finnhub":
        assert kind_of(lambda: hist.fetch_history(md, pid, identity, "2026-10-01", "2026-11-02")) in ("invalid", "not_found")


@pytest.mark.parametrize("raised", [ValueError("x"), TypeError("x"), KeyError("x"), IndexError("x"), AttributeError("x"), OverflowError("x"), ZeroDivisionError("x"), OSError(22, "x"), RecursionError("x"), csv.Error("x")], ids=lambda e: type(e).__name__)
def test_whatever_reading_an_answer_raises_is_a_failure_of_that_source(raised):
    with pytest.raises(DataError) as e, reading("Finnhub"):
        raise raised
    assert (e.value.kind, e.value.provider, e.value.message) == ("invalid", "Finnhub", "Finnhub's answer could not be read.")


def test_a_source_error_keeps_its_own_words_and_a_programming_mistake_is_not_hidden():
    with pytest.raises(DataError, match="its own words"), reading("Finnhub"):
        raise DataError("its own words", kind="auth")
    with pytest.raises(AssertionError), reading("Finnhub"):
        raise AssertionError


GATEWAY = "https://md.gateway.test"
HEALTH = {"schema": "md-gateway.health.v1", "status": "ok", "keyless": {"enabled": True, "reason": None}, "upstream": {"state": "ok"}}
LISTED = {"listing": {"symbol": "AAPL", "mic": "US"}, "source": {"attribution": "x"}, "currency": "USD", "rawCurrency": "USD", "quoteUnit": "major", "unitScale": 1,
          "retrievedAt": "2026-11-03T15:00:00.000Z", "cache": {"status": "miss", "ageSeconds": 0}}
GATEWAY_QUOTE = {"schema": "md-gateway.quote.v1", **LISTED, "price": 198.5, "rawPrice": 198.5, "priceBasis": "regular_market_price", "adjusted": False,
                 "tradingDate": "2026-11-02", "sourceTime": "2026-11-02T21:00:00.000Z", "delay": {"realTime": False}}
GATEWAY_HISTORY = {"schema": "md-gateway.history.v1", **LISTED, "range": "1mo", "interval": "1d", "frequency": "daily", "adjustment": {"adjCloseAvailable": True},
                   "observations": [["2026-10-30", 197.0, 196.0], ["2026-11-02", 198.5, 198.5]]}
NESTED = "[" * 100000  # deeper than Python reads
# Parts of an answer that are not the object, text or number its documentation gives.
ODD = [("listing", "AAPL"), ("listing", [1]), ("source", [1]), ("delay", "none"), ("cache", ["miss", 0]), ("retrievedAt", "0001-01-01T00:00:00Z"), ("retrievedAt", "0001-01-01T00:00:00"), ("price", 10**400), ("rawPrice", 10**400),
       ("adjustment", ["x"]), ("observations", [[1, 2, 3]]), ("observations", [["2026-11-02", 10**400, 1]]), ("tradingDate", ["2026-11-02"]), ("unitScale", [1]), ("currency", {"code": "USD"})]


def gateway_and_marketstack(*answers: str):
    """The gateway gives these answers in turn, and the last one from then on."""
    left = list(answers)

    def http(url: str, headers: dict) -> tuple[int, str]:
        if "md.gateway.test" in url:
            return 200, json.dumps(HEALTH) if url.endswith("/v1/health") else left.pop(0) if len(left) > 1 else left[0]
        return 200, QUOTE
    md = market(http, gateway_url=GATEWAY)
    md.gateway.check()
    md.set_key("marketstack", MS)
    return md


def test_the_gateway_answers_used_here_are_accepted_when_nothing_is_wrong():
    md = gateway_and_marketstack(json.dumps(GATEWAY_QUOTE))
    assert (md.price_instrument(md.resolve("AAPL"))["providerId"], md.gateway.status["state"]) == ("yahoo", "enabled")
    md = gateway_and_marketstack(json.dumps(GATEWAY_HISTORY))
    assert [r[0] for r in hist.fetch_history(md, "yahoo", md.resolve("AAPL"), "2026-10-20", "2026-11-02")["observations"]] == ["2026-10-30", "2026-11-02"]


@pytest.mark.parametrize("part,value", [*ODD, (None, NESTED)], ids=lambda v: str(v)[:24])
def test_a_gateway_answer_of_another_shape_sends_the_question_to_the_next_source(part, value):
    answer = NESTED if part is None else json.dumps({**GATEWAY_QUOTE, part: value})
    md = gateway_and_marketstack(answer)
    quote = md.price_instrument(md.resolve("AAPL"))
    if part in ("source", "delay", "retrievedAt", "adjustment", "observations") and quote["providerId"] == "yahoo":
        return  # a part no price depends on
    assert quote["providerId"] == "marketstack" and [(a["providerId"], a["kind"]) for a in quote["fallbackFrom"]] == [("yahoo", "invalid")]


@pytest.mark.parametrize("part,value", [*ODD, (None, NESTED)], ids=lambda v: str(v)[:24])
def test_a_gateway_history_of_another_shape_is_a_failure_of_that_source_only(part, value):
    answer = NESTED if part is None else json.dumps({**GATEWAY_HISTORY, part: value})
    md = gateway_and_marketstack(answer, json.dumps(GATEWAY_HISTORY))
    closes = lambda: [r[0] for r in hist.fetch_history(md, "yahoo", md.resolve("AAPL"), "2026-10-20", "2026-11-02")["observations"]]  # noqa: E731
    if part not in ("source", "delay", "price", "rawPrice", "tradingDate"):  # parts that a history does not have or need
        assert kind_of(closes) == "invalid"
    assert closes() == ["2026-10-30", "2026-11-02"], "nothing of the damaged answer is kept"


def test_closes_saved_from_the_gateway_are_used_when_a_newer_answer_cannot_be_read():
    clock, answer = [dt.datetime(2026, 11, 2, 22, tzinfo=dt.timezone.utc).timestamp()], [json.dumps({**GATEWAY_HISTORY, "retrievedAt": "2026-11-02T22:00:00.000Z"})]
    asked = []

    def http(url: str, headers: dict) -> tuple[int, str]:
        asked.append(urlsplit(url).path)
        return 200, json.dumps(HEALTH) if url.endswith("/v1/health") else answer[0]
    md = market(http, gateway_url=GATEWAY, now=lambda: clock[0])
    md.gateway.check()
    closes = lambda: [r[0] for r in hist.fetch_history(md, "yahoo", md.resolve("AAPL"), "2026-10-20", "2026-11-02")["observations"]]  # noqa: E731
    assert closes() == ["2026-10-30"], "the session of 2 November was not over for certain"
    clock[0] += 10 * 3600  # 3 November in New York: now it is over, and asked for again
    answer[0] = json.dumps({**GATEWAY_HISTORY, "listing": "AAPL"})
    assert closes() == ["2026-10-30"] and asked.count("/v1/history") == 2


HEALTH_ANSWERS = [(NESTED, "unreachable", False), ("null", "unreachable", False), ("[1]", "unreachable", False), ('{"keyless": [1]}', "unreachable", False),
                  (json.dumps({**HEALTH, "keyless": [1]}), "unreachable", False), (json.dumps({**HEALTH, "keyless": "on"}), "unreachable", False),
                  (json.dumps({**HEALTH, "upstream": ["ok"]}), "enabled", True), (json.dumps({**HEALTH, "upstream": {"state": "halted", "retryAfterSeconds": 10**400}}), "enabled", False)]


@pytest.mark.parametrize("answer,state,available", HEALTH_ANSWERS, ids=[a[0][:60] for a in HEALTH_ANSWERS])
def test_a_health_answer_of_another_shape_never_stops_the_program(answer, state, available):
    md = market(lambda url, headers: (200, answer), gateway_url=GATEWAY)
    assert (md.gateway.check()["state"], md.gateway.availability()["available"]) == (state, available)


@pytest.mark.parametrize("body", [NESTED, "null", '{"schema": "md-gateway.error.v1", "error": [1]}', '{"schema": "md-gateway.error.v1", "error": {"code": "x", "retryAfterSeconds": %d}}' % 10**400], ids=lambda v: v[:60])
def test_a_refusal_of_another_shape_is_a_failure_of_the_gateway(body):
    def http(url: str, headers: dict) -> tuple[int, str]:
        return (200, json.dumps(HEALTH)) if url.endswith("/v1/health") else (400, body)
    md = market(http, gateway_url=GATEWAY)
    md.gateway.check()
    assert kind_of(lambda: md.price_with("yahoo", md.resolve("AAPL"))) == "http"


def test_an_alpha_vantage_answer_that_is_nested_too_deep_is_its_failure():
    md = market(lambda url, headers: (200, NESTED if "alphavantage" in url else QUOTE))
    md.set_key("alphavantage", AV)
    md.set_key("marketstack", MS)
    quote = md.price_instrument(md.resolve("AAPL"))
    assert (quote["providerId"], [a["kind"] for a in quote["fallbackFrom"]]) == ("marketstack", ["invalid"])
    assert kind_of(lambda: hist.fetch_history(md, "alphavantage", md.resolve("AAPL"), "2026-10-01", "2026-11-02")) == "invalid"


# A stray carriage return, a quote that never ends and a bank's answer that is nested too deep.
CSV_HEAD = "CURRENCY,TIME_PERIOD,OBS_VALUE\r\nCAD,2026-11-02,1.6309\r\n"
BANK_ERRORS = {"a stray carriage return": CSV_HEAD + "USD,2026-11-02,1.1\r560", "a quote that never ends": CSV_HEAD + '"USD,2026-11-02,1.1560' + "x" * 140000}


@pytest.mark.parametrize("table", BANK_ERRORS.values(), ids=BANK_ERRORS)
def test_an_unreadable_answer_of_the_ecb_is_a_missing_rate_with_its_reason(table):
    md = market(lambda url, headers: (503, "") if "bankofcanada" in url else (200, table))
    for call in (lambda: md.latest_fx(["USD"]), lambda: hist.official_fx_history(md, ["USD"], "2026-10-01", "2026-11-02")):
        with pytest.raises(DataError) as e:
            call()
        assert e.value.kind == "unavailable" and "European Central Bank" in e.value.message


def test_an_unreadable_answer_of_the_bank_of_canada_sends_the_question_to_the_ecb():
    md = market(lambda url, headers: (200, NESTED) if "bankofcanada" in url else (200, CSV_HEAD + "USD,2026-11-02,1.1560"))
    assert md.latest_fx(["USD"])["provider"] == "European Central Bank"
    assert hist.official_fx_history(md, ["USD"], "2026-10-01", "2026-11-02")["provider"] == "European Central Bank"


def test_an_answer_no_source_may_replace_stops_the_list():
    """TSTB-07: kinds outside FALLBACK_KINDS end the search; "too_large" is what default_http raises for a body over 4 MB."""
    asked = []

    def http(url: str, headers: dict) -> tuple[int, str]:
        asked.append(urlsplit(url).hostname)
        if "finnhub" in url:
            raise DataError("response too large", kind="too_large")
        return 200, QUOTE
    md = market(http)
    md.set_key("finnhub", FH)
    md.set_key("marketstack", MS)
    md.move_source("finnhub", 0)
    with pytest.raises(DataError) as e:
        md.price_instrument(md.resolve("AAPL"))
    assert e.value.kind == "too_large" and asked == ["finnhub.io"], "Marketstack is not asked"
    assert [a["providerId"] for a in e.value.attempts] == ["finnhub"]


# ---------------------------------------------------------------- Marketstack history (MDD-09)
def marketstack(rows=None, **body):
    md = market(lambda url, headers: (200, json.dumps({"pagination": {"total": len(rows or [])}, "data": [{"symbol": "AAPL", "exchange": "XNAS", "price_currency": "USD", **r} for r in rows or []], **body})))
    md.set_key("marketstack", MS)
    return md, lambda: hist.fetch_history(md, "marketstack", md.resolve("AAPL"), "2026-10-01", "2026-11-02")


def test_an_error_in_a_successful_history_answer_is_the_error():
    md, ask = marketstack(error={"code": "usage_limit_reached", "message": "Your monthly usage limit has been reached."})
    with pytest.raises(DataError) as e:
        ask()
    assert (e.value.kind, e.value.quota_scope) == ("rate_limited", "monthly")
    assert md.budget("marketstack")["limitRecord"]["scope"] == "monthly", "nothing more is sent this month"
    assert kind_of(marketstack(error={"code": "invalid_access_key"})[1]) == "auth"


def test_prices_written_as_text_are_read_and_rows_without_one_are_left_out():
    rows = [{"date": "2026-10-28", "close": "10.5", "adj_close": "10.25"}, {"date": "2026-10-29", "close": None, "adj_close": None}, {"date": "2026-02-30", "close": 3},
            {"date": "2026-10-30", "close": 11, "adj_close": "1_1"}, {"date": "2026-11-02", "close": 0, "adj_close": 10.75}]
    assert marketstack(rows)[1]()["observations"] == [("2026-10-28", 10.5, 10.25), ("2026-10-30", 11.0, None), ("2026-11-02", None, 10.75)]
    assert kind_of(marketstack([{"date": "2026-10-28", "close": "n/a", "adj_close": None}])[1]) == "not_found"


# ---------------------------------------------------------------- "Check again" (MDD-10)
@pytest.mark.parametrize("answer,remains", [(DataError("network error", kind="network"), True), ((503, ""), True), ((200, "[]"), True), ((200, QUOTE), False)], ids=["no network", "an outage", "an unreadable answer", "a good answer"])
def test_a_reported_limit_is_forgotten_only_after_a_good_answer(answer, remains):
    def http(url: str, headers: dict) -> tuple[int, str]:
        if isinstance(answer, DataError):
            raise answer
        return answer
    md = market(http)
    md.set_key("marketstack", MS)
    session = md._session("marketstack")
    session.usage.mark_limit("monthly", "Your monthly usage limit has been reached.")
    session.rejected = True
    assert md.check_again("marketstack")["ok"] is not remains
    assert (session.usage.limit is not None, session.rejected) == (remains, remains)
    assert (kind_of(lambda: md.price_with("marketstack", md.resolve("MSFT"))) == "rate_limited") if remains else md.source_state("marketstack")["available"]


def test_a_price_found_by_a_fresh_request_replaces_an_earlier_no_data():
    body = ['{"data": []}']
    md = market(lambda url, headers: (200, body[0]))
    md.set_key("marketstack", MS)
    identity = md.resolve("AAPL")
    assert kind_of(lambda: md.price_instrument(identity)) == "not_found"
    body[0] = QUOTE
    assert kind_of(lambda: md.price_instrument(identity)) == "not_found", "remembered for an hour, so that no request is wasted"
    assert md.price_instrument(identity, use_cache=False)["nativePriceMajorUnits"] == 190.5
    assert md.price_instrument(identity)["nativePriceMajorUnits"] == 190.5, "and stays found"


# ---------------------------------------------------------------- the symbol Alpha Vantage answers for (MDW-05)
def test_an_alpha_vantage_answer_for_another_symbol_is_not_used():
    answers = {"SYMBOL_SEARCH": lambda s: {"bestMatches": [{"1. symbol": s, "8. currency": "USD"}]},
               "GLOBAL_QUOTE": lambda s: {"Global Quote": {"01. symbol": s, "05. price": "410.0", "07. latest trading day": "2026-11-02"}},
               "TIME_SERIES_DAILY": lambda s: {"Meta Data": {"2. Symbol": s}, "Time Series (Daily)": {"2026-11-02": {"4. close": "410.0"}}}}

    def md_for(answered) -> MarketData:
        def http(url: str, headers: dict) -> tuple[int, str]:
            q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
            return 200, json.dumps(answers[q["function"]](answered(q["symbol"]) if "symbol" in q else q["keywords"]))
        md = market(http)
        md.set_key("alphavantage", AV)
        return md
    for ticker, answered, usable in (("AAPL", lambda s: "MSFT", False), ("VEQT.TO", lambda s: "VEQT", False), ("VEQT.TO", lambda s: s.lower(), True), ("BRK.B", lambda s: "BRK-B", True), ("AAPL", lambda s: None, True)):
        for ask in (lambda md, i: md.price_with("alphavantage", i)["nativePriceMajorUnits"], lambda md, i: hist.fetch_history(md, "alphavantage", i, "2026-10-01", "2026-11-02")["observations"][0][1]):
            md = md_for(answered)
            identity = md.resolve(ticker)
            if usable:
                assert ask(md, identity) == 410.0, ticker
            else:
                assert kind_of(lambda: ask(md, identity)) == "ambiguous", ticker


# ---------------------------------------------------------------- a source that only pauses (MDW-06)
def test_while_the_only_source_pauses_the_failure_is_temporary():
    clock = [NOW]

    def http(url: str, headers: dict) -> tuple[int, str]:
        if url.endswith("/v1/health"):
            return 200, json.dumps({"schema": "md-gateway.health.v1", "status": "ok", "keyless": {"enabled": True, "reason": None}})
        return 429, json.dumps({"schema": "md-gateway.error.v1", "error": {"code": "upstream_rate_limited", "message": "x", "retryAfterSeconds": 300}})
    md = market(http, gateway_url="https://md.gateway.test", now=lambda: clock[0])
    with pytest.raises(DataError) as checking:
        md.price_instrument(md.resolve("AAPL"))
    assert (checking.value.kind, checking.value.definitive, checking.value.retryable) == ("unavailable", False, True), "still being checked"
    md.gateway.check()
    assert kind_of(lambda: md.price_instrument(md.resolve("AAPL"))) == "rate_limited"
    with pytest.raises(DataError) as e:
        md.price_instrument(md.resolve("MSFT"))
    assert (e.value.kind, e.value.definitive, e.value.retryable) == ("rate_limited", False, True)
    assert "paused after a rate limit" in e.value.message and "try again in about 5 minutes" in e.value.hint
    clock[0] += 3600
    assert md.gateway.availability()["available"]


def test_a_used_up_allowance_is_no_final_answer_but_not_worth_a_retry_today():
    md = market()
    md.set_key("marketstack", MS)
    md._session("marketstack").usage.mark_limit("monthly", "Your monthly usage limit has been reached.")
    with pytest.raises(DataError) as e:
        md.price_instrument(md.resolve("AAPL"))
    assert (e.value.kind, e.value.quota_scope, e.value.definitive, e.value.retryable) == ("rate_limited", "monthly", False, False)


def test_without_any_source_the_answer_stays_final():
    with pytest.raises(DataError) as e:
        market().price_instrument(market().resolve("AAPL"))
    assert (e.value.kind, e.value.definitive) == ("not_configured", True)
