"""Pure rebalancing logic — two modes and three invariants.

No GUI imports. This module can be tested in isolation. It is kept identical to
the web app's assets/js/portfolio-rebalancer/engine.js (checked by
_tools/tests/test_engine_parity.py): same numbers, same warning text.

Whether something can be paid for is decided in exact decimal arithmetic, never with a
rounding allowance: any allowance that grows with the amount is real money for a large one.

Valuation readiness (assess_valuation) decides whether a plan may be shown at all:
every holding that matters (shares > 0 or target > 0) needs a verified price in a
confirmed currency, or a price the user explicitly supplied. Holdings with 0 shares
and a 0% target are "not valued" and never block the plan.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import Callable, Sequence

HOLD_THRESHOLD_PCT = 0.0001  # 0.01% of pool value
READINESS_SCHEMA = "md.valuation-readiness.v1"
# A number here keeps any 15 decimal digits exactly, so every cent of an amount below this and not
# of a larger one (9,999,999,999,999.99 has 15 digits).
AMOUNT_LIMIT = 1e13

_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", re.ASCII)  # the digits 0 to 9 only
# What JavaScript's trim() removes. str.strip() keeps a byte-order mark and takes some control characters.
_SPACE = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"


def _plain_sum(values) -> float:
    """Left-to-right float addition, like JavaScript's reduce. (Python 3.12+ sum() uses
    compensated summation, which can differ from the web engine in the last bit.)"""
    total = 0.0
    for v in values:
        total += v
    return total


def _exactly(value: float) -> Fraction:
    """The decimal a number is shown as (0.7, not the binary fraction nearest to it), exactly."""
    return Fraction(repr(value))


def _dollars(value: float) -> str:
    return f"${value:,.2f}"


def parse_number(value) -> float | None:
    """Same rule as engine.parseNumber: a finite plain decimal number, else None.

    Blank, whitespace, "nan", "inf", "1e999" and text are rejected rather than
    read as 0 (RB-02, RB-03).
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    text = str(value if value is not None else "").strip(_SPACE)
    if not _NUMBER.fullmatch(text):
        return None
    number = float(text)
    return number if math.isfinite(number) else None


def weight_warnings(positions: list[dict]) -> list[str]:
    """Same text as engine.weightWarnings: says when targets do not add up to 100."""
    total = _plain_sum(p["targetWeight"] for p in positions)
    if not total > 0 or abs(total - 100) < 0.005:
        return []
    return [f"Target weights add up to {total:.2f}%, not 100%; each target is divided by "
            f"{total / 100:.4f} so that they add up to 100%."]


