"""Portfolio Rebalancer: hand-calculated reference cases for BOTH engines, plus web/desktop parity.

Every expected number below is worked out by hand in the comments (prices x shares x
exchange rate, normalized targets, whole-share rounding step by step); none is taken
from either engine. The browser engine runs under Node (js_engines.mjs), the desktop
engine in-process. Exchange rates are given the way both apps hold them: CAD per one
unit of each currency (Bank of Canada style), so "reporting units per 1 unit of X" is
cadPer[X] / cadPer[reporting].
"""
from __future__ import annotations

import heapq
import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNNER = Path(__file__).with_name("js_engines.mjs")
sys.path.insert(0, str(ROOT / "projects" / "portfolio-rebalancer-tool" / "scripts"))
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required")

from portfolio_rebalancer import core  # noqa: E402

CAD_PER = {"CAD": 1.0, "USD": 1.40, "EUR": 1.50, "GBP": 1.75}


def run_js(tool: str, cases: list) -> list:
    result = subprocess.run(["node", str(RUNNER)], input=json.dumps({"tool": tool, "cases": cases}),
                            capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def pos(ticker, shares, price, target, currency="USD"):
    return {"ticker": ticker, "shares": shares, "price": price, "currencyKey": currency, "targetWeight": target, "accountType": ""}


def both(positions, mode, budget, reporting="USD"):
    """[("web", plan), ("desktop", plan)]; plan = {summary, results, warnings, whole} or {error}."""
    positions = [{**p, "rowIndex": i} for i, p in enumerate(positions)]
    case = {"op": "whole", "positions": positions, "fxToUsd": CAD_PER, "reportingKey": reporting, "mode": mode, "budget": budget}
    (js,) = run_js("rebalancer-extras", [case])
    web = js if "error" in js else {**js["plan"], "whole": js["whole"]}
    rate = lambda code: CAD_PER[code] / CAD_PER[reporting]  # noqa: E731
    enriched = [{**p, "currencyLabel": p["currencyKey"], "fxToReporting": rate(p["currencyKey"]),
                 "currentValue": p["shares"] * p["price"] * rate(p["currencyKey"])} for p in positions]
    try:
        summary, results, warnings = core.calculate_rebalance_plan(enriched, mode, budget)
        desktop = {"summary": summary, "results": results, "warnings": warnings, "whole": core.apply_whole_shares(summary, results)}
    except ValueError as error:
        desktop = {"error": str(error)}
    return [("web", web), ("desktop", desktop)]


def near(a, b, tol=1e-9):
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=tol)


CENT = Fraction(1, 100)


def exact(x):
    """The decimal number itself, not its binary neighbour."""
    return Fraction(repr(x))


def cash_over(rows, budget, reporting="USD"):
    """(spent beyond the cash there is, what the rounding of the exchange rates can explain), in exact
    fractions. `rows`: [(whole shares, price, currency)]; the cash is `budget`, or the sales without one.
    Rates are exact ratios here, while a program holds each to 53 binary digits: that, for the converted
    rows, is all the allowance there is. In the reporting currency it is zero."""
    over = Fraction(0) if budget is None else -exact(budget)
    converted = Fraction(0)
    for shares, price, currency in rows:
        value = int(shares) * exact(price) * exact(CAD_PER[currency]) / exact(CAD_PER[reporting])
        over += value
        converted += abs(value) if currency != reporting else 0
    return over, converted / 2**51


def check_whole_cash(whole, mode, budget, reporting="USD"):
    """Whole shares never cost more than the cash there is: not by a cent, and not by less."""
    rows = [(r["wholeShares"], r["price"], r["currencyKey"]) for r in whole["results"]]
    over, rounding = cash_over(rows, budget if mode == "new_money" else None, reporting)
    assert rounding < CENT / 2 and over <= rounding, f"{float(over)} more than there is"
    left = max(-over, 0)
    assert abs(exact(whole["cashLeft"]) - left) <= rounding + left / 2**52, "the cash left is what is left"


def check_invariants(plan, mode, budget, reporting="USD"):
    """Rules that hold for every plan, checked with arithmetic independent of the engines."""
    s, results, whole = plan["summary"], plan["results"], plan["whole"]
    assert near(sum(r["targetWeightNorm"] for r in results), 1.0), "normalized targets add up to 100%"
    buys = sum(r["tradeValue"] for r in results if r["action"] == "Buy")
    sells = sum(-r["tradeValue"] for r in results if r["action"] == "Sell")
    assert near(s["totalBuys"], buys) and near(s["totalSells"], sells)
    for r in results:
        if r["action"] != "Hold":  # value = shares x price x rate; post = held + traded
            assert near(r["tradeValue"], r["tradeShares"] * r["price"] * r["fxToReporting"], 1e-7)
        assert near(r["postTradeShares"], r["shares"] + r["tradeShares"])
        assert r["postTradeShares"] >= -1e-9, "never sells more than is held"
    if mode == "new_money":
        assert not any(r["action"] == "Sell" for r in results), "New Money never sells"
        assert near(s["cashLeft"], max(0.0, budget - buys))
    else:
        assert near(s["cashLeft"], max(0.0, sells - buys))
    check_fractional_cash(plan, mode, budget)
    check_whole_cash(whole, mode, budget, reporting)
    w_buys = sum(r["wholeShares"] * r["price"] * r["fxToReporting"] for r in whole["results"] if r["wholeShares"] > 0)
    w_sells = sum(-r["wholeShares"] * r["price"] * r["fxToReporting"] for r in whole["results"] if r["wholeShares"] < 0)
    assert near(whole["totalBuys"], w_buys) and near(whole["totalSells"], w_sells)
    for r in whole["results"]:
        assert float(r["wholeShares"]).is_integer()
        assert -r["wholeShares"] <= math.floor(r["shares"] + 1e-9), "never sells more whole shares than held"
        assert near(r["wholeTradeValueLocal"], r["wholeShares"] * r["price"])
        assert near(r["wholePostTradeShares"], r["shares"] + r["wholeShares"])


def check_fractional_cash(plan, mode, budget):
    """The trade values, as shown and exported, add up exactly to no more than the cash there is."""
    trades = [exact(r["tradeValue"]) for r in plan["results"]]
    cash = exact(budget) if mode == "new_money" else -sum(t for t in trades if t < 0)
    assert sum(t for t in trades if t > 0) <= cash
    assert plan["summary"]["totalBuys"] <= (budget if mode == "new_money" else plan["summary"]["totalSells"])


def by_ticker(plan):
    return {r["ticker"]: r for r in plan["results"]}, {r["ticker"]: r for r in plan["whole"]["results"]}


