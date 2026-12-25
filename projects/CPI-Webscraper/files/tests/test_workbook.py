import csv
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock
import sys
import pytest
from cpi_config import ROOT, load_config, Column, Config
import cpi_webscraper as app
import data_sources as ds
import workbook_io as io

@pytest.fixture
def config():
    return load_config(ROOT/'scripts/config-default.toml')

@pytest.fixture
def rows(config):
    return [{'date':date(2024,1,1), **{c.id:float(i) for i,c in enumerate(config.columns) if c.id != 'date'}}]

@pytest.fixture
def com(monkeypatch,tmp_path):
    cell = Mock()
    cell.MergeCells = cell.HasFormula = False
    cell.Find.return_value = SimpleNamespace(Row=1500)
    # Existing raw data read back for the merge: the header only (no history yet).
    cell.Value2 = (tuple(f'h{i}' for i in range(19)),)
    sheet = Mock()
    sheet.Range.return_value = cell
    sheet.ProtectContents = False
    wb = Mock(ReadOnly=False,Date1904=False)
    wb.Worksheets = MagicMock()
    wb.Worksheets.__iter__.return_value = iter([sheet])
    wb.Worksheets.return_value = sheet
    excel = Mock()
    excel.Workbooks.Open.return_value = wb
    dispatch=Mock(return_value=excel)
    pythoncom=Mock()
    monkeypatch.setitem(sys.modules,'pythoncom',pythoncom)
    client=SimpleNamespace(DispatchEx=dispatch)
    monkeypatch.setitem(sys.modules,'win32com',SimpleNamespace(client=client))
    monkeypatch.setitem(sys.modules,'win32com.client',client)
    path=tmp_path/'test.xlsm'
    path.touch()
    return SimpleNamespace(path=path,wb=wb,excel=excel,sheet=sheet,cell=cell,pythoncom=pythoncom,dispatch=dispatch)

def test_bulk_clear_and_cleanup(com,config,rows):
    io.write_to_workbook(rows,com.path,config)
    com.cell.ClearContents.assert_called_once()
    assert com.cell.Value2[0] == config.headers
    assert com.cell.Value2[1][0] == (date(2024,1,1)-date(1899,12,30)).days
    assert len(com.cell.Value2[1])==19
    com.wb.Save.assert_called_once()
    com.wb.Close.assert_called_once_with(SaveChanges=False)
    com.excel.Quit.assert_called_once()
    com.pythoncom.CoUninitialize.assert_called_once()
    assert not any('Delete' in str(call) or 'Add(' in str(call) for call in com.sheet.mock_calls)
    assert com.sheet.EnableCalculation is False

@pytest.fixture
def ended(monkeypatch):
    calls=[]
    monkeypatch.setattr(io,'_excel_pid',lambda excel:4242)
    monkeypatch.setattr(io,'_end_stuck_excel',calls.append)
    return calls

def rejected():
    # pywintypes.com_error carries the HRESULT first; RPC_E_CALL_REJECTED.
    return OSError(-2147418111,'Call was rejected by callee.',None,None)

def test_close_failure_after_save_still_reports_the_write(com,config,rows,ended):
    com.wb.Close.side_effect=RuntimeError('close failed')
    stats=io.write_to_workbook(rows,com.path,config)
    assert stats['rows']==1
    com.wb.Save.assert_called_once()
    com.excel.Quit.assert_called_once()
    com.pythoncom.CoUninitialize.assert_called_once()
    assert ended==[4242]

def test_clean_exit_never_ends_excel(com,config,rows,ended):
    io.write_to_workbook(rows,com.path,config)
    assert ended==[]

@pytest.mark.parametrize('where',['open','find','save'])
def test_rejected_call_is_explained_and_excel_does_not_linger(com,config,rows,ended,where):
    # Real HOME-PC reproduction: an Office prompt makes every later call fail, Close and Quit too.
    if where=='open': com.excel.Workbooks.Open.side_effect=rejected()
    if where=='find': com.cell.Find.side_effect=rejected()
    if where=='save': com.wb.Save.side_effect=rejected()
    com.wb.Close.side_effect=rejected()
    com.excel.Quit.side_effect=rejected()
    with pytest.raises(io.WorkbookError,match='did not accept the request.*not changed'):
        io.write_to_workbook(rows,com.path,config)
    com.pythoncom.CoUninitialize.assert_called_once()
    assert ended==[4242]

def test_other_failures_keep_their_message_when_quit_also_fails(com,config,rows,ended):
    com.sheet.ProtectContents=True
    com.excel.Quit.side_effect=RuntimeError('quit failed')
    with pytest.raises(io.WorkbookError,match='protected'):
        io.write_to_workbook(rows,com.path,config)
    assert ended==[4242]

def test_rejection_detected_through_exception_chain():
    try:
        try: raise rejected()
        except OSError: raise RuntimeError('wrapped')
    except RuntimeError as exc:
        assert io._rejected(exc)
    assert not io._rejected(RuntimeError(-1))

def test_1904_dates(com,config,rows):
    com.wb.Date1904=True
    io.write_to_workbook(rows,com.path,config)
    assert com.cell.Value2[1][0]==(date(2024,1,1)-date(1904,1,1)).days

