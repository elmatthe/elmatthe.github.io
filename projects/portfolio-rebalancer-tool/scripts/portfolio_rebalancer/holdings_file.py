"""Reads a holdings file (CSV: ticker, shares, target and, optionally, account type).

A file is taken over whole or refused: with part of a portfolio, the plan would scale the
targets that are left to 100%. Whatever is left out or not recognised is named. The web app
follows the same rules in the same words (holdings-file.js; test_engine_parity.py).
"""
from __future__ import annotations

import csv
import io
import re

from portfolio_rebalancer import core
from portfolio_rebalancer.model import ACCOUNT_TYPES, MAX_ROWS

# In order of preference: a file can have a (current) weight column beside the target.
TICKER = ("ticker", "symbol")
SHARES = ("shares", "quantity", "units", "qty")
TARGET = ("target_pct", "target", "target%", "targetweight", "target_weight", "weight")
ACCOUNT = ("account", "account_type", "accounttype")


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _named(items: list) -> str:
    return ", ".join(str(i) for i in items[:5]) + (f" and {len(items) - 5} more" if len(items) > 5 else "")


def _column(headers: list[str], names: tuple[str, ...]) -> int | None:
    for name in names:
        hits = [i for i, header in enumerate(headers) if re.sub(r"[^a-z_%]", "", header.lower()) == name]
        if len(hits) > 1:
            raise ValueError(f'The file has more than one "{name}" column. Keep one.')
        if hits:
            return hits[0]
    return None


def _table(text: str) -> list[tuple[int, list[str]]]:
    """(line number, cells as written) of every row; a damaged quote is an error, never repaired."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    try:
        return [(reader.line_num, cells) for cells in reader if cells and cells != [""]]
    except csv.Error as error:
        raise ValueError(f'Line {reader.line_num}: {error}. A quote inside a value is written twice ("").') from error


def read_holdings(text: str) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    """[(ticker, shares, target, account type)] and what to tell the user, or ValueError."""
    table = _table(text)
    headers = [header.strip() for header in table[0][1]] if table else []
    ticker, shares, target, account = (_column(headers, names) for names in (TICKER, SHARES, TARGET, ACCOUNT))
    if ticker is None or shares is None or target is None:
        message = "The file needs ticker, shares and target_pct columns."
        separator = re.search(r"[;\t|]", headers[0]) if len(headers) == 1 else None
        if separator:
            named = "tabs" if separator[0] == "\t" else f'"{separator[0]}"'
            message += f" Its columns are separated by {named}: save it as a comma-separated file."
        raise ValueError(message)
    for line, cells in table[1:]:
        if any(cell.strip() for cell in cells[len(headers):]):
            raise ValueError(f"Line {line} has {len(cells)} values for {len(headers)} columns, so they may be in the wrong places. "
                             "Write numbers without a thousands separator and with a decimal point (1234.5).")

    types = {_letters(t or "Unassigned"): t for t in ACCOUNT_TYPES}
    rows: list[tuple[str, str, str, str]] = []
    nameless: list[int] = []  # lines
    unusable: list[str] = []
    unknown: dict[str, int] = {}  # account type as written -> holdings
    for line, cells in table[1:]:
        cells = cells + [""] * (len(headers) - len(cells))
        if not cells[ticker].strip():
            if any(cell.strip() for cell in cells):
                nameless.append(line)
            continue
        # Kept as written: the table marks them, and there is no plan until they are corrected.
        if any((n := core.parse_number(cells[c])) is None or n < 0 for c in (shares, target)):
            unusable.append(f"{cells[ticker].strip()} (line {line})")
        written = cells[account].strip() if account is not None else ""
        if written and _letters(written) not in types:
            unknown[written] = unknown.get(written, 0) + 1
        rows.append((cells[ticker].strip(), cells[shares], cells[target], types.get(_letters(written), "") if written else ""))
    if not rows:
        raise ValueError("No holdings found in the file: no row has a ticker.")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"The file has {len(rows)} holdings and at most {MAX_ROWS} fit, so {len(rows) - MAX_ROWS} cannot be imported "
                         f"({_named([row[0] for row in rows[MAX_ROWS:]])}). Combine or remove rows and import the file again.")

    notes = []
    if nameless:
        notes.append(f"Left out: {_count(len(nameless), 'row')} without a ticker ({'line' if len(nameless) == 1 else 'lines'} {_named(nameless)}).")
    if unknown:
        found = _named([f"{written} ({_count(n, 'holding')})" for written, n in unknown.items()])
        notes.append(f"Account types not recognised and set to Unassigned: {found}.")
    if unusable:
        notes.append(f"Correct the shares or target of {_named(unusable)}: a number of 0 or more is needed.")
    return rows, notes