def test_multi_currency_rebalance_in_usd_with_whole_shares():
    # Reporting USD; rates CAD per unit: USD 1.40, EUR 1.50, GBP 1.75.
    #   X 10 EUR @ 84 = 840 EUR x (1.50/1.40) = 900 USD;  Y 20 CAD @ 35 = 700 CAD / 1.40 = 500 USD
    #   Z 4 GBP @ 50 = 200 GBP x (1.75/1.40 = 1.25) = 250 USD;  W 5 USD @ 70 = 350 USD.  Total 2,000.
    # Targets 25% = 500 each: X sells 400 USD = 373.33 EUR = 4.444 sh; Y holds; Z buys 250 USD
    # = 200 GBP = 4 sh; W buys 150 USD = 2.142857 sh. Buys 400 = sells 400.
    # Whole shares: X sells 4 (336 EUR = 360 USD of proceeds). Z 4 (250) + W 2 (140) = 390 > 360,
    # so one share comes off the largest buy (Z -> 3, 187.50): 327.50 <= 360. Neither Z (62.50)
    # nor W (70) fits in the 32.50 left. Cash left 32.50.
    positions = [pos("X", 10, 84, 25, "EUR"), pos("Y", 20, 35, 25, "CAD"), pos("Z", 4, 50, 25, "GBP"), pos("W", 5, 70, 25, "USD")]
    for name, plan in both(positions, "rebalance", 0):
        check_invariants(plan, "rebalance", 0)
        r, w = by_ticker(plan)
        assert near(plan["summary"]["totalCurrent"], 2000), name
        assert [near(r[t]["currentValue"], v) for t, v in (("X", 900), ("Y", 500), ("Z", 250), ("W", 350))] == [True] * 4, name
        assert near(r["X"]["fxToReporting"], 1.5 / 1.4) and near(r["Z"]["fxToReporting"], 1.25)
        assert [r[t]["action"] for t in "XYZW"] == ["Sell", "Hold", "Buy", "Buy"], name
        assert near(r["X"]["tradeValue"], -400) and near(r["X"]["tradeValueLocal"], -400 * 1.4 / 1.5)
        assert near(r["X"]["tradeShares"], -400 * 1.4 / 1.5 / 84)
        assert near(r["Z"]["tradeValueLocal"], 200) and near(r["Z"]["tradeShares"], 4)
        assert near(r["W"]["tradeShares"], 150 / 70)
        assert near(plan["summary"]["totalBuys"], 400) and near(plan["summary"]["totalSells"], 400) and near(plan["summary"]["cashLeft"], 0)
        assert [w[t]["wholeShares"] for t in "XYZW"] == [-4, 0, 3, 2], name
        assert near(w["X"]["wholeTradeValueLocal"], -336) and near(w["X"]["wholeTradeValue"], -360)
        assert near(w["Z"]["wholeTradeValue"], 187.5) and near(w["Z"]["wholeTradeValueLocal"], 150)
        assert near(plan["whole"]["totalBuys"], 327.5) and near(plan["whole"]["totalSells"], 360) and near(plan["whole"]["cashLeft"], 32.5)
        assert not plan["warnings"]


def test_new_money_whole_shares_with_non_integer_prices():
    # A 10 @ 33.33 = 333.30, B 0 @ 47.10, 50/50, budget 500: pool 833.30, targets 416.65.
    # A buys 83.35 (2.50075 sh), B buys 416.65 (8.846 sh): 500 = budget, so no scaling.
    # Whole: A 2 (66.66) + B 8 (376.80) = 443.46, 56.54 left. Shortfalls: A 416.65 - 399.96 = 16.69,
    # B 416.65 - 376.80 = 39.85 -> B 9 (423.90). Buys 490.56, 9.44 left (< both prices).
    for name, plan in both([pos("A", 10, 33.33, 50), pos("B", 0, 47.10, 50)], "new_money", 500):
        check_invariants(plan, "new_money", 500)
        r, w = by_ticker(plan)
        assert near(r["A"]["tradeValue"], 83.35, 1e-9) and near(r["B"]["tradeValue"], 416.65, 1e-9), name
        assert near(r["A"]["tradeShares"], 83.35 / 33.33) and near(r["B"]["tradeShares"], 416.65 / 47.10)
        assert near(plan["summary"]["totalBuys"], 500) and not plan["warnings"]
        assert (w["A"]["wholeShares"], w["B"]["wholeShares"]) == (2, 9), name
        assert near(plan["whole"]["totalBuys"], 490.56) and near(plan["whole"]["cashLeft"], 9.44)


def test_sell_only_rebalance_whole_and_fractional():
    # Whole shares: A 20 @ 10 = 200 (target 25%), B 1 @ 200 (target 75%); total 400.
    # A sells 100 (10 sh), B buys 100 = 0.5 sh -> 0 whole shares, and B's 200 price does not fit
    # in the 100 of proceeds: the whole-share plan only sells, 100 left as cash.
    for name, plan in both([pos("A", 20, 10, 25), pos("B", 1, 200, 75)], "rebalance", 0):
        check_invariants(plan, "rebalance", 0)
        r, w = by_ticker(plan)
        assert near(r["A"]["tradeShares"], -10) and near(r["B"]["tradeShares"], 0.5), name
        assert (w["A"]["wholeAction"], w["A"]["wholeShares"], w["B"]["wholeAction"]) == ("Sell", -10, "Hold"), name
        assert near(plan["whole"]["totalBuys"], 0) and near(plan["whole"]["totalSells"], 100) and near(plan["whole"]["cashLeft"], 100)
    # Fractional: pool 10,000, hold band 0.01% = 1.00. A 2,003 vs 2,000 target sells 3; B-E each
    # 0.75 under target (inside the band) hold. Sells 3, buys 0, 3 of proceeds not reinvested.
    positions = [pos("A", 1, 2003, 20)] + [pos(t, 1, 1999.25, 20) for t in "BCDE"]
    for name, plan in both(positions, "rebalance", 0):
        check_invariants(plan, "rebalance", 0)
        assert [r["action"] for r in plan["results"]] == ["Sell", "Hold", "Hold", "Hold", "Hold"], name
        assert near(plan["summary"]["totalSells"], 3) and plan["summary"]["totalBuys"] == 0 and near(plan["summary"]["cashLeft"], 3)
        assert not plan["warnings"]
        assert plan["whole"]["results"][0]["wholeShares"] == 0, "3/2003 of a share rounds down to none"


def test_single_asset():
    # New Money: 10 @ 333.33 = 3,333.30 + 1,000 -> buy 1,000 = 3.00003 sh; whole 3 = 999.99, 0.01 left.
    for name, plan in both([pos("A", 10, 333.33, 100)], "new_money", 1000):
        check_invariants(plan, "new_money", 1000)
        assert plan["results"][0]["action"] == "Buy" and near(plan["results"][0]["tradeShares"], 1000 / 333.33), name
        assert plan["whole"]["results"][0]["wholeShares"] == 3 and near(plan["whole"]["cashLeft"], 0.01)
    # Rebalance: already 100% -> hold, nothing traded, no warnings.
    for name, plan in both([pos("A", 10, 333.33, 100)], "rebalance", 0):
        check_invariants(plan, "rebalance", 0)
        assert plan["results"][0]["action"] == "Hold" and plan["summary"]["totalBuys"] == plan["summary"]["totalSells"] == 0, name
        assert not plan["warnings"]


