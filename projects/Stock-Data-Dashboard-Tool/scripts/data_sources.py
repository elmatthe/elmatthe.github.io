"""Market data sources: your ordered source list (Yahoo Finance through the site's data
gateway, no key; Alpha Vantage, Marketstack or Alpaca with your own key) through the
shared market_data package, or your own CSV files.

The `yfinance` library is not used: Yahoo Finance is reached only through the site's
data gateway, which spaces and caches requests. Every price series records the source
it came from, the sources tried or skipped before it, its symbol and its price basis.
"""

from __future__ import annotations

import csv
import datetime as dt
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

from config import get_files_dir
from market_data.adapters import date_in
from market_data.errors import DataError
from market_data.history import FX_HISTORY_SOURCES, history_by_sources, official_fx_history
from market_data.sessions import unfinished_note
from market_data.sources import describe_skipped, short_failure
from market_data.spacing import edges_of

MARKET_SOURCE = "Market data (your source list)"
# Days of exchange-rate history requested before the analysis window (the browser tool asks for
# two weeks more, because its first price can be from before the window).
FX_LOOKBACK_DAYS = 14


class DataSourceError(Exception):
    """Raised when a data source cannot return usable prices."""


@dataclass
class TickerValidationResult:
    ticker: str
    is_valid: bool
    detected_currency: Optional[str] = None
    warning: Optional[str] = None


@dataclass
class PriceDataResult:
    ticker: str
    display_name: Optional[str]
    currency: Optional[str]
    prices: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    source: Optional[str] = None  # the source the series came from
    tried: list[str] = field(default_factory=list)  # sources that failed first, with the reason
    skipped: list[str] = field(default_factory=list)  # sources not asked, with the reason
    incomplete: Optional[str] = None  # "Partial: ..." when prices of the selected period are missing
    mic: Optional[str] = None  # the listing's exchange, when known: it decides which gaps are closures


class BaseDataSource:
    name = "Base"

    def is_configured(self) -> bool:
        return True

    def validate_ticker(self, ticker: str) -> TickerValidationResult:
        return TickerValidationResult(ticker=ticker.strip().upper(), is_valid=bool(ticker.strip()))

    def fetch_prices(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        price_type: str,
        frequency: str,
    ) -> PriceDataResult:
        raise NotImplementedError

    def fetch_fx_rate(
        self,
        from_currency: str,
        to_currency: str,
        start_date: str,
        end_date: str,
        frequency: str,
    ) -> Optional[pd.Series]:
        """Return a daily FX-rate series of `to` units per one `from` unit.

        Returns None when this source cannot provide FX rates so callers can
        fail soft and keep native-currency behaviour.
        """
        return None

    def prepare_fx(self, currencies, target: str, start_date: str, end_date: str) -> list[str]:
        """Fetches what fetch_fx_rate needs for these currencies at once; returns warnings."""
        return []


OFFLINE_FOLDER_HELP = (
    "Expected either:\n"
    "1. A combined CSV with columns Date, Ticker, Close, Adj Close, Currency\n"
    "2. One CSV per ticker named like AAPL.csv, MSFT.csv, XIU.TO.csv\n"
    "Dates are written YYYY-MM-DD (2024-01-31) and prices as plain numbers (1234.56)."
)

# Header names in lower case; they are matched whatever their case.
COLUMN_ALIASES = {
    "Date": ["date"],
    "Ticker": ["ticker"],
    "Close": ["close"],
    "Adj Close": ["adj close", "adjusted close", "adj_close"],
    "Currency": ["currency"],
}

# Last-resort guess used only when Yahoo reports no currency at all; the guess is
# reported as a warning. London (.L) is deliberately absent: its listings may be
# quoted in pence, pounds or US dollars, so no single guess is safe.
TICKER_SUFFIX_CURRENCY_MAP = {
    ".TO": "CAD",
    ".V": "CAD",
    ".NE": "CAD",
    ".CN": "CAD",
    ".AX": "AUD",
}


def normalize_ticker_symbol(ticker: str) -> str:
    return str(ticker).strip().upper()


def normalize_currency(value: object) -> str:
    return str(value).strip().upper()


