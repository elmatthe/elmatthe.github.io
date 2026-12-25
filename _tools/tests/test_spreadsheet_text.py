"""Text in CSV files that a spreadsheet may split in its own way.

The files are written with commas, but the reader decides: ";" is the list separator in much of
Europe, and a tab when a file is pasted or imported as text. Excel's text import also ends the
row at a line break inside quotes, and then a comma inside a text starts a new cell too. The rule
exists once for the desktop tools (market_data/spreadsheet_text.py) and once for the web
(assets/js/shared/export-files.js); here both meet the same texts, and so do the two files the
Portfolio Rebalancer writes. The Stock tool's files are tested in its own suite. Harmless
arithmetic only.
"""
from __future__ import annotations

import csv
import io
import random
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "projects" / "portfolio-rebalancer-tool" / "scripts"))

from market_data.spreadsheet_text import safe_csv_text, safe_text  # noqa: E402
from portfolio_rebalancer.export import write_csv_export, write_holdings_csv  # noqa: E402
from portfolio_rebalancer.holdings_file import read_holdings  # noqa: E402
from portfolio_rebalancer.model import Row, Settings, build_plan  # noqa: E402
from test_engine_parity import run_js  # noqa: E402

READINGS = [(s, quoted_breaks) for s in (",", ";", "\t", ",;\t") for quoted_breaks in (True, False)]
INNER = {  # text: what the CSV file holds instead
    "x;=1+1": "x;'=1+1", "x;+1+1;y": "x;'+1+1;y", "x;-1+1;y": "x;'-1+1;y", "x;@SUM(1,1);y": "x;'@SUM(1,1);y", "x;\uff1d1+1": "x;'\uff1d1+1",
    "x\t=1+1": "x\t'=1+1", "x\n=1+1\ny": "x\n'=1+1\ny", "x\r=1+1\ry": "x\r'=1+1\ry", "x\r\n=1+1\r\ny": "x\r\n'=1+1\r\ny",
    'x;"=1+1;y': "x;'\"=1+1;y", 'x\n"=1+1\ny': "x\n'\"=1+1\ny", "a, b;=1+1;c": "a, b;'=1+1;c", "a;\t=1+1;;=2+2;c": "a;\t'=1+1;;'=2+2;c", "=1+1;=2+2": "'=1+1;'=2+2",
    "x\ny,=1+1,z": "x\ny,'=1+1,z", 'x\r\n",=1+1,y': "x\r\n\",'=1+1,y", 'x\n",""-1+1,y': "x\n\",'\"\"-1+1,y",
}
HOSTILE = ["=1+1", "+1+1", "-2+3", "@SUM(1,1)", "\t=1+1", "\r=1+1", "\n=1+1", "\uff1d1+1", "\uff0b1+1", "\uff0d1+1", "\uff201"]
ORDINARY = ["Close; 5 gaps", "Down; -5% in March", "a, b; c", "2024-01-02;2024-01-03", "beta = 1.2", "BRK-B", "RY.TO", "S&P 500; TSX", "https://example.invalid/?a=1&b=2",
            'He said "x"; y', "line one\nline two", "10 prices, -5% in all", "\u00c9nergie \u2013 S\u00e3o", "EURUSD=X", "^GSPC", ""]


def cells(text: str, separators: str, quoted_breaks: bool = True) -> list[str]:
    """The cells a spreadsheet makes of a CSV text. A quote counts only at the start of a cell.
    quoted_breaks: a line break between quotes belongs to the cell; if not, it ends the row."""
    out, cell, i, start = [], "", 0, True
    while i < len(text):
        c = text[i]
        if start and c == '"':
            i += 1
            while i < len(text) and not (text[i] == '"' and text[i + 1:i + 2] != '"') and (quoted_breaks or text[i] not in "\r\n"):
                cell += text[i]
                i += 2 if text[i] == '"' else 1
            start = False
            i -= text[i:i + 1] in ("\r", "\n")  # the row ends below
        elif c in separators or c in "\r\n":
            out, cell, start = [*out, cell], "", True
        else:
            cell, start = cell + c, False
        i += 1
    return [*out, cell]


def formulas(text: str, separators: str, quoted_breaks: bool) -> list[str]:
    found = []
    for cell in cells(text, separators, quoted_breaks):
        if cell[:1] in tuple("=+-@\uff1d\uff0b\uff0d\uff20"):
            try:
                float(cell)  # only a real number may begin with a sign
            except ValueError:
                found.append(cell)
    return found


def random_texts(count: int) -> list[str]:
    rng = random.Random(20261125)
    return ["".join(rng.choice("=+-@;;\t\r\n\"\"',, x1\uff1d") for _ in range(rng.randint(1, 12))) for _ in range(count)]


