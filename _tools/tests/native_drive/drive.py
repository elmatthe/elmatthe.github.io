"""Uses a desktop program from the inside, in place of a person: fills its fields, presses its buttons, reads
what it shows, reads its files back and closes it. Started by sitecustomize.py; see native_programs.py.

File dialogs and message boxes belong to the system and would wait for a person, so they are answered here.
"""
from __future__ import annotations

import gc
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

STEP_MS = 100


def install(job: dict) -> None:
    import tkinter

    seen: dict = {"messages": [], "refused connections": []}
    refuse_connections(seen["refused connections"])
    original = tkinter.Misc.mainloop

    def mainloop(self, n=0):
        self.after(500, lambda: run(self, job, seen))
        return original(self, n)

    tkinter.Misc.mainloop = mainloop
    watch = threading.Timer(job["limit"], lambda: finish(job, seen, "took too long"))
    watch.daemon = True
    watch.start()


def refuse_connections(refused: list) -> None:
    """No price or rate source is asked: only this computer can be reached from the program."""
    look_up, connect = socket.getaddrinfo, socket.socket.connect

    def local(host) -> bool:
        return host in (None, "", "localhost", "127.0.0.1", "::1")

    def getaddrinfo(host, *args, **kwargs):
        if local(host):
            return look_up(host, *args, **kwargs)
        refused.append(str(host))
        raise OSError("refused: this check asks no source")

    def guarded(self, address):
        if isinstance(address, tuple) and not local(address[0]):
            refused.append(str(address[0]))
            raise OSError("refused: this check asks no source")
        return connect(self, address)

    socket.getaddrinfo, socket.socket.connect = getaddrinfo, guarded