def calculate_rebalance_plan(
    positions: list[dict],
    mode: str,
    budget: float = 0.0,
    money: Callable[[float], str] | None = None,
) -> tuple[dict, list[dict], list[str]]:
    """Compute rebalance trades.

    Returns (summary, results, warnings). `money` formats reporting-currency amounts
    in warnings (US-dollar style by default, as in the web engine's default).
    """
    money = money or _dollars
    total_current = _plain_sum(p["currentValue"] for p in positions)
    total_weight = _plain_sum(p["targetWeight"] for p in positions)

    if mode == "new_money":
        if not budget > 0:
            raise ValueError("New money budget must be greater than 0.")
        pool = total_current + budget
    else:
        pool = total_current

    if not pool > 0:
        raise ValueError("Portfolio value must be greater than 0.")
    if not total_weight > 0:
        raise ValueError("At least one target weight must be greater than 0.")
    if total_weight == math.inf:
        raise ValueError("Target weights are too large. Check the target percentages.")
    if not pool < AMOUNT_LIMIT:
        raise ValueError("Amounts of 10,000,000,000,000 or more cannot be calculated to the cent. Check the shares, "
                         "prices, exchange rates and budget, or report in another currency.")

    threshold = pool * HOLD_THRESHOLD_PCT

    results: list[dict] = []
    for p in positions:
        tw_norm = p["targetWeight"] / total_weight
        target_val = tw_norm * pool
        delta = target_val - p["currentValue"]

        if mode == "new_money" and delta <= 0:
            results.append(_hold_row(p, tw_norm, target_val))
            continue

        action = "Hold"
        if delta > threshold:
            action = "Buy"
        elif delta < -threshold:
            action = "Sell"

        if abs(delta) <= threshold:
            delta = 0.0

        tv_local = delta / p["fxToReporting"] if delta != 0 else 0.0
        t_shares = tv_local / p["price"] if delta != 0 else 0.0

        results.append({
            **_base_row(p, tw_norm, target_val),
            "tradeValue": delta,
            "tradeValueLocal": tv_local,
            "tradeShares": t_shares,
            "action": action,
            "postTradeShares": p["shares"] + t_shares,
        })
        if not math.isfinite(tv_local) or not math.isfinite(p["shares"] + t_shares):
            raise ValueError(f"{p['ticker']}: the price or exchange rate is too small to work out a number of shares. Check them.")

    buys, sells = _trade_total(results, "Buy"), _trade_total(results, "Sell")  # exact
    buys_needed, total_sells = float(buys), float(sells)
    total_buys = buys_needed

    # Invariant 1: new-money budget cap. Any excess is scaled away, however small (a holding
    # overweight by $0.009 used to leave $100.009 of buys on a $100 budget, and one overweight
    # by $50 that much on a budget of $100 billion); the warning is kept for excesses over a cent.
    if mode == "new_money" and buys > _exactly(budget):
        total_buys = _scale_buys(results, budget / buys_needed, _exactly(budget))

    # Invariant 2: rebalance self-funding. With no sell proceeds at all (every
    # overweight holding is inside the hold band) nothing can be bought (RB-01).
    if mode == "rebalance" and buys > sells:
        if total_sells > 0:
            total_buys = _scale_buys(results, total_sells / buys_needed, sells)
        else:
            _hold_buys(results)
            total_buys = 0.0

    if mode == "new_money":
        cash_left = max(0.0, budget - total_buys)
    else:
        cash_left = max(0.0, total_sells - total_buys)
    summary = {
        "totalCurrent": total_current,
        "pool": pool,
        "totalBuys": total_buys,
        "totalSells": total_sells,
        "mode": mode,
        "budget": budget if mode == "new_money" else 0.0,
        "cashLeft": cash_left,
        "buysNeeded": buys_needed,
    }
    trades = [(r["ticker"], r["accountType"], r["tradeValue"]) for r in results]
    return summary, results, _funding_warnings(summary, trades, total_buys, total_sells, money)


def _base_row(p: dict, tw_norm: float, target_val: float) -> dict:
    return {
        "rowIndex": p.get("rowIndex", 0),
        "ticker": p["ticker"],
        "currencyKey": p["currencyKey"],
        "currencyLabel": p["currencyLabel"],
        "shares": p["shares"],
        "price": p["price"],
        "currentValue": p["currentValue"],
        "targetWeightNorm": tw_norm,
        "targetValue": target_val,
        "accountType": p.get("accountType", ""),
        "fxToReporting": p["fxToReporting"],
    }


def _hold_row(p: dict, tw_norm: float, target_val: float) -> dict:
    return {
        **_base_row(p, tw_norm, target_val),
        "tradeValue": 0.0,
        "tradeValueLocal": 0.0,
        "tradeShares": 0.0,
        "action": "Hold",
        "postTradeShares": p["shares"],
    }


def _trade_total(results: list[dict], action: str) -> Fraction:
    """What the Buy (or Sell) rows add up to, exactly."""
    return sum((_exactly(abs(r["tradeValue"])) for r in results if r["action"] == action), Fraction(0))


def _set_buy(r: dict, trade_value: float) -> None:
    """Local values use the row's stored rate (no division by the scale)."""
    r["tradeValue"] = trade_value
    fx = r["fxToReporting"]
    r["tradeValueLocal"] = r["tradeValue"] / fx if fx else 0.0
    r["tradeShares"] = r["tradeValueLocal"] / r["price"] if r["price"] else 0.0
    r["postTradeShares"] = r["shares"] + r["tradeShares"]


