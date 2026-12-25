"""A series is annualized only when it has a price for every period the factor counts, and it
uses one kind of price throughout (SW-04 and its desktop twins).

Expected values are worked out here from calendars and closed forms. The original case: the 260
weekday closes of 2025-11-25 to 2026-11-23 without the six months from 2026-03-02 were
annualized at 23.96% (complete: 11.20%) and called "Complete"; 3 adjusted closes in 210 rows
gave 9,812,898%; two files of one ticker, one without adjusted closes, gave +106%."""
import datetime as dt
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from analytics import align_price_series, compute_dashboard_metrics, compute_returns, spacing_warnings  # noqa: E402
from config import get_periods_per_year  # noqa: E402
from data_sources import DataSourceError, OfflineCsvSource  # noqa: E402
from market_data.service import MarketData  # noqa: E402

TODAY = dt.date(2026, 11, 24)
START, END = "2025-11-25", "2026-11-23"


def weekdays(first, last):
    return [d.date() for d in pd.bdate_range(first, last)]


YEAR = weekdays(START, END)
assert len(YEAR) == 260


def price(i):
    return 100 * math.exp(0.0004 * i + 0.012 * math.sin(1.7 * i))


def write(folder, name, rows, header="Date,Close,Currency"):
    (folder / name).write_text(header + "\n" + "".join(",".join(str(c) for c in row) + "\n" for row in rows), encoding="utf-8")


def analyse(folder, ticker, start=START, end=END, price_type="Close", frequency="Daily", return_type="Log"):
    """(the ticker's row of the table, everything said about it), as the window computes them."""
    source = OfflineCsvSource(str(folder), MarketData(None, http=lambda *_: (_ for _ in ()).throw(AssertionError("offline")), gateway_url=""))
    result = source.fetch_prices(ticker, start, end, price_type, frequency)
    prices = align_price_series({ticker: result.prices}, "Adj Close" if price_type.startswith("Adj") else "Close")
    prices.attrs["mics"] = {ticker: result.mic}
    table = compute_dashboard_metrics(prices, compute_returns(prices, return_type), get_periods_per_year(frequency), 0.03, return_type, window=(start, end), today=TODAY,
                                      incomplete={ticker: result.incomplete} if result.incomplete else None)
    return table.iloc[0], result.warnings + spacing_warnings(prices, frequency)


ANNUALIZED = ["Annualized Return", "Annualized Volatility", "Sharpe Ratio"]


def test_a_complete_year_keeps_its_figures(tmp_path):
    write(tmp_path, "FULL.csv", [(d, repr(price(i)), "USD") for i, d in enumerate(YEAR)])
    row, said = analyse(tmp_path, "FULL")
    total = price(259) / price(0) - 1
    assert row["Total Return"] == pytest.approx(total, rel=1e-12)
    assert row["Annualized Return"] == pytest.approx(math.exp(math.log(1 + total) / 259 * 252) - 1, rel=1e-9) and round(row["Annualized Return"], 4) == 0.1120
    assert row["Data Completeness"] == "Complete" and not any("annualized" in w for w in said)


def test_six_months_without_prices_give_no_annualized_figure_and_are_not_complete(tmp_path):
    hole = [(d, repr(price(i)), "USD") for i, d in enumerate(YEAR) if not dt.date(2026, 3, 2) <= d <= dt.date(2026, 8, 31)]
    write(tmp_path, "HOLE.csv", hole)
    row, said = analyse(tmp_path, "HOLE")
    assert row["Total Return"] == pytest.approx(price(259) / price(0) - 1, rel=1e-12) and row["Observations"] == 128
    assert row[ANNUALIZED].isna().all(), "it was 23.96%, 21.52% and 0.94"
    assert row["Max Drawdown"] < 0 and row["Data Completeness"] == "Partial: no prices 2026-02-27 to 2026-09-01"
    assert ("HOLE: annualized return, volatility and Sharpe ratio are left out. They assume a price for every trading day, but 131 of the 260 weekdays from 2025-11-25 to 2026-11-23 have none "
            "(nothing between 2026-02-27 and 2026-09-01). Total return and drawdown describe the prices there are.") in said


def test_one_missing_week_keeps_the_figures_and_is_said(tmp_path):
    write(tmp_path, "GAP.csv", [(d, repr(price(i)), "USD") for i, d in enumerate(YEAR) if not dt.date(2026, 5, 4) <= d <= dt.date(2026, 5, 8)])
    row, said = analyse(tmp_path, "GAP")
    assert row["Annualized Return"] == pytest.approx(math.exp(math.log(price(259) / price(0)) / 254 * 252) - 1, rel=1e-9)
    assert row["Data Completeness"] == "Partial: no prices 2026-05-01 to 2026-05-11"
    assert "GAP: it has no prices between 2026-05-01 and 2026-05-11, so its annualized return, volatility and Sharpe ratio are only approximate." in said


