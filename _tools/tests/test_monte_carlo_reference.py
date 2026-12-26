"""Monte Carlo simulator: both engines against INDEPENDENT expected values.

- a plain-integer Python port of mulberry32 + Box-Muller written from the algorithm,
  checked against the desktop generator (rng.py) and the browser generator (engine.js);
- a small reference simulator written here from the documented model (MODEL_NOTE),
  driven by that generator, checked against both engines' seeded runs;
- a five-path case with injected draws whose every number is calculated by hand below;
- a two-year case whose probability of success is a one-dimensional integral (scipy),
  checking that the seeded generator gives the right distribution end to end;
- plans that end at exactly $0 by exact fractions, and the same plans with a cent left;
- balances just above, at and just below $0 of any size, and plans whose rounding grows every
  year, against the documented model in fractions of the amounts as they were typed (P03-R1-01);
- figures that are undefined or cannot be represented, which are never shown as 0.
"""
from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNNER = Path(__file__).with_name("js_engines.mjs")
ENGINE = ROOT / "assets" / "js" / "monte-carlo" / "engine.js"
sys.path.insert(0, str(ROOT / "projects" / "monte-carlo-retirement-simulator" / "scripts"))
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required")

np = pytest.importorskip("numpy")
from monte_carlo import core as mc_core  # noqa: E402
from monte_carlo.models import SimulationInputs  # noqa: E402
from monte_carlo.rng import SeededNormal  # noqa: E402

KEYS = ("p10", "p25", "p50", "p75", "p90")


def run_js(cases: list) -> list:
    result = subprocess.run(["node", str(RUNNER)], input=json.dumps({"tool": "monte-carlo", "cases": cases}),
                            capture_output=True, text=True, encoding="utf-8", timeout=300, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def desktop_inputs(raw: dict, seed: int | None = None) -> SimulationInputs:
    return SimulationInputs(
        current_portfolio=float(raw["currentPortfolio"]), annual_contribution=float(raw["annualContribution"]),
        contribution_growth_rate=float(raw["contributionGrowth"]), years_to_retirement=int(raw["yearsToRetirement"]),
        years_in_retirement=int(raw["yearsInRetirement"]), expected_return=float(raw["expectedReturn"]),
        volatility=float(raw["volatility"]), inflation_rate=float(raw["inflation"]), annual_spending=float(raw["annualSpending"]),
        pension_income=float(raw["pensionIncome"]), simulations=int(raw["simulations"]), workbook_path=Path("unused.xlsx"),
        spending_basis=raw.get("spendingBasis", "retirement"), seed=seed,
    )


# ------------------------------------------------------------ reference generator
def reference_normal(seed: int):
    """mulberry32 (Tommy Ettinger's 32-bit generator) with plain Python integers, then the
    Box-Muller cosine branch: z = sqrt(-2 ln max(u1, 1e-12)) cos(2 pi u2)."""
    state = seed & 0xFFFFFFFF

    def uniform() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = state
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t = (t ^ (t + ((t ^ (t >> 7)) * (t | 61)))) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    def normal() -> float:
        u1 = max(uniform(), 1e-12)
        u2 = uniform()
        return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)

    return normal


def js_draws(seed: int, count: int) -> list[float]:
    script = (f"import * as E from {json.dumps(ENGINE.as_uri())};"
              f"const n = E.boxMuller(E.mulberry32({seed}));"
              f"process.stdout.write(JSON.stringify(Array.from({{length: {count}}}, () => n())));")
    result = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("seed", [0, 1, 42, 4294967295])
def test_both_generators_match_an_independent_mulberry32_box_muller(seed):
    ref = reference_normal(seed)
    expected = [ref() for _ in range(70_000)]  # crosses the desktop's 32,768-normal refill
    desktop = SeededNormal(seed)
    assert [desktop() for _ in range(70_000)] == expected
    browser = js_draws(seed, 3_000)
    assert max(abs(a - b) for a, b in zip(browser, expected)) < 1e-12