def test_cash_only_portfolio():
    # No holdings yet: New Money invests the budget at target: A 600 = 12 sh @ 50, B 400 = 20 sh @ 20.
    for name, plan in both([pos("A", 0, 50, 60), pos("B", 0, 20, 40)], "new_money", 1000):
        check_invariants(plan, "new_money", 1000)
        r, w = by_ticker(plan)
        assert near(r["A"]["tradeShares"], 12) and near(r["B"]["tradeShares"], 20), name
        assert (w["A"]["wholeShares"], w["B"]["wholeShares"]) == (12, 20) and near(plan["whole"]["cashLeft"], 0)
    # Rebalance has nothing to sell: both refuse with the same message.
    for name, plan in both([pos("A", 0, 50, 60), pos("B", 0, 20, 40)], "rebalance", 0):
        assert plan == {"error": "Portfolio value must be greater than 0."}, name


def test_zero_target_holding():
    # Rebalance: A 10 @ 100 = 1,000 (target 0%), B 10 @ 50 = 500 (target 100%), total 1,500.
    # A sells everything (10 sh); B buys 1,000 = 20 sh, ending with 30.
    for name, plan in both([pos("A", 10, 100, 0), pos("B", 10, 50, 100)], "rebalance", 0):
        check_invariants(plan, "rebalance", 0)
        r, w = by_ticker(plan)
        assert near(r["A"]["tradeShares"], -10) and near(r["A"]["postTradeShares"], 0), name
        assert near(r["B"]["tradeShares"], 20) and near(r["B"]["postTradeShares"], 30)
        assert (w["A"]["wholeShares"], w["B"]["wholeShares"]) == (-10, 20)
    # New Money 500: pool 2,000; A is never sold (Hold); B needs 1,500, scaled to 500 = 10 sh
    # (scaled down by 1 - 500/1500 = 66.7%).
    for name, plan in both([pos("A", 10, 100, 0), pos("B", 10, 50, 100)], "new_money", 500):
        check_invariants(plan, "new_money", 500)
        r, _ = by_ticker(plan)
        assert r["A"]["action"] == "Hold" and r["A"]["tradeValue"] == 0 and r["A"]["postTradeShares"] == 10, name
        assert near(r["B"]["tradeShares"], 10) and any("scaled down by 66.7%" in x for x in plan["warnings"])


def test_fractional_holding_sold_in_whole_shares_never_oversells_or_overspends():
    # A 10.5 @ 10 = 105 (target 0%), B 0 @ 5 (target 100%). Fractional: sell 10.5, buy 21.
    # Whole: sell 10 (floor; 0.5 share stays) = 100 of proceeds; B 21 = 105 > 100 -> 20 = 100. Cash 0.
    for name, plan in both([pos("A", 10.5, 10, 0), pos("B", 0, 5, 100)], "rebalance", 0):
        check_invariants(plan, "rebalance", 0)
        _, w = by_ticker(plan)
        assert (w["A"]["wholeShares"], w["B"]["wholeShares"]) == (-10, 20), name
        assert near(plan["whole"]["cashLeft"], 0) and near(w["A"]["wholePostTradeShares"], 0.5)


def whole_result(plan):
    return [r["wholeShares"] for r in plan["whole"]["results"]], plan["whole"]["totalBuys"], plan["whole"]["totalSells"], plan["whole"]["cashLeft"]


# Whole shares, step by step by hand. Before 2026-12 both programs stopped after 100,000 one-share steps.
WHOLE_BY_HAND = [
    # 10 @ 4,000 = 40,000. X keeps 62.5% = 25,000 and sells 15,000 = 3.75 -> 3 shares = 12,000. PENNY's
    # 15,000 = 750,000 shares @ 0.02 must come down to 12,000 = 600,000 (150,000 one-share steps).
    ("a cheap buy next to an expensive sell", [pos("X", 10, 4000, 62.5), pos("PENNY", 0, 0.02, 37.5)], "rebalance", 0, [-3, 600000], 12000, 12000, 0),
    # 1,490,000 + 290,000 = 1,780,000. BRKA sells 600,000 = 0.805 -> 0 shares, so nothing pays for
    # VTI's 534 shares and LOWP's 111,250 (111,784 one-share steps).
    ("no whole share can be sold", [pos("BRKA", 2, 745000, 50), pos("VTI", 1000, 290, 25), pos("LOWP", 0, 4, 25)], "rebalance", 0, [0, 0, 0], 0, 0, 0),
    ("the same with fewer steps", [pos("BRKA", 2, 745000, 50), pos("VTI", 1000, 290, 25), pos("LOWP", 0, 40, 25)], "rebalance", 0, [0, 0, 0], 0, 0, 0),
    # 375 each = 1.5 -> 1 share each; 250 is left and one more share costs exactly 250. Equal shortfalls: the first row.
    ("the last share fits exactly", [pos("A", 0, 250, 50), pos("B", 0, 250, 50)], "new_money", 750, [2, 1], 750, 0, 0),
    # X 500 = 5.26 -> 5 (475), Y 500 = 9.09 -> 9 (495); 30 left. X is 25 short but costs 95, Y 5 short but 55.
    ("nothing that is short fits", [pos("X", 0, 95, 50), pos("Y", 0, 55, 50)], "new_money", 1000, [5, 9], 970, 0, 30),
    # Reporting USD, W in CAD at 1/1.40: 42 CAD = 30 USD. V 500 = 7.14 -> 7 (490); W 500 = 16.67 -> 16 (480).
    # 30 left: V is 10 short but costs 70, W is 20 short and costs exactly 30.
    ("an exact fit after conversion", [pos("V", 0, 70, 50), pos("W", 0, 42, 50, "CAD")], "new_money", 1000, [7, 17], 1000, 0, 0),
    # 352,450 x 280.85 = 98,985,582.50 exactly.
    ("an exact fit of a very large budget", [pos("A", 0, 280.85, 100)], "new_money", 98985582.5, [352450], 98985582.5, 0, 0),
    # Pool 1,010,000: BIG and PENNY want 505,000 each, scaled to 500,000. BIG 0.67 -> 0 shares, PENNY
    # 25,000,000. Of the 500,000 left BIG's 745,000 does not fit; PENNY is 5,000 short = 250,000 more shares.
    ("a long top-up", [pos("OLD", 100, 100, 0), pos("BIG", 0, 745000, 50), pos("PENNY", 0, 0.02, 50)], "new_money", 1000000, [0, 0, 25250000], 505000, 0, 495000),
]


@pytest.mark.parametrize("name,positions,mode,budget,shares,buys,sells,cash", WHOLE_BY_HAND, ids=[c[0] for c in WHOLE_BY_HAND])
def test_whole_shares_by_hand(name, positions, mode, budget, shares, buys, sells, cash):
    for engine, plan in both(positions, mode, budget):
        got = whole_result(plan)
        assert got[0] == shares, engine
        assert all(near(a, b, 1e-6) for a, b in zip(got[1:], (buys, sells, cash))), (engine, got)


