"""One plan uses the rates of one central bank (MDD-04): the desktop half of
_tools/tests/unit/official-rates.test.mjs, plus rows priced at the same time on worker threads.
Expected values worked out by hand from invented fixings."""
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from market_data.service import MarketData  # noqa: E402
from portfolio_rebalancer import core  # noqa: E402
from portfolio_rebalancer.official_rates import OfficialRates  # noqa: E402

DAY = "2026-11-16"
NOW = 1794927600.0  # 2026-11-17 15:00 UTC
BOC = {"USD": 1.405, "GBP": 1.8477, "INR": 0.0158, "TWD": 0.0432}
EARLIER, BEFORE = "2026-11-13", {"USD": 1.399, "GBP": 1.84, "INR": 0.0157, "TWD": 0.043}
ECB = {"CAD": 1.6309, "USD": 1.156, "GBP": 0.8827, "INR": 102.5, "DKK": 7.46}  # units per euro
BANK, EUROPE = "Bank of Canada", "European Central Bank"


class Market:
    """Both banks; `boc` and `ecb` are the HTTP status each answers with, `first` the Bank of Canada's first ones,
    `day` the date of the fixings. The currencies in `late` have none there on `day`, only the one of EARLIER,
    a day on which the others have theirs too if `common`."""

    def __init__(self, delay: float = 0.0) -> None:
        self.boc, self.ecb, self.first, self.calls, self.delay = 200, 200, [], [], delay
        self.now, self.day, self.late, self.common = NOW, DAY, [], True
        self.md = MarketData(None, http=self.http, now=lambda: self.now, sleep=lambda s: None, pacing_override_ms=0, gateway_url="")
        self.official = OfficialRates(self.md)

    def http(self, url: str, headers: dict) -> tuple[int, str]:
        self.calls.append(url)
        time.sleep(self.delay)
        if "bankofcanada" in url:
            status = self.first.pop(0) if self.first else self.boc
            codes = [s[2:5] for s in url.split("/observations/")[1].split("/")[0].split(",")]
            days = [{"d": EARLIER, **{f"FX{c}CAD": {"v": str(BEFORE[c])} for c in codes if self.common or c in self.late}},
                    {"d": self.day, **{f"FX{c}CAD": {"v": str(BOC[c])} for c in codes if c not in self.late}}]
            return status, json.dumps({"observations": days}) if status == 200 else "no"
        codes = url.split("/D.")[1].split(".")[0].split("+")
        rows = [f"D,{c},EUR,SP00,A,{self.day},{ECB[c]}" for c in codes]
        return self.ecb, "\r\n".join(["FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE", *rows]) if self.ecb == 200 else "no"

    def banks(self) -> set[str]:
        return {r["label"].split(",")[0] for c, r in self.official.rates.items() if c != "CAD"}


def test_a_currency_added_later_never_puts_a_second_bank_into_the_plan():
    m = Market()
    m.first = [503]  # only the first request fails
    assert m.official.ensure(["USD"]) and m.banks() == {EUROPE}
    assert m.official.ensure(["GBP"]) and m.banks() == {BANK}, "every rate comes from the new answer"
    quote = core.fx_quote(m.official.rates, {}, "GBP", "USD")
    assert quote["rate"] == pytest.approx(1.8477 / 1.405, rel=1e-14) and quote["label"] == f"{BANK}, {DAY}"
    assert BANK in m.official.note and EUROPE not in m.official.note
    assert m.official.ensure(["DKK"]) and m.banks() == {EUROPE}, "only the ECB publishes DKK: the whole plan moves"
    assert core.fx_quote(m.official.rates, {}, "DKK", "USD")["rate"] == pytest.approx(1.156 / 7.46, rel=1e-14)
    assert EUROPE in m.official.note and BANK not in m.official.note


def test_two_banks_are_named_when_neither_has_every_currency():
    m = Market()
    m.official.ensure(["USD", "TWD"])
    assert m.official.ensure(["DKK"]) and m.banks() == {BANK, EUROPE}
    assert core.fx_quote(m.official.rates, {}, "DKK", "USD")["label"] == f"DKK: {EUROPE}, {DAY}; USD: {BANK}, {DAY}"
    assert "Rates of both banks are in use" in m.official.note