@pytest.mark.parametrize('failure',['missing','readonly','open','clear','save','protected','formula','merged'])
def test_failure_cleanup(com,config,rows,failure):
    if failure=='missing': com.wb.Worksheets.side_effect=RuntimeError()
    if failure=='readonly': com.wb.ReadOnly=True
    if failure=='open': com.excel.Workbooks.Open.side_effect=RuntimeError()
    if failure=='clear': com.cell.ClearContents.side_effect=RuntimeError()
    if failure=='save': com.wb.Save.side_effect=RuntimeError()
    if failure=='protected': com.sheet.ProtectContents=True
    if failure=='formula': com.cell.HasFormula=None
    if failure=='merged': com.cell.MergeCells=None
    with pytest.raises(io.WorkbookError): io.write_to_workbook(rows,com.path,config)
    com.excel.Quit.assert_called_once()
    com.pythoncom.CoUninitialize.assert_called_once()
    if failure!='open': com.wb.Close.assert_called_once_with(SaveChanges=False)
    if failure in ['missing','readonly','open','protected','formula','merged']:
        com.cell.ClearContents.assert_not_called()
        com.wb.Save.assert_not_called()

def test_lock_and_bad_dataset_before_excel(com,config,rows):
    com.path.with_name('~$'+com.path.name).touch()
    with pytest.raises(io.WorkbookError): io.write_to_workbook(rows,com.path,config)
    com.dispatch.assert_not_called()
    rows[0]['us_pce_sa']=float('nan')
    with pytest.raises(io.WorkbookError): io.write_to_workbook(rows,com.path,config)
    com.dispatch.assert_not_called()

def test_csv_schema(config,rows,tmp_path):
    config=Config(config.sheet_name,'',tuple(reversed(config.columns)))
    path=tmp_path/'data.csv'
    io.write_to_csv(rows,path,config)
    with path.open(newline='',encoding='utf-8') as f: result=list(csv.reader(f))
    assert result[0]==list(config.headers)
    assert result[1][-1]=='2024-01-01'
    assert result[1][0]=='18.0'


def serial(d):
    return (d - date(1899,12,30)).days


def raw_row(d, value, width=19):
    return (serial(d), *([float(value)] * (width - 1)))


def test_merge_keeps_history_and_replaces_downloaded_months(config):
    header = config.headers
    existing = (tuple(header), raw_row(date(2023,12,1), 1), raw_row(date(2024,1,1), 2), (None,) * 19, raw_row(date(2024,2,1), 3))
    new = (tuple(header), raw_row(date(2024,2,1), 30), raw_row(date(2024,3,1), 40))
    merged, stats = io.merge_rows(existing, new, config)
    assert [row[0] for row in merged[1:]] == [serial(date(2023,12,1)), serial(date(2024,1,1)), serial(date(2024,2,1)), serial(date(2024,3,1))]
    assert merged[3][1] == 30.0 and merged[1][1] == 1.0
    assert stats == {'kept': 2, 'updated': 1, 'added': 1, 'preserved': 0}


@pytest.mark.parametrize('bad', [('text', *([1.0] * 18)), (45000.5, *([1.0] * 18)), (True, *([1.0] * 18))])
def test_merge_refuses_rows_without_a_valid_date(config, bad):
    with pytest.raises(io.WorkbookError, match='no valid date'):
        io.merge_rows((tuple(config.headers), bad), (tuple(config.headers),), config)


def test_merge_refuses_duplicate_months(config):
    row = raw_row(date(2024,1,1), 1)
    with pytest.raises(io.WorkbookError, match='repeats a month'):
        io.merge_rows((tuple(config.headers), row, row), (tuple(config.headers),), config)


def test_single_month_write_keeps_existing_history(com, config, rows):
    history = tuple(raw_row(date(2023,m,1), m) for m in range(1, 13))
    com.cell.Value2 = (tuple(config.headers), *history)
    com.cell.Find.return_value = SimpleNamespace(Row=13)
    stats = io.write_to_workbook(rows, com.path, config)
    assert stats == {'kept': 12, 'updated': 0, 'added': 1, 'preserved': 0, 'rows': 13}
    written = com.cell.Value2
    assert len(written) == 14 and written[1][0] == serial(date(2023,1,1)) and written[-1][0] == serial(date(2024,1,1))


def test_replace_mode_writes_only_downloaded_months(com, config, rows):
    com.cell.Value2 = (tuple(config.headers), *(raw_row(date(2023,m,1), m) for m in range(1, 13)))
    com.cell.Find.return_value = SimpleNamespace(Row=13)
    stats = io.write_to_workbook(rows, com.path, config, replace=True)
    assert stats == {'kept': 0, 'updated': 0, 'added': 1, 'preserved': 0, 'rows': 1}
    assert len(com.cell.Value2) == 2


def test_no_onedrive_switches_are_used():
    source = (ROOT / 'scripts/workbook_io.py').read_text(encoding='utf-8').lower()
    assert 'onedrive' not in source and '/pause' not in source


# ---------------------------------------------------------------- merging into stored data
# A workbook on "disk" behind a stand-in for Excel's object model: a write is visible only
# after Save, and the next write opens what was saved. All values here are invented.
IDS = tuple(c.id for c in load_config(ROOT/'scripts/config-default.toml').columns)
SP500, DFF, CURVE, GS10, PCE = (IDS.index(i) for i in ('us_sp500_eom', 'us_fed_funds_eom', 'us_10y2y_eom', 'us_treasury_10y_avg', 'us_pce_sa'))
TODAY = date(2026, 11, 3)


class Formula(str):
    """A formula in the stand-in sheet."""


# What desktop Excel makes of text assigned to Value2: it reads it as if it were typed.
# test_workbook_regression.py checks the same against the real application.
TYPED = {'2024': 2024.0, '007': 7.0, '3.10': 3.1, '1e5': 100000.0, '10-2': 46297.0, '1/2': 46024.0, '2024-01-01': 45292.0,
         'Jan 2020': 43831.0, '50%': 0.5, '(5)': -5.0, '1,234': 1234.0, 'TRUE': True, '#N/A': -2146826246}