def exact_whole_shares(positions, mode, budget, reporting="USD"):
    """The rule as it is written, one share at a time, in exact fractions: independent of both engines."""
    f = lambda x: Fraction(str(x))  # noqa: E731 - the decimal number itself, not its binary neighbour
    unit = [f(p["price"]) * f(CAD_PER[p["currencyKey"]]) / f(CAD_PER[reporting]) for p in positions]
    held = [f(p["shares"]) for p in positions]
    value = [h * u for h, u in zip(held, unit)]
    weight = sum(f(p["targetWeight"]) for p in positions)
    pool = sum(value) + (f(budget) if mode == "new_money" else 0)
    target = [f(p["targetWeight"]) / weight * pool for p in positions]
    trade = [t - v for t, v in zip(target, value)]
    trade = [Fraction(0) if abs(d) <= pool / 10000 and not (mode == "new_money" and d <= 0) else d for d in trade]
    if mode == "new_money":
        trade = [max(d, Fraction(0)) for d in trade]
    buys, sells = sum(d for d in trade if d > 0), -sum(d for d in trade if d < 0)
    cap = f(budget) if mode == "new_money" else sells
    if buys > cap:
        trade = [d * cap / buys if d > 0 else d for d in trade]
    buyer = [d > 0 for d in trade]
    n = [math.floor(d / u) if d > 0 else -min(math.floor(-d / u), math.floor(h)) for d, u, h in zip(trade, unit, held)]
    cash = f(budget) if mode == "new_money" else sum(-k * u for k, u in zip(n, unit) if k < 0)
    spent = sum(k * u for k, u in zip(n, unit) if k > 0)
    largest = [(-k * u, i) for i, (k, u) in enumerate(zip(n, unit)) if k > 0]
    heapq.heapify(largest)
    while spent > cash:  # one share off the largest buy, the first row if equal
        _, i = heapq.heappop(largest)
        n[i] -= 1
        spent -= unit[i]
        if n[i]:
            heapq.heappush(largest, (-n[i] * unit[i], i))
    short = [(-(target[i] - value[i] - max(n[i], 0) * unit[i]), i) for i in range(len(n)) if buyer[i]]
    heapq.heapify(short)
    while short:  # one share more of the holding furthest below its target, while one fits
        gap, i = heapq.heappop(short)
        if gap >= 0 or unit[i] > cash - spent:
            continue  # at its target, or it will not fit again: cash only gets less
        n[i] += 1
        spent += unit[i]
        heapq.heappush(short, (gap + unit[i], i))
    return n, spent, cash - spent


def test_whole_shares_match_the_written_rule_in_exact_arithmetic():
    rng = random.Random(20261225)
    cases = []
    while len(cases) < 240:
        rows = [pos(f"T{i}", rng.choice([0, 0, 3, 12.5, 40, 305, 1000]), rng.choice([round(rng.uniform(0.02, 1), 2), round(rng.uniform(1, 60), 2), round(rng.uniform(60, 6000), 2)]),
                    rng.choice([0, 1, 2, 5, 10, 30, 62.5]), rng.choice(["USD", "USD", "CAD", "EUR"])) for i in range(rng.randint(1, 8))]
        mode = rng.choice(["new_money", "rebalance"])
        if sum(r["targetWeight"] for r in rows) and (mode == "new_money" or any(r["shares"] for r in rows)):
            cases.append((rows, mode, rng.choice([750, 3000, 12345.67, 25000])))
    payload = [{"op": "whole", "positions": [{**p, "rowIndex": i} for i, p in enumerate(rows)], "fxToUsd": CAD_PER, "reportingKey": "USD", "mode": mode, "budget": budget} for rows, mode, budget in cases]
    trimmed = topped = 0
    for (rows, mode, budget), js in zip(cases, run_js("rebalancer-extras", payload), strict=True):
        enriched = [{**p, "rowIndex": i, "currencyLabel": p["currencyKey"], "fxToReporting": CAD_PER[p["currencyKey"]] / CAD_PER["USD"],
                     "currentValue": p["shares"] * p["price"] * (CAD_PER[p["currencyKey"]] / CAD_PER["USD"])} for i, p in enumerate(rows)]
        summary, results, _ = core.calculate_rebalance_plan(enriched, mode, budget)
        desktop = core.apply_whole_shares(summary, results)
        shares, spent, left = exact_whole_shares(rows, mode, budget)
        for engine, whole in (("web", js["whole"]), ("desktop", desktop)):
            got = [r["wholeShares"] for r in whole["results"]]
            assert got == shares, (engine, mode, budget, rows)
            assert near(whole["totalBuys"], float(spent), 1e-6) and near(whole["cashLeft"], float(left), 1e-6), engine
        floored = [math.floor(r["tradeShares"] + 1e-9) if r["action"] == "Buy" else 0 for r in results]
        trimmed += any(n < k for n, k in zip(shares, floored))
        topped += any(n > k for n, k in zip(shares, floored))
    assert trimmed > 40 and topped > 40, (trimmed, topped)


def test_extreme_price_spreads_keep_the_budget_and_finish_at_once():
    """Prices from a hundredth of a cent to a million: far too many one-share steps to follow one by one."""
    rng = random.Random(777001)
    price = lambda: round(10 ** rng.uniform(-4, 6), 4)  # noqa: E731
    cases = []
    for k in range(120):
        rows = [pos(f"T{i}", rng.choice([0, 1, 2, 10.5, 100, 5000]), price(), rng.choice([0, 1, 5, 10, 40]), rng.choice(["USD", "CAD", "GBP"])) for i in range(rng.randint(2, 50 if k % 10 == 0 else 6))]
        rows[0].update(shares=rng.choice([1, 2, 7]), targetWeight=rng.choice([1, 20]))
        cases.append((rows, "rebalance" if k % 2 else "new_money", rng.choice([5000, 1e6, 2.5e8])))
    payload = [{"op": "whole", "positions": [{**p, "rowIndex": i} for i, p in enumerate(rows)], "fxToUsd": CAD_PER, "reportingKey": "USD", "mode": mode, "budget": budget} for rows, mode, budget in cases]
    started = time.perf_counter()
    web = run_js("rebalancer-extras", payload)
    assert time.perf_counter() - started < 20
    for (rows, mode, budget), js in zip(cases, web, strict=True):
        enriched = [{**p, "rowIndex": i, "currencyLabel": p["currencyKey"], "fxToReporting": CAD_PER[p["currencyKey"]] / CAD_PER["USD"],
                     "currentValue": p["shares"] * p["price"] * (CAD_PER[p["currencyKey"]] / CAD_PER["USD"])} for i, p in enumerate(rows)]
        summary, results, _ = core.calculate_rebalance_plan(enriched, mode, budget)
        started = time.perf_counter()
        desktop = core.apply_whole_shares(summary, results)
        assert time.perf_counter() - started < 5
        assert [r["wholeShares"] for r in js["whole"]["results"]] == [r["wholeShares"] for r in desktop["results"]]
        unit = [Fraction(p["price"]) * Fraction(CAD_PER[p["currencyKey"]] / CAD_PER["USD"]) for p in rows]
        n = [int(r["wholeShares"]) for r in desktop["results"]]
        cash = Fraction(budget) if mode == "new_money" else sum(-k * u for k, u in zip(n, unit) if k < 0)
        spent = sum(k * u for k, u in zip(n, unit) if k > 0)
        for whole in (js["whole"], desktop):
            check_whole_cash(whole, mode, budget)
        slack = Fraction(1, 10**6)  # only for what is still short of a target, never for the cash
        assert all(-k <= math.floor(p["shares"]) for k, p in zip(n, rows)), "never sells more than is held"
        assert all(k == 0 or r["action"] == ("Buy" if k > 0 else "Sell") for k, r in zip(n, results))
        for k, u, r in zip(n, unit, results):  # nothing that is still short of its target fits in what is left
            if r["action"] == "Buy" and Fraction(r["targetValue"]) - Fraction(r["currentValue"]) - k * u > slack:
                assert u > cash - spent - slack, (mode, budget, r["ticker"])


