"""A weekly or monthly price is the last one of a week or month that is over in the data too (SD-06).

The original case: a window that ends on Wednesday 2024-03-13 gave a March bar with that day's
price, which was annualized as a whole month and turned a return of -1.11% into +1.73%. Expected
bars and figures are worked out here from the calendar. Also the messages for a period too short
for the frequency, as the README's sample is for the window's default, Monthly (SD-11)."""
import datetime as dt
import json
import math
import statistics
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from analytics import align_price_series, compute_dashboard_metrics, compute_returns  # noqa: E402
from data_sources import MARKET_SOURCE, DataSourceError, OfflineCsvSource, _resample_prices, get_data_source  # noqa: E402
from market_data.service import MarketData  # noqa: E402

TOOL = Path(__file__).resolve().parents[2]
TODAY = dt.date(2026, 11, 24)
DAYS = [d.date() for d in pd.bdate_range("2023-10-02", "2024-07-05")]


def price(day):
    i = (day - dt.date(2023, 10, 2)).days
    return round(100 + 9 * math.sin(i / 23) + 0.02 * i, 2)


def write(folder, days, ticker="AAA"):
    (folder / f"{ticker}.csv").write_text("Date,Close,Currency\n" + "".join(f"{d},{price(d)},USD\n" for d in days), encoding="utf-8")
    return OfflineCsvSource(str(folder))


def fetch(source, end, frequency="Monthly", start="2023-10-02", ticker="AAA"):
    result = source.fetch_prices(ticker, start, end, "Close", frequency)
    return [d.date().isoformat() for d in result.prices.index], result.warnings, result


MONTHS = ["2023-10-31", "2023-11-30", "2023-12-29", "2024-01-31", "2024-02-29"]


def test_data_cut_inside_a_week_or_month_give_no_bar_for_it():
    frame = pd.DataFrame({"Close": [price(d) for d in DAYS]}, index=pd.to_datetime(DAYS))
    assert [d.date().isoformat() for d in _resample_prices(frame.loc[:"2024-03-13"], "Monthly", TODAY).index] == MONTHS
    assert _resample_prices(frame.loc[:"2024-03-13"], "Weekly", TODAY).index[-1] == pd.Timestamp("2024-03-08")
    # March 2024 ends on a Sunday: its last weekday, Friday the 29th, completes it.
    assert _resample_prices(frame.loc[:"2024-03-29"], "Monthly", TODAY).index[-1] == pd.Timestamp("2024-03-29")
    assert _resample_prices(frame.loc[:"2024-03-28"], "Monthly", TODAY).index[-1] == pd.Timestamp("2024-02-29")
    assert _resample_prices(frame.loc[:"2024-03-15"], "Weekly", TODAY).index[-1] == pd.Timestamp("2024-03-15")


def test_the_figures_describe_completed_months_only_and_the_log_says_so(tmp_path):
    source = write(tmp_path, DAYS)
    bars, said, result = fetch(source, "2024-03-13")
    assert bars == MONTHS
    values = [price(dt.date.fromisoformat(d)) for d in MONTHS]
    returns = [b / a - 1 for a, b in zip(values[:-1], values[1:])]
    prices = align_price_series({"AAA": result.prices}, "Close")
    row = compute_dashboard_metrics(prices, compute_returns(prices, "Simple"), 12, window=("2023-10-02", "2024-03-13"), today=TODAY).iloc[0]
    total = values[-1] / values[0] - 1
    assert row["Observations"] == 4 and row["Total Return"] == pytest.approx(total, rel=1e-12)
    assert row["Annualized Return"] == pytest.approx((1 + total) ** 3 - 1, rel=1e-12)
    assert row["Annualized Volatility"] == pytest.approx(statistics.stdev(returns) * math.sqrt(12), rel=1e-12)
    assert row["Data Completeness"] == "Complete"
    assert said == ["AAA: the month of 2024-03-13 is left out, because the prices end before it does (its last weekday is 2024-03-29). A monthly price is the last one of a completed month."]
    bars, said, _ = fetch(source, "2024-03-13", "Weekly")
    assert bars[-1] == "2024-03-08"
    assert said == ["AAA: the week of 2024-03-13 is left out, because the prices end before it does (its last weekday is 2024-03-15). A weekly price is the last one of a completed week."]
    assert fetch(source, "2024-03-13", "Daily")[0][-1] == "2024-03-13", "a daily price is complete on its own"