# ------------------------------------------------------------ reference simulator
def reference_simulation(raw: dict, normal) -> dict:
    """The documented model, written independently of both engines."""
    n, m, sims = raw["yearsToRetirement"], raw["yearsInRetirement"], raw["simulations"]
    mu, sd = raw["expectedReturn"] / 100, raw["volatility"] / 100
    growth, infl = raw["contributionGrowth"] / 100, raw["inflation"] / 100
    entered = raw["annualSpending"] - raw["pensionIncome"]
    first = entered * (1 + infl) ** n if raw.get("spendingBasis") == "today" else entered
    paths = np.zeros((sims, n + m + 1))
    ruin_years = []
    for s in range(sims):
        value = paths[s, 0] = raw["currentPortfolio"]
        for k in range(1, n + 1):  # year-end contribution c(1+g)^(k-1); negative floored at 0
            value = max(0.0, value * (1 + mu + sd * normal()) + raw["annualContribution"] * (1 + growth) ** (k - 1))
            paths[s, k] = value
        for k in range(1, m + 1):  # year-end withdrawal W1(1+i)^(k-1); <= 0 is ruin, then 0
            value = value * (1 + mu + sd * normal()) - first * (1 + infl) ** (k - 1)
            if value <= 0:
                ruin_years.append(k)
                break
            paths[s, n + k] = value
    at_retirement, final = paths[:, n], paths[:, -1]
    median_ret = float(np.percentile(at_retirement, 50))
    return {
        "bands": np.percentile(paths, [10, 25, 50, 75, 90], axis=0),
        "real": np.percentile(paths, [10, 25, 50, 75, 90], axis=0) / (1 + infl) ** np.arange(n + m + 1),
        "failed": len(ruin_years), "success": 100 * (sims - len(ruin_years)) / sims,
        "median_ret": median_ret, "median_final": float(np.percentile(final, 50)),
        "p10_final": float(np.percentile(final, 10)), "p90_final": float(np.percentile(final, 90)),
        "swr": first / median_ret * 100 if median_ret > 0 else None, "first": first,
        "ruin": float(np.percentile(ruin_years, 50)) if ruin_years else None,
    }


def scenarios(count: int = 20):
    rng = random.Random(20261123)
    for _ in range(count):
        yield dict(currentPortfolio=rng.choice([20000, 150000, 900000]), annualContribution=rng.choice([0, 8000, 30000]),
                   contributionGrowth=rng.choice([-3, 0, 3]), yearsToRetirement=rng.randint(1, 35), yearsInRetirement=rng.randint(1, 40),
                   expectedReturn=rng.choice([-2, 4, 7, 10]), volatility=rng.choice([0, 6, 15, 30]), inflation=rng.choice([-1, 0, 2.5, 6]),
                   annualSpending=rng.choice([30000, 70000, 150000]), pensionIncome=rng.choice([0, 10000, 25000]),
                   simulations=rng.randint(1, 200), spendingBasis=rng.choice(["retirement", "today"])), rng.randrange(2 ** 32)


def close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def test_seeded_runs_match_an_independent_reference_simulation():
    cases = list(scenarios())
    browser = run_js([{"raw": raw, "seed": seed} for raw, seed in cases])
    for (raw, seed), b in zip(cases, browser):
        assert "error" not in b, b
        ref = reference_simulation(raw, reference_normal(seed))
        d = mc_core.run_monte_carlo(desktop_inputs(raw, seed))
        s = b["summary"]
        assert d.failed_simulations == s["failedRuns"] == ref["failed"], raw
        for label, desktop, web, expected in [
            ("success", d.success_probability, s["successProbability"], ref["success"]),
            ("median at retirement", d.median_portfolio_at_retirement, s["medianRetirement"]["nominal"], ref["median_ret"]),
            ("median final", d.median_final_value, s["medianFinal"]["nominal"], ref["median_final"]),
            ("p10 final", d.p10_final_value, s["finalP10"]["nominal"], ref["p10_final"]),
            ("p90 final", d.p90_final_value, s["finalP90"]["nominal"], ref["p90_final"]),
            ("initial withdrawal rate", d.safe_withdrawal_rate, s["swr"], ref["swr"]),
            ("first-year withdrawal", d.net_withdrawal, s["netWithdrawal"], ref["first"]),
            ("median ruin year", d.median_ruin_year, s["medianRuinYear"], ref["ruin"]),
        ]:
            assert close(desktop, expected) and close(web, expected), (raw, seed, label, desktop, web, expected)
        for q, key in enumerate(KEYS):
            desktop_series = getattr(d, key)
            for year in range(len(desktop_series)):
                assert close(float(desktop_series[year]), ref["bands"][q, year]), (raw, key, year)
                assert close(b["bands"][year][key], ref["bands"][q, year]), (raw, key, year)
                assert close(b["real"][year][key], ref["real"][q, year]), (raw, key, year)
                assert close(d.real(float(desktop_series[year]), year), ref["real"][q, year]), (raw, key, year)


# ------------------------------------------------------------ hand-calculated case
# Return 0%, volatility 10% (so r = 0.10 z), inflation 10%, 2 saving years, 5 retirement
# years, $100,000 today, $5,000 contribution growing 10% (5,000 then 5,500), spending
# $40,000 less $10,000 pension = $30,000 in TODAY's dollars -> W1 = 30,000 x 1.1^2 = 36,300,
# then 39,930; 43,923; 48,315.30; 53,146.83.
HAND = dict(currentPortfolio=100000, annualContribution=5000, contributionGrowth=10, yearsToRetirement=2, yearsInRetirement=5,
            expectedReturn=0, volatility=10, inflation=10, annualSpending=40000, pensionIncome=10000, simulations=5,
            spendingBasis="today")