def _scale_buys(results: list[dict], scale: float, cash: Fraction) -> float:
    """Scales every Buy down so that together they cost no more than `cash`, which they exceed.
    Scaling rounds each of them; what that leaves over comes off the largest. Returns their total."""
    buys = [r for r in results if r["action"] == "Buy"]
    for r in buys:
        _set_buy(r, r["tradeValue"] * scale)
    largest = max(buys, key=lambda r: r["tradeValue"])
    while (total := _trade_total(results, "Buy")) > cash:
        value = largest["tradeValue"]
        _set_buy(largest, min(value - float(total - cash), value * (1 - 2**-53)))  # at least the next lower number
    return float(total)


def _hold_buys(results: list[dict]) -> None:
    for r in results:
        if r["action"] == "Buy":
            r.update(action="Hold", tradeValue=0.0, tradeValueLocal=0.0, tradeShares=0.0, postTradeShares=r["shares"])


def _funding_warnings(summary: dict, trades: list[tuple], total_buys: float, total_sells: float, money: Callable[[float], str]) -> list[str]:
    """What has to be said about the funding of the trades that are shown: the fractional ones, or
    whole shares (apply_whole_shares). `summary` is the fractional plan's; trades: (ticker, account
    type, value) with value > 0 for a buy and < 0 for a sell. Same as engine.fundingWarnings."""
    mode, budget, needed = summary["mode"], summary["budget"], summary["buysNeeded"]
    warnings: list[str] = []
    if mode == "rebalance" and needed > 0 and not total_sells > 0:
        why = ("No whole share is sold (each sell is less than one share)" if summary["totalSells"] > 0
               else "No sells are needed (every overweight holding is within the 0.01% hold band)")
        warnings.append(f"{why}, so the {money(needed)} of buys cannot be funded in Rebalance mode and are "
                        f"shown as Hold. Use New Money mode to invest new cash.")
    elif needed > (budget if mode == "new_money" else summary["totalSells"]) + 0.01:
        limit = f"the new-money budget of {money(budget)}" if mode == "new_money" else f"sell proceeds of {money(total_sells)}"
        warnings.append(f"Buy recommendations scaled down by {(1 - total_buys / needed) * 100:.1f}% to stay within {limit} "
                        f"(raw need was {money(needed)}; scaled to {money(total_buys)}).")

    # Invariant 3: cross-account funding.
    if not any(account for _, account, _ in trades):
        return warnings
    if mode == "rebalance":
        sells_by: dict[str, float] = {}
        buys_by: dict[str, float] = {}
        for _, account, value in trades:
            at = account or "Unspecified"
            if value < 0:
                sells_by[at] = sells_by.get(at, 0.0) - value
            elif value > 0:
                buys_by[at] = buys_by.get(at, 0.0) + value
        for at, buy_amt in buys_by.items():
            sell_amt = sells_by.get(at, 0.0)
            if buy_amt > sell_amt + 0.01:
                warnings.append(
                    f"{at}: recommended buys total {money(buy_amt)} but same-account "
                    f"sells only total {money(sell_amt)}. The gap of "
                    f"{money(buy_amt - sell_amt)} must come from existing cash or new "
                    f"contributions — proceeds from other account types cannot be "
                    f"transferred without triggering a withdrawal/contribution event."
                )

    ticker_accts: dict[str, set[str]] = {}
    for ticker, account, value in trades:
        if value != 0 and account:
            ticker_accts.setdefault(ticker, set()).add(account)
    for ticker, accts in ticker_accts.items():
        if len(accts) > 1:
            listed = ", ".join(sorted(accts))
            if mode == "rebalance":
                warnings.append(f"{ticker} appears in multiple account types ({listed}) "
                                f"— sells from one account can’t fund buys in another.")
            else:
                warnings.append(f"{ticker} is bought in multiple account types ({listed}) "
                                f"— make sure each account has the cash for its part.")
    return warnings