def finish(job: dict, seen: dict, error: str = "") -> None:
    seen["error"] = error
    target = Path(job["result"])
    target.with_suffix(".part").write_text(json.dumps(seen, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(target.with_suffix(".part"), target)
    if error:
        picture(job)
        os._exit(70)


def picture(job: dict, root=None) -> None:
    """The whole screen only on GitHub's Mac, which nobody else uses; elsewhere the program's own window."""
    if sys.platform != "darwin" or not (root or job["whole screen"]):
        return
    part = [] if job["whole screen"] else [f"-R{root.winfo_rootx()},{root.winfo_rooty() - 32},{root.winfo_width()},{root.winfo_height() + 32}"]
    subprocess.run(["/usr/sbin/screencapture", "-x", *part, str(Path(job["result"]).with_suffix(".png"))], check=False, timeout=20)


def run(root, job: dict, seen: dict) -> None:
    from tkinter import filedialog, messagebox

    seen.update({"window after": round(time.time() - job["began"], 1), "title": root.title(), "size": [root.winfo_width(), root.winfo_height()],
                 "screen": [root.winfo_screenwidth(), root.winfo_screenheight()], "python": platform.python_version(), "python from": sys.base_prefix,
                 "machine": platform.machine(), "tk": root.tk.call("info", "patchlevel"), "window system": root.tk.call("tk", "windowingsystem"),
                 "all of it needs": [root.winfo_reqwidth(), root.winfo_reqheight()], "buttons outside": outside(root)})
    for name in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, name, lambda title="", message="", **_: seen["messages"].append(str(message)))
    messagebox.askyesno = lambda *_, **__: True
    paths = iter(job.get("save as", []))
    filedialog.asksaveasfilename = lambda **_: next(paths)
    steps = SCENARIOS[job["scenario"]](root, job, seen)

    def advance() -> None:
        try:
            wait = next(steps)
        except StopIteration:
            picture(job, root)
            finish(job, seen)
            close(root, job["close"])
        except Exception:  # noqa: BLE001 - reported to native_programs.py
            finish(job, seen, traceback.format_exc())
        else:
            root.after(wait or STEP_MS, advance)

    advance()


def close(root, how: str) -> None:
    from tkinter import TclError

    if how == "error":
        os._exit(5)
    if how == "quit":  # Command-Q: what Tk itself runs for it
        try:
            root.tk.eval("if {[llength [info commands ::tk::mac::Quit]]} {::tk::mac::Quit} else {exit}")
        except TclError:
            pass  # the program is ending
        return
    handler = root.protocol("WM_DELETE_WINDOW")
    root.tk.eval(handler) if handler else root.destroy()


# ------------------------------------------------------------------ a person's hands
def widgets(top):
    todo = [top]
    while todo:
        widget = todo.pop(0)
        todo += widget.winfo_children()
        yield widget


def outside(root) -> list:
    """The buttons a person would not find in the window as it opens. press() reaches them all the same."""
    root.update_idletasks()
    right, bottom = root.winfo_rootx() + root.winfo_width(), root.winfo_rooty() + root.winfo_height()
    beyond = []
    for w in widgets(root):
        if w.winfo_class() != "TButton" or not w.winfo_manager() or not w.master.winfo_ismapped() or ".!canvas" in str(w):
            continue  # another tab, or a list that scrolls
        if not w.winfo_ismapped() or w.winfo_rootx() + w.winfo_width() > right or w.winfo_rooty() + w.winfo_height() > bottom:
            beyond.append(str(w.cget("text")))
    return beyond


def press(top, text: str, nth: int = 0) -> None:
    found = [w for w in widgets(top) if w.winfo_class() in ("TButton", "TCheckbutton") and str(w.cget("text")) == text]
    assert len(found) > nth, f"no button {text!r}"
    assert found[nth].winfo_ismapped() and not found[nth].instate(["disabled"]), f"{text!r} cannot be pressed"
    found[nth].invoke()


def write(entry, text: str) -> None:
    entry.delete(0, "end")
    entry.insert(0, text)
    entry.event_generate("<KeyRelease>")


def choose(top, now: str, new: str) -> None:
    box = next(w for w in widgets(top) if w.winfo_class() == "TCombobox" and w.get() == now and new in w.cget("values"))
    box.set(new)
    box.event_generate("<<ComboboxSelected>>")


def entries(top) -> list:
    return [w for w in widgets(top) if w.winfo_class() == "TEntry"]


def the(name: str):
    """The program's own object: main() keeps it only as long as the window lives."""
    return next(o for o in gc.get_objects() if type(o).__name__ == name)


def sheet(path: str, name: str | None = None) -> list:
    import openpyxl

    book = openpyxl.load_workbook(path, data_only=True)
    return [[c.value for c in row] for ws in ([book[name]] if name else book.worksheets) for row in ws.iter_rows()]


# ------------------------------------------------------------------ what is done in each program
def only_open(root, job, seen):
    yield 500


def monte_carlo(root, job, seen):
    app = the("MonteCarloApp")
    values = {"currentPortfolio": "150000", "annualContribution": "10000", "yearsToRetirement": "30", "annualSpending": "60000", "pensionIncome": "18000", "seed": "2026"}
    for key, value in {**values, "volatility": "-5"}.items():
        write(app.entries[key], value)
    press(root, "Browse...")
    press(root, "Also export CSV")
    press(root, "Browse...", 1)
    press(root, "Run Simulation")
    yield
    seen["wrong input"] = seen["messages"].pop()
    write(app.entries["volatility"], "12")
    press(root, "Run Simulation")
    while app.is_running or not app.results_var.get():
        yield
    seen["window"] = app.results_var.get()
    seen["status"] = app.status_var.get()
    book, table = job["save as"]
    seen["workbook"] = {str(row[0]): row[1] for row in sheet(book, "MC_Summary") if row and row[0] and len(row) > 1}
    seen["csv"] = Path(table).read_text(encoding="utf-8-sig").splitlines()[:40]


def rebalancer(root, job, seen):
    app = the("RebalancerApp")

    def sources(move: str):
        press(root, "Sources…")
        yield 300
        dialog = app.sources_window
        names = [str(dialog.tree.item(i)["values"][1]) for i in dialog.tree.get_children()]
        seen["sources at the start"] = names
        row = dialog.tree.get_children()[names.index("Yahoo Finance")]
        dialog.tree.selection_set(row)
        dialog.tree.focus(row)
        yield
        press(dialog.top, move)
        yield
        seen["sources after it"] = [str(dialog.tree.item(i)["values"][1]) for i in dialog.tree.get_children()]
        press(dialog.top, "Close")

    yield from sources("Move up" if job["again"] else "Move down")
    if job["again"]:
        return
    for number, (ticker, shares, target) in enumerate((("VEQT.TO", "10", "50"), ("XIU.TO", "10", "50"))):
        if number:
            press(root, "Add holding")
            yield
        fields = entries(app.rows_frame)[number * 3:number * 3 + 3]
        for field, value in zip(fields, (ticker, shares, target)):
            write(field, value)
        fields[0].event_generate("<FocusOut>")
        yield
    for number, price in enumerate(("100", "300")):
        press(app.rows_frame, "My price", number)
        yield
        dialog = next(w for w in root.winfo_children() if w.winfo_class() == "Toplevel" and w.title().startswith("My price for"))
        write(entries(dialog)[0], price)
        press(dialog, "Use this price")
        yield
    choose(root, "New Money (buy only)", "Rebalance (sells fund buys)")
    yield
    press(root, "Calculate plan")
    yield
    seen["headline"] = app.headline.cget("text")
    seen["plan"] = [[str(v) for v in app.tree.item(i)["values"]] for i in app.tree.get_children()]
    press(root, "Export Excel…")
    press(root, "Export CSV…")
    yield
    seen["status"] = app.status.cget("text")
    book, table = job["save as"]
    seen["workbook"] = [v for row in sheet(book) for v in row if v is not None]
    seen["csv"] = Path(table).read_text(encoding="utf-8-sig").splitlines()[:40]


def stock(root, job, seen):
    app = root
    choose(root, app.source_var.get(), "Offline CSV")
    choose(root, app.frequency_var.get(), "Daily")
    for variable, day in ((app.start_var, "2024-01-02"), (app.end_var, "2024-01-04")):
        write(next(e for e in entries(root) if e.get() == variable.get()), day)
    yield
    press(root, "Fetch & Analyze")
    yield
    assert app.current_results, app.logs_text.get("1.0", "end")
    head = list(app.dashboard_tree["columns"])
    rows = [app.dashboard_tree.item(i)["values"] for i in app.dashboard_tree.get_children()]
    seen["total return"] = {str(r[0]): str(r[head.index("Total Return")]) for r in rows}
    seen["charts"] = {}
    for chart in app.chart_combo["values"]:
        app.chart_combo.set(chart)
        app.chart_combo.event_generate("<<ComboboxSelected>>")
        yield
        seen["charts"][chart] = [app.plot_image_ref.width(), app.plot_image_ref.height()] if app.plot_image_ref else app.plot_image_label.cget("text")
    seen["messages"].clear()
    press(root, "Export Results")
    yield
    folder = Path(app.export_folder_var.get())
    seen["exported to"] = str(folder)
    import openpyxl
    from PIL import Image, __version__

    seen["pillow"] = __version__
    book = openpyxl.load_workbook(next(folder.glob("stock_analysis_2*.xlsx")))
    seen["sheets"] = book.sheetnames
    seen["pictures in the workbook"] = len(book["Charts"]._images)
    seen["csv files"] = len(list(folder.glob("stock_analysis_csv_*/*.csv")))
    pictures = sorted(folder.glob("stock_analysis_images_*/*"))
    seen["jpg files"] = {p.name: Image.open(p).size for p in pictures if p.suffix == ".jpg"}
    seen["other files"] = [p.name for p in pictures if p.suffix != ".jpg"]


SCENARIOS = {"open": only_open, "mc": monte_carlo, "rb": rebalancer, "st": stock}