HAND_Z = (
    [0, 0, 0, 0, 0]          # A: 105,000; 110,500 | 74,200; 34,270; -9,653 -> ruin in year 3
    + [0, 0, 3, 0, 0, 0]     # B: 110,500 | x1.3 = 143,650 - 36,300 = 107,350; 67,420; 23,497; -24,818.30 -> ruin year 4
    + [10, 10, 0, 0, 0, 0, 0]  # C: 205,000; 415,500 | 379,200; 339,270; 295,347; 247,031.70; 193,884.87 survives
    + [-15, 0, 0]            # D: -150% -> -45,000 floored to 0; 0 + 5,500 = 5,500 | 5,500 - 36,300 -> ruin year 1
    + [0, 0, 3, 0, 0, 0]     # E: same as B -> ruin year 4
)
# Ruin years [1, 3, 4, 4]: median (3 + 4) / 2 = 3.5; success 1 of 5 = 20%.
HAND_BANDS = {
    0: [100000] * 5,
    1: [0.4 * 105000, 105000, 105000, 105000, 105000 + 0.6 * 100000],     # sorted 0, 105k x3, 205k
    2: [5500 + 0.4 * 105000, 110500, 110500, 110500, 110500 + 0.6 * 305000],  # 5.5k, 110.5k x3, 415.5k
    3: [0.4 * 74200, 74200, 107350, 107350, 107350 + 0.6 * 271850],        # 0, 74.2k, 107.35k x2, 379.2k
    7: [0, 0, 0, 0, 0.6 * 193884.87],                                     # 0 x4, 193,884.87
}


def test_hand_calculated_paths_in_both_engines():
    (b,) = run_js([{"raw": HAND, "z": HAND_Z}])
    assert "error" not in b, b
    draws = iter(HAND_Z)
    d = mc_core.run_monte_carlo(desktop_inputs(HAND), normal=lambda: next(draws))
    s = b["summary"]
    assert b["used"] == d.draws == len(HAND_Z) == 27  # ruined paths stop drawing
    assert d.failed_simulations == s["failedRuns"] == 4
    assert d.success_probability == s["successProbability"] == 20
    assert d.median_ruin_year == s["medianRuinYear"] == 3.5
    for value in (d.net_withdrawal, s["netWithdrawal"]):
        assert math.isclose(value, 36300, rel_tol=1e-12)
    assert d.net_withdrawal_entered == s["netWithdrawalEntered"] == 30000
    for value in (d.median_portfolio_at_retirement, s["medianRetirement"]["nominal"]):
        assert math.isclose(value, 110500, rel_tol=1e-12)
    assert math.isclose(s["medianRetirement"]["real"], 110500 / 1.21, rel_tol=1e-12)
    for value in (d.safe_withdrawal_rate, s["swr"]):
        assert math.isclose(value, 36300 / 110500 * 100, rel_tol=1e-12)
    assert d.median_final_value == s["medianFinal"]["nominal"] == 0
    for value in (d.p90_final_value, s["finalP90"]["nominal"]):
        assert math.isclose(value, 0.6 * 193884.87, rel_tol=1e-12)
    assert math.isclose(s["finalP90"]["real"], 0.6 * 193884.87 / 1.1 ** 7, rel_tol=1e-12)
    for year, expected in HAND_BANDS.items():
        for q, key in enumerate(KEYS):
            assert math.isclose(b["bands"][year][key], expected[q], rel_tol=1e-12, abs_tol=1e-9), (year, key)
            assert math.isclose(float(getattr(d, key)[year]), expected[q], rel_tol=1e-12, abs_tol=1e-9), (year, key)
            assert math.isclose(b["real"][year][key], expected[q] / 1.1 ** year, rel_tol=1e-12, abs_tol=1e-9), (year, key)