def _lowest_level(low: float, high: float, ok: Callable[[float], bool]) -> float:
    """The smallest level above `low` for which ok(level) holds. It must hold for `high` and not for `low`."""
    while True:
        mid = low + (high - low) / 2
        if not low < mid < high:
            return high
        if ok(mid):
            high = mid
        else:
            low = mid


def fx_pair(code: str, reporting: str) -> str:
    """Key of a rate the user typed: reporting units per 1 unit of `code`."""
    return f"{code}>{reporting}"


def fx_quote(official: dict, typed: dict, code: str | None, reporting: str) -> dict | None:
    """The rate that values `code` in `reporting` and where it comes from, or None if there is none.

    official: {CODE: {"cadPer", "label"}} with CAD = 1, as published; never rewritten. typed:
    {"CODE>REPORTING": {"rate"}}, used for that pair only: a rate typed while reporting in one
    currency must not change a plan in another. Same rule as engine.fxQuote.
    """
    def usable(v: object) -> bool:
        return isinstance(v, (int, float)) and math.isfinite(v) and v > 0

    if not code or not reporting:
        return None
    if code == reporting:
        return {"rate": 1.0, "kind": "same", "label": "reporting currency"}
    own = typed.get(fx_pair(code, reporting)) or {}
    if usable(own.get("rate")):
        return {"rate": own["rate"], "kind": "manual", "label": "Entered by you"}
    source, target = official.get(code) or {}, official.get(reporting) or {}
    if not usable(source.get("cadPer")) or not usable(target.get("cadPer")):
        return None
    # CAD is the base, not a source; a cross rate names both of its sources unless they are the same.
    sides = [(c, v.get("label") or "") for c, v in ((code, source), (reporting, target)) if c != "CAD"]
    label = sides[0][1] if all(text == sides[0][1] for _, text in sides) else "; ".join(f"{c}: {text}" for c, text in sides)
    return {"rate": source["cadPer"] / target["cadPer"], "kind": "official", "label": label}


