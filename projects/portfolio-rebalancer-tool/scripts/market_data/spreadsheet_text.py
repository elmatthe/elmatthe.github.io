"""Text for files that a spreadsheet opens: nothing in it may start a formula.

Used by every desktop tool that ships this package. The web apps follow the same rule in
assets/js/shared/export-files.js; _tools/tests/test_spreadsheet_text.py compares the two.
Python 3.11+ standard library only.
"""
from __future__ import annotations

import re

_FORMULA = re.compile(r"^[=+\-@\t\r\n\uFF1D\uFF0B\uFF0D\uFF20]")
# Where a cell of its own can start inside a text of a CSV file, depending on how it is opened:
# after ";" (the list separator in much of Europe), a tab or a line break, and after a comma too,
# because Excel's text import ends the row at a line break inside quotes and reads on without
# them. Quotes in between do not stop it.
_INNER_FORMULA = re.compile(r'(?<=[,;\t\r\n])(?="*[=+\-@\uFF1D\uFF0B\uFF0D\uFF20])')


def safe_text(value: object) -> object:
    """Text a spreadsheet would read as a formula is written as text (an apostrophe before it)."""
    if isinstance(value, str) and _FORMULA.match(value):
        return "'" + value
    return value


def safe_csv_text(value: object) -> object:
    """safe_text for a CSV file, where the reader chooses the separator: also marked wherever a
    separator or a line break inside the text could start a formula. Other text is unchanged."""
    return safe_text(_INNER_FORMULA.sub("'", value)) if isinstance(value, str) else value