def test_all_rates_are_of_one_day_when_the_bank_has_a_day_with_all_of_them():
    m = Market()
    m.late = ["GBP"]
    assert m.official.ensure(["USD", "GBP"])
    quote = core.fx_quote(m.official.rates, {}, "GBP", "USD")
    assert quote["rate"] == pytest.approx(1.84 / 1.399, rel=1e-14) and quote["label"] == f"{BANK}, {EARLIER}"
    assert "different days" not in m.official.note


def test_rates_of_different_days_are_used_only_when_no_day_has_them_all_and_the_note_says_so():
    m = Market()
    m.late, m.common = ["GBP"], False
    assert m.official.ensure(["USD", "GBP"]) and m.banks() == {EUROPE}, "the ECB has them all on one day"
    m.ecb = 503
    assert m.official.ensure([], force=True)
    assert core.fx_quote(m.official.rates, {}, "GBP", "USD")["label"] == f"GBP: {BANK}, {EARLIER}; USD: {BANK}, {DAY}"
    assert "of different days" in m.official.note


def test_a_rate_loaded_in_a_window_left_open_is_not_used_once_its_fixing_is_more_than_a_week_old():
    m = Market()
    m.official.ensure(["USD", "GBP"])
    m.now = NOW + 6.3 * 86400  # 23 November 22:12 UTC: seven days after the fixing
    assert core.fx_quote(m.official.rates, {}, "USD", "CAD")["rate"] == 1.405 and "more than a week old" not in m.official.note
    m.now = NOW + 6.5 * 86400  # 24 November 03:00 UTC: eight
    assert core.fx_quote(m.official.rates, {}, "USD", "CAD") is None and set(m.official.rates) == {"CAD"}
    assert "GBP, USD" in m.official.note and "more than a week old" in m.official.note
    m.boc = m.ecb = 503
    assert not m.official.ensure(["USD"]) and set(m.official.rates) == {"CAD"} and "stay in use" not in m.official.note
    m.boc, m.day = 200, "2026-11-23"
    assert m.official.ensure(["USD"]), "asked for again although it was loaded once"
    assert {m.official.rates[c]["label"] for c in ("USD", "GBP")} == {f"{BANK}, 2026-11-23"}, "with the others that were in use"
    assert "more than a week old" not in m.official.note


def test_a_currency_without_a_rate_is_named_and_the_loaded_rates_stay():
    m = Market()
    m.official.ensure(["USD"])
    assert not m.official.ensure(["AED"]) and set(m.official.rates) == {"CAD", "USD"}
    assert "No official rate for AED" in m.official.note
    m.boc = m.ecb = 503
    assert not m.official.ensure(["GBP"]) and m.official.rates["USD"]["cadPer"] == 1.405
    assert "unavailable right now" in m.official.note and "The rates loaded before stay in use" in m.official.note
    assert not m.official.ensure([], force=True)
    m.boc = 200
    assert m.official.ensure(["AED"], force=True), "an answer arrived, although no bank publishes AED"


def test_rows_priced_at_the_same_time_end_with_one_bank_and_few_requests():
    m = Market(delay=0.03)
    m.first = [503]
    start = threading.Barrier(8)

    def row(currency: str) -> bool:
        start.wait()
        return m.official.ensure([currency, "CAD"])
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(row, ["USD", "USD", "USD", "GBP", "GBP", "INR", "INR", "CAD"]))
    assert len(m.banks()) == 1 and set(m.official.rates) == {"CAD", "USD", "GBP", "INR"}
    assert len(m.calls) <= 5, "each currency is asked for once, not once per row"


def test_rows_waiting_for_a_request_that_failed_do_not_repeat_it():
    m = Market(delay=0.03)
    m.boc = m.ecb = 503
    start = threading.Barrier(6)

    def row(_: int) -> bool:
        start.wait()
        return m.official.ensure(["USD"])
    with ThreadPoolExecutor(6) as pool:
        assert not any(pool.map(row, range(6)))
    assert len(m.calls) == 2, "both banks once"
    assert not m.official.ensure(["USD"]) and len(m.calls) == 4, "a later request tries again"


def test_the_window_never_reads_a_half_replaced_set():
    m = Market()
    m.official.ensure(["USD"])
    held = m.official.rates
    m.boc = 503
    m.official.ensure(["GBP"])
    assert set(held) == {"CAD", "USD"} and held["USD"]["label"].startswith(BANK), "a plan being worked out keeps the set it started with"
    assert m.banks() == {EUROPE}
