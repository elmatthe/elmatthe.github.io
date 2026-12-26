"""The Tk window end to end (needs a display; skipped without one).

On Linux CI it runs under Xvfb; on Windows and macOS it runs on the desktop. It checks
the spending-basis conversion note, a seeded run that writes the workbook, that warnings
stay visible after "Done", and the safe new-workbook choice. It does not replace the
manual Windows check at 125% and 150% display scaling.
"""
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

tk = pytest.importorskip("tkinter")
pytest.importorskip("openpyxl")
pytest.importorskip("matplotlib")
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    pytest.skip("no display (run under xvfb-run)", allow_module_level=True)

from monte_carlo.ui import MonteCarloApp  # noqa: E402

VALUES = dict(currentPortfolio="150000", annualContribution="10000", yearsToRetirement="30", yearsInRetirement="25",
              annualSpending="60000", pensionIncome="18000", simulations="300", seed="11")


def new_root():
    """A Tk window. On Windows, Tcl under pytest now and then fails to read one of its own
    library files, a different one each time; a new attempt works. No display fails every time."""
    for _ in range(5):
        try:
            return tk.Tk()
        except tk.TclError as error:
            reason = error
    pytest.skip(f"no display: {reason}")


def pump(root, seconds=3.0, until=None):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if until and until():
            return True
        time.sleep(0.02)
    return False


def fill(app, **values):
    for key, value in values.items():
        entry = app.entries[key]
        entry.delete(0, "end")
        entry.insert(0, value)
    app._refresh_notes()


def test_window_runs_seeded_simulation_and_keeps_warnings(tmp_path):
    root = new_root()
    asked = []
    app = MonteCarloApp(root, ask=lambda title, message: asked.append(message) or True)
    pump(root, 0.3)
    fill(app, **VALUES)
    assert "$42,000 in first-retirement-year dollars" in app.conversion_var.get()
    app.basis_var.set("Today's dollars (converted with inflation)")
    app._refresh_notes()
    assert "$42,000 in today's dollars = $88,098" in app.conversion_var.get()
    assert "6.33% a year" in app.growth_var.get()

    app.workbook_path_var.set(str(tmp_path / "report.xlsx"))
    fill(app, volatility="45")
    app._on_run_clicked()
    assert pump(root, 30, until=lambda: not app.is_running and app.last_result is not None)
    status = app.status_var.get()
    assert status.startswith("Done. 300 simulations complete (seed 11). Workbook updated.") and "warnings below" in status
    assert "Volatility above 30%" in app.warnings_var.get()
    assert "Probability of success" in app.results_var.get()
    assert (tmp_path / "report.xlsx").exists() and asked == []

    # A workbook with a picture on another sheet is not modified: the report goes to a new file.
    import openpyxl
    from openpyxl.drawing.image import Image
    from PIL import Image as PILImage
    png = tmp_path / "p.png"
    PILImage.new("RGB", (8, 8)).save(png)
    wb = openpyxl.Workbook()
    wb.active.title = "Plan"
    wb.active.add_image(Image(str(png)), "B2")
    rich = tmp_path / "mine.xlsx"
    wb.save(rich)
    before = rich.read_bytes()
    app.workbook_path_var.set(str(rich))
    fill(app, volatility="12")
    app._on_run_clicked()
    assert pump(root, 30, until=lambda: not app.is_running and app.last_path is not None and app.last_path.name.startswith("mine ("))
    assert asked and "pictures, shapes" in asked[0]
    assert rich.read_bytes() == before
    assert app.last_path.name == "mine (Monte Carlo report).xlsx"
    assert "Saved as mine (Monte Carlo report).xlsx" in app.status_var.get()
    assert app.warnings_var.get() == ""

    # An unreadable target (here a folder named like a workbook; an Excel lock behaves the
    # same) is reported; Run no longer fails silently inside the Tk callback.
    shown = []
    import monte_carlo.ui as ui_module
    original = ui_module.messagebox.showerror
    ui_module.messagebox.showerror = lambda title, message: shown.append(message)
    try:
        folder = tmp_path / "folder.xlsx"
        folder.mkdir()
        app.workbook_path_var.set(str(folder))
        app.last_path = None
        app._on_run_clicked()
    finally:
        ui_module.messagebox.showerror = original
    assert not app.is_running and app.last_path is None and folder.is_dir()
    assert shown and "cannot be opened" in shown[0]
    assert app.status_var.get().startswith("Error: The selected workbook cannot be opened")

    # Fits a 1366x768 screen.
    root.update_idletasks()
    assert root.winfo_reqheight() <= 740 and root.winfo_reqwidth() <= 1366
    root.destroy()


@pytest.fixture
def app():
    root = new_root()
    yield MonteCarloApp(root, ask=lambda *_: True)
    root.destroy()


def test_the_conversion_note_does_not_work_through_years_a_run_refuses(app, monkeypatch):
    """The factor is multiplied out year by year: 1e12 years would block the window for hours."""
    import monte_carlo.ui as ui_module
    calls = []
    original = ui_module.first_year_withdrawal
    monkeypatch.setattr(ui_module, "first_year_withdrawal", lambda inputs: calls.append(inputs.years_to_retirement) or original(inputs))
    app.basis_var.set("Today's dollars (converted with inflation)")
    fill(app, **VALUES)
    assert calls == [30] and "= $88,098" in app.conversion_var.get()
    del calls[:]
    monkeypatch.setattr(ui_module, "first_year_withdrawal", lambda inputs: calls.append(inputs.years_to_retirement) or {"entered": 0.0, "factor": 1.0, "nominal": 0.0})
    refused = "Enter inflation (-100% to 100%) and years to retirement (1 to 120) to convert today's dollars."
    for years in ("121", "1000000000000", "1e300", "0", "-5", "2.5", ""):
        fill(app, yearsToRetirement=years)
        assert calls == [] and app.conversion_var.get() == refused, years
    fill(app, yearsToRetirement="120")
    assert calls == [120]
    for inflation in ("100.5", "-101", "1e10", ""):
        fill(app, inflation=inflation)
        assert calls == [120] and app.conversion_var.get() == refused, inflation


def test_the_result_line_shows_a_failed_path_and_an_undefined_rate(app, tmp_path):
    from dataclasses import replace
    from monte_carlo.core import run_monte_carlo
    fill(app, **VALUES)
    app.workbook_path_var.set(str(tmp_path / "r.xlsx"))
    inputs = replace(app._validate_inputs(), simulations=10000)
    result = run_monte_carlo(replace(inputs, simulations=20))
    for failed, rate, expected in [(1, 4.126, ("Probability of success 99.99% (1 of 10,000 failed)", "Initial withdrawal rate 4.13%.")),
                                   (10000, None, ("Probability of success 0.0% (10,000 of 10,000 failed)", "Initial withdrawal rate n/a."))]:
        shown = replace(result, failed_simulations=failed, success_probability=(10000 - failed) / 100, safe_withdrawal_rate=rate)
        app.worker_events.put(("success", (inputs, shown, tmp_path / "r.xlsx")))
        app._poll_worker_events()
        assert all(text in app.results_var.get() for text in expected), app.results_var.get()
