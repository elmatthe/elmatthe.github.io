"""The Tk window end to end with mocked providers (needs a display; skipped without one).

On Linux CI it runs under Xvfb; on Windows and macOS it runs on the desktop. It
proves the workflow (sample, keys, Get prices, plan withheld, user-supplied price,
plan ready) and that the window fits a 1366x768 screen. It does not replace the
manual Windows check at 125% and 150% display scaling.
"""
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

tk = pytest.importorskip("tkinter")
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    pytest.skip("no display (run under xvfb-run)", allow_module_level=True)

from test_model import AV_KEY, FH_KEY, FakeProviders  # noqa: E402
from market_data.service import MarketData  # noqa: E402
from portfolio_rebalancer.ui import RebalancerApp  # noqa: E402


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


def test_window_workflow():
    root = new_root()
    root.geometry("1366x768")
    md = MarketData(None, http=FakeProviders(), sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="")
    md.set_key("alphavantage", AV_KEY)
    md.set_key("finnhub", FH_KEY)
    md.move_source("finnhub", 1)
    app = RebalancerApp(root, market=md)
    pump(root, 0.5)
    app._load_sample()
    pump(root, 0.3)
    estimate = app.estimate.cget("text")
    assert "Get prices: about 8 Alpha Vantage requests" in estimate and "about 4 Finnhub requests" in estimate
    assert "YNVD.NE" in estimate and "Listings outside Canada and the US: 7203.T" in estimate
    assert len(app.rows) == 14 and all(r.active for r in app.rows)
    app._price_all()
    assert pump(root, 10, until=lambda: sum(1 for r in app.rows if r.effective()) == 12)
    assert pump(root, 3, until=lambda: "12 of 14 priced" in app.status.cget("text"))
    assert "YNVD.NE (not covered" in app.status.cget("text") and "7203.T (not covered" in app.status.cget("text")
    app._calculate()
    assert app.headline.cget("text") == "Plan withheld"
    app.rows[8].set_manual("44.21", "CAD")
    app.rows[10].set_manual("2850", "JPY")
    app._calculate()
    assert app.headline.cget("text").startswith("Plan includes 2 user-supplied price")
    assert len(app.tree.get_children()) == 14
    labels = [w.cget("text") for w in app.root.winfo_children()[0].winfo_children() if isinstance(w, tk.ttk.Button)]
    assert not hasattr(app, "_remove_international") and not any("international" in str(t).lower() for t in labels)
    assert "Sources, in the order tried: 1. Yahoo Finance (unavailable) · 2. Finnhub · 3. Alpha Vantage · 4. Marketstack (off) · 5. Alpaca (off)" in app.sources_line.cget("text")
    # The source editor: keyboard move, switch on/off, persisted through MarketData.
    app._sources_dialog()
    pump(root, 0.3)
    dialog = app.sources_window
    assert [dialog.tree.item(i)["values"][1] for i in dialog.tree.get_children()] == ["Yahoo Finance", "Finnhub", "Alpha Vantage", "Marketstack", "Alpaca"]
    dialog.tree.selection_set("alphavantage")
    dialog.tree.focus("alphavantage")
    dialog.tree.event_generate("<Alt-Up>")
    pump(root, 0.2)
    assert md.priority["order"][:3] == ["yahoo", "alphavantage", "finnhub"] and "Alpha Vantage moved to position 2 of 5." in dialog.live.cget("text")
    assert "Needs your API key" in dialog.tree.item("marketstack")["values"][2] and str(dialog.toggle.cget("state")) == "normal"
    dialog.tree.selection_set("marketstack")
    pump(root, 0.1)
    assert str(dialog.toggle.cget("state")) == "disabled", "a provider without a key cannot be switched on"
    dialog.top.destroy()
    app._calculate()
    first = app.tree.item(app.tree.get_children()[0])["values"]
    assert first[0] in ("BUY", "HOLD")
    app.tree.selection_set(app.tree.get_children()[0])
    pump(root, 0.3)
    assert "Price:" in app.details.get("1.0", "end")
    root.update_idletasks()
    # The window sizes itself to the screen (CI runs Xvfb at 1366x768): it must fit.
    assert root.winfo_width() <= root.winfo_screenwidth() and root.winfo_height() <= root.winfo_screenheight()
    shot = os.environ.get("RB_SCREENSHOT")
    if shot:
        pump(root, 0.5)
        os.system(f"import -window root {shot}")  # noqa: S605 - test artefact only
    app._close()


