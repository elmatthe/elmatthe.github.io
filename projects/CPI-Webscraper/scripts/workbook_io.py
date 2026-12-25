"""Excel owns workbook serialization; only raw-sheet contents are assigned.

By default a download is MERGED into the raw sheet, cell by cell: a downloaded value
replaces the stored one, a cell the download has no value for keeps the stored value, and
months that were not downloaded are kept whole. This matters because FRED's S&P 500 window
rolls forward: older months come back blank and cannot be downloaded again. `replace=True`
keeps the old behaviour: the sheet then holds exactly the downloaded months.
"""
import csv
from datetime import date, timedelta
import gc
import math
from pathlib import Path
from cpi_config import ROOT, SUPPORTED_IDS, load_config
from data_sources import FRED_DAILY_EOM_SERIES, eastern_today

RECALCULATE_NOTE = ('Open the workbook in desktop Excel and press Ctrl+Alt+F9 (full recalculation), then save: '
                    'the model sheets are not recalculated while this program writes the raw data.')

class WorkbookError(ValueError):
    pass

# Excel refuses COM calls while it shows a prompt (for example Microsoft 365's
# "Powering your experiences" privacy notice, which can appear a few seconds after
# a private instance starts) or is busy: RPC_E_CALL_REJECTED / RPC_E_SERVERCALL_RETRYLATER.
# A refused call is never executed, so a refusal before Save leaves the file unchanged.
_REJECTED_HRESULTS = (-2147418111, -2147417846)
# An error cell (#N/A, #REF!, ...) comes back from Value2 as an int, 0x800A0000 + its code
# (2000 and up); numbers always come back as floats.
_EXCEL_ERROR_CODES = range(-2146828288 + 2000, -2146828288 + 2100)
# Excel reads text assigned to Value2 as if it were typed: '=1+1' becomes a formula, '2024' a
# number, '1/2' a date. A leading apostrophe makes it keep the text exactly; it is not part of
# the value, but it counts towards the longest text a cell can hold (32,767 characters).
_LONGEST_TEXT = 32766
_DEFAULT_CONFIG = ROOT / 'scripts/config-default.toml'
EXCEL_BUSY_MESSAGE = ('Excel did not accept the request: it is busy or is showing a prompt (for example a Microsoft '
                      'privacy notice or a sign-in). Open Excel normally, answer any prompt, close Excel, then retry. '
                      'The workbook file was not changed.')


def _rejected(exc):
    while exc is not None:
        if exc.args and exc.args[0] in _REJECTED_HRESULTS:
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def _excel_pid(excel):
    """Process id of OUR private instance (DispatchEx never shares one), or None."""
    try:
        import win32process
        return win32process.GetWindowThreadProcessId(int(excel.Hwnd))[1]
    except Exception:  # noqa: BLE001 - best effort; only used to clean up a stuck instance
        return None


def _end_stuck_excel(pid):
    """Last resort when our private instance refused Close/Quit (for example behind a prompt):
    give it a few seconds to exit, then end it so no hidden EXCEL.EXE is left running."""
    if not pid:
        return
    try:
        import win32api, win32con, win32event, win32process
        handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, pid)
    except Exception:  # noqa: BLE001 - already gone, or not ours to end
        return
    try:
        if win32event.WaitForSingleObject(handle, 5000) == win32event.WAIT_TIMEOUT:
            win32process.TerminateProcess(handle, 1)
    except Exception:  # noqa: BLE001
        pass
    finally:
        win32api.CloseHandle(handle)

def validate_rows(rows, config):
    if not rows or len(rows)+1 > 1048576:
        raise WorkbookError('Dataset must contain 1 to 1048575 monthly rows.')
    previous = None
    for row in rows:
        if set(row) != set(SUPPORTED_IDS):
            raise WorkbookError('Incomplete dataset: workbook was not touched.')
        d = row['date']
        if type(d) is not date or d.day != 1 or (previous and d <= previous):
            raise WorkbookError('Dataset dates must be increasing first-of-month dates.')
        previous = d
        for key,value in row.items():
            if key != 'date' and value is not None and (type(value) not in (int,float) or not math.isfinite(value)):
                raise WorkbookError('Dataset contains an invalid numeric value.')
    return (config.headers, *(config.values(row) for row in rows))