# ------------------------------------------------------------ distribution check
def test_seeded_success_probability_matches_the_exact_two_year_probability():
    """1 saving year, 1 retirement year, no contribution: V1 = V0 (1 + mu + s z1), floored
    at 0; failure iff V1 (1 + mu + s z2) - W <= 0. So
        P(fail) = P(V1 <= 0) + integral over z1 with V1 > 0 of phi(z1) Phi(((W / V1) - 1 - mu) / s).
    The median at retirement is V0 (1 + mu) exactly in distribution."""
    stats = pytest.importorskip("scipy.stats")
    integrate = pytest.importorskip("scipy.integrate")
    v0, mu, s, w, sims = 100000.0, 0.05, 0.15, 90000.0, 10000
    z_zero = -(1 + mu) / s
    fail_when_positive, _ = integrate.quad(
        lambda z: stats.norm.pdf(z) * stats.norm.cdf((w / (v0 * (1 + mu + s * z)) - 1 - mu) / s), z_zero, np.inf, limit=200)
    p_fail = stats.norm.cdf(z_zero) + fail_when_positive
    raw = dict(currentPortfolio=v0, annualContribution=0, contributionGrowth=0, yearsToRetirement=1, yearsInRetirement=1,
               expectedReturn=mu * 100, volatility=s * 100, inflation=0, annualSpending=w, pensionIncome=0, simulations=sims)
    se = math.sqrt(p_fail * (1 - p_fail) / sims)
    median_se = 1.2533 * v0 * s / math.sqrt(sims)  # sqrt(pi/2) sigma / sqrt(N)
    browser = run_js([{"raw": raw, "seed": seed} for seed in (3, 2026)])
    for seed, b in zip((3, 2026), browser):
        d = mc_core.run_monte_carlo(desktop_inputs(raw, seed))
        assert d.failed_simulations == b["summary"]["failedRuns"]
        assert abs(d.failed_simulations / sims - p_fail) < 4 * se, (seed, d.failed_simulations / sims, p_fail)
        assert abs(d.median_portfolio_at_retirement - v0 * (1 + mu)) < 4 * median_se


# ------------------------------------------------------------ a plan that ends at exactly $0
def certain_plan(portfolio, contribution, saving, retirement, expected, inflation, spending) -> dict:
    """A plan without volatility; amounts are typed as text, so they are exact decimals."""
    return dict(currentPortfolio=portfolio, annualContribution=contribution, contributionGrowth="0", yearsToRetirement=str(saving),
                yearsInRetirement=str(retirement), expectedReturn=expected, volatility="0", inflation=inflation,
                annualSpending=spending, pensionIncome="0", simulations="3")


def exact_balances(raw: dict) -> list[Fraction]:
    """Year-end balances of the documented recursion, without rounding and without a floor."""
    value, withdrawal = Fraction(raw["currentPortfolio"]), Fraction(raw["annualSpending"])
    growth = 1 + Fraction(raw["expectedReturn"]) / 100
    out = []
    for _ in range(int(raw["yearsToRetirement"])):
        value = value * growth + Fraction(raw["annualContribution"])
        out.append(value)
    for _ in range(int(raw["yearsInRetirement"])):
        value = value * growth - withdrawal
        withdrawal *= 1 + Fraction(raw["inflation"]) / 100
        out.append(value)
    return out


ZERO_PLANS = [
    # 100,000 at retirement and ten withdrawals of 10,000: no rounding at all.
    certain_plan("90000", "10000", 1, 10, "0", "0", "10000"),
    # 100 (1 + k%)^2 spent after two years at k%. For 15 of these 100 the binary balance is not 0.
    *[certain_plan("100", "0", 1, 1, str(k), "0", f"{(100 + k) ** 2 / 100:.2f}") for k in range(1, 101)],
    # Longer plans, where the rounding of many years adds up (to at most 4e-13 of a withdrawal
    # in 4,336 plans of these kinds).
    certain_plan("2744.4", "0", 1, 120, "0", "0", "22.87"),
    certain_plan("3501.1", "7.7", 1, 120, "0", "0", "29.24"),
    certain_plan("12000", "0", 1, 120, "12", "12", "125.44"),
    certain_plan("12", "0", 1, 120, "7", "7", "0.11449"),
    certain_plan("144478.922678272", "0", 1, 12, "80", "0", "208229.64865671168"),
    certain_plan("356.61376", "0", 1, 8, "10", "-50", "235.7947691"),
    certain_plan("250000000", "0", 1, 25, "0", "0", "10000000"),
]