def test_saved_keys_that_cannot_be_read_are_mentioned_at_the_start(tmp_path):
    root = new_root()
    (tmp_path / "keys.json").write_text('{"finnhub": {"key": "FHKEY12', encoding="utf-8")
    md = MarketData(tmp_path, http=FakeProviders(), sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="")
    app = RebalancerApp(root, market=md)
    pump(root, 0.5)
    assert "keys.json could not be read" in app.status.cget("text")
    assert (tmp_path / "keys.json").read_text(encoding="utf-8").endswith("FHKEY12"), "the file is kept"
    app._close()


def test_exchange_rate_dialog_keeps_untouched_official_rates():
    """Regression: "Use these rates" turned every rate it showed (rounded to 6 digits) into a
    rate "Entered by you", even rates the user never edited. In USD, 1 EUR = 1.6 / 1.3978 =
    1.144655... USD is shown as 1.14466, so EUR (and CAD, shown as 0.71541) became manual."""
    from portfolio_rebalancer.model import Row

    root = new_root()
    md = MarketData(None, http=FakeProviders(), sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="")
    app = RebalancerApp(root, market=md)
    assert pump(root, 5, until=lambda: "EUR" in app.fx and "USD" in app.fx), "official rates load from the mocked Bank of Canada"
    official = {code: dict(app.fx[code]) for code in ("CAD", "USD", "EUR")}
    assert official["EUR"]["cadPer"] == 1.6 and official["USD"]["cadPer"] == 1.3978
    app.reporting.set("USD")
    sap, veqt = Row("SAP.DE", "1", "50"), Row("VEQT.TO", "1", "50")
    sap.set_manual("220", "EUR")
    veqt.set_manual("60", "CAD")
    app.rows = [sap, veqt]
    app._render_rows()
    pump(root, 0.3)

    app._fx_dialog()
    pump(root, 0.2)
    entries, use = fx_dialog_widgets(root)[:2]
    assert [e.get() for e in entries] == ["0.71541", "1.14466"], "CAD then EUR, in USD per unit, 6 significant digits"
    use.invoke()
    pump(root, 0.2)
    for code in ("CAD", "EUR"):
        assert app.fx[code] == official[code], f"{code} was not edited: it keeps its official rate and source"
    # Editing one rate makes only that one user-entered: 1 EUR = 1.20 USD -> 1.20 x 1.3978 CAD.
    app._fx_dialog()
    pump(root, 0.2)
    entries, use = fx_dialog_widgets(root)[:2]
    entries[1].delete(0, "end")
    entries[1].insert(0, "1.20")
    use.invoke()
    pump(root, 0.2)
    assert app.typed_fx == {"EUR>USD": {"rate": 1.20}}
    assert {code: app.fx[code] for code in official} == official, "official rates are kept as published"
    app._calculate()
    assert app.run["fx"]["EUR"] == {"rate": 1.20, "kind": "manual", "label": "Entered by you"} and app.run["fx"]["CAD"]["kind"] == "official"
    app._close()


def fx_dialog_widgets(root):
    """The open "Exchange rates" dialog: its boxes (in the order shown), its two buttons, all its text."""
    top = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    everything, stack = [], [top]
    while stack:
        w = stack.pop(0)  # breadth first: rows in the order they are shown
        everything.append(w)
        stack.extend(w.winfo_children())
    entries = [w for w in everything if isinstance(w, tk.ttk.Entry)]
    button = {w.cget("text"): w for w in everything if isinstance(w, tk.ttk.Button)}
    text = " | ".join(str(w.cget("text")) for w in everything if isinstance(w, tk.ttk.Label))
    return entries, button["Use these rates"], button["Reload official rates"], text