@pytest.mark.parametrize("end", ["2024-03-29", "2024-03-30", "2024-03-31", "2024-04-03"])
def test_a_window_that_reaches_the_last_weekday_keeps_the_month(tmp_path, end):
    bars, said, _ = fetch(write(tmp_path, DAYS), end)
    assert bars == [*MONTHS, "2024-03-29"]
    assert len(said) == (1 if end == "2024-04-03" else 0), "only April is cut"


def test_the_last_trading_day_before_a_holiday_completes_the_month(tmp_path):
    """New York was closed on Good Friday, 29 March 2024: Thursday's close is the month's last."""
    trading = [d for d in DAYS if d != dt.date(2024, 3, 29)]
    source = write(tmp_path, trading)
    for end in ("2024-03-28", "2024-03-29", "2024-03-31"):
        bars, said, _ = fetch(source, end)
        assert bars == [*MONTHS, "2024-03-28"] and not said, "the file goes on in April, so nothing is missing"
    # The same file up to the holiday: one weekday without a price is a closure, a month is not.
    (tmp_path / "older").mkdir()
    source = write(tmp_path / "older", [d for d in trading if d <= dt.date(2024, 3, 28)])
    assert fetch(source, "2024-03-31")[0][-1] == "2024-03-28"
    bars, said, _ = fetch(source, "2024-06-28")
    assert bars == MONTHS and "AAA: the month of 2024-03-28 is left out" in said[0]


def test_a_file_that_ends_inside_a_month_is_not_a_whole_month(tmp_path):
    source = write(tmp_path, [d for d in DAYS if d <= dt.date(2024, 3, 13)])
    for end in ("2024-03-13", "2024-04-02", "2026-11-23"):
        bars, said, _ = fetch(source, end)
        assert bars == MONTHS and "AAA: the month of 2024-03-13 is left out" in said[0], end


def test_a_market_that_closes_for_a_week_is_not_cut_short(tmp_path):
    """Shanghai was closed from Friday 2024-02-09 to Friday the 16th: six weekdays without a price,
    more than a closure explains in most other markets."""
    closed = {dt.date(2024, 2, 9) + dt.timedelta(days=k) for k in range(8)}
    trading = [d for d in DAYS if d not in closed and d < dt.date(2024, 2, 19)]
    (tmp_path / "600519.SS.csv").write_text("Date,Close,Currency\n" + "".join(f"{d},{price(d)},CNY\n" for d in trading), encoding="utf-8")
    source = OfflineCsvSource(str(tmp_path), MarketData(None, http=lambda *_: (_ for _ in ()).throw(AssertionError("offline")), gateway_url=""))
    bars, said, _ = fetch(source, "2024-02-16", "Weekly", ticker="600519.SS")
    assert bars[-1] == "2024-02-08" and not said, "Thursday the 8th was the last session of its week"


@pytest.mark.parametrize("name, days", [("months dated on their first day", [dt.date(2023 + (m > 12), (m - 1) % 12 + 1, 1) for m in range(1, 25)]),
                                        ("months dated on their last weekday", [d.date() for d in pd.bdate_range("2023-01-01", "2024-12-31", freq="BME")])])
def test_a_file_of_monthly_prices_keeps_its_last_month(tmp_path, name, days):
    """Yahoo Finance's own monthly file dates January's close 2024-01-01: that is not a month cut on
    its first day, because the next price is due a month later."""
    source = write(tmp_path, days)
    for end in ("2024-12-31", "2026-11-23"):
        bars, said, _ = fetch(source, end, start="2023-01-01")
        assert bars == [d.isoformat() for d in days] and not said, (name, end)


@pytest.mark.parametrize("weekday", ["W-MON", "W-FRI"])
def test_a_file_of_weekly_prices_keeps_its_last_week_and_month(tmp_path, weekday):
    days = [d.date() for d in pd.date_range("2023-01-02", "2024-11-29", freq=weekday)]
    source = write(tmp_path, days)
    for end in ("2024-11-30", "2026-11-23"):
        assert fetch(source, end, "Weekly", "2023-01-01")[:2] == ([d.isoformat() for d in days], []), end
        bars, said, _ = fetch(source, end, "Monthly", "2023-01-01")
        assert bars[-1] == days[-1].isoformat() and not said, end