def as_excel_keeps(value):
    if type(value) in (int, float):
        return float(value)  # every number is a double and comes back as a float
    if not isinstance(value, str):
        return value
    if value.startswith("'"):
        return value[1:32767]  # the apostrophe says "text" and counts towards the longest text
    return Formula(value) if value.startswith('=') else TYPED.get(value, value)


class SheetRange:
    merged_rows = ()  # rows holding merged cells

    @property
    def HasFormula(self):
        return any(isinstance(v, Formula) for (r, c), v in self.cells.items() if self.top <= r <= self.bottom and self.left <= c <= self.right)

    @property
    def MergeCells(self):
        return any(self.top <= r <= self.bottom for r in self.merged_rows)

    def __init__(self, cells, top=1, left=1, bottom=1048576, right=19):
        self.cells, self.top, self.left, self.bottom, self.right = cells, top, left, bottom, right

    def Find(self, **_):
        rows = [r for (r, _c), v in self.cells.items() if v is not None]
        return SimpleNamespace(Row=max(rows)) if rows else None

    def ClearContents(self):
        for r, c in [k for k in self.cells if self.top <= k[0] <= self.bottom and self.left <= k[1] <= self.right]:
            del self.cells[r, c]

    @property
    def Value2(self):
        found = (((self.cells.get((r, c)) for c in range(self.left, self.right + 1))) for r in range(self.top, self.bottom + 1))
        return tuple(tuple(2.0 if isinstance(v, Formula) else v for v in row) for row in found)

    @Value2.setter
    def Value2(self, values):
        assert len(values) == self.bottom - self.top + 1 and {len(v) for v in values} == {self.right - self.left + 1}
        for r, row in enumerate(values, self.top):
            for c, v in enumerate(row, self.left):
                self.cells[r, c] = as_excel_keeps(v)


class StoredWorkbook:
    """rows: the raw sheet as tuples, header first, as Value2 returns them."""

    def __init__(self, monkeypatch, tmp_path, rows, date1904=False):
        self.path = tmp_path/'model.xlsx'
        self.path.touch()
        self.disk = {(r, c): v for r, row in enumerate(rows, 1) for c, v in enumerate(row, 1) if v is not None}
        self.saves = 0
        self.date1904 = date1904
        client = SimpleNamespace(DispatchEx=lambda _name: SimpleNamespace(Workbooks=SimpleNamespace(Open=self.open), Quit=lambda: None))
        monkeypatch.setitem(sys.modules, 'pythoncom', Mock())
        monkeypatch.setitem(sys.modules, 'win32com', SimpleNamespace(client=client))
        monkeypatch.setitem(sys.modules, 'win32com.client', client)

    def open(self, *_args, **_kwargs):
        cells = dict(self.disk)
        sheet = SimpleNamespace(ProtectContents=False, EnableCalculation=True, Cells=lambda r, c: (r, c),
                                Range=lambda a, b=None: SheetRange(cells) if b is None else SheetRange(cells, *a, *b))
        sheets = MagicMock(return_value=sheet)
        sheets.__iter__.side_effect = lambda: iter([sheet])

        def save():
            self.disk, self.saves = {k: v for k, v in cells.items() if v is not None}, self.saves + 1
        return SimpleNamespace(ReadOnly=False, Date1904=self.date1904, Worksheets=sheets, Save=save, Close=lambda SaveChanges: None)

    def rows(self):
        height = max((r for r, _c in self.disk), default=0)
        return [tuple(self.disk.get((r, c)) for c in range(1, 20)) for r in range(1, height + 1)]

    def row(self, d):
        """The one stored row dated exactly d."""
        found = [r for r in self.rows()[1:] if r[0] == serial(d) - (1462 if self.date1904 else 0)]
        assert len(found) == 1, found
        return found[0]


@pytest.fixture
def stored(monkeypatch, tmp_path):
    return lambda rows, **kw: StoredWorkbook(monkeypatch, tmp_path, rows, **kw)


def stored_row(d, **values):
    """A raw row as Excel returns it: every column 1.0 unless given (by column ID)."""
    return (float(serial(d)), *(values.get(i, 1.0) for i in IDS[1:]))


def downloaded(d, value=2.0, **values):
    return {'date': d, **{i: values.get(i, value) for i in IDS[1:]}}


def reordered(config, a, b):
    columns = list(config.columns)
    columns[a], columns[b] = columns[b], columns[a]
    return Config(config.sheet_name, '', tuple(columns))


def refused(book, rows, config, match, **kw):
    before = dict(book.disk)
    with pytest.raises(io.WorkbookError, match=match) as error:
        io.write_to_workbook(rows, book.path, config, **{'today': TODAY, **kw})
    assert book.disk == before and book.saves == 0
    assert 'workbook was not changed' in str(error.value)
    return str(error.value)


def test_blank_download_keeps_the_stored_value(stored, config):
    # 2015 has left FRED's ten-year S&P 500 window: the download has every series except that one.
    months = [date(2015, 1, 1), date(2015, 2, 1), date(2015, 3, 1)]
    book = stored([config.headers, *(stored_row(d, us_sp500_eom=101.25 + i) for i, d in enumerate(months))])
    stats = io.write_to_workbook([downloaded(d, us_sp500_eom=None) for d in months], book.path, config, today=TODAY)
    assert [book.row(d)[SP500] for d in months] == [101.25, 102.25, 103.25]
    assert all(v == 2.0 for d in months for i, v in enumerate(book.row(d)[1:], 1) if i != SP500)
    assert stats == {'kept': 0, 'updated': 3, 'added': 0, 'preserved': 3, 'rows': 3}


