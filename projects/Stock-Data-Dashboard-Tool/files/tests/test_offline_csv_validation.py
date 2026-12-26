"""Offline CSV files are read as written or refused with the place and the reason.

SD-01 day-first dates were guessed from the first row; SD-02 prices that are not plain
numbers vanished; SD-04 zero, negative or infinite rates and prices reached the figures;
SD-05 pence and pounds mixed in one series; SD-10 a file without a Date header was dated
1970-01-01. Every case goes through the same steps as the program (`analyse`), and the
expected figures are recomputed here in plain Python."""
import datetime as dt
import math
import statistics
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from analytics import (  # noqa: E402
    align_fx_rate, align_price_series, compute_dashboard_metrics, compute_returns, normalize_price_frames_to_currency)
from config import get_periods_per_year  # noqa: E402
from data_sources import DataSourceError, OfflineCsvSource, get_offline_fx_rate, load_offline_csv_folder, load_offline_fx_rates  # noqa: E402

HEADER = "Date,Ticker,Close,Adj Close,Currency"


def business_days(count, start=dt.date(2024, 1, 2)):
    out, day = [], start
    while len(out) < count:
        if day.weekday() < 5:
            out.append(day)
        day += dt.timedelta(days=1)
    return out


DAYS = business_days(126)  # 2 January to 25 June 2024
PRICES = {"AAA": [round(100 + 8 * math.sin(i / 7) + 0.05 * i, 2) for i in range(126)], "BBB": [round(950 + 90 * math.sin(i / 11), 2) for i in range(126)]}


def combined(date=lambda d: d.isoformat(), price=lambda p: f"{p:.2f}", currency=lambda t, i: "USD", header=HEADER, prices=PRICES):
    lines = [header]
    for ticker, series in prices.items():
        lines += [f"{date(d)},{ticker},{price(p)},{price(p)},{currency(ticker, i)}" for i, (d, p) in enumerate(zip(DAYS, series))]
    return "\n".join(lines) + "\n"


def write(folder, text, name="prices.csv"):
    (folder / name).write_text(text, encoding="utf-8")
    return folder


def analyse(folder, tickers=("AAA", "BBB"), normalize_to=None, start="2024-01-01", end="2024-06-25", frequency="Daily"):
    """main.run_analysis without the window: load, fetch, convert, align, measure."""
    source = OfflineCsvSource(str(folder))
    source._load()
    results = {t: source.fetch_prices(t, start, end, "Adjusted Close", frequency) for t in tickers}
    frames, currencies = {t: r.prices for t, r in results.items()}, {t: r.currency for t, r in results.items() if r.currency}
    warnings = [w for r in results.values() for w in r.warnings]
    if normalize_to:
        warnings += source.prepare_fx(currencies.values(), normalize_to, start, end)
        frames, more, currencies = normalize_price_frames_to_currency(frames, currencies, normalize_to, lambda a, b: source.fetch_fx_rate(a, b, start, end, frequency))
        warnings += more
    prices = align_price_series(frames, "Adj Close")
    prices.attrs["currencies"] = currencies
    table = compute_dashboard_metrics(prices, compute_returns(prices), get_periods_per_year(frequency), window=(start, end),
                                      incomplete={t: r.incomplete for t, r in results.items() if r.incomplete})
    return table.set_index("Ticker"), prices, warnings


def reference(series):
    """Total return, annualized volatility and maximum drawdown, in plain Python."""
    returns = [b / a - 1 for a, b in zip(series, series[1:])]
    peak, worst = series[0], 0.0
    for p in series:
        peak = max(peak, p)
        worst = min(worst, p / peak - 1)
    return series[-1] / series[0] - 1, statistics.stdev(returns) * math.sqrt(252), worst


def assert_matches(row, series):
    total, volatility, drawdown = reference(series)
    assert row["Total Return"] == pytest.approx(total, rel=1e-9)
    assert row["Annualized Volatility"] == pytest.approx(volatility, rel=1e-9)
    assert row["Max Drawdown"] == pytest.approx(drawdown, rel=1e-9)
    assert row["Observations"] == len(series) - 1


def refusal(folder):
    with pytest.raises(DataSourceError) as e:
        load_offline_csv_folder(str(folder))
    return str(e.value)