# Listing currencies quoted in 1/100 of the ISO currency (Yahoo reports London
# listings as "GBp"/"GBX", Johannesburg as "ZAc", Tel Aviv as "ILA").
MINOR_UNIT_CURRENCIES = {"GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01), "ZAc": ("ZAR", 0.01), "ZAC": ("ZAR", 0.01), "ILA": ("ILS", 0.01)}


def _quote_unit(raw: object) -> tuple[str, float]:
    """(major currency, factor) of a currency cell: ("GBP", 0.01) for GBp, ("GBP", 1.0) for GBP.
    Compared before any upper-casing, which would turn pence (GBp) into pounds."""
    text = str(raw).strip()
    return MINOR_UNIT_CURRENCIES.get(text) or MINOR_UNIT_CURRENCIES.get(text.upper()) or (text.upper(), 1.0)


def convert_minor_units(frame: pd.DataFrame, currency: str | None, ticker: str) -> tuple[pd.DataFrame, str | None, list[str]]:
    """Convert minor-unit prices (e.g. pence) to the major currency.

    Returns (frame, currency, warnings). Without this, a London price of 412 GBp
    would be labelled 412 GBP: 100 times too large in levels, exports and FX
    normalization (returns are unaffected because the scale cancels).
    """
    raw = str(currency).strip() if currency else ""
    major, factor = _quote_unit(raw)
    if factor == 1.0:
        return frame, currency, []
    return _scale_prices(frame, factor, major), major, [f"{ticker}: prices quoted in {raw} (1/100 {major}) were converted to {major}."]


def _scale_prices(frame: pd.DataFrame, factor, major: str) -> pd.DataFrame:
    converted = frame.copy()
    for column in ("Close", "Adj Close"):
        if column in converted.columns:
            converted[column] = pd.to_numeric(converted[column], errors="coerce") * factor
    if "Currency" in converted.columns:
        converted["Currency"] = major
    return converted


def _settle_units(frame: pd.DataFrame, ticker: str) -> tuple[pd.DataFrame, str | None, list[str]]:
    """One series in one major currency, from the unit each row names: (frame, currency, warnings).

    Pence and pound rows are converted row by row. Two different currencies in one series are
    refused: a jump from one to the other is not a return. A row that names no currency takes
    the series' own, except where that leaves its unit open (pence or pounds): refused too."""
    cells = [str(v).strip() for v in frame["Currency"].fillna("")]
    named = sorted({c for c in cells if c})
    if not named:
        return frame, None, []
    units = {c: _quote_unit(c) for c in named}
    majors = {major for major, _factor in units.values()}
    if len(majors) > 1:
        raise DataSourceError(f"{ticker}: its rows are in more than one currency ({', '.join(named)}). Keep one price series in one currency.")
    major = majors.pop()
    has_price = frame[["Close", "Adj Close"]].notna().any(axis=1).tolist()
    unnamed = sum(priced and not c for c, priced in zip(cells, has_price))
    rows = "1 row with a price names" if unnamed == 1 else f"{unnamed} rows with a price name"
    if unnamed and any(major == m for m, _factor in MINOR_UNIT_CURRENCIES.values()):
        raise DataSourceError(f"{ticker}: {rows} no currency, and the others are in {' and '.join(named)}, so it is unknown whether {'it is' if unnamed == 1 else 'they are'} in {major} or in 1/100 {major}. Fill in the Currency column.")
    warnings = [f"{ticker}: {rows} no currency ({unnamed} of {len(cells)}); {'it was' if unnamed == 1 else 'they were'} taken as {major}, like the others."] if unnamed else []
    if len({factor for _major, factor in units.values()}) == 1:
        converted, _currency, converted_note = convert_minor_units(frame, named[0], ticker)
        return converted, major, converted_note + warnings
    factors = [units[c][1] if c else 1.0 for c in cells]
    minor = sum(factor != 1.0 for factor in factors)
    return (_scale_prices(frame, factors, major), major,
            [f"{ticker}: {minor} of {len(cells)} prices are quoted in 1/100 {major} ({', '.join(c for c in named if units[c][1] != 1.0)}) and were converted; the others are in {major}."])


def _canonical_price_column(price_type: str) -> str:
    return "Adj Close" if price_type.lower().startswith("adjust") else "Close"


# ---------------------------------------------------------------- cells of a user's CSV file
# A file is read as written or refused with its line, never guessed at:
#   dates     YYYY-MM-DD and a real day. 02/01/2024 can be 2 January or 1 February.
#   numbers   a decimal point; commas only as thousands separators that cannot be read
#             otherwise ("1,234.56", "1,234,567"). "1,234" can also be 1.234 and "12,50" 12.5.
#   missing   an empty cell, or the words spreadsheets use for one (N/A, NaN, null, None).
_ISO_DAY = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[ T]00:00(?::00(?:\.0+)?)?)?", re.ASCII)
_PLAIN_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", re.ASCII)
_GROUPED_NUMBER = re.compile(r"[+-]?[1-9]\d{0,2}(?:(?:,\d{3})+\.\d+|(?:,\d{3}){2,})", re.ASCII)
_MISSING = {"n/a", "#n/a", "na", "<na>", "nan", "null", "none"}
NUMBER_HELP = 'Write it as a plain number greater than 0, such as 1234.56 (or "1,234.56", in quotes).'
DATE_HELP = "Dates such as 02/01/2024 can mean two different days, so they are never guessed. Write every date as YYYY-MM-DD, for example 2024-01-31."


def _shown(cell: object) -> str:
    text = " ".join(str(cell).split())
    return f'"{text[:40]}{"…" if len(text) > 40 else ""}"'


def _is_blank(cell: object) -> bool:
    return cell is None or (isinstance(cell, float) and math.isnan(cell)) or not str(cell).strip()


def _is_missing(cell: object) -> bool:
    return _is_blank(cell) or (isinstance(cell, str) and cell.strip().lower() in _MISSING)