def _letter(position):
    return chr(ord('A') + position)


def _month(serial, epoch):
    """(year, month) of an Excel date serial, or None when the cell holds no valid date."""
    if isinstance(serial, bool) or not isinstance(serial, (int, float)) or not math.isfinite(serial) or serial != int(serial) or serial < 0:
        return None
    try:
        day = epoch + timedelta(days=int(serial))
    except OverflowError:
        return None
    return day.year, day.month


def _known_headers(config):
    """{header: column id}: what a header in the raw sheet may say.

    A header names a series by its config.toml header or by its default-template header, so
    both a reordered and a renamed column are recognised. config.toml names that could mean
    two series are refused before anything is written with them.
    """
    known = {}
    for source in (config, load_config(_DEFAULT_CONFIG)):
        for column in source.columns:
            name = column.header.strip()
            if known.setdefault(name, column.id) != column.id:
                whose = 'to more than one column' if source is config else 'to one series and the default layout gives it to another'
                raise WorkbookError(f'config.toml gives the header {name!r} {whose}, so a stored column with it could mean two series; '
                                    'workbook was not changed. Give every column its own header.')
    return known


def _stored_positions(header, stored, config):
    """Where each configured column is in the sheet, found by the sheet's own header row.

    A series the sheet has no column for gets None: only possible when a column is entirely
    empty (an older version wrote fewer columns). Anything else is refused: guessing would
    mix two series in one column.
    """
    known = _known_headers(config)
    advice = ('workbook was not changed. Correct the header in row 1 or in config.toml so that it names only the series '
              'stored in that column, or use "Replace all rows".')
    found, unnamed = {}, []
    for position, value in enumerate(header):
        text = '' if value is None else str(value).strip()
        if not text:
            if any(row[position] is not None for _index, row in stored):
                unnamed.append(position)
            continue
        series = known.get(text)
        if series is None:
            raise WorkbookError(f'The header of raw-data column {_letter(position)} ({text!r}) is not a known series; {advice}')
        if series in found:
            raise WorkbookError(f'Raw-data columns {_letter(found[series])} and {_letter(position)} both have a header for '
                                f'{next(c.header for c in config.columns if c.id == series)!r}; {advice}')
        found[series] = position
    if unnamed:
        missing = ', '.join(repr(c.header) for c in config.columns if c.id not in found)
        raise WorkbookError(f'Raw-data column {_letter(unnamed[0])} has no header. Row 1 does not name: {missing}; {advice}')
    if 'date' not in found:
        raise WorkbookError(f'The raw data has no column with the date header; {advice}')
    return [found.get(c.id) for c in config.columns]


def merge_rows(existing, matrix, config, epoch=date(1899,12,30), unfinished=None):
    """Existing raw-sheet values (Value2 rows, header first) + new rows -> merged rows.

    Months are matched by calendar month and columns by header, then cells one by one: a
    downloaded value (zero included) replaces the stored one, a blank keeps it. Only the
    end-of-month columns of the `unfinished` (year, month) take the blank. Dates in `matrix`
    and `existing` are Excel serials counted from `epoch`. Returns (rows, stats): months kept,
    updated and added, and stored values preserved because the download had none.
    """
    header, new_rows = matrix[0], matrix[1:]
    width = len(header)
    ids = [c.id for c in config.columns]
    key = ids.index('date')
    stored = []
    for index, row in enumerate(existing[1:], start=2):
        row = tuple(None if value == '' else value for value in row[:width]) + (None,) * (width - len(row))
        if any(value is not None for value in row):
            stored.append((index, row))
    positions = _stored_positions(existing[0], stored, config) if stored else range(width)
    merged, sheet_row = {}, {}
    for index, row in stored:
        month = _month(row[positions[key]], epoch)
        if month is None:
            raise WorkbookError(f'Raw-data row {index} has values but no valid date in column {_letter(positions[key])}; workbook was not changed. '
                                'Fix the row or use "Replace all rows".')
        if month in merged:
            raise WorkbookError(f'Raw-data row {index} repeats a month already in the sheet (row {sheet_row[month]}, {month[0]}-{month[1]:02d}); '
                                'workbook was not changed. Keep one row per month.')
        merged[month], sheet_row[month] = tuple(None if p is None else row[p] for p in positions), index
    stats = {'kept': len(merged), 'updated': 0, 'added': 0, 'preserved': 0}
    for row in new_rows:
        month = _month(row[key], epoch)
        if month not in sheet_row:
            merged[month] = tuple(row)
            stats['added'] += 1
            continue
        cells = list(row)
        for i, before in enumerate(merged[month]):
            if cells[i] is None and before is not None and not (month == unfinished and ids[i] in FRED_DAILY_EOM_SERIES):
                cells[i] = before
                stats['preserved'] += 1
        merged[month] = tuple(cells)
        stats['updated'] += 1
        stats['kept'] -= 1
    for month, index in sheet_row.items():
        for i, value in enumerate(merged[month]):
            if type(value) is int and value in _EXCEL_ERROR_CODES:
                raise WorkbookError(f'Raw-data cell {_letter(positions[i])}{index} holds an Excel error; workbook was not changed. '
                                    'Clear the cell, or download that month again.')
            if isinstance(value, str) and len(value) > _LONGEST_TEXT:
                raise WorkbookError(f'Raw-data cell {_letter(positions[i])}{index} holds text longer than {_LONGEST_TEXT:,} characters, which '
                                    'cannot be written back unchanged; workbook was not changed. Shorten or clear the cell.')
    return (tuple(header), *(merged[month] for month in sorted(merged))), stats