def apply_whole_shares(summary: dict, results: list[dict], money: Callable[[float], str] | None = None) -> dict:
    """Whole-share alternative to a fractional plan (identical to engine.applyWholeShares).

    1. Sells and buys are rounded DOWN to whole shares.
    2. If buys then cost more than the cash available (the budget in New Money,
       whole-share sell proceeds in Rebalance), one share at a time is removed from
       the largest buy until they fit.
    3. Leftover cash buys one more share at a time of the Buy row furthest below its
       target, while a share fits.

    A cheap share beside an expensive one can take millions of such steps, so most of them
    are made together, with the same result. Rules 2 and 3 always take the largest size that is
    left (what a buy is worth; how far a holding is below its target), so every step above some
    size comes before every step below it. Rule 2 goes straight to the smallest size at which the
    buys still cost too much, rule 3 to the smallest at which all its candidates still fit; steps
    of one share finish from there.

    What a share costs and what is left are exact decimals, so a share is bought only if it is
    paid for in full. The one thing not known exactly is an exchange rate, which is itself a
    rounded quotient: what is bought counts at the lowest rate that rounds to the one given and
    what is sold at the highest (2^-52 of the amount either way), so that 42 CAD at 1.40 still are
    30 USD. That is always less than one share, and less than a cent for the largest amounts
    accepted. A price in the reporting currency has no such margin.
    Returns {"results", "totalBuys", "totalSells", "cashLeft", "warnings"}. The warnings are for these
    trades: the fractional plan's have other amounts, and may be about another account.
    """
    eps = 1e-9  # of a share: 3.9999999999 shares to trade are 4
    rows = []
    for r in results:
        unit = r["price"] * r["fxToReporting"]
        whole = 0
        if r["action"] == "Buy":
            whole = math.floor(r["tradeShares"] + eps)
        elif r["action"] == "Sell":
            whole = -min(math.floor(-r["tradeShares"] + eps), math.floor(r["shares"]))
        rows.append({**r, "_unit": unit, "wholeShares": whole})

    new_money = summary["mode"] == "new_money"
    rough_cash = summary["budget"] if new_money else _plain_sum(-x["wholeShares"] * x["_unit"] for x in rows if x["wholeShares"] < 0)
    if any(x["action"] == "Buy" and not max(x["wholeShares"], rough_cash / x["_unit"]) < 2**51 for x in rows):
        raise ValueError("A price is too small to count whole shares; choose fractional shares.")

    # Exact, all in units of 1/scale: the cost of one share of each row, also at the lowest and the
    # highest rate that rounds to the row's.
    given = _exactly(summary["budget"])
    priced = []
    for x in rows:
        cost = _exactly(x["price"]) * _exactly(x["fxToReporting"])
        margin = 0 if x["fxToReporting"] == 1 else Fraction(1, 2**52)
        priced.append((cost, cost * (1 - margin), cost * (1 + margin)))
    scale = math.lcm(given.denominator, *(c.denominator for costs in priced for c in costs))
    for x, costs in zip(rows, priced):
        x["_cost"], x["_lowest"], x["_highest"] = (int(c * scale) for c in costs)

    def total(side: int, cost: str) -> int:
        return sum(x["wholeShares"] * side * x[cost] for x in rows if x["wholeShares"] * side > 0)

    cash = int(given * scale) if new_money else total(-1, "_highest")

    def left() -> int:
        return cash - total(1, "_lowest")

    close = max(eps, 2**-50 * summary["pool"])  # rounding of a target and of the value compared with it

    def largest(items: list[dict], size: Callable[[dict], float]) -> dict | None:
        return min(items, key=lambda x: (-size(x), x["rowIndex"]), default=None)

    # Rule 2.
    buys = [x for x in rows if x["wholeShares"] > 0]
    worth = lambda x: x["wholeShares"] * x["_unit"]  # noqa: E731
    if left() < 0:
        start = [x["wholeShares"] for x in buys]

        def cut_to(level: float) -> None:
            """Each buy as it is once every share is gone that was removed from a buy worth more than `level`."""
            for x, held in zip(buys, start):
                n = min(held, math.floor(level / x["_unit"]))
                while n > 0 and n * x["_unit"] > level:
                    n -= 1
                while n < held and (n + 1) * x["_unit"] <= level:
                    n += 1
                x["wholeShares"] = n

        def too_much(level: float) -> bool:
            cut_to(level)
            return left() < 0

        cut_to(_lowest_level(0.0, max(worth(x) for x in buys), too_much))
        while left() < 0:
            largest([x for x in buys if x["wholeShares"] > 0], worth)["wholeShares"] -= 1

    # Rule 3.
    short_of = lambda x, n: x["targetValue"] - (x["currentValue"] + n * x["_unit"])  # noqa: E731
    short = lambda x: short_of(x, x["wholeShares"])  # noqa: E731

    def candidates() -> list[dict]:
        room = left()
        return [x for x in rows if x["action"] == "Buy" and x["_lowest"] <= room and short(x) > close]

    while candidates():
        opened = candidates()
        start = [x["wholeShares"] for x in opened]
        most = [x["wholeShares"] + left() // x["_lowest"] + 1 for x in opened]  # one more than can fit
        widest = max(x["_lowest"] for x in opened)

        def fill_to(level: float) -> None:
            """Each candidate as it is once it is no more than `level` below its target."""
            for x, held, top in zip(opened, start, most):
                n = min(top, max(held, math.ceil((x["targetValue"] - x["currentValue"] - level) / x["_unit"])))
                while n < top and short_of(x, n) > level:
                    n += 1
                while n > held and short_of(x, n - 1) <= level:
                    n -= 1
                x["wholeShares"] = n

        def all_fit(level: float) -> bool:
            fill_to(level)
            return widest <= left()

        fill_to(close if all_fit(close) else _lowest_level(close, max(short_of(x, n) for x, n in zip(opened, start)), all_fit))
        for _ in range(len(opened) + 1):
            following = largest(candidates(), short)
            if following is None:
                break
            following["wholeShares"] += 1
    if left() < 0:
        raise ValueError("The whole-share plan would cost more than the cash available; choose fractional shares.")

    bought, sold = total(1, "_cost"), total(-1, "_cost")
    unspent = (cash if new_money else sold) - bought
    totals = {"totalBuys": bought / scale, "totalSells": sold / scale, "cashLeft": max(0, unspent) / scale}
    out = []
    for x in rows:
        unit = x.pop("_unit")
        del x["_cost"], x["_lowest"], x["_highest"]
        w = x["wholeShares"]
        out.append({
            **x,
            "wholeAction": "Buy" if w > 0 else "Sell" if w < 0 else "Hold",
            "wholeTradeValueLocal": w * x["price"],
            "wholeTradeValue": w * unit,
            "wholePostTradeShares": x["shares"] + w,
        })
    trades = [(x["ticker"], x["accountType"], x["wholeTradeValue"]) for x in out]
    return {"results": out, **totals, "warnings": _funding_warnings(summary, trades, totals["totalBuys"], totals["totalSells"], money or _dollars)}


def assess_valuation(rows: list[dict], accepted_stale: Sequence[dict] = ()) -> dict:
    """Same rules and output as engine.assessValuation (md.valuation-readiness.v1).

    accepted_stale: the "stale" list of an earlier call that the user was shown and accepted. It
    covers those prices as they were (this holding, source, date, age and price); any other older
    price is asked about again.
    """
    out = {"schema": READINESS_SCHEMA, "ready": False, "required": 0, "priced": [], "unpriced": [], "stale": [],
           "manualOverrides": [], "notValued": [], "fxMissing": [], "blockedReason": None}
    for row in rows:
        shares = parse_number(row.get("shares"))
        target = parse_number(row.get("targetWeight"))
        ref = {"rowId": row.get("rowId"), "ticker": row.get("ticker")}
        if shares == 0 and target == 0:
            out["notValued"].append({**ref, "reason": "0 shares and a 0% target: not part of the plan"})
            continue
        out["required"] += 1
        src = row.get("source") or {}
        price = parse_number(row.get("price"))
        reason = None
        # Negative shares or targets would be normalized into sells beyond the holding.
        if shares is None or target is None or shares < 0 or target < 0:
            reason = "shares and target must be numbers of 0 or more"
        elif not (price is not None and price > 0):
            reason = row.get("problem") or "no price yet"
        elif not row.get("currency"):
            reason = "quote currency unknown"
        elif src.get("kind") == "provider" and not src.get("currencyVerified"):
            reason = "the provider did not confirm the quote currency"
        elif src.get("kind") not in ("provider", "manual", "csv"):
            reason = "price source unknown"
        elif src.get("freshness") == "too_old":
            reason = f"price is too old ({src.get('tradingDate') or 'date unknown'})"
        elif not row.get("fxAvailable"):
            out["fxMissing"].append({**ref, "currency": row.get("currency")})
            reason = f"no exchange rate for {row.get('currency')}"
        if reason:
            out["unpriced"].append({**ref, "reason": reason})
            continue
        if src.get("kind") in ("manual", "csv"):
            out["manualOverrides"].append({**ref, "kind": src.get("kind")})
        if src.get("freshness") in ("stale", "unknown"):
            out["stale"].append({**ref, "tradingDate": src.get("tradingDate"), "freshness": src.get("freshness"), "missed": src.get("missed"),
                                 "provider": src.get("provider"), "price": price, "currency": row.get("currency")})
        out["priced"].append(ref)
    required = out["required"]
    unpriced = len(out["unpriced"])
    stale = len(out["stale"])
    if not required:
        out["blockedReason"] = "Add at least one holding with shares or a target weight."
    elif unpriced:
        out["blockedReason"] = (f"{unpriced} of {required} holding{'' if required == 1 else 's'} "
                                f"{'has' if unpriced == 1 else 'have'} no usable price.")
    elif not all(s in accepted_stale for s in out["stale"]):
        out["blockedReason"] = (f"{stale} price{' is' if stale == 1 else 's are'} older than the latest trading "
                                f"session. Review and accept them, or refresh.")
    out["ready"] = out["blockedReason"] is None
    return out