def test_a_typed_rate_stays_with_its_reporting_currency():
    """RB-02 and RB-07 in the window: type "USD per 1 CAD", go back to CAD, return to USD, empty
    the box, type something that is no number, and reload the official rates (works, then fails)."""
    from portfolio_rebalancer.model import Row

    root = new_root()
    providers = FakeProviders()
    offline = {"on": False}

    def http(url, headers):
        if offline["on"] and ("bankofcanada" in url or "ecb.europa" in url):
            return 503, "unavailable"
        return providers(url, headers)

    md = MarketData(None, http=http, sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="")
    app = RebalancerApp(root, market=md)
    assert pump(root, 5, until=lambda: "EUR" in app.fx and "USD" in app.fx)
    rows = [Row("USX", "100", "35"), Row("EUX", "100", "40"), Row("CAX", "100", "25")]
    for row, currency in zip(rows, ("USD", "EUR", "CAD")):
        row.set_manual("100", currency)
    app.rows = rows
    app._render_rows()
    app.budget.set("1000")

    def value():
        app._calculate()
        return app.run["plan"]["summary"]["totalCurrent"] if app.run else None

    def type_rate(code, text):
        app._fx_dialog()
        pump(root, 0.1)
        entries, use = fx_dialog_widgets(root)[:2]
        codes = sorted({"USD", "EUR", "CAD"} - {app.reporting.get()})
        entries[codes.index(code)].delete(0, "end")
        entries[codes.index(code)].insert(0, text)
        use.invoke()
        pump(root, 0.1)

    in_cad = 10000 * 1.3978 + 10000 * 1.6 + 10000  # the mocked Bank of Canada: USD 1.3978, EUR 1.6
    in_usd = 10000 + 10000 * 1.6 / 1.3978 + 10000 / 1.3978
    typed_usd = 10000 + 10000 * 1.6 / 1.3978 + 7000  # CAD at 0.70 USD, as typed
    assert value() == pytest.approx(in_cad)
    app.reporting.set("USD")
    assert value() == pytest.approx(in_usd)
    type_rate("CAD", "0.70")
    assert value() == pytest.approx(typed_usd) and any("Exchange rates you entered: CAD." in n for n in app.run["notes"]["attention"])
    assert "value US$28,446.56" in app.summary.cget("text"), "the total above the plan uses the same rate: 10,000 + 16,000 / 1.3978 + 7,000"

    app.reporting.set("CAD")
    assert value() == pytest.approx(in_cad), "back in CAD: the official rates, unchanged"
    assert {q["label"] for c, q in app.run["fx"].items() if c != "CAD"} == {"Bank of Canada, 2026-11-02"} and not any("you entered" in n for n in app.run["notes"]["attention"])
    assert "value C$39,978.00" in app.summary.cget("text")
    app._fx_dialog()
    pump(root, 0.1)
    entries, use, _, text = fx_dialog_widgets(root)
    assert [e.get() for e in entries] == ["1.6", "1.3978"] and "while reporting in USD" in text, "the kept rate is mentioned, not used"
    use.invoke()

    app.reporting.set("USD")
    assert value() == pytest.approx(typed_usd), "in USD again it is the user's rate, still labelled so"
    type_rate("CAD", "")
    assert value() == pytest.approx(in_usd) and app.typed_fx == {}, "an emptied box goes back to the official rate"

    app._fx_dialog()
    pump(root, 0.1)
    entries, use, _, _ = fx_dialog_widgets(root)
    entries[0].delete(0, "end")
    entries[0].insert(0, "0,70")
    use.invoke()
    pump(root, 0.1)
    assert "CAD: enter a number greater than 0" in fx_dialog_widgets(root)[3] and app.typed_fx == {}, "said, and the dialog stays open"
    entries[0].delete(0, "end")
    entries[0].insert(0, "0.70")
    use.invoke()
    assert value() == pytest.approx(typed_usd)

    def reload_rates():
        app.official._note = "waiting"
        app._fx_dialog()
        pump(root, 0.1)
        fx_dialog_widgets(root)[2].invoke()
        assert pump(root, 5, until=lambda: app.official.note != "waiting")
        pump(root, 0.2)

    offline["on"] = True
    reload_rates()
    assert "unavailable right now" in app.official.note
    assert value() == pytest.approx(typed_usd), "nothing official arrived: the rates in use stay"
    offline["on"] = False
    reload_rates()
    assert app.typed_fx == {} and value() == pytest.approx(in_usd), "official rates replace the typed one"
    app._close()


def test_holdings_import_takes_a_file_whole_or_says_what_is_missing(tmp_path, monkeypatch):
    """RB-04: a file of 60 holdings became 50 with "Imported 50 holdings"; their targets (50 of
    100) were then scaled to 100%. 50 rows fit, 51 do not, and a refused file changes nothing."""
    root = new_root()
    md = MarketData(None, http=FakeProviders(), sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="")
    app = RebalancerApp(root, market=md)

    def imported(name, *lines):
        path = tmp_path / name
        path.write_text("\n".join(["ticker,shares,target_pct,account", *lines]), encoding="utf-8-sig")
        monkeypatch.setattr("portfolio_rebalancer.ui.filedialog.askopenfilename", lambda **k: str(path))
        app._import_holdings()
        pump(root, 0.1)
        return app.status.cget("text")

    rows = lambda n: [f"T{i:02d},1,{1 if i <= 50 else 5}," for i in range(1, n + 1)]  # noqa: E731
    assert imported("fifty.csv", *rows(50)) == "Imported 50 holdings. No prices were imported; press Get prices." and len(app.rows) == 50
    before = list(app.rows)
    for n, left_out in ((51, "1 cannot be imported (T51)"), (60, "10 cannot be imported (T51, T52, T53, T54, T55 and 5 more)")):
        text = imported(f"{n}.csv", *rows(n))
        assert text.startswith(f"Import failed: The file has {n} holdings and at most 50 fit, so {left_out}.") and text.endswith("The holdings on screen were not changed.")
        assert app.rows == before
    assert "Line 2 has 5 values for 4 columns" in imported("shifted.csv", "VEQT.TO,1,234,50,TFSA") and app.rows == before
    text = imported("notes.csv", "VEQT.TO,10,60,tfsa", ",5,40,RRSP", "XQQ.TO,abc,40,Joint")
    assert text == ("Imported 2 holdings. Left out: 1 row without a ticker (line 3). Account types not recognised and set to Unassigned: Joint (1 holding). "
                    "Correct the shares or target of XQQ.TO (line 4): a number of 0 or more is needed. No prices were imported; press Get prices.")
    assert [(r.ticker, r.shares, r.target, r.account) for r in app.rows] == [("VEQT.TO", "10", "60", "TFSA"), ("XQQ.TO", "abc", "40", "")]
    app._close()