def _refuse_long_headers(config):
    for column in config.columns:
        if len(column.header) > _LONGEST_TEXT:
            raise WorkbookError(f'The config.toml header of column {column.id!r} is longer than {_LONGEST_TEXT:,} characters; '
                                'workbook was not changed. Shorten the header.')


def _assignable(values):
    """The rows as they must be assigned to Value2 for Excel to store exactly these values.

    All text gets the apostrophe, so nothing here has to know what Excel would make of it. The
    default headers are known to stay text and go in as they are, so that the header cells of
    an ordinary workbook do not change.
    """
    plain = load_config(_DEFAULT_CONFIG).headers
    literal = lambda value: "'" + value if isinstance(value, str) else value
    return (tuple(h if h in plain else literal(h) for h in values[0]), *(tuple(literal(v) for v in row) for row in values[1:]))


def _refuse_changed_values(target, values, config, epoch):
    """The last check before Save: Excel holds exactly the values it was given."""
    kind = lambda value: type(value) if value is None or isinstance(value, (str, bool)) else float
    key = [c.id for c in config.columns].index('date')
    for number, (row, kept) in enumerate(zip(values, target.Value2)):
        for header, value, found in zip(config.headers, row, kept):
            if kind(value) is not kind(found) or value != found:
                what = 'header {!r}'.format(header) if number == 0 else '{!r} for {}-{:02d}'.format(header, *_month(row[key], epoch))
                raise WorkbookError(f'Excel changed the raw-data value while it was written ({what}); it was not saved and the workbook was not changed. '
                                    'Check that cell and its number format, then retry.')


def _refuse_merged_cells(target):
    if target.MergeCells is not False and target.MergeCells != 0:
        raise WorkbookError('Raw output area contains merged cells; workbook was not changed.')