def test_market_data_follow_the_same_rule():
    def http(url, headers):
        u = urlsplit(url)
        if u.path == "/v1/health":
            return 200, json.dumps({"schema": "md-gateway.health.v1", "keyless": {"enabled": True}})
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        rows = [d.date() for d in pd.bdate_range(TODAY - dt.timedelta(days={"5y": 1827, "2y": 731}[q["range"]]), TODAY)]
        return 200, json.dumps({"schema": "md-gateway.history.v1", "listing": {"symbol": q["symbol"], "mic": "US", "timeZone": "America/New_York"}, "currency": "USD", "rawCurrency": "USD",
                                "unitScale": 1, "quoteUnit": "major", "retrievedAt": f"{TODAY}T23:30:00+00:00", "cache": {"status": "miss", "ageSeconds": 0}, "frequency": "daily", "interval": "1d",
                                "range": q["range"], "observations": [[d.isoformat(), price(d), price(d)] for d in rows], "adjustment": {"adjCloseAvailable": True}})
    now = dt.datetime(2026, 11, 24, 23, 30, tzinfo=dt.timezone.utc)
    md = MarketData(None, http=http, now=now.timestamp, sleep=lambda s: None, pacing_override_ms=0, gateway_url="http://127.0.0.1:9")
    md.gateway.check()
    source = get_data_source(MARKET_SOURCE, None, md)
    for end, frequency, last in (("2024-03-13", "Monthly", "2024-02-29"), ("2024-03-13", "Weekly", "2024-03-08"), ("2024-03-31", "Monthly", "2024-03-29"), ("2024-03-15", "Weekly", "2024-03-15")):
        bars, said, _ = fetch(source, end, frequency, ticker="AAPL")
        assert bars[-1] == last, (end, frequency)
        assert sum("is left out, because the prices end before it does" in w for w in said) == (end == "2024-03-13"), said
    # The current month is not over: left out as before, and nothing needs saying.
    bars, said, _ = fetch(source, "2026-11-24", ticker="AAPL")
    assert bars[-1] == "2026-10-30" and not any("the prices end before it does" in w for w in said)


# --------------------------------------------------------- too short for the frequency (SD-11)
def test_a_period_without_a_completed_month_is_refused_with_the_way_out(tmp_path):
    with pytest.raises(DataSourceError) as error:
        fetch(write(tmp_path, DAYS), "2024-03-13", start="2024-03-04")
    assert str(error.value) == "AAA: its prices from 2024-03-04 to 2024-03-13 contain no completed month, so there is no monthly price. Choose a longer period, or Daily as the frequency."


def test_one_price_gives_no_return_and_the_log_says_so(tmp_path):
    source = write(tmp_path, DAYS)
    bars, said, _ = fetch(source, "2024-02-29", start="2024-02-05")
    assert bars == ["2024-02-29"]
    assert said == ["AAA: only one monthly price in the selected period, so there are no returns. Choose a longer period, or Daily as the frequency."]
    bars, said, _ = fetch(source, "2024-02-05", "Daily", start="2024-02-03")
    assert bars == ["2024-02-05"] and said == ["AAA: only one daily price in the selected period, so there are no returns. Choose a longer period."]
    assert not fetch(source, "2024-03-29", start="2024-02-05")[1], "two prices make a return"


def test_the_readme_steps_for_the_sample_give_returns():
    """The sample has three days: Monthly, the window's default, has nothing to show for them."""
    readme = (TOOL / "README.md").read_text(encoding="utf-8")
    steps = readme[readme.index("The included Offline CSV sample"):].split("\n\n")[0]
    assert "`test-files/`" in steps and "`2024-01-02`" in steps and "`2024-01-04`" in steps and "**Daily**" in steps
    source = OfflineCsvSource(str(TOOL / "test-files"))
    for ticker in ("AAPL", "MSFT", "XIU.TO"):
        bars, said, _ = fetch(source, "2024-01-04", "Daily", "2024-01-02", ticker)
        assert bars == ["2024-01-02", "2024-01-03", "2024-01-04"] and not said
        with pytest.raises(DataSourceError, match="no completed month"):
            fetch(source, "2024-01-04", "Monthly", "2024-01-02", ticker)