def test_zero_is_a_value_and_new_values_replace(stored, config):
    d = date(2021, 3, 1)
    book = stored([config.headers, stored_row(d, us_fed_funds_avg=0.07, us_10y2y_eom=1.5)])
    stats = io.write_to_workbook([downloaded(d, us_fed_funds_avg=0, us_fed_funds_eom=0.0, us_10y2y_eom=-1.08)], book.path, config, today=TODAY)
    row = book.row(d)
    assert (row[IDS.index('us_fed_funds_avg')], row[DFF], row[CURVE], row[SP500]) == (0.0, 0.0, -1.08, 2.0)
    assert stats['preserved'] == 0


def test_a_stored_zero_is_preserved_and_blank_stays_blank(stored, config):
    d = date(2021, 3, 1)
    book = stored([config.headers, stored_row(d, us_fed_funds_avg=0.0, us_pce_sa=None)])
    stats = io.write_to_workbook([downloaded(d, us_fed_funds_avg=None, us_pce_sa=None)], book.path, config, today=TODAY)
    assert book.row(d)[IDS.index('us_fed_funds_avg')] == 0.0 and book.row(d)[PCE] is None
    assert stats['preserved'] == 1


@pytest.mark.parametrize('day', [date(2023, 12, 31), date(2023, 12, 15), date(2023, 12, 1)])
def test_a_stored_month_is_matched_whatever_its_day(stored, config, day):
    book = stored([config.headers, stored_row(date(2023, 11, 30)), stored_row(day, us_sp500_eom=55.5)])
    stats = io.write_to_workbook([downloaded(date(2023, 12, 1), us_sp500_eom=None)], book.path, config, today=TODAY)
    assert stats == {'kept': 1, 'updated': 1, 'added': 0, 'preserved': 1, 'rows': 2}
    assert [r[0] for r in book.rows()[1:]] == [serial(date(2023, 11, 30)), serial(date(2023, 12, 1))]
    assert book.row(date(2023, 12, 1))[1] == 2.0 and book.row(date(2023, 12, 1))[SP500] == 55.5
    assert book.row(date(2023, 11, 30)) == stored_row(date(2023, 11, 30))


def test_two_stored_rows_for_one_month_are_refused(stored, config):
    book = stored([config.headers, stored_row(date(2023, 11, 1)), stored_row(date(2023, 12, 1)), stored_row(date(2023, 12, 31))])
    message = refused(book, [downloaded(date(2024, 1, 1))], config, 'repeats a month')
    assert 'row 4' in message and 'row 3' in message and '2023-12' in message


@pytest.mark.parametrize('bad', [-1.0, 1e12, -2146826246])
def test_impossible_stored_dates_are_refused(stored, config, bad):
    refused(stored([config.headers, (bad, *([1.0] * 18))]), [downloaded(date(2024, 1, 1))], config, 'row 2 .*no valid date')


def test_1904_workbook_matches_the_same_month(stored, config):
    old = (float((date(2015, 1, 31) - date(1904, 1, 1)).days), *([7.5] * 18))
    book = stored([config.headers, old], date1904=True)
    stats = io.write_to_workbook([downloaded(date(2015, 1, 1), us_sp500_eom=None)], book.path, config, today=TODAY)
    assert (stats['updated'], stats['rows']) == (1, 1)
    assert book.rows()[1][0] == (date(2015, 1, 1) - date(1904, 1, 1)).days and book.rows()[1][SP500] == 7.5


def test_months_outside_the_download_are_untouched(stored, config):
    history = [stored_row(date(2010, m, 1), us_sp500_eom=float(m), us_pce_sa=None) for m in range(1, 13)]
    book = stored([config.headers, *history])
    io.write_to_workbook([downloaded(date(2010, 6, 1)), downloaded(date(2011, 1, 1))], book.path, config, today=TODAY)
    kept = [r for r in book.rows()[1:] if r[0] not in (serial(date(2010, 6, 1)), serial(date(2011, 1, 1)))]
    assert kept == [r for i, r in enumerate(history, 1) if i != 6]


def test_unfinished_month_still_loses_a_mid_month_value(stored, config):
    # INCOMPLETE_MONTH_NOTE: end-of-month columns are blank until the month ends.
    eom = dict(us_fed_funds_eom=None, us_sp500_eom=None, us_10y2y_eom=None)
    book = stored([config.headers, stored_row(date(2026, 10, 1)), stored_row(date(2026, 11, 1))])
    rows = [downloaded(date(2026, 10, 1), **eom), downloaded(date(2026, 11, 1), us_pce_sa=None, **eom)]
    stats = io.write_to_workbook(rows, book.path, config, today=date(2026, 11, 30))
    current = book.row(date(2026, 11, 1))
    assert [current[i] for i in (DFF, SP500, CURVE)] == [None] * 3
    assert current[PCE] == 1.0  # not an end-of-month column: the stored value stays
    assert [book.row(date(2026, 10, 1))[i] for i in (DFF, SP500, CURVE)] == [1.0] * 3
    assert stats['preserved'] == 4


def test_unfinished_month_follows_the_column_ids(stored, config):
    swapped = reordered(config, SP500, PCE)
    book = stored([swapped.headers, stored_row(date(2026, 11, 1))])
    io.write_to_workbook([downloaded(date(2026, 11, 1), us_sp500_eom=None, us_pce_sa=None)], book.path, swapped, today=TODAY)
    assert book.row(date(2026, 11, 1))[PCE] is None and book.row(date(2026, 11, 1))[SP500] == 1.0