def write_to_workbook(rows, workbook_path, config, replace=False, today=None):
    """Write the downloaded months into the raw sheet; returns {'kept','updated','added','preserved','rows'}.

    `today` is the date the rows were built with; it decides which month is unfinished.
    """
    matrix = validate_rows(rows, config)
    _refuse_long_headers(config)
    if not replace:
        _known_headers(config)
    today = today or eastern_today()
    path = Path(workbook_path).resolve()
    if path.suffix.lower() not in ('.xlsx','.xlsm') or not path.is_file():
        raise WorkbookError('Select an existing .xlsx or .xlsm workbook.')
    if path.with_name('~$'+path.name).exists():
        raise WorkbookError('Workbook is open or locked. Close it in Excel before downloading.')
    import pythoncom
    import win32com.client
    excel = workbook = sheet = target = owned = last = model_sheet = None
    stats = pid = None
    pythoncom.CoInitialize()
    try:
        excel = win32com.client.DispatchEx('Excel.Application')
        pid = _excel_pid(excel)
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.EnableEvents = False
        excel.AutomationSecurity = 3  # Disable workbook macros during programmatic open.
        excel.AskToUpdateLinks = False
        workbook = excel.Workbooks.Open(str(path), UpdateLinks=0, ReadOnly=False,
                                        IgnoreReadOnlyRecommended=True, Notify=False, AddToMru=False)
        if workbook.ReadOnly:
            raise WorkbookError('Workbook is read-only or locked. Close it and check write permissions.')
        try:
            sheet = workbook.Worksheets(config.sheet_name)
        except Exception:
            raise WorkbookError('Configured raw-data sheet does not exist; workbook was not changed.') from None
        if sheet.ProtectContents:
            raise WorkbookError('Configured raw-data sheet is protected; workbook was not changed.')
        # Find contents only within the 19 owned columns, including stale historical rows.
        owned = sheet.Range('A:S')
        last = owned.Find(What='*', After=sheet.Cells(1,1), LookIn=-4123,
                          LookAt=2, SearchOrder=1, SearchDirection=2, MatchCase=False)
        used = int(last.Row) if last is not None else 1
        height = max(len(matrix), used)
        target = sheet.Range(sheet.Cells(1,1), sheet.Cells(height,19))
        _refuse_merged_cells(target)
        if target.HasFormula is not False and target.HasFormula != 0:
            raise WorkbookError('Raw output area contains formulas; workbook was not changed.')
        # Value2 serials preserve existing number formats and respect the workbook date system.
        epoch = date(1904,1,1) if workbook.Date1904 else date(1899,12,30)
        values = tuple(tuple((value-epoch).days if type(value) is date else value for value in row) for row in matrix)
        if replace or used < 2:
            stats = {'kept': 0, 'updated': 0, 'added': len(values) - 1, 'preserved': 0}
        else:
            existing = sheet.Range(sheet.Cells(1,1), sheet.Cells(used,19)).Value2
            if not isinstance(existing, tuple) or not all(isinstance(row, tuple) for row in existing):
                raise WorkbookError('The existing raw data could not be read; workbook was not changed.')
            values, stats = merge_rows(existing, values, config, epoch, (today.year, today.month))
            height = max(height, len(values))
            target = sheet.Range(sheet.Cells(1,1), sheet.Cells(height,19))
            _refuse_merged_cells(target)  # added months can reach below what was checked above
        assigned = _assignable(values)
        # Session-only Excel calculation suppression prevents dynamic-array spills
        # from changing model cells/formatting during raw-data replacement.
        # EnableCalculation is not a workbook calculation-mode change.
        for model_sheet in workbook.Worksheets:
            model_sheet.EnableCalculation = False
        model_sheet = None
        target.ClearContents()
        target = sheet.Range(sheet.Cells(1,1), sheet.Cells(len(values),19))
        target.Value2 = assigned
        _refuse_changed_values(target, values, config, epoch)
        workbook.Save()
        stats['rows'] = len(values) - 1
    except WorkbookError:
        raise
    except Exception as exc:
        if _rejected(exc):
            raise WorkbookError(EXCEL_BUSY_MESSAGE) from None
        raise WorkbookError('Excel could not safely write or save the workbook. Close the workbook, check permissions and Excel availability, then retry. No recovery or row deletion was attempted.') from None
    finally:
        # Cleanup never replaces the outcome: a completed Save is still reported as
        # written, and a failed write keeps its own message. An instance that refuses
        # to close is ended so it cannot linger hidden.
        target = owned = last = sheet = model_sheet = None
        stuck = False
        try:
            if workbook is not None:
                workbook.Close(SaveChanges=False)
        except Exception:  # noqa: BLE001
            stuck = True
        workbook = None
        try:
            if excel is not None:
                excel.Quit()
        except Exception:  # noqa: BLE001
            stuck = True
        excel = None
        gc.collect()
        pythoncom.CoUninitialize()
        if stuck:
            _end_stuck_excel(pid)
    return stats


def write_to_csv(rows, csv_path, config):
    matrix = validate_rows(rows, config)
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(tuple(value.isoformat() if type(value) is date else value for value in row) for row in matrix)
