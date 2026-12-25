"""The Tk window with the download mocked (needs a display; skipped without one).

Checks that the download runs on a worker thread with progress, that the summary
reports merged months and the recalculation step, that Cancel stops cleanly, and that
the FRED key is saved only when "Remember" is ticked. Excel is never started.
"""
import os
import sys
import time
from datetime import date
from types import SimpleNamespace

import pytest

tk = pytest.importorskip("tkinter")
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    pytest.skip("no display (run under xvfb-run)", allow_module_level=True)

import cpi_webscraper as app  # noqa: E402
import data_sources as ds  # noqa: E402


def pump(root, seconds, until):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def window(monkeypatch):
    # On Windows, Tcl under pytest now and then fails to read one of its own library files, a
    # different one each time; a new attempt works. Without a display every attempt fails.
    for _ in range(5):
        try:
            root = tk.Tk()
            break
        except tk.TclError as error:
            reason = error
    else:
        pytest.skip(f"no display: {reason}")
    saved = []
    monkeypatch.setattr(app, "load_config", lambda: SimpleNamespace(api_key="", sheet_name="CPI_Downloader", add_missing_data=False))
    monkeypatch.setattr(app, "save_api_key", lambda key: saved.append(key))
    shown = []
    monkeypatch.setattr(app.messagebox, "showinfo", lambda title, msg: shown.append(msg))
    monkeypatch.setattr(app.messagebox, "showerror", lambda title, msg: shown.append("ERROR " + msg))
    ui = app.App(root)
    ui.year.insert(0, "2024")
    ui.month.insert(0, "1")
    ui.key.insert(0, "placeholder-key")
    ui.workbook.insert(0, "C:/models/CPI.xlsx")
    yield SimpleNamespace(root=root, ui=ui, saved=saved, shown=shown)
    root.destroy()


def test_download_runs_on_a_worker_and_reports_the_merge(window, monkeypatch):
    def fake_download(start, end, key, workbook, csv_path, replace, progress, cancel, today):
        for i in range(1, 4):
            progress(i, 3, "FRED GS10")
            time.sleep(0.05)
        return [{"date": None}], SimpleNamespace(sheet_name="CPI_Downloader"), {"kept": 1367, "updated": 1, "added": 0, "rows": 1368}
    monkeypatch.setattr(app, "download", fake_download)
    w = window
    w.ui.remember.set(False)
    w.ui.start()
    assert w.ui.button.cget("state") == "disabled" and w.ui.cancel_button.cget("state") == "normal"
    assert pump(w.root, 5, lambda: w.shown)
    assert "1 updated, 0 added, 1367 other months kept (1368 rows in total)" in w.shown[0]
    assert "Ctrl+Alt+F9" in w.shown[0]
    assert "already stored" not in w.shown[0]
    assert w.saved == []  # not remembered, and nothing was saved before
    assert w.ui.button.cget("state") == "normal"


def test_remember_saves_the_key_and_cancel_stops(window, monkeypatch):
    def slow_download(start, end, key, workbook, csv_path, replace, progress, cancel, today):
        for i in range(50):
            if cancel():
                raise ds.Cancelled("Download cancelled; workbook was not touched.")
            time.sleep(0.02)
        return [], SimpleNamespace(sheet_name="CPI_Downloader"), {"kept": 0, "updated": 0, "added": 0, "rows": 0}
    monkeypatch.setattr(app, "download", slow_download)
    w = window
    w.ui.start()
    w.ui.cancel()
    assert pump(w.root, 5, lambda: w.ui.worker is None)
    assert w.ui.status.get() == "Download cancelled; workbook was not touched."
    w.ui.remember.set(True)
    monkeypatch.setattr(app, "download", lambda *a: ([], SimpleNamespace(sheet_name="CPI_Downloader"), {"kept": 0, "updated": 0, "added": 1, "rows": 1}))
    w.ui.start()
    assert pump(w.root, 5, lambda: w.saved)
    assert w.saved == ["placeholder-key"]


def test_invalid_month_is_rejected_before_any_download(window, monkeypatch):
    called = []
    monkeypatch.setattr(app, "download", lambda *a: called.append(a))
    w = window
    w.ui.month.delete(0, "end")
    w.ui.month.insert(0, "13")
    w.ui.start()
    assert w.shown and w.shown[0].startswith("ERROR Enter the month") and not called