def test_a_plan_that_ends_at_exactly_zero_fails_and_one_cent_less_spending_saves_it():
    """The documented rule: a plan that ends at exactly $0 fails. The balance is worked out
    here with fractions. In binary arithmetic a trace of the last withdrawal can be left,
    which is not money; a cent that is left is."""
    saved = [dict(raw, annualSpending=str(Decimal(raw["annualSpending"]) - Decimal("0.01"))) for raw in ZERO_PLANS]
    browser = run_js([{"raw": raw, "seed": 1} for raw in ZERO_PLANS + saved])
    wrong = []
    for raw, b in zip(ZERO_PLANS, browser):
        balances = exact_balances(raw)
        assert balances[-1] == 0 and min(balances[:-1]) > 0, raw
        d = mc_core.run_monte_carlo(desktop_inputs(raw, 1))
        s = b["summary"]
        last_year = int(raw["yearsInRetirement"])
        got = [(d.success_probability, d.failed_simulations, d.median_ruin_year, d.median_final_value),
               (s["successProbability"], s["failedRuns"], s["medianRuinYear"], s["medianFinal"]["nominal"])]
        if got != [(0, 3, last_year, 0)] * 2:
            wrong.append((raw["expectedReturn"], raw["yearsInRetirement"], got))
    assert not wrong, f"{len(wrong)} of {len(ZERO_PLANS)} plans that end at $0: {wrong[:4]}"
    for raw, b in zip(saved, browser[len(ZERO_PLANS):]):
        left = float(exact_balances(raw)[-1])
        assert left >= 0.01, raw
        d = mc_core.run_monte_carlo(desktop_inputs(raw, 1))
        assert d.success_probability == b["summary"]["successProbability"] == 100, raw
        for value in (d.median_final_value, b["summary"]["medianFinal"]["nominal"]):
            assert math.isclose(value, left, rel_tol=1e-6), (raw, value, left)


def test_a_balance_of_zero_fails_even_in_a_year_without_a_withdrawal():
    """Inflation -100%: the second withdrawal is 0. 100; 100 - 50 = 50; then a year at -100%
    leaves exactly 0, which is "$0 or less", in retirement year 2."""
    raw = dict(currentPortfolio=100, annualContribution=0, contributionGrowth=0, yearsToRetirement=1, yearsInRetirement=3, expectedReturn=0,
               volatility=100, inflation=-100, annualSpending=50, pensionIncome=0, simulations=1)
    (b,) = run_js([{"raw": raw, "z": [0, 0, -1]}])
    draws = iter([0, 0, -1])
    d = mc_core.run_monte_carlo(desktop_inputs(raw), normal=lambda: next(draws))
    assert "error" not in b, b
    assert [float(v) for v in d.p50] == [band["p50"] for band in b["bands"]] == [100, 100, 50, 0, 0]
    assert d.success_probability == b["summary"]["successProbability"] == 0
    assert d.median_ruin_year == b["summary"]["medianRuinYear"] == 2


# ------------------------------------------------------------ just above $0, at $0 and just below (P03-R1-01)
def exact_outcome(raw: dict, draws=()) -> tuple[Fraction, int | None]:
    """The documented model without any rounding: the final balance and the retirement year of ruin.
    Inputs are the decimals typed, a draw is the number as it is written; no draws: volatility 0."""
    n, m = int(raw["yearsToRetirement"]), int(raw["yearsInRetirement"])
    mean, deviation, saved, index = (Fraction(raw[k]) / 100 for k in ("expectedReturn", "volatility", "contributionGrowth", "inflation"))
    returns = [mean + deviation * Fraction(repr(z)) for z in draws] or [mean] * (n + m)
    first = (Fraction(raw["annualSpending"]) - Fraction(raw["pensionIncome"])) * ((1 + index) ** n if raw.get("spendingBasis") == "today" else 1)
    value = Fraction(raw["currentPortfolio"])
    for k in range(n):
        value = max(Fraction(0), value * (1 + returns[k]) + Fraction(raw["annualContribution"]) * (1 + saved) ** k)
    for k in range(m):
        value = value * (1 + returns[n + k]) - first * (1 + index) ** k
        if value <= 0:
            return Fraction(0), k + 1
    return value, None


def in_both_engines(cases: list[tuple[dict, list | None]]):
    """[(inputs as text, the draws of its one path or None)] -> (inputs, draws, [(failed, year of ruin, final balance) per engine]).
    Both engines read the text themselves, as the page and the window hand it to them."""
    browser = run_js([{"raw": raw, **({"seed": 1} if z is None else {"z": z})} for raw, z in cases])
    for (raw, z), b in zip(cases, browser):
        assert "error" not in b, (raw, b)
        draws = iter(z or [])
        inputs = mc_core.parse_raw_inputs(raw, workbook_path=Path("unused.xlsx"), seed=1)
        d = mc_core.run_monte_carlo(inputs, normal=None if z is None else lambda: next(draws))
        s = b["summary"]
        yield raw, z or [], [(s["failedRuns"], s["medianRuinYear"], s["medianFinal"]["nominal"]), (d.failed_simulations, d.median_ruin_year, d.median_final_value)]


