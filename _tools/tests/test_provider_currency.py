"""A currency or unit the provider does not state is never made up (TSTB-06).

The desktop half of the "a currency the provider does not state" tests in
unit/providers.test.mjs, with the same cells and quotes, and Marketstack's price history,
which only the desktop programs use.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "projects" / "portfolio-rebalancer-tool" / "scripts"))

from market_data import history as hist  # noqa: E402
from market_data.adapters import ADAPTERS, normalize_currency  # noqa: E402
from market_data.errors import DataError  # noqa: E402
from market_data.service import MarketData  # noqa: E402
from portfolio_rebalancer import core  # noqa: E402

UNSTATED = [None, "", "  ", "XX", "DOLLAR", "US$", "$", "840", 840, "U S", "n/a", "€"]
MISSING = object()  # no price_currency field at all
NOW = 1793718000.0  # 2026-11-03 15:00 UTC


def market(rows: list[dict], exchange: str) -> MarketData:
    def http(url: str, headers: dict) -> tuple[int, str]:
        symbol = parse_qs(urlsplit(url).query)["symbols"][0]
        return 200, json.dumps({"pagination": {"total": len(rows)}, "data": [{"symbol": symbol, "exchange": exchange, "close": 72.4, "date": "2026-11-02T00:00:00+0000", **r} for r in rows]})
    md = MarketData(None, http=http, now=lambda: NOW, sleep=lambda s: None, pacing_override_ms=0, gateway_url="")
    md.set_key("marketstack", "MSKEY1234567890ABCDEF")
    return md


@pytest.mark.parametrize("raw", UNSTATED)
def test_a_missing_or_invalid_currency_stays_unknown(raw):
    code, scale, _text = normalize_currency(raw)
    assert (code, scale) == (None, 1.0), "never US dollars or any other currency"
    identity = market([], "XTSE").resolve("RY.TO")
    body = json.dumps({"data": [{"symbol": "RY.XTSE", "exchange": "XTSE", "close": 190.5, "date": "2026-11-02T00:00:00+0000", "price_currency": raw}]})
    q = ADAPTERS["marketstack"].parse(body, "RY.XTSE", identity)
    assert (q["currency"], q["unitScale"], q["rawPrice"]) == (None, 1.0, 190.5)


@pytest.mark.parametrize("raw", [MISSING, "XX", "US$"])
def test_an_unstated_currency_is_unconfirmed_and_holds_the_plan_back(raw):
    row = {} if raw is MISSING else {"price_currency": raw}
    for ticker, exchange, venue_default in (("RY.TO", "XTSE", "CAD"), ("ZZTOP", "XNAS", "USD")):
        md = market([row], exchange)
        q = md.price_with("marketstack", md.resolve(ticker))
        assert (q["currencyVerified"], q["currencyEvidence"], q["nativeCurrency"]) == (False, "venue_default_unconfirmed", venue_default), ticker
        assert q["notes"] == ["Marketstack did not state the currency."]
        v = core.assess_valuation([{"rowId": "r", "ticker": ticker, "shares": 10, "targetWeight": 100, "price": q["nativePriceMajorUnits"], "currency": q["nativeCurrency"], "fxAvailable": True,
                                    "source": {"kind": "provider", "currencyVerified": q["currencyVerified"], "freshness": "current"}}])
        assert v["ready"] is False and "did not confirm the quote currency" in json.dumps(v)
    md = market([row], "XLON")
    q = md.price_with("marketstack", md.resolve("VOD.L"))  # quoted in pence, according to the curated listing
    assert (q["nativeCurrency"], q["currencyVerified"], q["currencyEvidence"], q["quoteUnit"]) == ("GBP", True, "curated_reference", "minor")
    assert q["nativePriceMajorUnits"] == pytest.approx(0.724, abs=1e-12)


# ---------------------------------------------------------------- Marketstack's price history
def series(codes: list, ticker: str, exchange: str) -> dict:
    """Closes of 71.00, 71.01, … with the currency of each row (MISSING: no field)."""
    rows = [{"date": f"2026-10-{12 + i:02d}T00:00:00+0000", "close": 71 + i / 100, "adj_close": 71 + i / 100, **({} if c is MISSING else {"price_currency": c})} for i, c in enumerate(codes)]
    md = market(rows, exchange)
    return hist.fetch_history(md, "marketstack", md.resolve(ticker), "2026-10-12", "2026-10-16")


@pytest.mark.parametrize("code", [MISSING, "XX", ""])
def test_history_without_a_stated_currency_uses_the_curated_unit_or_stays_unknown(code):
    pence = series([code] * 4, "VOD.L", "XLON")
    assert pence["currency"] == "GBP" and [c for _d, c, _a in pence["observations"]] == pytest.approx([0.71, 0.7101, 0.7102, 0.7103], abs=1e-12), "71 pounds before"
    unknown = series([code] * 4, "ZZTOP", "XNAS")
    assert unknown["currency"] is None and unknown["currencyVerified"] is False


@pytest.mark.parametrize("codes", [["GBp", "GBp", MISSING, "GBp"], ["GBp", "XX", "GBp", "GBp"], ["GBP", "GBP", MISSING, "GBP"]])
def test_a_row_of_unknown_unit_among_pence_or_pounds_is_refused(codes):
    """0.71, 0.7101, 71.02, 0.7103 before: a day of +9,900 % and one of -99 %."""
    with pytest.raises(DataError) as e:
        series(codes, "VOD.L", "XLON")
    assert e.value.kind == "invalid" and "1 of 4 prices" in e.value.message and "currency" in e.value.message


@pytest.mark.parametrize("codes", [["USD", "USD", "CAD", "CAD"], ["GBp", "GBp", "GBP", "GBP"]])
def test_a_series_in_two_currencies_or_units_is_refused(codes):
    with pytest.raises(DataError) as e:
        series(codes, "ZZTOP", "XNAS")
    assert e.value.kind == "invalid" and codes[0] in e.value.message and codes[-1] in e.value.message


def test_a_row_that_names_no_currency_takes_the_series_own_when_its_unit_is_certain():
    h = series(["usd", MISSING, "USD", "XX"], "ZZTOP", "XNAS")
    assert h["currency"] == "USD" and h["currencyVerified"] is True
    assert [c for _d, c, _a in h["observations"]] == [71.0, 71.01, 71.02, 71.03]