# ---------------------------------------------------------------- SD-01: dates
def test_iso_files_give_the_reference_figures(tmp_path):
    table, prices, warnings = analyse(write(tmp_path, combined()))
    for ticker, series in PRICES.items():
        assert_matches(table.loc[ticker], series)
        assert table.loc[ticker, "Data Completeness"] == "Complete"
    assert [d.date() for d in prices.index] == DAYS and warnings == []


@pytest.mark.parametrize("pattern", ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%m/%d/%Y", "%Y/%m/%d", "%Y%m%d", "%d %b %Y"])
def test_every_other_date_form_is_refused_and_never_guessed(tmp_path, pattern):
    """02/01/2024 is 2 January or 1 February; 51 of 126 rows were used, 48 on a wrong date."""
    message = refusal(write(tmp_path, combined(date=lambda d: d.strftime(pattern))))
    assert "prices.csv, line 2" in message and DAYS[0].strftime(pattern) in message
    assert "YYYY-MM-DD" in message and "252 rows" in message


def test_a_day_first_file_is_refused_whatever_its_first_row_is(tmp_path):
    lines = combined(date=lambda d: d.strftime("%d/%m/%Y")).splitlines()
    assert "15/01/2024" in refusal(write(tmp_path, "\n".join([lines[0]] + lines[10:]) + "\n"))


def test_one_row_in_another_form_is_refused_with_its_line(tmp_path):
    lines = combined().splitlines()
    lines[45] = lines[45].replace(DAYS[44].isoformat(), DAYS[44].strftime("%Y/%m/%d"))
    message = refusal(write(tmp_path, "\n".join(lines) + "\n"))
    assert "prices.csv, line 46" in message and DAYS[44].strftime("%Y/%m/%d") in message and "1 row" in message


@pytest.mark.parametrize("cell, reason", [("2024-02-30", "not a real calendar date"), ("", "empty"), ("45293", "not in the form"), ("2024-1-5", "not in the form"),
                                          ("2024-01-15 16:00", "not in the form"), ("2024-01-15 00:00:00-05:00", "not in the form"), ("２０２４-01-15", "not in the form")])
def test_unusable_date_cells_are_refused(tmp_path, cell, reason):
    message = refusal(write(tmp_path, f"Date,Close\n2024-01-12,100\n{cell},101\n", "AAA.csv"))
    assert "AAA.csv, line 3" in message and reason in message


def test_iso_dates_written_with_a_midnight_time_are_the_same_day(tmp_path):
    data = load_offline_csv_folder(str(write(tmp_path, "Date,Close\n2024-01-12 00:00:00,100\n2024-01-15T00:00,101\n2024-01-16 ,102\n", "AAA.csv")))
    assert [d.date().isoformat() for d in data["AAA"].index] == ["2024-01-12", "2024-01-15", "2024-01-16"]


# ---------------------------------------------------------------- SD-10: the Date header
@pytest.mark.parametrize("header", ["date,Ticker,Close,Adj Close,Currency", " DATE ,ticker,close,adj close,currency"])
def test_headers_are_matched_whatever_their_case(tmp_path, header):
    table, _prices, _warnings = analyse(write(tmp_path, combined(header=header)))
    assert_matches(table.loc["AAA"], PRICES["AAA"])
    assert table.loc["AAA", "Currency"] == "USD"


@pytest.mark.parametrize("header", ["Day,Ticker,Close,Adj Close,Currency", "Date;Ticker;Close;Adj Close;Currency"])
def test_a_missing_date_header_is_named_and_never_becomes_1970(tmp_path, header):
    text = combined(header=header)
    message = refusal(write(tmp_path, text.replace(",", ";") if ";" in header else text))
    assert "prices.csv" in message and "missing a Date column" in message and "1970" not in message
    assert header.split(",")[0] in message, "the columns it does have are listed"


def test_a_column_given_twice_is_refused(tmp_path):
    assert "more than one Adj Close column" in refusal(write(tmp_path, "Date,Close,Adj Close,Adjusted Close\n2024-01-12,1,1,2\n", "AAA.csv"))


# ---------------------------------------------------------------- SD-02 and SD-04: prices
def test_quoted_thousands_separators_are_read(tmp_path):
    table, _prices, warnings = analyse(write(tmp_path, combined(price=lambda p: f'"{p:,.2f}"')))
    assert any(p >= 1000 for p in PRICES["BBB"]) and any(p < 1000 for p in PRICES["BBB"])
    assert_matches(table.loc["BBB"], PRICES["BBB"])
    assert warnings == []


@pytest.mark.parametrize("cell, value", [("100", 100.0), ("+100.5", 100.5), (" 100.50 ", 100.5), (".5", 0.5), ("1e3", 1000.0), ('"1,234.56"', 1234.56), ('"1,234,567"', 1234567.0), ('"12,345,678.9"', 12345678.9)])
def test_accepted_number_forms(tmp_path, cell, value):
    data = load_offline_csv_folder(str(write(tmp_path, f"Date,Close\n2024-01-12,{cell}\n", "AAA.csv")))
    assert data["AAA"]["Close"].tolist() == [value]


@pytest.mark.parametrize("cell", ["abc", "$101.50", "101.50 USD", '"12,50"', '"1.234,56"', '"1,234"', '"12,34,567.0"', "0x10", "1_000", "(5.00)", "5%", "inf", "-inf", "Infinity", "1e999", "0", "-5", "-0.0", "١٠٠", "TRUE", "-"])
def test_anything_else_in_a_price_cell_is_refused_with_its_place(tmp_path, cell):
    message = refusal(write(tmp_path, f"Date,Close\n2024-01-12,100\n2024-01-15,{cell}\n2024-01-16,102\n", "AAA.csv"))
    assert "AAA.csv, line 3" in message and "Close" in message and "2024-01-15" in message and cell.strip('"') in message


def test_the_unselected_price_column_is_checked_too(tmp_path):
    assert "Adj Close" in refusal(write(tmp_path, "Date,Close,Adj Close\n2024-01-12,100,x\n", "AAA.csv"))


@pytest.mark.parametrize("header, row, cells", [("Date,Close,Adj Close", "2024-01-12,1,234.56,1,234.56", 5), ("Date,Close,Volume", "2024-01-12,1,234.56,", 4)])
def test_an_unquoted_thousands_separator_cannot_shift_the_columns(tmp_path, header, row, cells):
    message = refusal(write(tmp_path, f"{header}\n{row}\n", "AAA.csv"))
    assert "AAA.csv, line 2" in message and f"{cells} cells" in message and "3 columns" in message


def test_a_decimal_comma_that_fills_close_and_adjusted_close_is_recognised(tmp_path):
    """12,50 / 12,60 / 12,70 without quotes under Date,Close,Adj Close: no row has a cell too
    many, and the program measured adjusted closes of 50, 60 and 70 (MDW-02)."""
    message = refusal(write(tmp_path, "Date,Close,Adj Close\n2026-01-02,12,50\n2026-01-05,12,60\n2026-01-06,12,70\n", "XIU.TO.csv"))
    assert message.startswith("XIU.TO.csv: XIU.TO: Close and Adj Close look like the two halves of one number (12 and 50 on 2026-01-02)")
    assert "decimal point" in message
    assert "AAA" in refusal(write(tmp_path, "Date,Ticker,Close,Adj Close,Currency\n2026-01-02,AAA,12,5,CAD\n2026-01-05,AAA,12,6,CAD\n2026-01-06,AAA,12,7,CAD\n2026-01-07,AAA,13,1,CAD\n", "XIU.TO.csv"))


@pytest.mark.parametrize("rows", [
    "2026-01-28,2850,2810\n2026-01-29,2900,2859\n2026-01-30,2880,2880\n2026-02-02,2895,2895",  # whole prices, one dividend (Tokyo)
    "2026-01-30,20.10,12.05\n2026-02-27,19.05,12.41\n2026-03-31,18.20,12.90\n2026-04-30,17.44,13.41",  # a fund that pays 8 % a month
    "2026-01-02,12,50\n2026-01-05,13,60",  # two rows prove nothing
])
def test_real_adjusted_closes_are_not_mistaken_for_one(tmp_path, rows):
    data = load_offline_csv_folder(str(write(tmp_path, f"Date,Close,Adj Close\n{rows}\n", "AAA.csv")))
    assert data["AAA"]["Close"].tolist() == [float(r.split(",")[1]) for r in rows.split("\n")]


def test_empty_rows_short_rows_and_line_numbers(tmp_path):
    text = "Date,Close,Note\n\n2024-01-12,100\n,,\n2024-01-15,101,\"two\nlines\"\n2024-01-16,x,\n"
    assert "AAA.csv, line 7" in refusal(write(tmp_path, text, "AAA.csv"))
    data = load_offline_csv_folder(str(write(tmp_path, text.replace(",x,", ",102,"), "AAA.csv")))
    assert data["AAA"]["Close"].tolist() == [100, 101, 102]


def test_a_quote_that_is_never_closed_cannot_swallow_the_rest_of_the_file(tmp_path):
    assert "cannot be read as a CSV file" in refusal(write(tmp_path, 'Date,Close,Note\n2024-01-12,100,"open\n2024-01-15,101,x\n', "AAA.csv"))


def test_a_ticker_may_be_called_na(tmp_path):
    data = load_offline_csv_folder(str(write(tmp_path, "Date,Ticker,Close\n2024-01-12,NA,100\n2024-01-12,NULL,5\n")))
    assert set(data) == {"NA", "NULL"}


@pytest.mark.parametrize("blank", ["", "N/A", "#N/A", "nan", "null", " "])
def test_missing_prices_are_counted_named_and_not_called_complete(tmp_path, blank):
    lines = combined().splitlines()
    for i in range(30, 40):
        day, ticker, _close, _adj, currency = lines[1 + i].split(",")
        lines[1 + i] = f"{day},{ticker},{blank},{blank},{currency}"
    table, _prices, warnings = analyse(write(tmp_path, "\n".join(lines) + "\n"))
    assert table.loc["AAA", "Data Completeness"] == "Partial: 10 prices missing" and table.loc["BBB", "Data Completeness"] == "Complete"
    assert len(warnings) == 1 and "AAA" in warnings[0] and "10 of 126" in warnings[0] and DAYS[30].isoformat() in warnings[0]
    assert_matches(table.loc["AAA"], PRICES["AAA"][:30] + PRICES["AAA"][40:])


def test_a_missing_month_end_uses_the_last_price_of_the_month_as_online(tmp_path):
    text = "Date,Close\n2024-01-30,100\n2024-01-31,\n2024-02-28,110\n2024-02-29,120\n"
    result = OfflineCsvSource(str(write(tmp_path, text, "AAA.csv"))).fetch_prices("AAA", "2024-01-01", "2024-02-29", "Close", "Monthly")
    assert result.prices["Close"].tolist() == [100, 120] and any("1 of 4" in w for w in result.warnings)
    assert result.incomplete == "Partial: 1 price missing"


def test_a_price_missing_inside_a_month_does_not_affect_monthly_bars(tmp_path):
    text = "Date,Close\n2024-01-30,\n2024-01-31,100\n2024-02-28,\n2024-02-29,120\n"
    result = OfflineCsvSource(str(write(tmp_path, text, "AAA.csv"))).fetch_prices("AAA", "2024-01-01", "2024-02-29", "Close", "Monthly")
    assert result.prices["Close"].tolist() == [100, 120] and result.incomplete is None and any("2 of 4" in w for w in result.warnings)


def test_a_file_that_covers_part_of_the_period_is_partial(tmp_path):
    table, _prices, _warnings = analyse(write(tmp_path, combined()), end="2024-12-31")
    assert set(table["Data Completeness"]) == {"Partial: to 2024-06-25"}


# ---------------------------------------------------------------- SD-05: currencies and units
def pence(share):
    """AAA in pence for the first `share` rows (or all), BBB in pounds."""
    return {"AAA": [round(p * 100, 2) if i < share else p for i, p in enumerate(PRICES["AAA"])], "BBB": PRICES["BBB"]}


def test_pence_and_pound_rows_of_one_ticker_are_converted_row_by_row(tmp_path):
    text = combined(prices=pence(63), currency=lambda t, i: "GBp" if t == "AAA" and i < 63 else "GBP")
    table, prices, warnings = analyse(write(tmp_path, text))
    assert_matches(table.loc["AAA"], PRICES["AAA"])
    assert prices["AAA"].tolist() == pytest.approx(PRICES["AAA"], rel=1e-12) and table.loc["AAA", "Currency"] == "GBP"
    assert len(warnings) == 1 and "63 of 126" in warnings[0] and "GBp" in warnings[0]


@pytest.mark.parametrize("code, major", [("GBp", "GBP"), ("GBX", "GBP"), ("GBx", "GBP"), ("gbx", "GBP"), ("ZAc", "ZAR"), ("ZAC", "ZAR"), ("ILA", "ILS")])
def test_every_spelling_of_a_minor_unit_is_converted(tmp_path, code, major):
    result = OfflineCsvSource(str(write(tmp_path, f"Date,Close,Currency\n2024-01-12,41200,{code}\n2024-01-15,41500,{code}\n", "AAA.csv"))).fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily")
    assert result.currency == major and result.prices["Close"].tolist() == pytest.approx([412.0, 415.0])
    assert set(result.prices["Currency"]) == {major} and any(f"1/100 {major}" in w for w in result.warnings)


@pytest.mark.parametrize("code, currency", [("GBP", "GBP"), ("gbp", "GBP"), ("usd", "USD"), (" CAD ", "CAD")])
def test_major_currencies_are_never_scaled(tmp_path, code, currency):
    result = OfflineCsvSource(str(write(tmp_path, f"Date,Close,Currency\n2024-01-12,412,{code}\n", "AAA.csv"))).fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily")
    assert result.currency == currency and result.prices["Close"].tolist() == [412.0] and result.warnings[1:] == []


@pytest.mark.parametrize("second", ["CAD", "GBp", "GBP", "EUR"])
def test_two_currencies_in_one_series_are_refused(tmp_path, second):
    source = OfflineCsvSource(str(write(tmp_path, f"Date,Close,Currency\n2024-01-12,100,USD\n2024-01-15,101,{second}\n", "AAA.csv")))
    with pytest.raises(DataSourceError, match="more than one currency") as e:
        source.fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily")
    assert "USD" in str(e.value) and second in str(e.value)


@pytest.mark.parametrize("rows", ["2024-01-12,41200,GBp\n2024-01-15,413,GBP\n2024-01-16,414,", "2024-01-12,41200,GBp\n2024-01-16,414,", "2024-01-12,412,GBP\n2024-01-16,41400,"])
def test_pence_and_pounds_with_unlabelled_rows_cannot_be_told_apart(tmp_path, rows):
    """An unlabelled 414 after 41200 GBp read as pence was a return of -99%."""
    source = OfflineCsvSource(str(write(tmp_path, f"Date,Close,Currency\n{rows}\n", "AAA.csv")))
    # The same answer for any window: a unit does not depend on the dates selected.
    for start in ("2024-01-01", "2024-01-16"):
        with pytest.raises(DataSourceError, match="AAA: 1 row with a price names no currency"):
            source.fetch_prices("AAA", start, "2024-01-31", "Close", "Daily")


def test_two_files_of_one_ticker_only_one_naming_pence_are_refused(tmp_path):
    write(tmp_path, "Date,Ticker,Close,Currency\n2024-01-12,AAA,41200,GBp\n", "a.csv")
    write(tmp_path, "Date,Ticker,Close\n2024-01-15,AAA,413\n", "b.csv")
    with pytest.raises(DataSourceError, match="names no currency"):
        OfflineCsvSource(str(tmp_path)).fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily")


def test_an_unlabelled_row_without_a_price_needs_no_unit(tmp_path):
    source = OfflineCsvSource(str(write(tmp_path, "Date,Close,Currency\n2024-01-12,41200,GBp\n2024-01-15,,\n2024-01-16,414,GBP\n", "AAA.csv")))
    assert source.fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily").prices["Close"].tolist() == [412.0, 414.0]


def test_unlabelled_rows_beside_one_plain_currency_are_counted(tmp_path):
    source = OfflineCsvSource(str(write(tmp_path, "Date,Close,Currency\n2024-01-12,100,USD\n2024-01-15,101,\n2024-01-16,102,\n", "AAA.csv")))
    result = source.fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily")
    assert result.currency == "USD" and result.prices["Close"].tolist() == [100.0, 101.0, 102.0]
    assert any("2 of 3" in w and "name no currency" in w and "USD" in w for w in result.warnings)


@pytest.mark.parametrize("cell, reason", [("", "is empty"), ("  ", "is empty"), ("#N/A", "is empty"), ("A\x01A", "control character")])
def test_a_row_without_a_usable_ticker_is_refused_not_lost(tmp_path, cell, reason):
    """The row went to a ticker named after the file, and AAA was measured without it."""
    message = refusal(write(tmp_path, f"Date,Ticker,Close\n2024-01-12,AAA,100\n2024-01-15,{cell},50\n2024-01-16,AAA,101\n"))
    assert "prices.csv, line 3" in message and "Ticker" in message and reason in message


def test_a_ticker_column_left_blank_throughout_uses_the_file_name(tmp_path):
    source = OfflineCsvSource(str(write(tmp_path, "Date,Ticker,Close\n2024-01-12,,100\n2024-01-15,,101\n", "AAA.csv")))
    assert source.fetch_prices("AAA", "2024-01-01", "2024-01-31", "Close", "Daily").prices["Close"].tolist() == [100.0, 101.0]


@pytest.mark.parametrize("cell", ["=1+1", "US$", "Gbp", "DOLLAR", "£"])
def test_a_currency_cell_that_is_not_a_code_is_refused(tmp_path, cell):
    message = refusal(write(tmp_path, f"Date,Close,Currency\n2024-01-12,100,{cell}\n", "AAA.csv"))
    assert "AAA.csv, line 2" in message and "Currency" in message and cell in message


# ---------------------------------------------------------------- SD-04: offline exchange rates
RATES = [round(1.35 + 0.001 * i, 4) for i in range(126)]


def with_rates(folder, rates, pair="USDCAD"):
    write(folder, combined(currency=lambda t, i: "USD" if t == "AAA" else "CAD"))
    return write(folder, "Date,Pair,Rate\n" + "\n".join(f"{d},{pair},{r}" for d, r in zip(DAYS, rates)) + "\n", "fx_rates.csv")


def test_valid_rates_convert_by_hand(tmp_path):
    table, _prices, _warnings = analyse(with_rates(tmp_path, RATES), normalize_to="CAD")
    assert_matches(table.loc["AAA"], [p * r for p, r in zip(PRICES["AAA"], RATES)])
    assert_matches(table.loc["BBB"], PRICES["BBB"])
    assert set(table["Currency"]) == {"CAD"}


def test_an_inverse_pair_converts_by_hand(tmp_path):
    table, _prices, _warnings = analyse(with_rates(tmp_path, RATES, pair="CADUSD"), normalize_to="CAD")
    assert_matches(table.loc["AAA"], [p / r for p, r in zip(PRICES["AAA"], RATES)])


@pytest.mark.parametrize("pair", ["USDCAD", "CADUSD"])
@pytest.mark.parametrize("position", [0, 60, 125])
@pytest.mark.parametrize("rate", ["0", "-1.36", "inf", "abc", "1e-320"])
def test_an_unusable_rate_stops_the_run_and_never_reaches_a_figure(tmp_path, pair, position, rate):
    """A 0 gave a maximum drawdown or total return of -100%, a negative rate -193.6%."""
    rates = [*RATES[:position], rate, *RATES[position + 1:]]
    with pytest.raises(DataSourceError) as e:
        analyse(with_rates(tmp_path, rates, pair), normalize_to="CAD")
    message = str(e.value)
    assert "fx_rates.csv" in message and rate in message and f"line {position + 2}" in message


def test_a_rate_left_blank_uses_the_previous_fixing_as_on_a_holiday(tmp_path):
    rates = [*RATES[:60], "", *RATES[61:]]
    table, _prices, _warnings = analyse(with_rates(tmp_path, rates), normalize_to="CAD")
    assert_matches(table.loc["AAA"], [p * r for p, r in zip(PRICES["AAA"], [*RATES[:60], RATES[59], *RATES[61:]])])


@pytest.mark.parametrize("text, reason", [
    ("Date,Pair,Rate\n02/01/2024,USDCAD,1.35\n", "YYYY-MM-DD"),
    ("Date,Pair,Rate\n2024-01-02,GBpCAD,0.017\n", "GBP"),
    ("Date,Pair,Rate\n2024-01-02,USD/CAD,1.35\n", "USD/CAD"),
    ("Date,Pair,Rate\n2024-01-02,USDCAD,1.35\n2024-01-02,USDCAD,1.36\n", "more than one rate"),
    ("Day,Pair,Rate\n2024-01-02,USDCAD,1.35\n", "Date, Pair and Rate"),
])
def test_unusable_rate_files_are_refused_with_the_reason(tmp_path, text, reason):
    with pytest.raises(DataSourceError) as e:
        load_offline_fx_rates(str(write(tmp_path, text, "fx_rates.csv")))
    assert "fx_rates.csv" in str(e.value) and reason in str(e.value)


def test_no_rate_file_and_the_same_currency_need_no_rate(tmp_path):
    assert load_offline_fx_rates(str(tmp_path)) == {}
    assert get_offline_fx_rate({}, "CAD", "CAD") is None and get_offline_fx_rate({}, "USD", "CAD") is None


def test_no_invalid_rate_passes_the_alignment_either():
    import pandas as pd
    for bad in (0.0, -1.0, float("inf")):
        with pytest.raises(ValueError, match="exchange rate"):
            align_fx_rate(pd.Series([1.3, bad], index=pd.to_datetime(["2024-01-02", "2024-01-03"])), pd.to_datetime(["2024-01-03"]))


def test_total_return_and_drawdown_use_the_same_prices_as_the_returns():
    import pandas as pd
    prices = pd.DataFrame({"A": [100.0, 0.0, 110.0, float("inf"), 121.0, -5.0]}, index=pd.bdate_range("2024-01-02", periods=6))
    row = compute_dashboard_metrics(prices, compute_returns(prices), 252).iloc[0]
    assert (row["Total Return"], row["Max Drawdown"], row["Observations"]) == (pytest.approx(0.21), 0.0, 2)


# ------------------------------------------------------ files that are not UTF-8 text (SD-09)
@pytest.mark.parametrize("encoding, header", [("utf-16", HEADER), ("utf-16-le", HEADER), ("utf-16-be", HEADER), ("cp1252", HEADER.replace("Currency", "Currency,Soci\u00e9t\u00e9"))])
def test_a_file_in_another_encoding_is_named_with_the_way_to_save_it(tmp_path, encoding, header):
    """Excel's "Unicode Text" is UTF-16 and its plain "CSV" is the Windows code page."""
    text = combined(header=header)
    (tmp_path / "from excel.csv").write_bytes(text.encode(encoding))
    with pytest.raises(DataSourceError) as error:
        load_offline_csv_folder(str(tmp_path))
    assert str(error.value) == 'from excel.csv is not a UTF-8 text file. In Excel, save it as "CSV UTF-8 (Comma delimited)".'
    (tmp_path / "from excel.csv").write_bytes(text.encode("utf-8-sig"))
    assert sorted(load_offline_csv_folder(str(tmp_path))) == ["AAA", "BBB"], "the same file as Excel's CSV UTF-8 is read"


@pytest.mark.parametrize("stamp", [lambda d: f"{d} 00:00:00-05:00", lambda d: f"{d} 00:00:00{'-05:00' if d < dt.date(2024, 3, 10) else '-04:00'}"])
def test_dates_with_a_utc_offset_are_named_with_their_line(tmp_path, stamp):
    with pytest.raises(DataSourceError) as error:
        load_offline_csv_folder(str(write(tmp_path, combined(date=stamp))))
    assert str(error.value).startswith('prices.csv, line 2: Date "2024-01-02 00:00:00-05:00" is not in the form YYYY-MM-DD. 252 rows of 252 cannot be used.')
    assert "Write every date as YYYY-MM-DD" in str(error.value)


def test_a_file_that_cannot_be_opened_is_named(tmp_path):
    write(tmp_path, combined())
    (tmp_path / "archive.csv").mkdir()  # opening it fails, as a file locked by another program does
    with pytest.raises(DataSourceError, match=r"^archive\.csv cannot be opened \(.+\)\. If another program has it open, close it there and try again\.$"):
        load_offline_csv_folder(str(tmp_path))