def test_what_is_left_decides_however_small_it_is_beside_the_withdrawal():
    """One saving and one retirement year without a return: exactly `left` remains. An allowance
    that grows with the withdrawal erased up to $1,000 at a trillion a year."""
    cases = []
    for size in ("100", "1000000", "10000000000", "1000000000000", "10000000000000", "1000000000000000"):
        for left in ("0.01", "1", "10", "50.5", "0", "-0.01", "-1"):
            held, spent = Decimal(size) + min(Decimal(left), 0), Decimal(size) - max(Decimal(left), 0)
            cases.append((dict(certain_plan(str(held), "0", 1, 1, "0", "0", str(spent)), simulations="1"), None))
    # The cases of the review: 500, 1, 0 and 1,001 left of a trillion.
    cases += [(dict(certain_plan(str(10 ** 12 + left), "0", 1, 1, "0", "0", str(10 ** 12)), simulations="1"), None) for left in (500, 1, 0, 1001)]
    wrong = []
    for raw, _, got in in_both_engines(cases):
        left = Decimal(raw["currentPortfolio"]) - Decimal(raw["annualSpending"])
        for failed, year, final in got:
            # A balance is a binary number: right to the step between two of them at this size.
            close_enough = abs(final - float(max(left, 0))) <= math.ulp(float(raw["annualSpending"]))
            if (failed, year) != ((0, None) if left > 0 else (1, 1)) or not close_enough or (final > 0) != (left > 0):
                wrong.append((raw["currentPortfolio"], raw["annualSpending"], str(left), failed, final))
    assert not wrong, f"{len(wrong)} of {2 * len(cases)}: {wrong[:5]}"


def test_rounding_that_grows_every_year_does_not_decide():
    """The return of each year is spent, so the balance stays the same for 120 years. In binary
    numbers it does not: a first error of 1e-14 grows by the return, at 40% to 100 dollars. That is
    noticed before it can decide; the balance itself is right to a thousandth here, no better."""
    cases = []
    for expected, start, contribution, spending, stays in [
        ("40", "50", "30.05", "40.02", "100.05"), ("40", "0.1", "0.035", "0.07", "0.175"), ("50", "100000", "49999.98", "99999.99", "199999.98"),
        ("60", "100", "45.75", "123.45", "205.75"), ("80", "25", "5.0125", "40.01", "50.0125"), ("100", "20", "0.01", "40.01", "40.01"),
        ("100", "20", "0.02", "40.02", "40.02"), ("100", "49999", "1.99", "99999.99", "99999.99"),
    ]:
        cases.append((dict(certain_plan(start, contribution, 1, 120, expected, "0", spending), simulations="1"), None))
        assert exact_outcome(cases[-1][0]) == (Fraction(stays), None)
    for raw, _, got in in_both_engines(cases):
        final = float(exact_outcome(raw)[0])
        for failed, year, value in got:
            assert (failed, year) == (0, None) and math.isclose(value, final, rel_tol=1e-3), (raw, failed, year, value)


def close_calls(count: int):
    """Plans of all kinds whose portfolio is the amount that just lasts, rounded to a number of
    decimals and moved by up to three of its last digits: the last balance is just above or below
    $0, often by less than binary numbers can tell. With and without volatility (then with draws)."""
    rng = random.Random(20261226)
    while count:
        n, m = rng.choice([1, 1, 2, 5, 20, 60, 120]), rng.choice([1, 2, 3, 10, 30, 75, 120])
        size = 10 ** rng.uniform(0, 14)
        raw = dict(currentPortfolio="1", annualContribution=rng.choice(["0", f"{size * rng.random() / n:.2f}"]), contributionGrowth=rng.choice(["0", "2.5", "-3", "7.25"]),
                   yearsToRetirement=str(n), yearsInRetirement=str(m), expectedReturn=rng.choice(["0", "7", "-2.5", "4.35", "12", "40", "-60", "100"]),
                   volatility=rng.choice(["0", "0", "12", "0.0000000001", "35.5"]), inflation=rng.choice(["0", "2.5", "-1", "9.99", "-50", "40"]),
                   annualSpending=f"{size:.2f}", pensionIncome=rng.choice(["0", f"{size * 0.3:.2f}"]), simulations="1", spendingBasis=rng.choice(["retirement", "today"]))
        z = [rng.gauss(0, 1) for _ in range(n + m)] if raw["volatility"] != "0" else None
        # The final balance is a + b x portfolio while nothing is floored: two runs give a and b. Here
        # 80 digits are enough; what a plan comes to is worked out in fractions afterwards.
        percent = {k: Decimal(raw[k]) / 100 for k in ("expectedReturn", "volatility", "contributionGrowth", "inflation")}
        ends = []
        for value in (Decimal(0), Decimal(1)):
            contribution, withdrawal = Decimal(raw["annualContribution"]), Decimal(raw["annualSpending"]) - Decimal(raw["pensionIncome"])
            if raw["spendingBasis"] == "today":
                withdrawal *= (1 + percent["inflation"]) ** n
            for k in range(n + m):
                value *= 1 + percent["expectedReturn"] + (percent["volatility"] * Decimal(repr(z[k])) if z else 0)
                if k < n:
                    value, contribution = value + contribution, contribution * (1 + percent["contributionGrowth"])
                else:
                    value, withdrawal = value - withdrawal, withdrawal * (1 + percent["inflation"])
            ends.append(value)
        growth = ends[1] - ends[0]
        if growth <= 0 or not 1 <= -ends[0] / growth < 10 ** 15:
            continue
        digits = rng.choice([2, 2, 4, 8, 12])
        portfolio = round(-ends[0] / growth * 10 ** digits) + rng.randint(-3, 3)
        if not 0 < portfolio <= 10 ** (15 + digits):
            continue
        raw["currentPortfolio"] = str(Decimal(portfolio).scaleb(-digits))
        count -= 1
        yield raw, z