# (name, positions, mode, budget, whole shares, exact cost, exact cash left): all by hand, in cents.
CASH_BY_HAND = [
    # 50,000,000,000 each. 0.49 x 102,040,816,326 = 49,999,999,999.74 and 0.70 x 71,428,571,428 = 49,999,999,999.60
    # leave 0.66. T1 is 0.40 below its target but costs 0.70; T0 is 0.26 below and costs 0.49: one more T0.
    # Both programs used to buy one more T1 as well: 100,000,000,000.04, four cents that are not there.
    ("the review's case", [pos("T0", 0, 0.49, 50), pos("T1", 0, 0.70, 50)], "new_money", 100000000000.0, [102040816327, 71428571428], "99999999999.83", "0.17"),
    # 0.49 x 204,081,632,653 = 99,999,999,999.97: an exact fit, and one cent less.
    ("an exact fit", [pos("A", 0, 0.49, 100)], "new_money", 99999999999.97, [204081632653], "99999999999.97", "0"),
    ("one cent short", [pos("A", 0, 0.49, 100)], "new_money", 99999999999.96, [204081632652], "99999999999.48", "0.48"),
    ("one cent short, an ordinary amount", [pos("A", 0, 250, 50), pos("B", 0, 250, 50)], "new_money", 749.99, [1, 1], "500", "249.99"),
    # 99.99 x 100,000,000,000 = 9,999,000,000,000.00.
    ("one cent short of a very large amount", [pos("A", 0, 99.99, 100)], "new_money", 9998999999999.99, [99999999999], "9998999999900.01", "99.98"),
    # 0.0007 x 1,285,714,285,714,286 = 900,000,000,000.0002, a hundredth of a cent more than there is: less than the
    # margin a converted price would have here. A price in the reporting currency has none.
    ("no margin in the reporting currency", [pos("A", 0, 0.0007, 100)], "new_money", 900000000000.0001, [1285714285714285], "899999999999.9995", "0.0006"),
    # 7.77 / 0.0003 = 25,900 exactly; a hundredth of a cent less buys one share less.
    ("prices below a cent", [pos("A", 0, 0.0003, 100)], "new_money", 7.77, [25900], "7.77", "0"),
    ("prices below a cent, just short", [pos("A", 0, 0.0003, 100)], "new_money", 7.7699, [25899], "7.7697", "0.0002"),
    # Sales of 1,000,000 x 49,999.99 = 49,999,990,000 pay for 0.07 x 714,285,571,428 = 49,999,989,999.96.
    ("sales pay for a cheap share", [pos("X", 1000000, 49999.99, 0), pos("Y", 0, 0.07, 100)], "rebalance", 0, [-1000000, 714285571428], "49999989999.96", "0.04"),
    # 10.9999999999 shares are not 11: ten are sold, 100.00, for 20 of Y.
    ("a share that is not fully held", [pos("X", 10.9999999999, 10, 0), pos("Y", 0, 5, 100)], "rebalance", 0, [-10, 20], "100", "0"),
]


@pytest.mark.parametrize("name,positions,mode,budget,shares,cost,left", CASH_BY_HAND, ids=[c[0] for c in CASH_BY_HAND])
def test_whole_shares_are_paid_for_to_the_last_cent(name, positions, mode, budget, shares, cost, left):
    unit = [Fraction(repr(p["price"])) for p in positions]
    assert sum(n * u for n, u in zip(shares, unit) if n > 0) == Fraction(cost), "the case itself"
    for engine, plan in both(positions, mode, budget):
        got = whole_result(plan)
        assert got[0] == shares, engine
        assert (got[1], got[3]) == (float(cost), float(left)), engine
        check_invariants(plan, mode, budget)


def big_cases(rng, count, budgets, currencies):
    out = []
    while len(out) < count:
        mode = rng.choice(["new_money", "rebalance"])
        budget = round(10 ** rng.uniform(*budgets), 2)
        rows = [pos(f"T{i}", 0, rng.choice([round(rng.uniform(0.01, 1), 2), round(rng.uniform(1, 90), 2), round(rng.uniform(0.01, 90), 4), round(rng.uniform(90, 700000), 2)]),
                    rng.choice([1, 5, 10, 33.3, 40]), rng.choice(currencies)) for i in range(rng.randint(1, 7))]
        if mode == "rebalance":  # one large holding to sell for the others
            rows[0].update(shares=math.floor(budget / rows[0]["price"] / 1.8), targetWeight=rng.choice([0, 1]))
        if sum(r["targetWeight"] for r in rows) and (mode == "new_money" or rows[0]["shares"]):
            out.append((rows, mode, budget))
    return out


@pytest.mark.parametrize("label,budgets,currencies", [
    ("ordinary", (2, 6), ["USD"]), ("large", (6, 10), ["USD"]), ("up to the limit", (10, 12.6), ["USD"]), ("large, converted", (6, 12.6), ["USD", "CAD", "EUR", "GBP"])])