def test_reordered_columns_move_with_their_header(stored, config):
    book = stored([config.headers, stored_row(date(2015, 1, 1), us_treasury_10y_avg=1.88, us_pce_sa=101.5)])
    swapped = reordered(config, GS10, PCE)
    io.write_to_workbook([downloaded(date(2023, 12, 1), us_treasury_10y_avg=4.02, us_pce_sa=121.0)], book.path, swapped, today=TODAY)
    assert book.rows()[0] == swapped.headers
    for d, treasury, pce in ((date(2015, 1, 1), 1.88, 101.5), (date(2023, 12, 1), 4.02, 121.0)):
        assert book.row(d)[swapped.headers.index(config.headers[GS10])] == treasury
        assert book.row(d)[swapped.headers.index(config.headers[PCE])] == pce
    assert book.rows()[1] == tuple(1.0 if i not in (0, GS10, PCE) else book.rows()[1][i] for i in range(19))


def test_a_moved_date_column_is_found_by_its_header(stored, config):
    book = stored([config.headers, stored_row(date(2015, 1, 1), ca_cpi_headline_nsa=88.0)])
    swapped = reordered(config, 0, 1)
    io.write_to_workbook([downloaded(date(2015, 2, 1))], book.path, swapped, today=TODAY)
    assert [r[:2] for r in book.rows()[1:]] == [(88.0, serial(date(2015, 1, 1))), (2.0, serial(date(2015, 2, 1)))]


def test_renamed_header_is_recognised_by_the_default_name(stored, config):
    columns = tuple(Column(c.id, 'My 10-year' if c.id == 'us_treasury_10y_avg' else c.header) for c in config.columns)
    renamed = Config(config.sheet_name, '', columns)
    book = stored([config.headers, stored_row(date(2015, 1, 1), us_treasury_10y_avg=1.88)])
    io.write_to_workbook([downloaded(date(2015, 2, 1))], book.path, renamed, today=TODAY)
    assert book.rows()[0][GS10] == 'My 10-year' and book.row(date(2015, 1, 1))[GS10] == 1.88


@pytest.mark.parametrize('header,match', [
    ('Something else', "column P .*'Something else'"), (None, 'column P has no header'), (17.0, "column P .*'17.0'"),
    ('PCE - Seasonally Adjusted US', 'columns P and R .*PCE - Seasonally Adjusted US')])
def test_unusable_stored_headers_are_refused(stored, config, header, match):
    headers = list(config.headers)
    headers[GS10] = header
    message = refused(stored([headers, stored_row(date(2015, 1, 1))]), [downloaded(date(2015, 1, 1))], config, match)
    assert 'Replace all rows' in message and 'header' in message


def test_a_header_that_could_mean_two_series_is_refused(stored, config):
    # config.toml gives the 10-year yield the name the default layout uses for PCE.
    names = {'us_treasury_10y_avg': config.headers[PCE], 'us_pce_sa': 'PCE index'}
    confusing = Config(config.sheet_name, '', tuple(Column(c.id, names.get(c.id, c.header)) for c in config.columns))
    # Refused whatever row 1 says, and before anything is stored: the next merge could not
    # tell the two columns apart once these headers are in the sheet.
    halfway = [names.get(i, h) if i == 'us_pce_sa' else h for i, h in zip(IDS, config.headers)]
    for rows in ([config.headers, stored_row(date(2015, 1, 1))], [halfway, stored_row(date(2015, 1, 1))], [config.headers], []):
        refused(stored(rows), [downloaded(date(2015, 1, 1))], confusing, "config.toml .*'PCE - Seasonally Adjusted US'.*two series")


def test_duplicate_configured_headers_are_refused(stored, config):
    twice = Config(config.sheet_name, '', tuple(Column(c.id, 'Same' if i in (GS10, PCE) else c.header) for i, c in enumerate(config.columns)))
    for rows in ([config.headers, stored_row(date(2015, 1, 1))], [config.headers], []):
        refused(stored(rows), [downloaded(date(2015, 1, 1))], twice, "config.toml .*'Same'")


def test_an_empty_column_without_a_header_belongs_to_the_missing_series(stored, config):
    # Version 0.2.0 wrote 17 columns: no 10-year yield and no Fed Funds month end in this layout.
    kept = [i for i in range(19) if i not in (GS10, DFF)]
    old = lambda row: tuple(row[i] for i in kept) + (None, None)
    row = stored_row(date(2015, 1, 1), us_sp500_eom=101.25, us_pce_sa=98.5)
    book = stored([old(config.headers), old(row)])
    stats = io.write_to_workbook([downloaded(date(2015, 2, 1))], book.path, config, today=TODAY)
    assert book.rows()[0] == config.headers and (stats['kept'], stats['added']) == (1, 1)
    assert book.row(date(2015, 1, 1)) == tuple(None if i in (GS10, DFF) else v for i, v in enumerate(row))


def test_a_column_with_values_and_no_header_is_refused_with_the_missing_names(stored, config):
    headers = [None if i in (GS10, PCE) else h for i, h in enumerate(config.headers)]
    message = refused(stored([headers, stored_row(date(2015, 1, 1))]), [downloaded(date(2015, 1, 1))], config, 'column P has no header')
    assert config.headers[GS10] in message and config.headers[PCE] in message


def test_rows_without_any_date_column_are_refused(stored, config):
    refused(stored([(None, *config.headers[1:]), (None, *([1.0] * 18))]), [downloaded(date(2015, 1, 1))], config, 'no .*date')