def test_typed_rates_work_while_official_rates_are_unavailable():
    from portfolio_rebalancer.model import Row

    root = new_root()
    providers = FakeProviders()
    md = MarketData(None, http=lambda url, headers: (503, "unavailable") if "bankofcanada" in url or "ecb.europa" in url else providers(url, headers),
                    sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="")
    app = RebalancerApp(root, market=md)
    assert pump(root, 5, until=lambda: "unavailable" in app.official.note)
    aapl, cax = Row("AAPL", "10", "50"), Row("CAX", "100", "50")
    aapl.set_manual("229.87", "USD")
    cax.set_manual("100", "CAD")
    app.rows = [aapl]
    app._render_rows()
    app.reporting.set("USD")
    app._calculate()
    assert app.run and app.run["plan"]["summary"]["totalCurrent"] == pytest.approx(2298.70), "a USD holding needs no rate in USD"
    app.rows = [aapl, cax]
    app._render_rows()
    app._calculate(quiet=True)
    assert app.run is None and "no exchange rate for CAD" in app.details.get("1.0", "end")
    app._fx_dialog()
    pump(root, 0.1)
    entries, use, _, text = fx_dialog_widgets(root)
    assert entries[0].get() == "" and "not loaded" in text
    entries[0].insert(0, "0.71")
    use.invoke()
    app._calculate()
    assert app.run["plan"]["summary"]["totalCurrent"] == pytest.approx(2298.70 + 7100)
    app._close()


def test_each_older_price_is_asked_about_once(monkeypatch):
    """Friday's prices on Tuesday 3 November. The question names them; a new older price is a new question."""
    import portfolio_rebalancer.ui as ui
    root = new_root()
    questions, answers = [], [False, True, True]
    monkeypatch.setattr(ui.messagebox, "askyesno", lambda title, text: questions.append(text) or answers.pop(0))
    md = MarketData(None, http=FakeProviders({"staleDays": 3}), sleep=lambda s: None, pacing_override_ms=0, now=lambda: 1793718000.0, gateway_url="https://md.gateway.test")
    md.gateway.check()
    app = RebalancerApp(root, market=md)
    app.rows = [ui.Row("AAPL", "1", "50"), ui.Row("VEQT.TO", "1", "50")]
    app._render_rows()
    app._price_all()
    assert pump(root, 10, until=lambda: all(r.effective() for r in app.rows) and "USD" in app.fx)
    app._calculate()
    assert app.headline.cget("text") == "Plan withheld" and len(questions) == 1
    assert "AAPL (2026-10-30)" in questions[0] and "VEQT.TO (2026-10-30)" in questions[0]
    app._calculate()
    assert app.headline.cget("text").startswith("Plan ready") and len(questions) == 2
    app.rows[0].shares = "3"
    app._calculate()
    assert app.headline.cget("text").startswith("Plan ready") and len(questions) == 2, "the same prices"
    app.budget.set("")  # another reason to withhold the plan: the accepted prices are not asked about again and again
    app._calculate()
    assert app.headline.cget("text") == "Plan withheld" and "Enter a New Money budget" in app.status.cget("text") and len(questions) == 2
    app.budget.set("3000")
    app._ticker_edited(app.rows[1], "CNQ.TO")
    app._commit(app.rows[1])
    app._price_all()
    assert pump(root, 10, until=lambda: all(r.effective() for r in app.rows))
    pump(root, 0.3)
    assert app.headline.cget("text") == "Plan withheld" and len(questions) == 2, "a plan updated by itself does not ask"
    app._calculate()
    assert len(questions) == 3 and "CNQ.TO (2026-10-30)" in questions[2] and "VEQT" not in questions[2]
    assert app.headline.cget("text").startswith("Plan ready")
    app._close()