def test_values_the_download_did_not_have_are_reported_as_kept(window, monkeypatch):
    stats = {"kept": 0, "updated": 3, "added": 0, "preserved": 3, "rows": 3}
    monkeypatch.setattr(app, "download", lambda *a: ([{}] * 3, SimpleNamespace(sheet_name="CPI_Downloader"), stats))
    w = window
    w.ui.remember.set(False)
    w.ui.start()
    assert pump(w.root, 5, lambda: w.shown)
    assert "3 values already stored were kept because the download had none for them" in w.shown[0]


@pytest.mark.parametrize("unfinished", [True, False])
def test_the_unfinished_month_note_follows_the_run_not_the_clock(window, monkeypatch, unfinished):
    """A run that crosses midnight at a month end still says which cells were left blank."""
    stats = {"kept": 0, "updated": 1, "added": 0, "preserved": 0, "rows": 1, "unfinished": unfinished}
    monkeypatch.setattr(app, "download", lambda *a: ([{}], SimpleNamespace(sheet_name="CPI_Downloader"), stats))
    monkeypatch.setattr(app, "current_month", lambda today=None: "2099-01" if unfinished else w.ui.year.get() + "-" + w.ui.month.get().zfill(2))
    w = window
    w.ui.remember.set(False)
    w.ui.start()
    assert pump(w.root, 5, lambda: w.shown)
    assert (ds.INCOMPLETE_MONTH_NOTE in w.shown[0]) is unfinished


def test_values_not_published_yet_are_named(window, monkeypatch):
    stats = {"kept": 0, "updated": 1, "added": 0, "preserved": 0, "rows": 1, "pending": [("us_fed_funds_eom", "2024-01"), ("us_10y2y_eom", "2024-01")]}
    monkeypatch.setattr(app, "download", lambda *a: ([{}], SimpleNamespace(sheet_name="CPI_Downloader"), stats))
    w = window
    w.ui.remember.set(False)
    w.ui.start()
    assert pump(w.root, 5, lambda: w.shown)
    assert "Not final yet: DFF, 10Y-2Y for 2024-01." in w.shown[0]


def test_month_ends_the_source_lacks_are_named(window, monkeypatch):
    stats = {"kept": 0, "updated": 1, "added": 0, "preserved": 1, "rows": 1, "pending": [], "missing_ends": [("us_sp500_eom", "2024-07")]}
    monkeypatch.setattr(app, "download", lambda *a: ([{}], SimpleNamespace(sheet_name="CPI_Downloader"), stats))
    w = window
    w.ui.remember.set(False)
    w.ui.start()
    assert pump(w.root, 5, lambda: w.shown)
    assert "No month-end value: S&P 500 for 2024-07." in w.shown[0] and "Not final yet" not in w.shown[0]
    assert "a value already stored there is kept" in w.shown[0]


def test_one_date_from_the_click_to_the_workbook(window, monkeypatch):
    """The months are checked and downloaded against the same New York date, also when midnight passes in between."""
    days = iter([date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 1)])
    monkeypatch.setattr(app, "eastern_today", lambda now=None: next(days))
    seen = []
    monkeypatch.setattr(app, "download", lambda *a: seen.append(a) or ([{}], SimpleNamespace(sheet_name="CPI_Downloader"), {"kept": 0, "updated": 1, "added": 0, "rows": 1}))
    w = window
    w.ui.remember.set(False)
    for entry, text in ((w.ui.year, "2026"), (w.ui.month, "11")):
        entry.delete(0, "end")
        entry.insert(0, text)
    w.ui.start()
    assert ds.INCOMPLETE_MONTH_NOTE in w.ui.status.get()
    assert pump(w.root, 5, lambda: seen)
    assert seen[0][:2] == ("2026-11", "2026-11") and seen[0][-1] == date(2026, 11, 30)


def test_years_left_out_by_a_source_are_named(window, monkeypatch):
    columns = [SimpleNamespace(id="ca_cpi_headline_nsa", header="My CPI")]
    stats = {"kept": 0, "updated": 1, "added": 0, "preserved": 0, "rows": 1, "gaps": [("ca_cpi_headline_nsa", "1993-01", "2002-12")]}
    monkeypatch.setattr(app, "download", lambda *a: ([{}], SimpleNamespace(sheet_name="CPI_Downloader", columns=columns), stats))
    w = window
    w.ui.remember.set(False)
    w.ui.start()
    assert pump(w.root, 5, lambda: w.shown)
    assert "My CPI for 1993-01 to 2002-12" in w.shown[0]