def test_spaces_around_a_header_do_not_matter(stored, config):
    # In the sheet, and in config.toml (a name of the user's own, so the default cannot match).
    renamed = Config(config.sheet_name, '', tuple(Column(c.id, ' My PCE ' if c.id == 'us_pce_sa' else c.header) for c in config.columns))
    for cfg in (config, renamed):
        book = stored([tuple(f'  {h.strip()} ' for h in cfg.headers), stored_row(date(2015, 1, 1), us_pce_sa=98.5)])
        io.write_to_workbook([downloaded(date(2015, 2, 1))], book.path, cfg, today=TODAY)
        assert book.row(date(2015, 1, 1))[PCE] == 98.5


def test_an_older_month_is_placed_in_order_and_no_stale_row_stays_below(stored, config):
    # A blank row in the sheet: the merged data is one row shorter than what was there.
    book = stored([config.headers, stored_row(date(2015, 3, 1)), (None,) * 19, stored_row(date(2015, 4, 1)), stored_row(date(2015, 5, 1))])
    io.write_to_workbook([downloaded(date(2015, 4, 1))], book.path, config, today=TODAY)
    assert [r[0] for r in book.rows()[1:]] == [serial(date(2015, m, 1)) for m in (3, 4, 5)]
    io.write_to_workbook([downloaded(date(2014, 12, 1))], book.path, config, today=TODAY)
    assert [r[0] for r in book.rows()[1:]] == [serial(d) for d in (date(2014, 12, 1), date(2015, 3, 1), date(2015, 4, 1), date(2015, 5, 1))]


def test_an_empty_text_cell_is_a_blank(stored, config):
    book = stored([config.headers, stored_row(date(2015, 1, 1), us_sp500_eom=''), ('',) * 19])
    stats = io.write_to_workbook([downloaded(date(2015, 1, 1), us_sp500_eom=None)], book.path, config, today=TODAY)
    assert book.row(date(2015, 1, 1))[SP500] is None and (stats['preserved'], stats['rows']) == (0, 1)


def test_merged_cells_are_refused_where_the_merged_rows_will_be_written(stored, config, monkeypatch):
    # Six stored months and two new ones fill rows 2 to 9; the download alone needs three rows.
    book = stored([config.headers, *(stored_row(date(2015, m, 1)) for m in range(1, 7))])
    rows = [downloaded(date(2015, 7, 1)), downloaded(date(2015, 8, 1))]
    monkeypatch.setattr(SheetRange, 'merged_rows', (9,))
    refused(book, rows, config, 'merged cells')
    monkeypatch.setattr(SheetRange, 'merged_rows', (10,))
    assert io.write_to_workbook(rows, book.path, config, today=TODAY)['rows'] == 8


def test_headers_do_not_matter_without_stored_rows(stored, config):
    book = stored([tuple(f'h{i}' for i in range(19))])
    assert io.write_to_workbook([downloaded(date(2015, 1, 1))], book.path, config, today=TODAY)['added'] == 1
    assert book.rows()[0] == config.headers


def test_replace_all_rows_ignores_stored_headers_and_values(stored, config):
    book = stored([tuple(f'h{i}' for i in range(19)), stored_row(date(2015, 1, 1)), stored_row(date(2015, 2, 1))])
    stats = io.write_to_workbook([downloaded(date(2015, 1, 1), us_sp500_eom=None)], book.path, config, replace=True, today=TODAY)
    assert stats == {'kept': 0, 'updated': 0, 'added': 1, 'preserved': 0, 'rows': 1}
    assert len(book.rows()) == 2 and book.rows()[1][SP500] is None


@pytest.mark.parametrize('code', [2000, 2042, 2045, 2050])  # #NULL!, #N/A, #SPILL!, #CALC!
def test_stored_excel_errors_are_not_turned_into_numbers(stored, config, code):
    # pywin32 returns #N/A through Value2 as the integer -2146826246; numbers arrive as floats.
    error = {'us_sp500_eom': -2146828288 + code}
    kept = stored([config.headers, stored_row(date(2015, 1, 1), **error)])
    assert 'N2' in refused(kept, [downloaded(date(2015, 2, 1))], config, 'Excel error')
    assert 'N2' in refused(kept, [downloaded(date(2015, 1, 1), us_sp500_eom=None)], config, 'Excel error')
    io.write_to_workbook([downloaded(date(2015, 1, 1), us_sp500_eom=9.0)], kept.path, config, today=TODAY)
    assert kept.row(date(2015, 1, 1))[SP500] == 9.0  # a downloaded value repairs the cell


# ---------------------------------------------------------------- text stays the same text
TEXTS = ['=1+1', '=A1', '=', "'=1+1", "'quoted", '+1+1', '-1+1', '@SUM(1,1)', ' =1+1', '\t=1+1', '\uff1d1+1', *TYPED, 'n/a', '.', ' ', ' two\nlines ', 'x' * 32766]


def same(found, expected):
    return type(found) is type(expected) and found == expected


@pytest.mark.parametrize('text', TEXTS, ids=lambda t: ascii(t)[:24])
def test_stored_text_is_written_back_as_the_same_text(stored, config, text):
    # One month is downloaded without this series, one is not downloaded, and an added month moves both rows.
    book = stored([config.headers, stored_row(date(2015, 2, 1), us_sp500_eom=text), stored_row(date(2015, 3, 1), us_pce_sa=text)])
    rows = [downloaded(date(2015, 1, 1)), downloaded(date(2015, 2, 1), us_sp500_eom=None)]
    for repeat in (False, True):
        stats = io.write_to_workbook(rows, book.path, config, today=TODAY)
        assert same(book.row(date(2015, 2, 1))[SP500], text) and same(book.row(date(2015, 3, 1))[PCE], text)
        assert not any(isinstance(v, Formula) for v in book.disk.values())
        assert stats == {'kept': 1, 'updated': 1 + repeat, 'added': 1 - repeat, 'preserved': 1, 'rows': 3}
    assert book.row(date(2015, 3, 1)) == stored_row(date(2015, 3, 1), us_pce_sa=text)