@pytest.mark.parametrize("keep, frequency, completeness, reason", [
    (lambda d: d.weekday() == 4, "Daily", "Partial: 204 of 256 weekdays missing", "a price for every trading day, but 204 of the 256 weekdays"),
    (lambda d: d.weekday() in (0, 3), "Daily", "Partial: 154 of 258 weekdays missing", "a price for every trading day, but 154 of the 258 weekdays"),
    (lambda d: d.day < 8, "Weekly", "Partial: 2025-12-05 to 2026-11-06", "a price for every week"),
])
def test_a_file_with_fewer_prices_than_the_frequency_chosen_is_not_annualized(tmp_path, keep, frequency, completeness, reason):
    """Weekly prices analysed as Daily were annualized with 252 periods of a week each."""
    write(tmp_path, "FEW.csv", [(d, repr(price(i)), "USD") for i, d in enumerate(YEAR) if keep(d)])
    row, said = analyse(tmp_path, "FEW", frequency=frequency)
    assert row[ANNUALIZED].isna().all() and row["Total Return"] == row["Total Return"]
    assert any(reason in w for w in said), said
    assert row["Data Completeness"] == completeness


def test_the_same_weekly_file_analysed_as_weekly_is_complete(tmp_path):
    rows = [(d, repr(price(i)), "USD") for i, d in enumerate(YEAR) if d.weekday() == 4]
    write(tmp_path, "WEEK.csv", rows)
    row, said = analyse(tmp_path, "WEEK", frequency="Weekly")
    n = len(rows) - 1
    assert row["Annualized Return"] == pytest.approx((float(rows[-1][1]) / float(rows[0][1])) ** (52 / n) - 1, rel=1e-9)
    assert row["Data Completeness"] == "Complete" and not any("annualized" in w for w in said)


def test_prices_on_weekends_are_not_trading_days(tmp_path):
    days = [YEAR[0] + dt.timedelta(days=k) for k in range(364)]
    write(tmp_path, "COIN.csv", [(d, repr(price(i)), "USD") for i, d in enumerate(days)])
    row, said = analyse(tmp_path, "COIN")
    assert row[ANNUALIZED].isna().all() and row["Data Completeness"] == "Irregular: 104 extra prices"
    assert any("They assume one price per trading day, but 104 of its 364 prices are on extra days (weekends)." in w for w in said)


def test_one_return_is_not_annualized_however_large(tmp_path):
    """(1 + 20) ** 252 overflowed and stopped the whole analysis; the website shows no figure for one return."""
    write(tmp_path, "TWO.csv", [("2026-11-19", 1, "USD"), ("2026-11-20", 21, "USD")])
    write(tmp_path, "THREE.csv", [("2026-11-18", 1, "USD"), ("2026-11-19", 1, "USD"), ("2026-11-20", 2000, "USD")])
    write(tmp_path, "DAY.csv", [("2026-11-19", 100, "USD"), ("2026-11-20", 98, "USD")])
    row, _ = analyse(tmp_path, "TWO", "2026-11-19", "2026-11-20")
    assert row["Total Return"] == 20 and math.isnan(row["Annualized Return"]) and math.isnan(row["Sharpe Ratio"])
    row, _ = analyse(tmp_path, "DAY", "2026-11-19", "2026-11-20")
    assert row["Total Return"] == pytest.approx(-0.02) and math.isnan(row["Annualized Return"]), "not -99.4% a year"
    row, _ = analyse(tmp_path, "THREE", "2026-11-18", "2026-11-20")
    assert row["Total Return"] == 1999 and math.isnan(row["Annualized Return"]), "2000 ** 126 is beyond any number"


def test_a_period_that_starts_with_a_holiday_week_is_complete_in_shanghai_and_tokyo(tmp_path):
    """National Day 2023 closed Shanghai for six weekdays from 29 September, Golden Week 2019 Tokyo for six from 29 April."""
    for ticker, start, first, end in (("600519.SS", "2023-09-29", "2023-10-09", "2023-12-29"), ("7203.T", "2019-04-29", "2019-05-07", "2019-09-30"), ("AAPL", "2023-09-29", "2023-10-09", "2023-12-29")):
        write(tmp_path, f"{ticker}.csv", [(d, repr(price(i)), "USD") for i, d in enumerate(weekdays(first, end))])
        row, _ = analyse(tmp_path, ticker, start, end)
        assert row["Data Completeness"] == ("Partial: from 2023-10-09" if ticker == "AAPL" else "Complete"), ticker


