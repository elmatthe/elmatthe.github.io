"""A window the source cannot fully cover never looks complete in the application (MDD-01).

The original case: calendar 2024, asked for on 2026-11-24, came back as 27 of its 262
sessions with a total return of +2.63% instead of +29.81% and "Complete" beside it.
Prices rise 0.1% on every weekday, so any window has a return known in closed form."""
import datetime as dt
import json
import math
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from analytics import align_price_series, compute_dashboard_metrics, compute_returns  # noqa: E402
from config import get_periods_per_year  # noqa: E402
from data_sources import MARKET_SOURCE, DataSourceError, get_data_source  # noqa: E402
from market_data.service import MarketData  # noqa: E402

TODAY = dt.date(2026, 11, 24)
NOW = dt.datetime(2026, 11, 24, 23, 30, tzinfo=dt.timezone.utc)
RANGE_DAYS = {"1mo": 31, "3mo": 92, "6mo": 184, "1y": 366, "2y": 731, "5y": 1827}


def weekdays(first, last):
    day, last = dt.date.fromisoformat(str(first)), dt.date.fromisoformat(str(last))
    out = []
    while day <= last:
        if day.weekday() < 5:
            out.append(day)
        day += dt.timedelta(days=1)
    return out


NUMBER = {d: i for i, d in enumerate(weekdays("2015-01-01", TODAY))}


def close(day):
    return 100.0 * 1.001 ** NUMBER[day]


def http(url, headers):
    u = urlsplit(url)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    if u.path == "/v1/health":
        return 200, json.dumps({"schema": "md-gateway.health.v1", "keyless": {"enabled": True}})
    if u.path == "/v1/history":
        days = weekdays(TODAY - dt.timedelta(days=RANGE_DAYS[q["range"]]), TODAY)
        return 200, json.dumps({"schema": "md-gateway.history.v1", "listing": {"symbol": q["symbol"], "mic": "US", "timeZone": "America/New_York"}, "currency": "USD", "rawCurrency": "USD",
                                "unitScale": 1, "quoteUnit": "major", "retrievedAt": NOW.isoformat(), "cache": {"status": "miss", "ageSeconds": 0}, "frequency": "daily", "interval": "1d",
                                "range": q["range"], "observations": [[d.isoformat(), close(d), close(d)] for d in days], "adjustment": {"adjCloseAvailable": True}})
    if u.netloc == "api.marketstack.com":
        days = weekdays(q["date_from"], min(q["date_to"], TODAY.isoformat()))
        rows = [{"symbol": q["symbols"], "exchange": "XNAS", "price_currency": "usd", "date": f"{d}T00:00:00+0000", "close": close(d), "adj_close": close(d)} for d in days]
        return 200, json.dumps({"pagination": {"total": len(rows)}, "data": rows[int(q["offset"]):int(q["offset"]) + 1000]})
    raise AssertionError(url)


def source(marketstack=False, http=http):
    md = MarketData(None, http=http, now=NOW.timestamp, sleep=lambda s: None, pacing_override_ms=0, gateway_url="http://127.0.0.1:9")
    md.gateway.check()
    if marketstack:
        md.set_key("marketstack", "MSKEY1234567890ABCDEF")
    return get_data_source(MARKET_SOURCE, None, md)


def metrics(result, start, end, frequency="Daily"):
    prices = align_price_series({"AAPL": result.prices}, "Adj Close")
    table = compute_dashboard_metrics(prices, compute_returns(prices), get_periods_per_year(frequency), window=(start, end), today=TODAY, incomplete={"AAPL": result.incomplete} if result.incomplete else None)
    return table.iloc[0]


def test_calendar_2024_gives_the_return_of_the_whole_year():
    result = source().fetch_prices("AAPL", "2024-01-01", "2024-12-31", "Adjusted Close", "Daily")
    assert len(result.prices) == 262
    row = metrics(result, "2024-01-01", "2024-12-31")
    assert row["Total Return"] == pytest.approx(1.001 ** 261 - 1, rel=1e-12) and round(row["Total Return"], 4) == 0.2981
    assert row["Annualized Return"] == pytest.approx(1.001 ** 252 - 1, rel=1e-9)
    assert row["Observations"] == 261 and row["Data Completeness"] == "Complete"
    assert result.incomplete is None and not any("selected period" in w for w in result.warnings)


def test_a_window_older_than_the_source_says_which_dates_the_figures_describe():
    result = source().fetch_prices("AAPL", "2019-01-01", "2026-11-24", "Adjusted Close", "Daily")
    first = "2021-11-23"
    assert result.incomplete == f"Partial: from {first}"
    assert "2019-01-01 to 2026-11-24" in result.warnings[0] and f"{first} to 2026-11-23" in result.warnings[0]
    row = metrics(result, "2019-01-01", "2026-11-24")
    assert row["Data Completeness"] == f"Partial: from {first}"
    n = len(weekdays(first, "2026-11-23")) - 1
    assert row["Total Return"] == pytest.approx(1.001 ** n - 1, rel=1e-12), "the figure of the dates named, not of the dates asked for"