def _parse_day(cell: object) -> dt.date:
    """The calendar day of a cell; ValueError with the reason."""
    if isinstance(cell, dt.date):  # a DataFrame that already holds dates
        return cell.date() if isinstance(cell, dt.datetime) else cell
    text = str(cell).strip()
    if _is_missing(cell):
        raise ValueError("is empty")
    match = _ISO_DAY.fullmatch(text)
    if not match:
        raise ValueError("is not in the form YYYY-MM-DD")
    try:
        return dt.date.fromisoformat(match.group(1))
    except ValueError:
        raise ValueError("is not a real calendar date") from None


def _parse_positive(cell: object) -> float:
    """A price or exchange rate greater than 0; ValueError with the reason."""
    if isinstance(cell, str):
        text = cell.strip()
        if _GROUPED_NUMBER.fullmatch(text):
            text = text.replace(",", "")
        elif not _PLAIN_NUMBER.fullmatch(text):
            raise ValueError("can be read as two different numbers" if re.fullmatch(r"[1-9]\d{0,2},\d{3}", text, re.ASCII) else "is not a plain number")
        number = float(text)
    elif isinstance(cell, bool):
        raise ValueError("is not a number")
    else:
        number = float(cell)
    if not math.isfinite(number):
        raise ValueError("is not a finite number")
    if number <= 0:
        raise ValueError("is zero or negative")
    return number


_NOT_UTF8 = 'is not a UTF-8 text file. In Excel, save it as "CSV UTF-8 (Comma delimited)".'


def _read_table(path: Path) -> pd.DataFrame:
    """A CSV file as text cells, indexed by line number. Fully empty rows are ignored; a row
    with more cells than the header is refused (an unquoted 1,234.56 is two cells)."""
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle, strict=True)  # a quote that is never closed is an error
            rows = [(reader.line_num, row) for row in reader if any(cell.strip() for cell in row)]
    except UnicodeDecodeError:
        raise DataSourceError(f"{path.name} {_NOT_UTF8}") from None
    except OSError as exc:
        raise DataSourceError(f"{path.name} cannot be opened ({exc.strerror or exc}). If another program has it open, close it there and try again.") from None
    except csv.Error as exc:
        raise DataSourceError(f"{path.name} cannot be read as a CSV file ({exc}).") from None
    if rows and any("\0" in cell for cell in rows[0][1]):  # UTF-16 without a byte-order mark
        raise DataSourceError(f"{path.name} {_NOT_UTF8}")
    if not rows:
        raise DataSourceError(f"{path.name} is empty.")
    headers = [cell.strip() for cell in rows[0][1]]
    for line, row in rows[1:]:
        if len(row) > len(headers):
            raise DataSourceError(f"{path.name}, line {line}: {len(row)} cells for {len(headers)} columns. A price with a thousands separator must be in quotes (\"1,234.56\") or written without it.")
    return pd.DataFrame([(row + [""] * len(headers))[:len(headers)] for _line, row in rows[1:]], columns=headers, index=[line for line, _row in rows[1:]], dtype=object)


def _canonical_columns(frame: pd.DataFrame, where: str) -> pd.DataFrame:
    names = {alias: canonical for canonical, aliases in COLUMN_ALIASES.items() for alias in aliases}
    columns = [names.get(str(c).strip().lower(), str(c).strip()) for c in frame.columns]
    for canonical in COLUMN_ALIASES:
        if columns.count(canonical) > 1:
            raise DataSourceError(f"{where} has more than one {canonical} column. Keep one.")
    out = frame.copy()
    out.columns = columns
    return out


def _parse_column(frame: pd.DataFrame, column: str, parse, where: str, place, context=lambda position: "", help_text: str = "", skip_missing: bool = True) -> list:
    """Every cell of a column, parsed; None for a missing one. The first unusable cell stops
    the file with its place, its content, the reason and how many rows have the same problem."""
    values, bad = [], []
    for position, cell in enumerate(frame[column].tolist()):
        if skip_missing and _is_missing(cell):
            values.append(None)
            continue
        try:
            values.append(parse(cell))
        except ValueError as reason:
            values.append(None)
            bad.append((position, cell, reason))
    if bad:
        position, cell, reason = bad[0]
        rows = f"{len(bad)} row{'' if len(bad) == 1 else 's'} of {len(frame)} cannot be used."
        raise DataSourceError(f"{where}, {place(position)}: {column} {_shown(cell)} {reason}{context(position)}. {rows}{f' {help_text}' if help_text else ''}")
    return values


def _split_by_decimal_commas(frame: pd.DataFrame) -> pd.Series | None:
    """Whether Close and Adj Close are the two halves of one number: 12,50 without quotes fills
    both columns, as 12 and 50. Then every value is a whole number and the second one has no
    steady relation to the first, while a real adjusted close moves with the close except on the
    few days of a split or dividend. Returns the first such row, or None (price-import.js)."""
    both = frame[["Close", "Adj Close"]].dropna()
    if len(both) < 3 or not (both % 1 == 0).all(axis=None):
        return None
    factor = both["Adj Close"] / both["Close"]
    jumps = ((factor / factor.shift(1) - 1).abs() > 0.05).sum()
    return both.iloc[0] if jumps * 2 > len(both) - 1 else None