def test_close_calls_of_all_kinds_are_decided_as_in_fractions():
    with localcontext() as context:
        context.prec = 80
        cases = list(close_calls(600))
    wrong, tiny, survived = [], 0, 0
    for raw, z, got in in_both_engines(cases):
        final, ruin = exact_outcome(raw, z)
        survived += ruin is None
        tiny += ruin in (None, int(raw["yearsInRetirement"])) and abs(final) < Fraction(raw["annualSpending"]) / 10 ** 12
        for engine, (failed, year, value) in zip(("browser", "desktop"), got):
            if (failed, year) != ((0, None) if ruin is None else (1, ruin)) or (value > 0) != (final > 0):
                wrong.append((engine, raw, float(final), ruin, failed, year, value))
    assert not wrong, f"{len(wrong)} of {2 * len(cases)}: {wrong[:2]}"
    assert survived > 150 and len(cases) - survived > 150 and tiny > 100, (survived, tiny)  # the cases are as close as they are meant to be


@pytest.mark.parametrize("raw, z, almost", [
    # Everything is lost while saving (-160%), so the balance starts again at $0: 50; 50 x 1.1 - 55.
    (dict(certain_plan("100", "50", 2, 1, "10", "0", "55"), volatility="10"), [-17, 0, 0], dict(annualSpending="54.9999999999999")),
    # A loss of more than everything beside the only contribution: 1,000,000.1 x -0.1 + 100,000.02 is
    # 0.01. The rounding of that sum grows by 40% a year for 60 years.
    (dict(certain_plan("1000000.1", "100000.02", 60, 1, "40", "0", f"{14 ** 60}e-62"), contributionGrowth="-100", volatility="50"), [-3] + [0] * 60, dict(annualSpending=f"{14 ** 60 - 1}e-62")),
    # -99.99999% leaves 0.0000001, as a binary number 0.00000010000000006: of the balance while saving and
    # in retirement, of a withdrawal in today's dollars, of the contribution after everything was lost.
    (dict(certain_plan("1000000000", "0", 1, 1, "0", "0", "100"), volatility="100"), [-0.9999999, 0], dict(annualSpending="99.99999999")),
    (dict(certain_plan("1000000000", "0", 1, 1, "0", "0", "100"), volatility="100"), [0, -0.9999999], dict(annualSpending="99.99999999")),
    (dict(certain_plan("100", "0", 1, 1, "0", "-99.99999", "1000000000"), spendingBasis="today"), None, dict(currentPortfolio="100.00000001")),
    (dict(certain_plan("1", "1000000000", 3, 1, "0", "0", "0.00001"), contributionGrowth="-99.99999", volatility="100"), [0, -2, 0, 0], dict(annualSpending="0.00000999999999")),
    # A pension of nearly all the spending: 0.1 is left to pay, as binary numbers 0.09997.
    (dict(certain_plan("0.1", "0", 1, 1, "0", "0", "1000000000000.1"), pensionIncome="1000000000000"), None, dict(currentPortfolio="0.1000000000001")),
    # The smallest numbers there are have hardly a digit: 2e-323 stays 2e-323 at 10% a year, where it
    # should be 2.756e-319 after 100 years.
    (certain_plan("2e-323", "0", 99, 1, "10", "0", "2.8e-319"), None, dict(annualSpending="2.7e-319")),
    # 5e-324 is 4.94e-324 as a number, which is still a hundredth when it has doubled for 120 years:
    # 5e-324 x (2^120 - 1) is 6.646e-288, to be paid here and saved in the next plan.
    (certain_plan("6.6e-288", "0", 1, 120, "0", "100", "5e-324"), None, dict(currentPortfolio="6.7e-288")),
    (dict(certain_plan("5e-324", "5e-324", 120, 1, "0", "0", "6.7e-288"), contributionGrowth="100"), None, dict(annualSpending="6.6e-288")),
    # What is left can be less than the smallest number, and is not $0.
    (certain_plan("1", "0", 1, 1, "0", "0", "1"), None, dict(annualSpending="0." + "9" * 330)),
])
def test_nothing_left_is_ruin_and_almost_nothing_is_not(raw, z, almost):
    raw = dict(raw, simulations="1")
    for plan, left in ((raw, False), ({**raw, **almost}, True)):
        final, ruin = exact_outcome(plan, z or ())
        assert (final > 0, ruin) == ((True, None) if left else (False, int(raw["yearsInRetirement"])))
        ((_, _, got),) = in_both_engines([(plan, z)])
        exact, paid = max(float(final), 5e-324) if left else 0, float(Fraction(plan["annualSpending"]) - Fraction(plan["pensionIncome"]))
        for failed, year, value in got:
            assert (failed, year, value > 0) == ((0, None, True) if left else (1, ruin, False)), (plan, got)
            assert abs(value - exact) <= 2 ** -50 * paid, (plan, value, exact)  # the rounding of the last subtraction