def test_the_next_source_serves_what_the_first_one_cannot():
    result = source(marketstack=True).fetch_prices("AAPL", "2019-01-01", "2026-11-24", "Adjusted Close", "Daily")
    assert result.source == "Marketstack" and result.incomplete is None
    assert result.tried == ["Yahoo Finance: does not cover the selected period"]
    row = metrics(result, "2019-01-01", "2026-11-24")
    n = len(weekdays("2019-01-01", "2026-11-24")) - 1
    assert row["Total Return"] == pytest.approx(1.001 ** n - 1, rel=1e-12) and row["Data Completeness"] == "Complete"


def test_a_window_before_the_reach_of_every_source_is_refused_clearly():
    with pytest.raises(DataSourceError) as e:
        source().fetch_prices("AAPL", "2015-01-01", "2015-12-31", "Close", "Daily")
    assert "from 2015-01-01 to 2015-12-31" in str(e.value) and "five years" in str(e.value) and "2021-11-23" in str(e.value)


@pytest.mark.parametrize("frequency, bars", [("Weekly", 52), ("Monthly", 12)])
def test_weekly_and_monthly_bars_of_a_past_year(frequency, bars):
    result = source().fetch_prices("AAPL", "2024-01-01", "2024-12-31", "Adjusted Close", frequency)
    last_days = {}
    for day in weekdays("2024-01-01", "2024-12-31"):
        last_days[day.isocalendar()[:2] if frequency == "Weekly" else day.month] = day
    last_days.pop((2025, 1), None)  # 2024 ends on a Tuesday, inside this week (SD-06)
    expected = sorted(last_days.values())
    assert [d.date() for d in result.prices.index] == expected and len(expected) == bars
    assert metrics(result, "2024-01-01", "2024-12-31", frequency)["Data Completeness"] == "Complete"


# ------------------------------------------------ the week and month that are over (MDW-01)
class Clock:
    """Yahoo Finance as it answers at `now`; the gateway keeps that answer for 12 hours."""
    def __init__(self, now):
        self.now, self.saved = now, None
        md = MarketData(None, http=self.http, now=lambda: self.now.timestamp(), sleep=lambda s: None, pacing_override_ms=0, gateway_url="http://127.0.0.1:9")
        md.gateway.check()
        self.source = get_data_source(MARKET_SOURCE, None, md)

    def http(self, url, headers):
        status, text = http(url, headers)
        if "/v1/history" in url:
            if not self.saved or self.now - self.saved > dt.timedelta(hours=12):
                self.saved = self.now
            body = json.loads(text)
            body.update(retrievedAt=self.saved.isoformat(), observations=[o for o in body["observations"] if o[0] <= self.saved.date().isoformat()])
            text = json.dumps(body)
        return status, text

    def bars(self, frequency, end):
        return self.source.fetch_prices("AAPL", "2026-08-03", end, "Adjusted Close", frequency)


FRIDAY_NOON = dt.datetime(2026, 11, 20, 17, 30, tzinfo=dt.timezone.utc)  # 12:30 in New York; already Saturday in Tokyo and Sydney


def test_a_week_ends_on_the_exchanges_calendar_not_on_this_computers():
    """The date of the computer running this test is later than 2026-11-20, as it is on a
    Saturday morning in Asia while New York still trades on Friday."""
    result = Clock(FRIDAY_NOON).bars("Weekly", "2026-11-20")
    assert result.prices.index[-1].date() == dt.date(2026, 11, 13), "Thursday is not the close of a week that is still trading"
    assert Clock(FRIDAY_NOON).bars("Monthly", "2026-11-20").prices.index[-1].date() == dt.date(2026, 10, 30)


def test_a_copy_taken_during_the_last_session_does_not_end_the_week_a_day_early():
    clock = Clock(FRIDAY_NOON)
    daily = clock.bars("Daily", "2026-11-23")
    assert daily.prices.index[-1].date() == dt.date(2026, 11, 19) and not any("still trading when" in w for w in daily.warnings)
    clock.now = dt.datetime(2026, 11, 21, 5, 10, tzinfo=dt.timezone.utc)  # Saturday 00:10 in New York, the same copy
    daily = clock.bars("Daily", "2026-11-23")
    assert daily.prices.index[-1].date() == dt.date(2026, 11, 19)
    assert sum("the 2026-11-20 session was still trading when Yahoo Finance was asked (2026-11-20 17:30 UTC)" in w for w in daily.warnings) == 1
    assert clock.bars("Weekly", "2026-11-23").prices.index[-1].date() == dt.date(2026, 11, 13)
    clock.now = dt.datetime(2026, 11, 21, 6, 0, tzinfo=dt.timezone.utc)  # more than 12 hours later: asked again
    daily, weekly = clock.bars("Daily", "2026-11-23"), clock.bars("Weekly", "2026-11-23")
    assert daily.prices.index[-1].date() == weekly.prices.index[-1].date() == dt.date(2026, 11, 20)
    assert not any("still trading when" in w for w in daily.warnings + weekly.warnings)
    assert weekly.prices["Adj Close"].iloc[-1] / weekly.prices["Adj Close"].iloc[-2] - 1 == pytest.approx(1.001 ** 5 - 1, rel=1e-12)


