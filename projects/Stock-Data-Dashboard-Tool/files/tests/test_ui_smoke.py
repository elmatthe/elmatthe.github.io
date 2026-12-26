"""The Tk window runs a full analysis from the bundled CSV sample (needs a display).

Skipped without a display; on Linux CI it runs under Xvfb. Exercises the whole
pipeline in main.py (data source, analytics, charts, exports) rather than a stub.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
tk = pytest.importorskip("tkinter")
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    pytest.skip("no display (run under xvfb-run)", allow_module_level=True)


def _window(main):
    """The app's window. On Windows, Tcl under pytest now and then fails to read one of its own
    library files, a different one each time; a new attempt works. No display fails every time."""
    for _ in range(5):
        try:
            return main.StockAnalyticsApp()
        except tk.TclError as error:
            reason = error
    pytest.skip(f"no display: {reason}")


def test_saved_keys_that_cannot_be_read_are_mentioned_at_the_start(tmp_path, monkeypatch):
    import main
    monkeypatch.setattr(main, "RUNTIME_DIR", tmp_path)
    monkeypatch.setenv("MD_GATEWAY_URL", "")
    (tmp_path / "keys.json").write_text('{"alphavantage": {"key": "AVKEY12', encoding="utf-8")
    app = _window(main)
    for _ in range(2):  # also after the gateway check has redrawn the line
        assert "Sources, in the order tried" in app.sources_line.cget("text") and "keys.json could not be read" in app.sources_line.cget("text")
        app._refresh_sources_line()
    assert (tmp_path / "keys.json").read_text(encoding="utf-8").endswith("AVKEY12"), "the file is kept"
    app.destroy()


def test_offline_csv_analysis_and_export(tmp_path, monkeypatch):
    import matplotlib
    matplotlib.use("Agg")
    import main
    from tkinter import messagebox
    for name in ("showwarning", "showinfo", "showerror"):
        monkeypatch.setattr(messagebox, name, lambda *a, **k: None)
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(main, "RUNTIME_DIR", tmp_path / "runtime")
    # The window checks the gateway at start-up; a unit test never reaches the live one.
    monkeypatch.setenv("MD_GATEWAY_URL", "")
    app = _window(main)
    assert app.source_var.get() == "Market data (your source list)" and main.SOURCES == ["Market data (your source list)", "Offline CSV"]
    assert "Sources, in the order tried: 1. Yahoo Finance" in app.sources_line.cget("text")
    app._sources_dialog()
    dialog = app.sources_window
    assert [dialog.tree.item(i)["values"][1] for i in dialog.tree.get_children()][0] == "Yahoo Finance"
    assert "not used here (price history not available)" in dialog.tree.item("finnhub")["values"][3], "a quote-only source is shown as such"
    dialog.top.destroy()
    app.source_var.set("Offline CSV")
    app.start_var.set("2024-01-01")
    app.end_var.set("2024-01-05")
    app.frequency_var.set("Daily")
    app.risk_free_var.set("4")
    app.export_folder_var.set(str(tmp_path / "exports"))
    rows = [r for r in app.ticker_rows if r["ticker"].get()]
    assert len(rows) >= 2
    app.run_analysis()
    assert app.current_results, app.logs_text.get("1.0", "end")
    assert app.current_results["settings"]["risk_free_rate"] == pytest.approx(0.04), "risk-free entered in percent"
    app.export_results()
    workbooks = list((tmp_path / "exports").glob("stock_analysis_*.xlsx"))
    assert workbooks
    import openpyxl
    wb = openpyxl.load_workbook(workbooks[0])
    assert {"Prices", "Returns", "Settings", "Dashboard Metrics"} <= set(wb.sheetnames)
    app.destroy()


@pytest.fixture
def offline_app(tmp_path, monkeypatch):
    """The window on a folder of CSV files the test writes, with every message recorded."""
    import matplotlib
    matplotlib.use("Agg")
    import main
    from tkinter import messagebox
    said = []
    for name in ("showwarning", "showinfo", "showerror"):
        monkeypatch.setattr(messagebox, name, lambda title, text="", **k: said.append((title, text)))
    monkeypatch.setattr(main, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setenv("MD_GATEWAY_URL", "")
    app = _window(main)
    folder = tmp_path / "csv"
    folder.mkdir()
    app.source_var.set("Offline CSV")
    app.offline_folder_var.set(str(folder))
    app.frequency_var.set("Daily")
    app.price_type_var.set("Close")
    for row, ticker in zip(app.ticker_rows, ["AAA", "BBB", "", "", "", ""]):
        row["ticker"].set(ticker)
        row["currency"].set("USD")
    app.start_var.set("2024-01-01")
    app.end_var.set("2024-12-31")
    yield app, folder, said
    app.destroy()


def _prices(ticker, start, end):
    import pandas as pd
    return "".join(f"{day:%Y-%m-%d},{ticker},{100 + i % 7},USD\n" for i, day in enumerate(pd.bdate_range(start, end)))


def test_a_half_year_of_prices_is_never_called_complete_in_the_window_or_the_export(offline_app, tmp_path):
    """Both tickers miss the same half: compared only with each other they would look complete."""
    app, folder, _ = offline_app
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + _prices("AAA", "2024-07-01", "2024-12-31") + _prices("BBB", "2024-07-01", "2024-12-31"), encoding="utf-8")

    def completeness() -> dict:
        app.run_analysis()
        assert app.current_results, app.logs_text.get("1.0", "end")
        column = list(app.dashboard_tree["columns"]).index("Data Completeness")
        return {v[0]: v[column] for v in (app.dashboard_tree.item(i)["values"] for i in app.dashboard_tree.get_children())}

    assert completeness() == {"AAA": "Partial: from 2024-07-01", "BBB": "Partial: from 2024-07-01"}
    covered = app.current_results["settings"]["dates_covered"]
    assert covered == "AAA: 2024-07-01 to 2024-12-31 (Partial: from 2024-07-01) | BBB: 2024-07-01 to 2024-12-31 (Partial: from 2024-07-01)"
    app.export_folder_var.set(str(tmp_path / "exports"))
    app.export_results()
    import openpyxl
    book = openpyxl.load_workbook(next((tmp_path / "exports").glob("stock_analysis_*.xlsx")))
    assert covered in [c.value for row in book["Settings"].iter_rows() for c in row], "the export says which dates each figure covers"
    app.start_var.set("2024-07-01")
    assert completeness() == {"AAA": "Complete", "BBB": "Complete"}


def test_a_day_first_file_gives_a_message_with_the_line_and_no_result(offline_app):
    app, folder, said = offline_app
    (folder / "eu.csv").write_text("Date,Ticker,Close,Currency\n03/01/2024,AAA,100,USD\n04/01/2024,AAA,101,USD\n", encoding="utf-8")
    app.run_analysis()
    assert not app.current_results
    title, text = said[-1]
    assert title == "Offline CSV folder problem" and "eu.csv" in text and "line 2" in text and "03/01/2024" in text, said


def test_the_start_date_must_be_before_the_end_date(offline_app):
    app, folder, said = offline_app
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + _prices("AAA", "2024-01-01", "2024-12-31") + _prices("BBB", "2024-01-01", "2024-12-31"), encoding="utf-8")
    for start, end, reason in [("2024-12-31", "2024-01-01", "start date must be before the end date"), ("2024-01-01", "", "YYYY-MM-DD"), ("", "2024-12-31", "YYYY-MM-DD"), ("01/02/2024", "2024-12-31", "YYYY-MM-DD")]:
        app.start_var.set(start)
        app.end_var.set(end)
        app.run_analysis()
        assert not app.current_results and reason in said[-1][1], said[-1]


def test_missing_prices_are_said_in_the_log_the_table_and_the_export(offline_app, tmp_path):
    app, folder, _ = offline_app
    rows = _prices("AAA", "2024-01-01", "2024-12-31").replace("2024-03-05,AAA,", "2024-03-05,AAA,N/A;").splitlines()
    rows = [r.split(",")[0] + ",AAA,N/A,USD" if "N/A;" in r else r for r in rows]
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + "\n".join(rows) + "\n" + _prices("BBB", "2024-01-01", "2024-12-31"), encoding="utf-8")
    app.run_analysis()
    metrics = app.current_results["metrics"].set_index("Ticker")["Data Completeness"]
    assert metrics.to_dict() == {"AAA": "Partial: 1 price missing", "BBB": "Complete"}
    assert "1 of 262 rows" in app.logs_text.get("1.0", "end") and "2024-03-05" in app.logs_text.get("1.0", "end")
    app.export_folder_var.set(str(tmp_path / "exports"))
    app.export_results()
    folder_csv = next((tmp_path / "exports").glob("stock_analysis_csv_*"))
    assert "2024-03-05" in (folder_csv / "warnings.csv").read_text(encoding="utf-8")


def test_prices_lost_for_want_of_an_exchange_rate_are_not_complete(offline_app):
    app, folder, _ = offline_app
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + _prices("AAA", "2024-01-01", "2024-12-31") + _prices("BBB", "2024-01-01", "2024-12-31").replace("USD", "CAD"), encoding="utf-8")
    import pandas as pd
    days = [d for d in pd.bdate_range("2024-01-01", "2024-12-31") if not pd.Timestamp("2024-04-01") <= d <= pd.Timestamp("2024-09-30")]
    (folder / "fx_rates.csv").write_text("Date,Pair,Rate\n" + "".join(f"{d:%Y-%m-%d},USDCAD,1.35\n" for d in days), encoding="utf-8")
    app.normalize_currency_var.set("CAD")
    app.run_analysis()
    metrics = app.current_results["metrics"].set_index("Ticker")["Data Completeness"]
    # Rates end on 29 March and serve for 7 days, to 5 April: 126 weekdays from 8 April to 30 September.
    assert metrics.to_dict() == {"AAA": "Partial: 126 prices without an exchange rate", "BBB": "Complete"}


@pytest.mark.parametrize("incomplete, words", [(None, "tried first"), ("Partial: from 2024-03-01", "also tried")])
def test_the_export_does_not_say_a_later_source_was_tried_first(offline_app, monkeypatch, incomplete, words):
    """A partial series is kept only after the sources below it were asked as well."""
    import main
    import pandas as pd
    from data_sources import BaseDataSource, PriceDataResult

    class Source(BaseDataSource):
        def fetch_prices(self, ticker, *_):
            index = pd.bdate_range("2024-03-01", "2024-12-31")
            prices = pd.DataFrame({"Close": range(100, 100 + len(index)), "Adj Close": range(100, 100 + len(index))}, index=index, dtype=float)
            return PriceDataResult(ticker, ticker, "USD", prices, source="Yahoo Finance", tried=["Marketstack: network problem"], incomplete=incomplete)
    app, _folder, _said = offline_app
    monkeypatch.setattr(main, "get_data_source", lambda *a: Source())
    app.run_analysis()
    assert app.current_results["settings"]["series_sources"].startswith(f"AAA: Yahoo Finance; {words}: Marketstack: network problem | BBB:")


def test_a_hole_in_a_file_is_said_in_the_window_and_leaves_the_annualized_cells_empty(offline_app):
    app, folder, _ = offline_app
    hole = "".join(r + "\n" for r in _prices("AAA", "2024-01-01", "2024-12-31").splitlines() if not "2024-03-01" <= r[:10] <= "2024-08-30")
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + hole + _prices("BBB", "2024-01-01", "2024-12-31"), encoding="utf-8")
    app.run_analysis()
    columns = list(app.dashboard_tree["columns"])
    shown = {v[0]: dict(zip(columns, v)) for v in (app.dashboard_tree.item(i)["values"] for i in app.dashboard_tree.get_children())}
    assert [shown["AAA"][c] for c in ("Annualized Return", "Annualized Volatility", "Sharpe Ratio")] == ["", "", ""] and shown["AAA"]["Total Return"] != ""
    assert shown["AAA"]["Data Completeness"] == "Partial: no prices 2024-02-29 to 2024-09-02" and shown["BBB"]["Data Completeness"] == "Complete" and shown["BBB"]["Annualized Volatility"] != ""
    assert "AAA: annualized return, volatility and Sharpe ratio are left out." in app.logs_text.get("1.0", "end")
    rolling, *_rest = app._rolling_chart_inputs(app.current_results["prices"], app.current_results["returns"], "Daily", "Simple")
    assert list(rolling.columns) == ["BBB"], "the rolling-volatility chart annualizes too"


@pytest.mark.parametrize("currencies, left", [(("EUR", "EUR"), 0), (("CAD", "EUR"), 1)])
def test_no_ticker_convertible_gives_the_reason_and_one_left_gives_its_results(offline_app, currencies, left):
    """It stopped with "Analysis failed: no types given"."""
    app, folder, said = offline_app
    rows = "".join(_prices(t, "2024-01-01", "2024-12-31").replace("USD", c) for t, c in zip(("AAA", "BBB"), currencies))
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + rows, encoding="utf-8")
    app.normalize_currency_var.set("CAD")
    app.run_analysis()
    messages = " ".join(f"{title}: {text}" for title, text in said)
    if left:
        assert list(app.current_results["metrics"]["Ticker"]) == ["AAA"]
    else:
        assert "None of the securities can be shown in CAD" in messages and "EUR->CAD" in messages and "Analysis failed" not in messages
        assert not app.current_results


def test_the_window_knows_which_exchange_a_ticker_is_from(offline_app):
    """National Day 2023 closed mainland China for six weekdays, from the first day of this period."""
    app, folder, _ = offline_app
    for row, ticker in zip(app.ticker_rows, ["600519.SS", "AAA"]):
        row["ticker"].set(ticker)
    (folder / "p.csv").write_text("Date,Ticker,Close,Currency\n" + _prices("600519.SS", "2023-10-09", "2023-12-29") + _prices("AAA", "2023-10-09", "2023-12-29"), encoding="utf-8")
    app.start_var.set("2023-09-29")
    app.end_var.set("2023-12-29")
    app.run_analysis()
    assert app.current_results["metrics"].set_index("Ticker")["Data Completeness"].to_dict() == {"600519.SS": "Complete", "AAA": "Partial: from 2023-10-09"}


def test_the_sample_at_the_default_frequency_says_what_to_change(offline_app):
    """SD-11: three days have no completed month. The window showed a table without figures."""
    import main
    app, _folder, said = offline_app
    app.offline_folder_var.set(str(Path(main.__file__).resolve().parents[1] / "test-files"))
    for row, ticker in zip(app.ticker_rows, ["AAPL", "MSFT", "XIU.TO"]):
        row["ticker"].set(ticker)
        row["currency"].set("CAD" if ticker == "XIU.TO" else "USD")
    app.start_var.set("2024-01-02")
    app.end_var.set("2024-01-04")
    app.frequency_var.set("Monthly")
    app.run_analysis()
    assert not app.current_results
    title, text = said[-1]
    assert title == "Offline CSV date range" and "AAPL: its prices from 2024-01-02 to 2024-01-04 contain no completed month" in text and "Daily" in text, said
    assert "Daily" in app.offline_helper_label.cget("text"), "the line under the folder names the sample's frequency"
    app.frequency_var.set("Daily")
    app.run_analysis()
    assert list(app.current_results["metrics"]["Observations"]) == [2, 2, 2]