def _currency_cell(cell: object) -> str:
    text = str(cell).strip()
    if text in MINOR_UNIT_CURRENCIES or (re.fullmatch(r"[A-Za-z]{3}", text) and (text.upper() != "GBP" or text in ("GBP", "gbp"))):
        return text
    raise ValueError("is not a 3-letter currency code such as USD (GBP for pounds, GBp for pence)")


def _ticker_cell(cell: object) -> str:
    text = "" if _is_blank(cell) else str(cell).strip()
    if text.lower() in ("", "#n/a"):
        raise ValueError("is empty, so it is unknown whose price the row holds")
    if not text.isprintable():
        raise ValueError("contains a control character")
    return normalize_ticker_symbol(text)


def normalize_price_frame(df: pd.DataFrame, ticker: str, file_name: str | None = None) -> pd.DataFrame:
    """Prices indexed by day, with the columns Ticker, Close, Adj Close and Currency.

    `df` is a file read by _read_table (then `file_name` is given and its index holds line
    numbers), or a DataFrame with the same columns or a date index. Raises DataSourceError for
    a date, price or currency that cannot be read exactly (see the rules above)."""
    where = file_name or f"{ticker} CSV"

    def place(position: int) -> str:
        return f"line {df.index[position]}" if file_name else f"row {position + 1}"

    frame = _canonical_columns(df, where)
    if "Date" in frame.columns:
        days = _parse_column(frame, "Date", _parse_day, where, place, help_text=DATE_HELP, skip_missing=False)
    elif isinstance(frame.index, pd.DatetimeIndex) and not frame.index.hasnans:
        days = [stamp.date() for stamp in frame.index]
    else:
        raise DataSourceError(f"{where} is missing a Date column (its columns are: {', '.join(str(c) for c in df.columns)[:200]}). {OFFLINE_FOLDER_HELP}")
    if "Close" not in frame.columns and "Adj Close" not in frame.columns:
        raise DataSourceError(f"{where} is missing a Close or Adjusted Close price column. {OFFLINE_FOLDER_HELP}")

    def on_day(position: int) -> str:
        return f" on {days[position].isoformat()}"

    for column in ("Close", "Adj Close"):
        # A column the file does not have is empty, never a copy of the other one: which of the
        # two a series uses is decided for the whole period (_one_kind_of_price).
        cells = _parse_column(frame, column, _parse_positive, where, place, on_day, NUMBER_HELP) if column in frame.columns else [None] * len(frame)
        frame[column] = pd.Series(cells, index=frame.index, dtype=float)
    if "Ticker" not in frame.columns or all(_is_blank(t) for t in frame["Ticker"]):
        frame["Ticker"] = normalize_ticker_symbol(ticker)
    else:
        frame["Ticker"] = _parse_column(frame, "Ticker", _ticker_cell, where, place, on_day, skip_missing=False)
    if "Currency" not in frame.columns:
        frame["Currency"] = ""
    else:
        frame["Currency"] = [c or "" for c in _parse_column(frame, "Currency", _currency_cell, where, place, on_day)]
    frame.index = pd.to_datetime([day.isoformat() for day in days], format="%Y-%m-%d")
    frame = frame.sort_index()
    frame.index.name = "Date"
    result = frame[["Ticker", "Close", "Adj Close", "Currency"]]
    for name, part in result.groupby("Ticker"):
        first = _split_by_decimal_commas(part)
        if first is not None:
            raise DataSourceError(f"{where}: {name}: Close and Adj Close look like the two halves of one number ({first['Close']:.0f} and {first['Adj Close']:.0f} on {first.name.date()}): "
                                  "a decimal comma without quotes fills two columns. Write prices with a decimal point.")
    return result


def load_offline_csv_folder(folder_path: str) -> dict[str, pd.DataFrame]:
    folder = Path(folder_path)
    if not folder.exists() or not folder.is_dir():
        raise DataSourceError(f"Offline CSV folder does not exist: {folder}\n\n{OFFLINE_FOLDER_HELP}")

    csv_files = sorted(file for file in folder.glob("*.csv") if file.name.lower() not in FX_RATES_FILENAMES)
    if not csv_files:
        raise DataSourceError(f"No CSV files were found in the selected Offline CSV folder: {folder}\n\n{OFFLINE_FOLDER_HELP}")

    frames_by_ticker: dict[str, list[pd.DataFrame]] = {}
    for csv_file in csv_files:
        inferred_ticker = normalize_ticker_symbol(csv_file.stem)
        normalized = normalize_price_frame(_read_table(csv_file), inferred_ticker, csv_file.name)
        for ticker, ticker_frame in normalized.groupby("Ticker", dropna=False):
            ticker_key = normalize_ticker_symbol(ticker)
            frames_by_ticker.setdefault(ticker_key, []).append(ticker_frame.drop(columns=["Ticker"]))

    result = {}
    for ticker, parts in frames_by_ticker.items():
        combined = pd.concat(parts).sort_index()[["Close", "Adj Close", "Currency"]]
        duplicated = combined.index[combined.index.duplicated()]
        if len(duplicated):
            raise DataSourceError(f"{ticker}: the CSV files contain more than one row for {', '.join(sorted({d.date().isoformat() for d in duplicated})[:5])}. "
                                  "Keep one price per date (a duplicate row creates a false return).")
        result[ticker] = combined
    return result