def test_a_downloaded_value_still_replaces_stored_text(stored, config):
    book = stored([config.headers, stored_row(date(2015, 1, 1), us_sp500_eom='=1+1')])
    io.write_to_workbook([downloaded(date(2015, 1, 1), us_sp500_eom=0)], book.path, config, today=TODAY)
    assert same(book.row(date(2015, 1, 1))[SP500], 0.0)


@pytest.mark.parametrize('replace', [False, True])
@pytest.mark.parametrize('header', ['=1+1', "'quoted", '2024', '10-2', 'Jan 2020', 'TRUE', '#N/A'])
def test_a_configured_header_is_written_as_that_text(stored, config, header, replace):
    # config.toml refuses a header that starts with "="; the writer does not depend on it.
    named = Config(config.sheet_name, '', tuple(Column(c.id, header if c.id == 'us_pce_sa' else c.header) for c in config.columns))
    book = stored([config.headers, stored_row(date(2015, 1, 1), us_pce_sa=98.5)])
    io.write_to_workbook([downloaded(date(2015, 1, 1))], book.path, named, replace=replace, today=TODAY)
    assert book.rows()[0] == named.headers and same(book.rows()[0][PCE], header)
    # The next merge finds the column by that header.
    io.write_to_workbook([downloaded(date(2015, 2, 1), us_pce_sa=99.5)], book.path, named, today=TODAY)
    assert [r[PCE] for r in book.rows()] == [header, 2.0, 99.5]


def test_text_too_long_to_be_written_safely_is_refused_with_its_cell(stored, config):
    book = stored([config.headers, stored_row(date(2015, 1, 1)), stored_row(date(2015, 2, 1), us_sp500_eom='x' * 32767)])
    assert 'N3' in refused(book, [downloaded(date(2014, 1, 1))], config, '32,766 characters')
    io.write_to_workbook([downloaded(date(2015, 2, 1), us_sp500_eom=9.0)], book.path, config, today=TODAY)
    assert book.row(date(2015, 2, 1))[SP500] == 9.0


@pytest.mark.parametrize('replace', [False, True])
def test_a_header_too_long_to_be_written_safely_is_refused(stored, config, replace):
    named = Config(config.sheet_name, '', tuple(Column(c.id, 'x' * 32767 if c.id == 'us_pce_sa' else c.header) for c in config.columns))
    refused(stored([config.headers, stored_row(date(2015, 1, 1))]), [downloaded(date(2015, 1, 1))], named, "config.toml .*'us_pce_sa'.*32,766 characters", replace=replace)


@pytest.mark.parametrize('replace', [False, True])
@pytest.mark.parametrize('where,kept,named', [((2, 14), 7.0, "'SP by month US' for 2015-01"), ((2, 14), None, "'SP by month US' for 2015-01"), ((2, 14), '2.0', "'SP by month US' for 2015-01"),
                                              ((2, 14), True, "'SP by month US' for 2015-01"), ((1, 14), 17.0, "header 'SP by month US'")])
def test_nothing_is_saved_when_excel_kept_something_else(stored, config, monkeypatch, where, kept, named, replace):
    # Whatever the reason, a value Excel changed on the way in is found before Save.
    write = SheetRange.Value2.fset

    def changed(self, values):
        write(self, values)
        self.cells[where] = kept
    monkeypatch.setattr(SheetRange, 'Value2', SheetRange.Value2.setter(changed))
    value = 1.0 if kept is True else 2.0
    refused(stored([config.headers, stored_row(date(2015, 1, 1))]), [downloaded(date(2015, 1, 1), value)], config, f'Excel changed .*{named}', replace=replace)


def test_repeating_a_merge_changes_nothing(stored, config):
    book = stored([config.headers, stored_row(date(2014, 12, 31)), stored_row(date(2015, 1, 31), us_sp500_eom=101.25)])
    rows = [downloaded(date(2015, 1, 1), us_sp500_eom=None), downloaded(date(2015, 2, 1), us_sp500_eom=None)]
    io.write_to_workbook(rows, book.path, config, today=TODAY)
    first = dict(book.disk)
    stats = io.write_to_workbook(rows, book.path, config, today=TODAY)
    assert book.disk == first and book.saves == 2 and book.row(date(2015, 1, 1))[SP500] == 101.25
    assert stats == {'kept': 1, 'updated': 2, 'added': 0, 'preserved': 1, 'rows': 3}