def test_no_amount_is_too_large_to_be_paid_for(label, budgets, currencies):
    """Random plans up to the largest amounts accepted: exact cash, no share sold that is not held, the same on
    both platforms, and the plan of the written rule in exact fractions."""
    cases = big_cases(random.Random(f"P02-R1 {label}"), 150, budgets, currencies)
    payload = [{"op": "whole", "positions": [{**p, "rowIndex": i} for i, p in enumerate(rows)], "fxToUsd": CAD_PER, "reportingKey": "USD", "mode": mode, "budget": budget} for rows, mode, budget in cases]
    same = 0
    for (rows, mode, budget), js in zip(cases, run_js("rebalancer-extras", payload), strict=True):
        rate = lambda code: CAD_PER[code] / CAD_PER["USD"]  # noqa: E731
        enriched = [{**p, "rowIndex": i, "currencyLabel": p["currencyKey"], "fxToReporting": rate(p["currencyKey"]), "currentValue": p["shares"] * p["price"] * rate(p["currencyKey"])} for i, p in enumerate(rows)]
        summary, results, _ = core.calculate_rebalance_plan(enriched, mode, budget)
        desktop = core.apply_whole_shares(summary, results)
        counts = [r["wholeShares"] for r in desktop["results"]]
        assert [r["wholeShares"] for r in js["whole"]["results"]] == counts
        for plan, whole in ((js["plan"], js["whole"]), ({"summary": summary, "results": results}, desktop)):
            check_fractional_cash(plan, mode, budget)
            check_whole_cash(whole, mode, budget)
        assert all(-n <= p["shares"] for n, p in zip(counts, rows))
        assert (js["whole"]["totalBuys"], js["whole"]["totalSells"], js["whole"]["cashLeft"]) == (desktop["totalBuys"], desktop["totalSells"], desktop["cashLeft"])
        written = exact_whole_shares(rows, mode, budget)[0]
        # Of hundreds of millions of shares to sell, the fractional count can round to just under a whole one:
        # the last share is then kept (less is sold, never more), and what it would have paid for is not bought.
        kept = any(n < 0 and n == m + 1 for n, m in zip(counts, written))
        assert counts == written or (kept and mode == "rebalance"), (mode, budget, rows, counts, written)
        same += counts == written
    assert same >= len(cases) - 2, f"{len(cases) - same} of {len(cases)} differ from the written rule"


def test_very_large_plans_end():
    """With an allowance for the cash, one more share "fitted" that then had to go again, for ever."""
    for rows, budget in (([pos("A", 305, 0.01, 33.3), pos("B", 1, 26.53, 10), pos("C", 542975004, 61.29, 33.3), pos("D", 1, 805.31, 0)], 99836814065.08),
                         ([pos("A", 27223206455, 71.9157, 1), pos("B", 1, 0.62, 0), pos("C", 0, 83.6, 0), pos("D", 2879082277168, 0.68, 10)], 5873327845424.39)):
        shares, spent, left = exact_whole_shares(rows, "new_money", budget)
        for name, plan in both(rows, "new_money", budget):
            assert whole_result(plan) == (shares, float(spent), 0, float(left)), name
            check_invariants(plan, "new_money", budget)


def test_a_fractional_plan_spends_no_more_than_the_budget_either():
    # A is 50.00 above its target of 0, so B needs the budget and 50.00 more. At a hundred billion the
    # rounding allowed used to be 100.00: the plan bought for 100,000,000,050 and said nothing was left.
    for name, plan in both([pos("A", 50, 1, 0), pos("B", 0, 1, 100)], "new_money", 100000000000.0):
        assert plan["summary"]["totalBuys"] == 100000000000.0 and plan["summary"]["cashLeft"] == 0, name
        assert plan["warnings"] == ["Buy recommendations scaled down by 0.0% to stay within the new-money budget of $100,000,000,000.00 "
                                    "(raw need was $100,000,000,050.00; scaled to $100,000,000,000.00)."], name
        check_invariants(plan, "new_money", 100000000000.0)
    # The same below a cent: 0.005 too much of an ordinary budget, without a warning as before.
    for name, plan in both([pos("A", 0.005, 1, 0), pos("B", 0, 1, 100)], "new_money", 7000000.0):
        assert plan["summary"]["totalBuys"] <= 7000000.0 and not plan["warnings"], name
        check_invariants(plan, "new_money", 7000000.0)
    # Sales: X gives 60,000,000,000; Y needs that and the 40.00 that Z, inside the hold band, does not sell.
    rows = [pos("X", 60000000000, 1, 0), pos("Z", 40000000040, 1, 40000000000), pos("Y", 0, 1, 60000000040)]
    for name, plan in both(rows, "rebalance", 0):
        assert plan["summary"]["totalBuys"] <= plan["summary"]["totalSells"] == 60000000000.0, name
        check_invariants(plan, "rebalance", 0)


def test_amounts_without_exact_cents_are_refused():
    """A program keeps 15 digits of any amount: cents are exact below 10,000,000,000,000 and not above."""
    message = "Amounts of 10,000,000,000,000 or more cannot be calculated to the cent. Check the shares, prices, exchange rates and budget, or report in another currency."
    for positions, mode, budget in (([pos("A", 0, 100, 100)], "new_money", 1e13), ([pos("A", 1e11, 60, 50), pos("B", 1e11, 60, 50)], "rebalance", 0),
                                    ([pos("A", 1, 100, 100)], "new_money", 1e300), ([pos("A", 1e300, 1e300, 100)], "rebalance", 0)):
        assert [plan for _, plan in both(positions, mode, budget)] == [{"error": message}] * 2, (mode, budget)
    for name, plan in both([pos("A", 0, 100, 100)], "new_money", 9999999999999.99):
        assert whole_result(plan) == ([99999999999], 9999999999900.0, 0, 99.99), name


PARITY_CASES = [
    ([pos("X", 10, 84, 25, "EUR"), pos("Y", 20, 35, 25, "CAD"), pos("Z", 4, 50, 25, "GBP"), pos("W", 5, 70, 25, "USD")], "rebalance", 0, "USD"),
    ([pos("X", 10, 84, 25, "EUR"), pos("Y", 20, 35, 25, "CAD"), pos("Z", 4, 50, 25, "GBP"), pos("W", 5, 70, 25, "USD")], "new_money", 750, "CAD"),
    ([pos("A", 10, 33.33, 50), pos("B", 0, 47.10, 50)], "new_money", 500, "USD"),
    ([pos("A", 20, 10, 25), pos("B", 1, 200, 75)], "rebalance", 0, "USD"),
    ([pos("A", 1, 2003, 20)] + [pos(t, 1, 1999.25, 20) for t in "BCDE"], "rebalance", 0, "USD"),
    ([pos("A", 10, 333.33, 100)], "new_money", 1000, "EUR"),
    ([pos("A", 10, 333.33, 100)], "rebalance", 0, "USD"),
    ([pos("A", 0, 50, 60), pos("B", 0, 20, 40)], "new_money", 1000, "USD"),
    ([pos("A", 0, 50, 60), pos("B", 0, 20, 40)], "rebalance", 0, "USD"),
    ([pos("A", 10, 100, 0), pos("B", 10, 50, 100)], "new_money", 500, "GBP"),
    ([pos("A", 10.5, 10, 0), pos("B", 0, 5, 100)], "rebalance", 0, "USD"),
    ([pos("A", 3, 19.99, 33.3), pos("B", 7.25, 101.01, 33.3, "CAD"), pos("C", 1, 0.37, 33.4, "GBP")], "new_money", 0.5, "USD"),
]