FX_RATES_FILENAMES = ("fx_rates.csv", "sample_fx_rates.csv")


def load_offline_fx_rates(folder_path: str) -> dict[str, pd.Series]:
    """Load bundled FX rates from an offline folder, if present.

    Expected format: columns Date, Pair, Rate where Pair is a 6-letter
    `<FROM><TO>` code and Rate is `TO` units per one `FROM` unit, e.g.
    `2024-01-02,CADUSD,0.75`. Returns {pair: Series indexed by date}. Missing
    file returns an empty mapping (callers fail soft); a file with a date, pair or rate that
    cannot be used raises DataSourceError, because a 0 or a negative rate would look like a
    price move. An empty rate is a day without a fixing: the latest earlier one is used, at
    most 7 days old, as for official rates.
    """
    folder = Path(folder_path) if folder_path else None
    if not folder or not folder.is_dir():
        return {}
    fx_file = None
    for name in FX_RATES_FILENAMES:
        candidate = folder / name
        if candidate.exists():
            fx_file = candidate
            break
    if fx_file is None:
        return {}
    table = _read_table(fx_file)
    table.columns = [str(c).strip().lower() for c in table.columns]
    if any(list(table.columns).count(c) != 1 for c in ("date", "pair", "rate")):
        raise DataSourceError(f"{fx_file.name} needs the columns Date, Pair and Rate once each, for example 2024-01-02,CADUSD,0.75.")

    def place(position: int) -> str:
        return f"line {table.index[position]}"

    days = _parse_column(table, "date", _parse_day, fx_file.name, place, help_text=DATE_HELP, skip_missing=False)
    pairs = _parse_column(table, "pair", _currency_pair, fx_file.name, place, skip_missing=False)
    values = _parse_column(table, "rate", _parse_rate, fx_file.name, place, lambda position: f" for {pairs[position]} on {days[position].isoformat()}", NUMBER_HELP)
    points: dict[str, dict[str, float]] = {}
    for position, (day, pair, value) in enumerate(zip(days, pairs, values)):
        if value is None:
            continue
        if points.setdefault(pair, {}).setdefault(day.isoformat(), value) != value:
            raise DataSourceError(f"{fx_file.name}, {place(position)}: more than one rate for {pair} on {day.isoformat()}. Keep one.")
    return {pair: pd.Series(list(series.values()), index=pd.to_datetime(list(series), format="%Y-%m-%d"), dtype=float).sort_index() for pair, series in points.items()}


def _parse_rate(cell: object) -> float:
    value = _parse_positive(cell)
    if not math.isfinite(1.0 / value):  # the inverse pair may be the one needed
        raise ValueError("is too small to be an exchange rate")
    return value


def _currency_pair(cell: object) -> str:
    text = str(cell).strip()
    if not re.fullmatch(r"[A-Za-z]{6}", text):
        raise ValueError("is not two 3-letter currency codes such as CADUSD")
    for code in (text[:3], text[3:]):
        major, factor = _quote_unit(code)
        if factor != 1.0:
            raise ValueError(f"names {code} (1/100 {major}); give the rate for {major}, because prices are converted to {major} first")
    return text.upper()


def get_offline_fx_rate(rates: dict[str, pd.Series], from_currency: str, to_currency: str) -> Optional[pd.Series]:
    """Resolve a `from`->`to` rate from a loaded FX map, deriving the inverse."""
    from_code = normalize_currency(from_currency)
    to_code = normalize_currency(to_currency)
    if from_code == to_code:
        return None
    direct = rates.get(f"{from_code}{to_code}")
    if direct is not None and not direct.empty:
        return direct
    inverse = rates.get(f"{to_code}{from_code}")
    if inverse is not None and not inverse.empty:
        return 1.0 / inverse
    return None


PERIODS = {"weekly": "week", "monthly": "month"}
_DAY = pd.Timedelta(days=1)


def period_ends(days: pd.DatetimeIndex, frequency: str) -> pd.DatetimeIndex:
    """The last calendar day of the week (to Friday) or month that each day belongs to."""
    return days.to_period("W-FRI" if frequency == "weekly" else "M").to_timestamp(how="end").normalize()