def test_download_uses_one_today_for_the_sources_and_the_merge(stored, config, monkeypatch):
    """The whole path: build_rows with the sources stubbed, then the merge, across a month end."""
    days = iter([date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 1), date(2026, 12, 1)])
    for module in (app, ds, io):
        monkeypatch.setattr(module, 'eastern_today', lambda now=None: next(days))
    monkeypatch.setattr(app, 'load_config', lambda: config)
    months = ('2015-01', '2026-11')
    monkeypatch.setattr(ds, 'fetch_all_statcan', lambda start, end: {k: {m: 5.0 for m in ds.month_range(start, end)} for k in ds.STATCAN_VECTORS})
    monkeypatch.setattr(ds, 'fetch_fred_monthly', lambda sid, start, end, key: {m: 6.0 for m in ds.month_range(start, end)})
    monkeypatch.setattr(ds, 'fetch_fred_daily_eom', lambda sid, start, end, key:
                        {m: 7.0 for m in ds.month_range('2016-12' if sid == 'SP500' else start, end)})
    book = stored([config.headers, stored_row(date(2015, 1, 1), us_sp500_eom=101.25), stored_row(date(2026, 11, 1), us_sp500_eom=99.0)])
    _rows, _config, stats = app.download(*months, 'placeholder-key', book.path)
    assert book.row(date(2015, 1, 1))[SP500] == 101.25 and book.row(date(2015, 1, 1))[DFF] == 7.0
    assert book.row(date(2015, 2, 1))[SP500] is None and book.row(date(2016, 12, 1))[SP500] == 7.0
    assert book.row(date(2026, 11, 1))[SP500] is None  # November had not ended when the download began
    assert (stats['updated'], stats['preserved'], stats['rows']) == (2, 1, 143)
    assert stats['gaps'] == []
    assert stats['unfinished'] is True  # and the closing message says so


def test_a_missing_last_day_never_replaces_the_stored_month_end(stored, config, monkeypatch):
    """October's last day has no value and November's first has: 7.1 is Thursday's value, not the month's end."""
    monkeypatch.setattr(app, 'load_config', lambda: config)
    monkeypatch.setattr(ds, 'fetch_all_statcan', lambda start, end: {k: {m: 5.0 for m in ds.month_range(start, end)} for k in ds.STATCAN_VECTORS})
    monkeypatch.setattr(ds, 'fetch_fred_monthly', lambda sid, start, end, key: {m: 0.0 for m in ds.month_range(start, end)})
    last = {'DFF': ('2026-10-31', '.'), 'SP500': ('2026-10-30', '.'), 'T10Y2Y': ('2026-10-30', '0.00')}

    def answer(url, params, source, *_args, **_kwargs):
        rows = [('2026-09-30', '7.0'), ('2026-10-29', '7.1'), last[params['series_id']], ('2026-11-02', '7.4')]
        rows = [{'date': d, 'value': v} for d, v in rows if params['observation_start'] <= d <= params['observation_end']]
        return {'count': len(rows), 'observations': rows}
    monkeypatch.setattr(ds, 'request_json', answer)
    book = stored([config.headers, stored_row(date(2026, 9, 1)), stored_row(date(2026, 10, 1), us_fed_funds_eom=3.87, us_sp500_eom=6731.42, us_10y2y_eom=0.47)])
    _rows, _config, stats = app.download('2026-09', '2026-10', 'placeholder-key', book.path, today=date(2026, 11, 4))
    october = book.row(date(2026, 10, 1))
    assert (october[DFF], october[SP500]) == (3.87, 6731.42), 'the stored values are kept'
    assert october[IDS.index('us_10y2y_eom')] == 0.0 and october[IDS.index('us_fed_funds_avg')] == 0.0, 'zero is a value and replaces'
    assert stats['missing_ends'] == [('us_fed_funds_eom', '2026-10'), ('us_sp500_eom', '2026-10')] and stats['pending'] == []
    assert stats['preserved'] == 2


def test_a_month_end_not_published_yet_keeps_the_stored_value_and_is_reported(stored, config, monkeypatch):
    """October is over, FRED still lacks its last day: the cell keeps what it holds, and a new row stays blank."""
    monkeypatch.setattr(app, 'load_config', lambda: config)
    monkeypatch.setattr(ds, 'fetch_all_statcan', lambda start, end: {k: {m: 5.0 for m in ds.month_range(start, end)} for k in ds.STATCAN_VECTORS})
    monkeypatch.setattr(ds, 'fetch_fred_monthly', lambda sid, start, end, key: {m: 6.0 for m in ds.month_range(start, end)})
    published = {'last': '2026-10-29'}

    def answer(url, params, source, *_args, **_kwargs):
        rows = [('2026-09-30', '7.0'), ('2026-10-29', '7.1'), ('2026-10-30', '7.2'), ('2026-10-31', '7.3'), ('2026-11-02', '7.4')]
        rows = [{'date': d, 'value': v} for d, v in rows if params['observation_start'] <= d <= min(published['last'], params['observation_end'])
                and (params['series_id'] == 'DFF' or d != '2026-10-31')]
        return {'count': len(rows), 'observations': rows}
    monkeypatch.setattr(ds, 'request_json', answer)
    book = stored([config.headers, stored_row(date(2026, 9, 1), us_fed_funds_eom=1.0), stored_row(date(2026, 10, 1), us_fed_funds_eom=2.0, us_sp500_eom=None, us_10y2y_eom=None)])
    today = date(2026, 11, 2)
    _rows, _config, stats = app.download('2026-09', '2026-10', 'placeholder-key', book.path, today=today)
    assert book.row(date(2026, 9, 1))[DFF] == 7.0
    assert book.row(date(2026, 10, 1))[DFF] == 2.0 and book.row(date(2026, 10, 1))[SP500] is None
    assert stats['pending'] == [('us_fed_funds_eom', '2026-10'), ('us_sp500_eom', '2026-10'), ('us_10y2y_eom', '2026-10')]
    assert stats['preserved'] == 1 and stats['unfinished'] is False
    # Two days later the final values replace what was kept.
    published['last'] = '2026-11-02'
    _rows, _config, stats = app.download('2026-10', '2026-10', 'placeholder-key', book.path, today=date(2026, 11, 4))
    assert book.row(date(2026, 10, 1))[DFF] == 7.3 and book.row(date(2026, 10, 1))[SP500] == 7.2
    assert stats['pending'] == [] and stats['preserved'] == 0