@pytest.mark.parametrize("positions,mode,budget,reporting", PARITY_CASES)
def test_web_and_desktop_give_the_same_plan(positions, mode, budget, reporting):
    (_, web), (_, desktop) = both(positions, mode, budget, reporting)
    if "error" in desktop or "error" in web:
        assert web == desktop
        return
    check_invariants(web, mode, budget, reporting)
    check_invariants(desktop, mode, budget, reporting)
    assert web["warnings"] == desktop["warnings"]
    for key in ("totalCurrent", "pool", "totalBuys", "totalSells", "cashLeft"):
        assert math.isclose(web["summary"][key], desktop["summary"][key], rel_tol=1e-12, abs_tol=1e-9), key
    for a, b in zip(web["results"], desktop["results"], strict=True):
        assert a["action"] == b["action"]
        for key in ("currentValue", "targetWeightNorm", "targetValue", "tradeValue", "tradeValueLocal", "tradeShares", "postTradeShares"):
            assert math.isclose(a[key], b[key], rel_tol=1e-12, abs_tol=1e-9), (a["ticker"], key)
    assert [r["wholeShares"] for r in web["whole"]["results"]] == [r["wholeShares"] for r in desktop["whole"]["results"]]
    for key in ("totalBuys", "totalSells", "cashLeft"):
        assert math.isclose(web["whole"][key], desktop["whole"][key], rel_tol=1e-12, abs_tol=1e-9), key


def test_negative_shares_or_target_withhold_the_plan_in_both_apps():
    # Regression: a negative target (-10%) used to be accepted and normalized, so B (10 held)
    # was told to sell 12 shares (target value -200 vs 1,000 held), ending at -2 shares.
    def row(t, shares, target):
        return {"rowId": t, "ticker": t, "shares": shares, "targetWeight": target, "price": 100, "currency": "USD",
                "fxAvailable": True, "source": {"kind": "manual", "currencyVerified": False, "freshness": "current"}}
    sets = [[row("A", "10", "110"), row("B", "10", "-10")], [row("A", "-10", "50"), row("B", "30", "50")], [row("A", "-5", "0")]]
    cases = [{"op": "valuation", "rows": rows} for rows in sets]
    for c, web in zip(cases, run_js("rebalancer-extras", cases), strict=True):
        desktop = core.assess_valuation(c["rows"])
        assert web == desktop
        assert desktop["ready"] is False and desktop["blockedReason"].startswith("1 of ")
        assert [u["reason"] for u in desktop["unpriced"]] == ["shares and target must be numbers of 0 or more"]


def test_the_ecb_fallback_gives_canadian_dollars_per_unit():
    """The ECB states units per euro. By hand: 1 EUR = 1.25 USD = 1.75 CAD = 175 JPY, so 1 USD = 1.40 CAD,
    1 EUR = 1.75 CAD and 1 JPY = 0.01 CAD; a plan in EUR values 1 USD at 0.80."""
    from market_data.fx import latest_cad_rates

    days = {"2026-12-22": {"USD": 2, "CAD": 2, "JPY": 2}, "2026-12-23": {"USD": 1.25, "CAD": 1.75, "JPY": 175}}
    table = "\r\n".join(["KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE",
                         *(f"EXR.D.{c}.EUR.SP00.A,D,{c},EUR,SP00,A,{day},{v}" for day, row in days.items() for c, v in row.items())])
    fx = latest_cad_rates(["USD", "EUR", "JPY"], lambda url, headers: (503, "") if "bankofcanada" in url else (200, table), "2026-12-24")
    assert fx["provider"] == "European Central Bank" and {v["date"] for c, v in fx["cadPer"].items() if c != "CAD"} == {"2026-12-23"}
    assert {c: v["cadPer"] for c, v in fx["cadPer"].items()} == pytest.approx({"CAD": 1, "USD": 1.40, "EUR": 1.75, "JPY": 0.01})
    official = {c: {"cadPer": v["cadPer"], "label": f"{fx['provider']}, {v['date']}"} for c, v in fx["cadPer"].items()}
    assert core.fx_quote(official, {}, "USD", "EUR") == {"rate": pytest.approx(0.80), "kind": "official", "label": "European Central Bank, 2026-12-23"}
    assert core.fx_quote(official, {}, "CAD", "USD")["rate"] == pytest.approx(1 / 1.40)


# ------------------------------------------------------------ what is said about the funding of the trades shown
def acct(ticker, shares, price, target, account):
    return {**pos(ticker, shares, price, target), "accountType": account}


def gap_note(account, buys, sells, gap):
    return (f"{account}: recommended buys total ${buys} but same-account sells only total ${sells}. The gap of ${gap} must come from existing cash or "
            "new contributions — proceeds from other account types cannot be transferred without triggering a withdrawal/contribution event.")


NOTES_BY_HAND = [
    # 20,000 in all, 5,000 each. AAA is over by 400 (0.67 of a share), CCC by 2,000 (200 shares), BBB and DDD are short
    # by as much. In whole shares AAA is not sold; the 2,000 of CCC buy BBB 40 and DDD 160 (200 less the 40 that BBB
    # takes): the 400 for BBB no longer come from its own account.
    ("a gap that only the whole shares have", "rebalance", 0,
     [acct("AAA", 9, 600, 25, "TFSA"), acct("BBB", 460, 10, 25, "TFSA"), acct("CCC", 700, 10, 25, "RRSP"), acct("DDD", 300, 10, 25, "RRSP")],
     [0, 40, -200, 160], [], [gap_note("TFSA", "400.00", "0.00", "400.00")]),
    # 10,000: A 3,000 -> 2,000, B 2,950 -> 4,000 (1.05 shares), C 4,050 -> 4,000. One share of B costs what A gives.
    ("a gap that only the fractions have", "rebalance", 0,
     [acct("A", 300, 10, 20, "TFSA"), acct("B", 2.95, 1000, 40, "TFSA"), acct("C", 405, 10, 40, "RRSP")],
     [-100, 1, -5], [gap_note("TFSA", "1,050.00", "1,000.00", "50.00")], []),
    # 900 held and 300 new: B should get 600, there are 300, which are 4 shares of 70.
    ("the budget is less than the need", "new_money", 300, [pos("A", 9, 100, 50), pos("B", 0, 70, 50)],
     [0, 4], ["Buy recommendations scaled down by 50.0% to stay within the new-money budget of $300.00 (raw need was $600.00; scaled to $300.00)."],
     ["Buy recommendations scaled down by 53.3% to stay within the new-money budget of $300.00 (raw need was $600.00; scaled to $280.00)."]),
    # 1,000,000: S is over by 10,000 (33.3 shares), H by 90, less than the 100 at which it is sold, and B short by 10,090.
    # 33 shares of S are 9,900, which are 1,650 shares of B.
    ("the sells are less than the need", "rebalance", 0, [pos("S", 1700, 300, 50), pos("H", 10009, 10, 10), pos("B", 64985, 6, 40)],
     [-33, 0, 1650], ["Buy recommendations scaled down by 0.9% to stay within sell proceeds of $10,000.00 (raw need was $10,090.00; scaled to $10,000.00)."],
     ["Buy recommendations scaled down by 1.9% to stay within sell proceeds of $9,900.00 (raw need was $10,090.00; scaled to $9,900.00)."]),
    # Half a share of A would pay for 50 shares of B.
    ("no whole share can be sold", "rebalance", 0, [pos("A", 1.5, 1000, 50), pos("B", 50, 10, 50)], [0, 0], [],
     ["No whole share is sold (each sell is less than one share), so the $500.00 of buys cannot be funded in Rebalance mode and are shown as Hold. "
      "Use New Money mode to invest new cash."]),
    # The same ticker in two accounts: 0.4 of a share in one of them is no whole share, so only one account trades.
    ("a ticker traded in two accounts only in fractions", "new_money", 1400,
     [acct("X", 0, 1000, 50, "TFSA"), acct("X", 0.3, 1000, 50, "RRSP")],
     [1, 0], ["X is bought in multiple account types (RRSP, TFSA) — make sure each account has the cash for its part."], []),
]