def last_weekdays(ends: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The last weekday of periods with these last days: the Friday before a weekend."""
    return ends - pd.to_timedelta((ends.dayofweek - 4).to_numpy().clip(min=0), unit="D")


def _resample_prices(frame: pd.DataFrame, frequency: str, today: dt.date | None = None, through: dt.date | None = None) -> pd.DataFrame:
    """Weekly or monthly bars: the LAST trading day of each completed period.

    Each bar is dated by its actual last trading date (not a future Friday or month end). A
    week or month counts when it is over, on `today` (the current one may still be trading, D3)
    as in the data: they are complete up to `through`, by default the last price's day, and a
    period whose last weekday comes later is cut short (SD-06).
    """
    normalized = frequency.strip().lower()
    if normalized not in PERIODS or frame.empty:
        return frame
    today = today or dt.date.today()
    data = frame.sort_index()
    ends = period_ends(data.index, normalized)
    last_rows = data.groupby(ends.to_numpy()).tail(1)
    ends = ends.unique()
    complete = (ends < pd.Timestamp(today)) & (last_weekdays(ends) <= pd.Timestamp(through or data.index[-1]))
    return last_rows[complete].dropna(how="all")


def _known_through(days: pd.DatetimeIndex, last: pd.Timestamp, end: pd.Timestamp, mic: str | None = None) -> dt.date:
    """The last day up to which no price is missing after `last`, the latest one in the period
    selected, which ends on `end`. `days` are all dates of the series. That is the day before its
    next price; where it has none, the day before the next one is due (a day, week or month later,
    as the series goes), or `end` when a market closure explains the days without a price."""
    later = days[days > last]
    if len(later):
        return (later[0] - _DAY).date()
    step = days.to_series().diff().dt.days.median()
    native = "monthly" if step > 20 else "weekly" if step > 4 else "daily"
    due = last + {"daily": pd.offsets.BDay(1), "weekly": pd.Timedelta(days=7), "monthly": pd.DateOffset(months=1)}[native]
    day = last.date().isoformat()
    closed = not edges_of(day, day, day, end.date().isoformat(), native, mic)["early"]
    return max(due - _DAY, end if closed else last).date()


def _one_kind_of_price(frame: pd.DataFrame, price_type: str, ticker: str, unavailable: str = "Adjusted Close was requested but not available. Falling back to Close.") -> tuple[pd.DataFrame, list[str]]:
    """`frame` with one kind of price in the requested column, and what to say. Plain closes stand
    in for adjusted ones only when the period has none at all; a series never steps from one kind
    to the other, which would not be a return (as the website's selectBasis)."""
    plain, adjusted = frame["Close"].notna().any(), frame["Adj Close"].notna().any()
    if not plain and not adjusted:
        raise DataSourceError(f"{ticker} is missing usable values for requested price type: {price_type}.")
    if _canonical_price_column(price_type) == "Close":
        if not plain:
            raise DataSourceError(f"{ticker} has adjusted closes only, and Close was requested. Choose Adjusted Close as the price type to include it.")
    elif not adjusted:
        return frame.assign(**{"Adj Close": frame["Close"]}), [f"{ticker}: {unavailable}"]
    return frame, []


def _priced_bars(frame: pd.DataFrame, price_column: str, frequency: str, ticker: str, through: dt.date, today: dt.date | None = None) -> tuple[pd.DataFrame, list[str], str | None]:
    """The bars that have a price, what to say about rows without one and about a period cut short
    (`through`: _known_through), and the short form for "Data Completeness" when a bar is missing or
    has another date for want of a price. A period without any bar is refused."""
    today = today or dt.date.today()
    period = PERIODS.get(frequency.strip().lower())
    missing = frame.index[frame[price_column].isna()]
    priced = _resample_prices(frame.loc[frame[price_column].notna()], frequency, today, through)
    first, last = frame.index[0].date(), frame.index[-1].date()
    if priced.empty:
        raise DataSourceError(f"{ticker}: its prices from {first} to {last} contain no completed {period}, so there is no {period}ly price. Choose a longer period, or Daily as the frequency.")
    notes = []
    if period:
        end = period_ends(frame.index[-1:], f"{period}ly")
        weekday = last_weekdays(end)[0].date()
        if end[0].date() < today and weekday > through:
            notes.append(f"{ticker}: the {period} of {last} is left out, because the prices end before it does (its last weekday is {weekday}). A {period}ly price is the last one of a completed {period}.")
    if len(priced) == 1:
        notes.append(f"{ticker}: only one {f'{period}ly' if period else 'daily'} price in the selected period, so there are no returns. Choose a longer period{', or Daily as the frequency' if period else ''}.")
    if not len(missing):
        return priced, notes, None
    affected = len(_resample_prices(frame, frequency, today, through).index.difference(priced.index))
    listed = ", ".join(d.date().isoformat() for d in missing[:5]) + (", …" if len(missing) > 5 else "")
    other = "Close" if price_column == "Adj Close" else "Adjusted Close"
    use = f" Choose {other} as the price type to use them." if frame.loc[missing, ["Close", "Adj Close"]].notna().any(axis=None) else ""
    return (priced, notes + [f"{ticker}: {len(missing)} of {len(frame)} rows in the selected period have no {price_column} ({listed}). They are left out and nothing is filled in.{use}"],
            f"Partial: {affected} price{'' if affected == 1 else 's'} missing" if affected else None)


class OfflineCsvSource(BaseDataSource):
    name = "Offline CSV"

    def __init__(self, folder_path: str | None = None, market=None):
        self.folder_path = folder_path
        self.md = market
        self._cache: dict[str, pd.DataFrame] | None = None

    def is_configured(self) -> bool:
        return bool(self.folder_path)

    def _load(self) -> dict[str, pd.DataFrame]:
        if self._cache is None:
            if not self.folder_path:
                raise DataSourceError("Choose an offline CSV folder before fetching data.")
            self._cache = load_offline_csv_folder(self.folder_path)
        return self._cache

    def validate_ticker(self, ticker: str) -> TickerValidationResult:
        ticker_key = normalize_ticker_symbol(ticker)
        try:
            data = self._load()
        except DataSourceError as exc:
            return TickerValidationResult(ticker_key, False, warning=str(exc))
        is_valid = ticker_key in data
        currency = None
        if is_valid:
            try:
                _frame, currency, _warnings = _settle_units(data[ticker_key], ticker_key)
            except DataSourceError as exc:
                return TickerValidationResult(ticker_key, False, warning=str(exc))
        return TickerValidationResult(ticker_key, is_valid, currency, None if is_valid else f"{ticker_key} not found in offline CSV files.")

    def fetch_prices(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        price_type: str,
        frequency: str,
    ) -> PriceDataResult:
        ticker_key = normalize_ticker_symbol(ticker)
        data = self._load()
        if ticker_key not in data:
            available = ", ".join(sorted(data)) or "none"
            raise DataSourceError(
                f"{ticker_key} was not found in the selected Offline CSV folder.\n\n"
                "Check that the combined CSV contains a Ticker column or that one-file-per-ticker CSVs are named like AAPL.csv, MSFT.csv, XIU.TO.csv.\n\n"
                f"Available tickers: {available}"
            )
        # Units are settled on the whole series, so they do not depend on the dates selected.
        frame, currency, unit_warnings = _settle_units(data[ticker_key], ticker_key)
        available_start = frame.index.min()
        available_end = frame.index.max()
        selected_start = pd.to_datetime(start_date)
        selected_end = pd.to_datetime(end_date)
        days = frame.index
        frame = frame.loc[selected_start:selected_end].copy()
        if frame.empty:
            raise DataSourceError(
                f"{ticker_key} exists in the Offline CSV data, but no rows overlap the selected date range.\n\n"
                f"Selected range: {selected_start.date()} to {selected_end.date()}\n"
                f"Available range: {available_start.date()} to {available_end.date()}"
            )
        frame, basis_warnings = _one_kind_of_price(frame, price_type, ticker_key)
        mic = self.md.resolve(ticker_key).get("mic") if self.md else None
        priced, missing_warnings, incomplete = _priced_bars(frame, _canonical_price_column(price_type), frequency, ticker_key, _known_through(days, frame.index[-1], selected_end, mic))
        return PriceDataResult(ticker_key, ticker_key, currency, priced, basis_warnings + unit_warnings + missing_warnings, incomplete=incomplete, mic=mic)

    def fetch_fx_rate(
        self,
        from_currency: str,
        to_currency: str,
        start_date: str,
        end_date: str,
        frequency: str,
    ) -> Optional[pd.Series]:
        rates = load_offline_fx_rates(self.folder_path or "")
        return get_offline_fx_rate(rates, from_currency, to_currency)


class SourceListHistorySource(BaseDataSource):
    """Daily history from the first source in the user's list that can give it."""

    name = MARKET_SOURCE

    def __init__(self, market) -> None:
        self.md = market
        self._fx: dict | None = None
        self.fx_sources: dict[str, str] = {}  # {native currency: where its rates came from}

    def is_configured(self) -> bool:
        return self.md.has_price_source("history")

    def validate_ticker(self, ticker: str) -> TickerValidationResult:
        identity = self.md.resolve(ticker)
        ok = identity["status"] == "resolved"
        return TickerValidationResult(identity["displayTicker"], ok, identity.get("currency") if ok else None, None if ok else identity.get("reason"))

    def fetch_prices(self, ticker: str, start_date: str, end_date: str, price_type: str, frequency: str) -> PriceDataResult:
        identity = self.md.resolve(ticker)
        if identity["status"] != "resolved":
            if identity.get("instrumentType") == "index":
                raise DataSourceError(f"{identity['displayTicker']}: market indexes are not available from these sources (they serve stocks, ETFs and funds). Use an index ETF, or Offline CSV.")
            raise DataSourceError(f"{identity['displayTicker']}: {identity.get('reason')}")
        try:
            h = history_by_sources(self.md, identity, start_date, end_date, analysis_frequency=frequency, adjusted=_canonical_price_column(price_type) == "Adj Close")
        except DataError as exc:
            details = "; ".join(f"{a['provider']}: {a['message']}" for a in getattr(exc, "attempts", []) or [])
            raise DataSourceError(f"{identity['displayTicker']}: {exc.message}{f' Details: {details}' if details else ''}") from exc
        if not h["observations"]:
            raise DataSourceError(f"{identity['displayTicker']}: no prices in the selected window.")
        frame = pd.DataFrame(h["observations"], columns=["Date", "Close", "Adj Close"]).set_index("Date")
        frame.index = pd.to_datetime(frame.index)
        tried = [f"{a['provider']}: {short_failure(a)}" for a in h["attempts"]]
        skipped = describe_skipped(h["skipped"])
        coverage = h["coverage"]
        warnings = [] if coverage["complete"] else [coverage["note"]]
        warnings.append(f"{identity['displayTicker']}: from {h['sourceName']}. {h['basisNote']}")
        if tried:
            warnings.append(f"{identity['displayTicker']}: {h['sourceName']} was used because {'; '.join(tried)}.")
        frame, basis_warnings = _one_kind_of_price(frame, price_type, identity["displayTicker"], f"adjusted closes are not available from {h['provider']} for this window; plain closes (price return) are used.")
        warnings.extend(basis_warnings)
        left_out = unfinished_note(identity["displayTicker"], h["provider"], h.get("unfinishedSession"), h.get("retrievedAt"))
        if left_out:
            warnings.append(left_out)
        # A week or month ends on its last day with the price that is used. It is over on the
        # exchange's calendar, and not before a session this answer was taken too early for.
        final_until = h.get("unfinishedSession") or date_in(self.md.now() * 1000, identity.get("timeZone"))
        through = _known_through(frame.index, frame.index[-1], pd.Timestamp(end_date), identity.get("mic"))
        frame, missing_warnings, incomplete = _priced_bars(frame, _canonical_price_column(price_type), frequency, identity["displayTicker"], through, dt.date.fromisoformat(final_until))
        warnings.extend(missing_warnings)
        # history_by_sources has already removed prices from before the listing's date.
        if (h.get("listing") or {}).get("note"):
            warnings.append(h["listing"]["note"])
        currency = h["currency"] if h["currencyVerified"] else None
        if currency:
            frame["Currency"] = currency
        return PriceDataResult(identity["displayTicker"], identity.get("name") or identity["displayTicker"], currency, frame, warnings,
                               source=h["sourceName"], tried=tried, skipped=skipped, incomplete=incomplete if coverage["complete"] else coverage["label"], mic=identity.get("mic"))

    def prepare_fx(self, currencies, target: str, start_date: str, end_date: str) -> list[str]:
        """Fetches the official daily rates for every listing currency of this comparison in
        ONE request, as the browser tool does: the Bank of Canada, or the ECB when the Bank
        does not publish one of the currencies or its answer fails. Currencies neither
        publishes are left out (their series cannot be converted). Returns warnings."""
        self._fx, warnings = self._official_rates(currencies, target, start_date, end_date)
        self.fx_sources = {}
        return warnings

    def _official_rates(self, currencies, target: str, start_date: str, end_date: str) -> tuple[dict, list[str]]:
        target_code = normalize_currency(target)
        natives = sorted({normalize_currency(c) for c in currencies if c} - {"", target_code})
        official = [c for c in natives if any(supports(c) for _name, supports, _fetch in FX_HISTORY_SOURCES)]
        state = {"key": (start_date, end_date), "covers": set(official) | {target_code, "CAD"}, "series": {}, "provider": None}
        if not official:
            return state, []
        # Fixings from before the window, so a first price on a day without a fixing (a
        # Bank of Canada holiday) still gets the latest earlier one; align_fx_rate keeps the
        # 7-day limit.
        fx_start = (pd.Timestamp(start_date) - pd.Timedelta(days=FX_LOOKBACK_DAYS)).strftime("%Y-%m-%d")
        try:
            result = official_fx_history(self.md, official + [target_code], fx_start, end_date)
        except DataError as exc:
            return state, [f"Official exchange rates are unavailable ({exc.message}); series in other currencies were left out."]
        state.update(series=result["series"], provider=result["provider"])
        return state, []

    def fetch_fx_rate(self, from_currency: str, to_currency: str, start_date: str, end_date: str, frequency: str) -> Optional[pd.Series]:
        """`to` units per one `from` unit on dates where both official fixings exist (derived
        through CAD; boc.js crossHistory), from the rates prepare_fx fetched for this
        comparison, or fetched now for this pair alone."""
        from_code, to_code = normalize_currency(from_currency), normalize_currency(to_currency)
        if not from_code or not to_code or from_code == to_code:
            return None
        state = getattr(self, "_fx", None)
        if not state or state["key"] != (start_date, end_date) or not {from_code, to_code} <= state["covers"]:
            state, _warnings = self._official_rates([from_code], to_code, start_date, end_date)
        if not state["provider"]:
            return None
        points = {code: dict(state["series"].get(code, [])) for code in (from_code, to_code)}
        if from_code == "CAD":
            rate = {d: 1.0 / v for d, v in points[to_code].items()}
        elif to_code == "CAD":
            rate = points[from_code]
        else:
            rate = {d: v / points[to_code][d] for d, v in points[from_code].items() if d in points[to_code]}
        if not rate:
            return None
        # Same wording as the browser's fxSources.
        self.fx_sources[from_code] = f"{state['provider']} daily rates{' (derived via CAD)' if 'CAD' not in (from_code, to_code) else ''}"
        return pd.Series({pd.Timestamp(d): r for d, r in rate.items()}, dtype=float).sort_index()


def get_data_source(name: str, offline_folder: str | None = None, market=None) -> BaseDataSource:
    """Offline CSV, or market data from the user's ordered source list."""
    if name == OfflineCsvSource.name:
        return OfflineCsvSource(offline_folder, market)
    if name == MARKET_SOURCE:
        return SourceListHistorySource(market)
    raise DataSourceError(f"Unknown data source: {name}")