# ------------------------------------------------ completeness is judged against the request
def table_for(first, last, window, periods=252, **kw):
    index = pd.bdate_range(first, last)
    prices = pd.DataFrame({"A": range(100, 100 + len(index)), "B": range(200, 200 + len(index))}, index=index, dtype=float)
    return compute_dashboard_metrics(prices, compute_returns(prices), periods, window=window, today=TODAY, **kw).set_index("Ticker")["Data Completeness"]


def test_completeness_is_measured_against_the_selected_period_not_against_the_prices_returned():
    assert set(table_for("2024-11-25", "2024-12-31", ("2024-01-01", "2024-12-31"))) == {"Partial: from 2024-11-25"}, "both series cut alike used to read Complete"
    assert set(table_for("2024-01-02", "2024-06-28", ("2024-01-01", "2024-12-31"))) == {"Partial: to 2024-06-28"}
    assert set(table_for("2024-03-01", "2024-06-28", ("2024-01-01", "2024-12-31"))) == {"Partial: 2024-03-01 to 2024-06-28"}
    assert set(table_for("2024-01-02", "2024-12-31", ("2024-01-01", "2024-12-31"))) == {"Complete"}
    assert set(table_for("2026-01-02", "2026-11-23", ("2026-01-01", "2027-12-31"))) == {"Complete"}, "a period that has not ended is due up to yesterday"


def test_a_reason_from_the_data_source_replaces_complete_only():
    window = ("2024-01-01", "2024-12-31")
    assert table_for("2024-01-02", "2024-12-31", window, incomplete={"A": "Partial: 3 prices missing"}).to_dict() == {"A": "Partial: 3 prices missing", "B": "Complete"}
    assert table_for("2024-06-03", "2024-12-31", window, incomplete={"A": "Partial: 3 prices missing"})["A"] == "Partial: from 2024-06-03"


# ------------------------------------------------ annualization factors (TST-01)
@pytest.mark.parametrize("frequency, periods, days", [("Daily", 252, ["2024-02-01", "2024-02-02", "2024-02-05", "2024-02-06"]), ("Weekly", 52, ["2024-02-02", "2024-02-09", "2024-02-16", "2024-02-23"]),
                                                      ("Monthly", 12, ["2024-01-31", "2024-02-29", "2024-03-28", "2024-04-30"])])
def test_annualization_factor_of_each_frequency(frequency, periods, days):
    """252, 52 and 12 (CALCULATION_METHODOLOGY.md), taken the way the program takes them. The
    expected values are plain arithmetic on four prices, one per day, week or month."""
    prices = pd.DataFrame({"A": [100.0, 110.0, 99.0, 108.9]}, index=pd.to_datetime(days))
    row = compute_dashboard_metrics(prices, compute_returns(prices), get_periods_per_year(frequency), 0.0).iloc[0]
    returns = [0.10, -0.10, 0.10]
    mean = sum(returns) / 3
    stdev = math.sqrt(sum((r - mean) ** 2 for r in returns) / 2)
    assert row["Annualized Volatility"] == pytest.approx(stdev * math.sqrt(periods), rel=1e-12)
    assert row["Sharpe Ratio"] == pytest.approx(mean / stdev * math.sqrt(periods), rel=1e-12)
    assert row["Annualized Return"] == pytest.approx(1.089 ** (periods / 3) - 1, rel=1e-9)


# ------------------------------------------------ the price column that is used
def without_adjusted(first, last):
    """Yahoo Finance as above, without an adjusted close on these days."""
    def answer(url, headers):
        status, text = http(url, headers)
        body = json.loads(text)
        if urlsplit(url).path == "/v1/history":
            body["observations"] = [[d, c, None if first <= d <= last else a] for d, c, a in body["observations"]]
        return status, json.dumps(body)
    return answer


def test_months_without_an_adjusted_close_are_not_complete():
    market = without_adjusted("2024-03-01", "2024-09-30")
    result = source(http=market).fetch_prices("AAPL", "2024-01-01", "2024-12-31", "Adjusted Close", "Daily")
    assert result.incomplete == "Partial: no prices 2024-02-29 to 2024-10-01" and result.prices["Adj Close"].notna().all()
    plain = source(http=market).fetch_prices("AAPL", "2024-01-01", "2024-12-31", "Close", "Daily")
    assert plain.incomplete is None and len(plain.prices) == 262
    other = source(marketstack=True, http=market).fetch_prices("AAPL", "2024-01-01", "2024-12-31", "Adjusted Close", "Daily")
    assert other.source == "Marketstack" and other.incomplete is None


def test_a_month_ends_on_its_last_day_with_the_price_that_is_used():
    """31 January without an adjusted close: January's bar is the 30th, it does not vanish."""
    result = source(http=without_adjusted("2024-01-31", "2024-01-31")).fetch_prices("AAPL", "2024-01-01", "2024-12-31", "Adjusted Close", "Monthly")
    assert len(result.prices) == 12 and result.prices.index[0] == pd.Timestamp("2024-01-30")