# ------------------------------------------------ one kind of price for the whole series
def test_three_adjusted_closes_in_210_rows_are_not_annualized_and_the_rest_is_said(tmp_path):
    rows = [(d, repr(price(i)), repr(price(i) * 0.98) if i in (50, 170, 259) else "", "USD") for i, d in enumerate(YEAR) if i >= 50]
    write(tmp_path, "SPARSE.csv", rows, "Date,Close,Adj Close,Currency")
    row, said = analyse(tmp_path, "SPARSE", start=str(YEAR[50]), price_type="Adjusted Close")
    assert row["Observations"] == 2 and row["Total Return"] == pytest.approx(price(259) / price(50) - 1, rel=1e-12)
    assert row[ANNUALIZED].isna().all() and row["Data Completeness"] == "Partial: 207 prices missing"
    assert any("SPARSE: 207 of 210 rows in the selected period have no Adj Close (" in w and w.endswith("Choose Close as the price type to use them.") for w in said)
    row, said = analyse(tmp_path, "SPARSE", start=str(YEAR[50]))
    assert row["Observations"] == 209 and row["Data Completeness"] == "Complete" and not any("annualized" in w or "left out" in w for w in said)


def test_two_files_of_one_ticker_never_mix_adjusted_and_plain_closes(tmp_path):
    """The original case: 100 with an adjusted close of 50, then 103 in a file without one, was a rise of 106%."""
    write(tmp_path, "a.csv", [(f"2026-01-{d:02d}", "MIX", 100, 50) for d in (5, 6, 7, 8, 9)], "Date,Ticker,Close,Adj Close")
    write(tmp_path, "b.csv", [(f"2026-01-{d:02d}", "MIX", 103) for d in (12, 13, 14, 15, 16)], "Date,Ticker,Close")
    row, said = analyse(tmp_path, "MIX", "2026-01-05", "2026-01-16", "Adjusted Close")
    assert row["Total Return"] == 0 and row["Observations"] == 4, "only the adjusted closes of the first file"
    assert row["Data Completeness"] == "Partial: to 2026-01-09" and any("MIX: 5 of 10 rows in the selected period have no Adj Close (2026-01-12, " in w for w in said)
    row, said = analyse(tmp_path, "MIX", "2026-01-05", "2026-01-16", "Close")
    assert row["Total Return"] == pytest.approx(0.03, rel=1e-12) and row["Data Completeness"] == "Complete"
    row, said = analyse(tmp_path, "MIX", "2026-01-12", "2026-01-16", "Adjusted Close")
    assert row["Observations"] == 4 and any("Falling back to Close" in w for w in said), "a period without any adjusted close uses plain closes, and says so"


def test_adjusted_closes_are_never_called_close(tmp_path):
    write(tmp_path, "ADJ.csv", [(d, repr(price(i)), "USD") for i, d in enumerate(YEAR)], "Date,Adj Close,Currency")
    with pytest.raises(DataSourceError, match="ADJ has adjusted closes only, and Close was requested. Choose Adjusted Close"):
        analyse(tmp_path, "ADJ")
    row, said = analyse(tmp_path, "ADJ", price_type="Adjusted Close")
    assert row["Observations"] == 259 and row["Data Completeness"] == "Complete" and not any("Falling back" in w for w in said)


def test_weekly_bars_need_one_adjusted_close_a_week(tmp_path):
    def rows(lacking):
        return [(d, repr(price(i)), "" if lacking(d) else repr(price(i) * 0.98), "USD") for i, d in enumerate(YEAR)]
    write(tmp_path, "OK.csv", rows(lambda d: d.weekday() in (1, 2)), "Date,Close,Adj Close,Currency")
    row, said = analyse(tmp_path, "OK", end="2026-11-20", price_type="Adjusted Close", frequency="Weekly")
    fridays = [i for i, d in enumerate(YEAR) if d.weekday() == 4]
    assert row["Total Return"] == pytest.approx(price(fridays[-1]) / price(fridays[0]) - 1, rel=1e-12) and row["Data Completeness"] == "Complete"
    write(tmp_path, "NO.csv", rows(lambda d: d.isocalendar()[1] == 20), "Date,Close,Adj Close,Currency")
    row, said = analyse(tmp_path, "NO", end="2026-11-20", price_type="Adjusted Close", frequency="Weekly")
    assert row["Data Completeness"] == "Partial: 1 price missing" and row["Annualized Return"] == row["Annualized Return"]
    assert any("NO: it has no prices between 2026-05-08 and 2026-05-22, so its annualized return, volatility and Sharpe ratio are only approximate." in w for w in said)