def test_draws_decide_a_plan_that_would_end_at_exactly_zero():
    """100 x 1.1 x 1.1 - 121 with volatility. Draws of 0 leave exactly $0: ruin. With a volatility of
    1e-12 % the draws move the balance by about 1e-12 dollars, which decides as any amount does."""
    raw = dict(certain_plan("100", "0", 1, 1, "10", "0", "121"), volatility="12", simulations="1")
    exact_zero = [(raw, [0, 0]), (raw, [-0.0, 0.0]), (dict(raw, currentPortfolio="100.01"), [0, 0])]
    assert [[g[0] for g in got] for _, _, got in in_both_engines(exact_zero)] == [[1, 1], [1, 1], [0, 0]]
    raw = dict(raw, volatility="0.000000000001", simulations="400")
    draw = reference_normal(3)
    failed = sum(exact_outcome(raw, [draw() for _ in range(2)])[1] is not None for _ in range(400))
    assert 150 < failed < 250
    (b,) = run_js([{"raw": raw, "seed": 3}])
    d = mc_core.run_monte_carlo(mc_core.parse_raw_inputs(raw, workbook_path=Path("unused.xlsx"), seed=3))
    assert b["summary"]["failedRuns"] == d.failed_simulations == failed


# ------------------------------------------------------------ undefined is not 0
@pytest.mark.parametrize("raw, seed", [
    # A total loss in the only saving year: 42,000 / 0.
    (dict(currentPortfolio=150000, annualContribution=0, contributionGrowth=0, yearsToRetirement=1, yearsInRetirement=25, expectedReturn=-100,
          volatility=0, inflation=2.5, annualSpending=60000, pensionIncome=18000, simulations=3), 3),
    # Volatility 300%, no contributions: more than half the paths have nothing at retirement.
    (dict(currentPortfolio=150000, annualContribution=0, contributionGrowth=0, yearsToRetirement=30, yearsInRetirement=25, expectedReturn=7,
          volatility=300, inflation=2.5, annualSpending=60000, pensionIncome=18000, simulations=2000), 3),
])
def test_the_withdrawal_rate_is_undefined_when_the_median_at_retirement_is_zero(raw, seed):
    (b,) = run_js([{"raw": raw, "seed": seed}])
    d = mc_core.run_monte_carlo(desktop_inputs(raw, seed))
    assert d.median_portfolio_at_retirement == b["summary"]["medianRetirement"]["nominal"] == 0
    assert d.net_withdrawal == b["summary"]["netWithdrawal"] == 42000
    assert d.safe_withdrawal_rate is None and b["summary"]["swr"] is None


def test_real_values_beyond_the_range_of_a_number_are_unavailable_in_both_engines():
    """Inflation -99%: today's dollars are the balance / 0.01^year, too large for a number
    after about 150 years. Both engines leave exactly those values out."""
    raw = dict(currentPortfolio=150000, annualContribution=10000, contributionGrowth=0, yearsToRetirement=120, yearsInRetirement=120, expectedReturn=7,
               volatility=12, inflation=-99, annualSpending=60000, pensionIncome=18000, simulations=50)
    (b,) = run_js([{"raw": raw, "seed": 7}])
    d = mc_core.run_monte_carlo(desktop_inputs(raw, 7))
    largest = Fraction(sys.float_info.max)
    missing = 0
    for year in range(241):
        for key in KEYS:
            nominal = float(getattr(d, key)[year])
            exact = Fraction(nominal) * Fraction(100) ** year
            desktop, web = d.real(nominal, year), b["real"][year][key]
            if exact > largest:
                missing += 1
                assert desktop is None and web is None, (year, key, desktop, web)
            else:
                assert math.isclose(desktop, float(exact), rel_tol=1e-9) and math.isclose(web, float(exact), rel_tol=1e-9), (year, key)
    assert missing > 400
