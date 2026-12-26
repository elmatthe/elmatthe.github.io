"""The latest official exchange rates in the browser and on the desktop (MDD-04 to MDD-06, MDW-03, MDW-04).

One bank gives every rate of a plan, of one day: the last on which it has them all. Two banks or
two days are used only when neither bank has such a day, and every rate names its own. A value that is not a finite positive number, a day that does not
exist, a fixing dated after today or more than seven days old is not used. The expected rates
in fixtures/fx/latest-rates.json were worked out by hand from the invented fixings.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "_tools" / "shared_py"))
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required")

from market_data.errors import DataError  # noqa: E402
from market_data.fx import latest_cad_rates  # noqa: E402

CASES = json.loads((ROOT / "_tools" / "tests" / "fixtures" / "fx" / "latest-rates.json").read_text(encoding="utf-8"))["cases"]
BANKS = ["Bank of Canada", "European Central Bank"]


def body(rows, bank: str) -> tuple[int, str]:
    if isinstance(rows, int):
        return rows, "not here"
    if isinstance(rows, str):
        return 200, rows
    if bank == "boc":
        return 200, json.dumps({"observations": [{"d": r["d"], **{f"FX{c}CAD": {"v": v} for c, v in r.items() if c != "d"}} for r in rows]})
    lines = [f"EXR.D.{c}.EUR.SP00.A,D,{c},EUR,SP00,A,{day},\"{v}\"" for c, day, v in rows]
    return 200, "\r\n".join(["KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE", *lines])


def answers(case: dict) -> dict:
    return {bank: body(case[bank], bank) for bank in ("boc", "ecb")}


def desktop(case: dict) -> dict:
    texts = answers(case)
    try:
        return latest_cad_rates(case["codes"], lambda url, headers: texts["boc" if "bankofcanada" in url else "ecb"], case["today"])
    except DataError as error:
        assert error.kind == "unavailable"
        return {"error": error.message}


@pytest.fixture(scope="module")
def browser() -> list[dict]:
    payload = {"tool": "fx-latest", "cases": [{"codes": c["codes"], "today": c["today"], **answers(c)} for c in CASES]}
    result = subprocess.run(["node", str(Path(__file__).with_name("js_engines.mjs"))], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def value(text: str) -> float:
    top, _, bottom = text.partition(" / ")
    return float(Fraction(top) / Fraction(bottom or "1"))


@pytest.mark.parametrize("index", range(len(CASES)), ids=[c["name"] for c in CASES])
def test_latest_rates(browser, index):
    case = CASES[index]
    for platform, got in (("desktop", desktop(case)), ("browser", browser[index])):
        if case["expect"] is None:
            assert "could not be retrieved" in got.get("error", ""), (platform, got)
            continue
        assert "error" not in got, (platform, got)
        wanted = {c: e for c, e in case["expect"].items() if e}
        rates = {c: v for c, v in got["cadPer"].items() if c != "CAD"}
        assert got["cadPer"]["CAD"] == {"date": None, "cadPer": 1}
        assert set(rates) == set(wanted), (platform, rates)
        for code, (rate, day, bank) in wanted.items():
            assert rates[code]["cadPer"] == pytest.approx(value(rate), rel=1e-14), (platform, code)
            assert (rates[code]["date"], rates[code]["provider"]) == (day, bank), (platform, code)
        assert set(got["missing"]) == {c for c, e in case["expect"].items() if not e}, platform
        assert all(got["missing"].values()), "a missing rate says why"
        used = [b for b in BANKS if b in {e[2] for e in wanted.values()}]
        assert (got["provider"], got["mixed"]) == (" and ".join(used), len(used) > 1), platform
        assert all(b in got["attribution"] for b in used), platform


def test_canadian_dollars_alone_need_no_rate():
    def never(url, headers):
        raise AssertionError("nothing is asked")
    assert latest_cad_rates(["CAD", "", None], never, "2026-11-17")["cadPer"] == {"CAD": {"date": None, "cadPer": 1.0}}