def test_text_is_marked_where_a_formula_could_start_and_nowhere_else():
    assert {text: safe_csv_text(text) for text in INNER} == INNER
    assert [safe_csv_text(text) for text in HOSTILE] == ["'" + text if text[0] not in "\t\r\n" else f"'{text[0]}'{text[1:]}" for text in HOSTILE]
    assert [safe_csv_text(text) for text in ORDINARY] == ORDINARY
    assert [safe_csv_text(v) for v in (-0.25, 3, None)] == [-0.25, 3, None], "numbers are what they were"
    assert [safe_text(text) for text in ("x;=1+1", "x\n=1+1", "=1+1")] == ["x;=1+1", "x\n=1+1", "'=1+1"], "a workbook has no separators"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required")
def test_the_web_writes_the_same_text():
    texts = [*INNER, *HOSTILE, *ORDINARY, *random_texts(3000)]
    web = [(next(csv.reader(io.StringIO(line, newline=""))) or [""])[0] for line in run_js("csv-cells", texts)]
    assert web == [safe_csv_text(text) for text in texts]


def plan_with(texts: list[str]) -> dict:
    """A plan in which every text the export shows is one of `texts`."""
    rows = []
    for i, text in enumerate(texts):
        row = Row("X", "10", "1", text)
        row.ticker = text
        row.identity = {"status": "resolved", "canonicalId": text, "name": texts[-1 - i], "currency": "CAD", "displayTicker": text}
        row.set_manual("100", "CAD")
        row.manual["label"] = texts[-1 - i]
        rows.append(row)
    rows.append(Row(texts[0], "0", "0"))
    run = build_plan(rows, Settings(budget="1000", show_accounts=True), {"CAD": {"cadPer": 1.0, "label": ""}}, now=1793718000.0)
    assert run["plan"], run["valuation"]
    run["sourceOrder"] = texts[0]
    return run


@pytest.mark.parametrize("separators,quoted_breaks", READINGS)
def test_no_reading_of_the_rebalancer_plan_finds_a_formula(tmp_path, separators, quoted_breaks):
    for name, texts in {"known": [*INNER, *HOSTILE], "random": random_texts(400)}.items():
        path = tmp_path / f"{name}.csv"
        write_csv_export(path, plan_with(texts))
        assert formulas(path.read_bytes().decode("utf-8"), separators, quoted_breaks) == [], name


def test_the_rebalancer_plan_keeps_ordinary_text_and_every_number(tmp_path):
    texts = [t for t in ORDINARY if t]
    write_csv_export(tmp_path / "plan.csv", plan_with(texts))
    table = list(csv.reader(io.StringIO((tmp_path / "plan.csv").read_bytes().decode("utf-8"), newline="")))
    start = next(i for i, r in enumerate(table) if r and r[0] == "Ticker (as entered)")
    col = {name: i for i, name in enumerate(table[start])}
    body = {r[0]: r for r in table[start + 1:start + 1 + len(texts)]}
    assert list(body) == texts and [r[col["Listing"]] for r in body.values()] == texts and [r[col["Account type"]] for r in body.values()] == texts
    assert [r[col["Instrument"]] for r in body.values()] == texts[::-1]
    assert {float(r[col["Current value (CAD)"]]) for r in body.values()} == {1000.0} and {float(r[col["Shares"]]) for r in body.values()} == {10.0}
    assert sum(float(r[col["Trade value (CAD)"]]) for r in body.values()) == pytest.approx(1000)


@pytest.mark.parametrize("separators,quoted_breaks", READINGS)
def test_no_reading_of_the_holdings_file_finds_a_formula(tmp_path, separators, quoted_breaks):
    texts = [*INNER, *HOSTILE, *random_texts(400)]
    rows = [Row("X", text, texts[-1 - i], "TFSA") for i, text in enumerate(texts)]
    for row, text in zip(rows, texts):
        row.ticker = text
    write_holdings_csv(tmp_path / "holdings.csv", rows)
    assert formulas((tmp_path / "holdings.csv").read_bytes().decode("utf-8"), separators, quoted_breaks) == []


def test_a_holdings_file_is_read_back_as_it_was_written(tmp_path):
    held = [("VEQT.TO", "+10", "33.333", "TFSA"), ("BRK-B", "-0", "+4", "Non-Registered"), ("CNQ.TO", "1e3", ".5", ""), ("SAP.DE", "0.1234567890123", "10.50", "RRSP"), ("ABC", "-5", "+2.5%", "")]
    write_holdings_csv(tmp_path / "holdings.csv", [Row(*h) for h in held])
    rows, notes = read_holdings((tmp_path / "holdings.csv").read_text(encoding="utf-8"))
    assert rows == held and notes == ["Correct the shares or target of ABC (line 6): a number of 0 or more is needed."]