@pytest.mark.parametrize("name,mode,budget,positions,shares,fractional,whole", NOTES_BY_HAND, ids=[c[0] for c in NOTES_BY_HAND])
def test_the_notes_describe_the_plan_that_is_shown(name, mode, budget, positions, shares, fractional, whole):
    for engine, plan in both(positions, mode, budget):
        assert "error" not in plan, plan
        assert [r["wholeShares"] for r in plan["whole"]["results"]] == shares, engine
        assert plan["warnings"] == fractional, engine
        assert plan["whole"]["warnings"] == whole, engine


def account_gaps(trades):
    """Accounts whose buys cost over a cent more than their own sells bring in, with the gap; exact."""
    net = {}
    for account, value in trades:
        net[account or "Unspecified"] = net.get(account or "Unspecified", 0) + value
    bought = {account or "Unspecified" for account, value in trades if value > 0}
    return {account: gap for account, gap in net.items() if account in bought and gap > CENT}


def same_notes(a, b):
    """The same text with the same amounts to a cent (JavaScript and Python print half a cent differently)."""
    amount = re.compile(r"\$([\d,]+\.\d\d)")
    numbers = lambda notes: [float(n.replace(",", "")) for note in notes for n in amount.findall(note)]  # noqa: E731
    return ([amount.sub("$", n) for n in a] == [amount.sub("$", n) for n in b]
            and all(abs(x - y) < 0.0101 for x, y in zip(numbers(a), numbers(b), strict=True)))


def test_the_account_notes_of_random_plans_are_those_of_the_plan_that_is_shown():
    rng = random.Random(777001)
    cases = []
    while len(cases) < 400:
        rows = [acct(f"T{i % 5}", rng.choice([1, 3, 12.5, 40, 305]), round(rng.choice([rng.uniform(1, 60), rng.uniform(60, 3000)]), 2), rng.choice([0, 5, 10, 30]),
                     rng.choice(["", "TFSA", "RRSP", "RESP"])) for i in range(rng.randint(2, 8))]
        if any(r["targetWeight"] for r in rows):
            cases.append((rows, rng.choice(["rebalance", "rebalance", "new_money"]), rng.choice([750, 25000])))
    payload = [{"op": "whole", "positions": [{**p, "rowIndex": i} for i, p in enumerate(rows)], "fxToUsd": {"USD": 1.0}, "reportingKey": "USD", "mode": mode, "budget": budget}
               for rows, mode, budget in cases]
    differ = 0
    for (rows, mode, budget), js in zip(cases, run_js("rebalancer-extras", payload), strict=True):
        enriched = [{**p, "rowIndex": i, "currencyLabel": "USD", "fxToReporting": 1.0, "currentValue": p["shares"] * p["price"]} for i, p in enumerate(rows)]
        summary, results, warnings = core.calculate_rebalance_plan(enriched, mode, budget)
        desktop = core.apply_whole_shares(summary, results)
        assert same_notes(js["plan"]["warnings"], warnings) and same_notes(js["whole"]["warnings"], desktop["warnings"]), (rows, mode, budget)
        if not any(r["accountType"] for r in rows):
            continue
        views = [(warnings, [(r["accountType"], exact(r["tradeValue"])) for r in results], results, "action"),
                 (desktop["warnings"], [(r["accountType"], r["wholeShares"] * exact(p["price"])) for r, p in zip(desktop["results"], rows)], desktop["results"], "wholeAction")]
        found = []
        for notes, trades, shown, action in views:
            gaps = account_gaps(trades) if mode == "rebalance" else {}
            named = {n.split(":")[0]: n for n in notes if "same-account sells" in n}
            assert set(named) == set(gaps), (rows, mode, budget, notes, gaps)
            for account, gap in gaps.items():
                assert abs(float(named[account].split("The gap of $")[1].split(" ")[0].replace(",", "")) - float(gap)) < 0.0051
            accounts = {}
            for r in shown:
                if r[action] != "Hold" and r["accountType"]:
                    accounts.setdefault(r["ticker"], set()).add(r["accountType"])
            assert {n.split(" ")[0] for n in notes if "multiple account types" in n} == {t for t, a in accounts.items() if len(a) > 1}
            found.append((set(gaps), {n for n in notes if "multiple account types" in n}))
        differ += found[0] != found[1]
    assert differ > 20, f"the two views differ in {differ} plans"


# ------------------------------------------------------------ numbers that cannot make a plan
@pytest.mark.parametrize("name,positions,mode,budget,message", [
    ("a value beyond the range", [pos("BIG", 1e308, 100, 50), pos("OK", 10, 100, 50)], "new_money", 1000, "Amounts of 10,000,000,000,000 or more"),
    ("a value that is not a number", [pos("BIG", 1e308, 1e308, 50), pos("OK", 0, 100, 50)], "rebalance", 0, "Amounts of 10,000,000,000,000 or more"),
    # Both targets divided by infinity were 0%: everything was to be sold.
    ("targets that add up beyond the range", [pos("A", 10, 100, 1e308), pos("B", 30, 100, 1e308)], "rebalance", 0, "Target weights are too large"),
    # 500 / 1e-310 is infinitely many shares.
    ("a price too small to divide by", [pos("TINY", 0, 1e-310, 50), pos("OK", 10, 100, 50)], "new_money", 1000, "TINY: the price or exchange rate is too small"),
])
def test_values_beyond_the_range_of_a_number_make_no_plan(name, positions, mode, budget, message):
    for engine, plan in both(positions, mode, budget):
        assert plan.get("error", "").startswith(message), (engine, {k: plan[k] for k in plan if k != "whole"})


def test_a_rate_too_small_to_divide_by_makes_no_plan():
    position = {**pos("TINY", 1, 100, 50), "rowIndex": 0, "currencyLabel": "USD", "fxToReporting": 1e-310, "currentValue": 1e-308}
    with pytest.raises(ValueError, match="^TINY: the price or exchange rate is too small"):
        core.calculate_rebalance_plan([position], "new_money", 1000)
    (web,) = run_js("rebalancer-extras", [{"op": "whole", "positions": [{**pos("TINY", 1, 100, 50), "rowIndex": 0}], "fxToUsd": {"USD": 1e-310, "CAD": 1.0}, "reportingKey": "CAD",
                                           "mode": "new_money", "budget": 1000}])
    assert web["error"].startswith("TINY: the price or exchange rate is too small")
