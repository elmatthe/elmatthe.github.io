"""Unit tests for the Monte Carlo simulation engine and input validation."""
import sys
import time
from pathlib import Path

import numpy as np  # noqa: F401 - used in assertions
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from monte_carlo.core import parse_raw_inputs, run_monte_carlo, validate_simulation_inputs
from monte_carlo.models import SimulationInputs, ValidationError


def _inputs(**overrides) -> SimulationInputs:
    base = dict(
        current_portfolio=150000.0,
        annual_contribution=10000.0,
        contribution_growth_rate=0.0,
        years_to_retirement=30,
        years_in_retirement=25,
        expected_return=7.0,
        volatility=12.0,
        inflation_rate=2.5,
        annual_spending=60000.0,
        pension_income=18000.0,
        simulations=500,
        workbook_path=Path("unused.xlsx"),
        csv_path=None,
    )
    base.update(overrides)
    return SimulationInputs(**base)


def test_result_shape_and_percentile_ordering():
    """Paths span every year and percentile bands are correctly ordered."""
    result = run_monte_carlo(_inputs(seed=42))
    total_years = 30 + 25
    assert len(result.years) == total_years + 1
    for arr in (result.p10, result.p25, result.p50, result.p75, result.p90):
        assert len(arr) == total_years + 1
    # At the final year, P10 <= P25 <= P50 <= P75 <= P90.
    last = -1
    assert result.p10[last] <= result.p25[last] <= result.p50[last] <= result.p75[last] <= result.p90[last]


def test_success_probability_within_bounds():
    """Probability of success is always a valid percentage and matches failures."""
    sims = 500
    result = run_monte_carlo(_inputs(simulations=sims, seed=7))
    assert 0.0 <= result.success_probability <= 100.0
    assert 0 <= result.failed_simulations <= sims
    expected = (sims - result.failed_simulations) / sims * 100.0
    assert result.success_probability == pytest.approx(expected)


def test_strong_plan_rarely_fails():
    """A well-funded, low-spending plan should almost always succeed."""
    result = run_monte_carlo(
        _inputs(current_portfolio=2_000_000.0, annual_spending=40000.0, pension_income=20000.0, volatility=8.0, seed=1)
    )
    assert result.success_probability >= 95.0


def test_seed_makes_run_deterministic():
    """Same seed + same inputs -> identical results; the seed is reported."""
    first = run_monte_carlo(_inputs(seed=123))
    second = run_monte_carlo(_inputs(seed=123))
    other = run_monte_carlo(_inputs(seed=124))
    assert first.success_probability == second.success_probability
    assert first.median_final_value == second.median_final_value
    assert np.array_equal(first.p50, second.p50)
    assert first.seed == 123 and "mulberry32" in first.rng
    assert not np.array_equal(first.p50, other.p50)


def test_blank_seed_draws_and_reports_a_fresh_seed():
    result = run_monte_carlo(_inputs(seed=None, simulations=20))
    assert isinstance(result.seed, int) and 0 <= result.seed < 4294967295


def test_pension_must_be_less_than_spending():
    with pytest.raises(ValidationError):
        validate_simulation_inputs(
            _inputs(annual_spending=30000.0, pension_income=30000.0), error_type=ValidationError
        )


def test_portfolio_must_be_positive():
    with pytest.raises(ValidationError):
        validate_simulation_inputs(_inputs(current_portfolio=0.0), error_type=ValidationError)


def test_simulation_count_bounds():
    with pytest.raises(ValidationError):
        validate_simulation_inputs(_inputs(simulations=0), error_type=ValidationError)
    with pytest.raises(ValidationError):
        validate_simulation_inputs(_inputs(simulations=10001), error_type=ValidationError)


def test_a_path_is_worked_out_exactly_once_at_most():
    """Amounts this small are decided exactly in every year. Going back to the first year each time made
    10,000 such paths take many minutes; the longest exact plans take seconds."""
    started = time.perf_counter()
    result = run_monte_carlo(_inputs(current_portfolio=2e-322, annual_contribution=0.0, years_to_retirement=120, years_in_retirement=120, expected_return=7.0,
                                     volatility=12.0, inflation_rate=6.0, annual_spending=2e-321, pension_income=0.0, simulations=200, seed=7))
    seconds = time.perf_counter() - started
    assert 40 < result.failed_simulations < 160  # both outcomes occur
    assert seconds < 5, f"{seconds:.1f} s"


@pytest.mark.parametrize("portfolio, spending, left", [
    ("1000000000500", "1000000000000", 500.0), ("1000000000001", "1000000000000", 1.0), ("1000000001001", "1000000000000", 1001.0),
    ("1000000000000", "1000000000000", 0.0), ("999999999999", "1000000000000", 0.0),
    ("1000000000000000", "999999999999999.875", 0.125),  # the largest amount and the number below it
])
def test_any_balance_above_zero_is_success_and_zero_is_ruin(portfolio, spending, left):
    """However small it is beside the withdrawal. One saving and one retirement year, no return."""
    plan = dict(annual_contribution=0.0, years_to_retirement=1, years_in_retirement=1, expected_return=0.0, volatility=0.0,
                inflation_rate=0.0, pension_income=0.0, simulations=3, seed=1)
    for inputs in (
        _inputs(current_portfolio=float(portfolio), annual_spending=float(spending), **plan),
        parse_raw_inputs(dict(currentPortfolio=portfolio, annualContribution="0", contributionGrowth="0", yearsToRetirement="1", yearsInRetirement="1",
                              expectedReturn="0", volatility="0", inflation="0", annualSpending=spending, pensionIncome="0", simulations="3"), seed=1),
    ):
        result = run_monte_carlo(inputs)
        assert (result.failed_simulations, result.success_probability) == ((0, 100.0) if left else (3, 0.0))
        assert result.median_final_value == left and result.median_ruin_year == (None if left else 1)


def test_every_package_the_program_needs_is_pinned():
    """The launcher checks and repairs the packages requirements.txt names, so it has to name them all."""
    from importlib import metadata

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    text = (Path(__file__).resolve().parents[2] / "scripts" / "requirements.txt").read_text(encoding="utf-8")
    pins = {canonicalize_name(line.split("==")[0]) for line in text.splitlines() if "==" in line and not line.startswith("#")}
    for name in pins:
        for needed in map(Requirement, metadata.requires(name) or ()):
            if needed.marker is None or needed.marker.evaluate({"extra": ""}):
                assert canonicalize_name(needed.name) in pins, f"{name} needs {needed.name}, which requirements.txt does not pin"
