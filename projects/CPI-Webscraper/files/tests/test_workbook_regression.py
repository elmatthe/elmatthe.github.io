"""Opt-in real Excel regression; ordinary pytest never launches Excel."""
from copy import copy
from datetime import date
import hashlib
import os
from pathlib import Path
import re
import shutil
import warnings
import zipfile
import io
from xml.etree import ElementTree as ET
import openpyxl
from openpyxl.worksheet.cell_range import CellRange
import pytest
from cpi_config import ROOT, Column, Config, load_config
from workbook_io import WorkbookError, write_to_workbook

# files/CPI.xlsx is the canonical workbook in the CPI-Webscraper repository, and in the
# website's download the public copy: S&P 500 values, cached results and local metadata
# removed by _tools/cpi_public_workbook.py.
APPROVED_SHA256 = {'7df41a06452c854b3a4f5536b7b648b64d936513a999a3c2eaa12cddc250f8c1',
                   'fc88e36ee737d9e3f3ca72a697a1d4a1b521068c9ef5720b610f40f967bceaa1'}

def test_reference_schema_matches_default():
    config=load_config(ROOT/'scripts/config-default.toml')
    wb=openpyxl.load_workbook(ROOT/'files/CPI.xlsx',read_only=True,data_only=False)
    try:
        assert tuple(next(wb['CPI_Downloader'].iter_rows(min_row=1,max_row=1,max_col=19,values_only=True)))==config.headers
        cells={openpyxl.utils.get_column_letter(i):getattr(c.value,'text',c.value) for i,c in enumerate(next(wb['US Data'].iter_rows(min_row=5,max_row=5)),1)}
        for output,raw in [('AI','O'),('AJ','P'),('AK','Q')]:
            assert f'CPI_Downloader!${raw}$2:${raw}$5000' in cells[output]
        for output in ['AM','AN','AO','AP','AQ','AR','AS']:
            assert 'CPI_Downloader!$R$2:$R$5000' in cells[output]
        for output in ['AU','AV','AW','AX','AY','AZ','BA']:
            assert 'CPI_Downloader!$S$2:$S$5000' in cells[output]
        assert 'CPI_Downloader!$B$2:$S$5000' in cells['A']
    finally:
        wb.close()

def formula_value(value):
    # Modern array/dynamic formulas are objects, not plain strings.
    if hasattr(value, '__dict__'):
        return (type(value).__name__, dict(vars(value)))
    return value

def snapshot(path):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        wb = openpyxl.load_workbook(path, data_only=False)
        cached = openpyxl.load_workbook(path, data_only=True)
    sheets = {}
    for ws in wb:
        cells = {}
        styles = {}
        array_ranges = [CellRange(ref) for ref in ws.array_formulae.values()]
        for cell in list(ws._cells.values()):
            if cell.value is not None or cell.has_style:
                if cell.style_id not in styles:
                    styles[cell.style_id] = (copy(cell.font), copy(cell.fill), copy(cell.border), copy(cell.alignment), cell.number_format, copy(cell.protection))
                value = cell.value
                # Excel can serialize array interior cells with an empty <f/>.
                # openpyxl exposes those markers as '='; saving in Excel removes
                # them. Compare their actual cached values, only inside a known
                # array range; retain the real anchor formula and all formatting.
                if value == '=':
                    assert any(cell.coordinate in r and (cell.row,cell.column)!=(r.min_row,r.min_col) for r in array_ranges), 'Empty formula outside array interior'
                    value = cached[ws.title][cell.coordinate].value
                cells[cell.coordinate] = (formula_value(value), *styles[cell.style_id])
        sheets[ws.title] = {
            'cells':cells,
            'cached_values':{c.coordinate:c.value for c in cached[ws.title]._cells.values() if c.value is not None},
            'rows': {k:dict(v) for k,v in ws.row_dimensions.items()},
            'cols': {k:dict(v) for k,v in ws.column_dimensions.items()},
            'merges':str(ws.merged_cells),
            'tables':[openpyxl.xml.functions.tostring(t.to_tree()) for t in ws.tables.values()],
            'conditional':[ (str(k), [openpyxl.xml.functions.tostring(r.to_tree()) for r in rules]) for k,rules in ws.conditional_formatting._cf_rules.items()],
            'charts':[openpyxl.xml.functions.tostring(c._write()) for c in ws._charts],
            'state':ws.sheet_state,
        }
    result = {'sheets':sheets,'names':[(k,dict(v)) for k,v in wb.defined_names.items()], 'calculation':dict(wb.calculation)}
    wb.close()
    cached.close()
    return result

def test_array_interior_serialization_preserves_real_values(tmp_path):
    path=tmp_path/'array.xlsx'
    wb=openpyxl.Workbook()
    ws=wb.active
    ws['A1']=openpyxl.worksheet.formula.ArrayFormula(ref='A1:A2',text='=SEQUENCE(2)')
    ws['A2']=2
    wb.save(path);wb.close()
    expected=snapshot(path)
    original=path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(original)) as source, zipfile.ZipFile(path,'w') as target:
        for entry in source.infolist():
            data=source.read(entry.filename)
            if entry.filename=='xl/worksheets/sheet1.xml':
                root=ET.fromstring(data)
                cell=root.find(".//{*}c[@r='A2']")
                cell.insert(0,ET.Element('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}f',ca='1'))
                data=ET.tostring(root)
            target.writestr(entry,data)
    assert snapshot(path)==expected
    # A real value or anchor-formula change must still fail preservation.
    wb=openpyxl.load_workbook(io.BytesIO(original))
    wb.active['A2']=3;wb.save(path)
    assert snapshot(path)!=expected
    wb.active['A2']=2
    wb.active['A1']=openpyxl.worksheet.formula.ArrayFormula(ref='A1:A2',text='=SEQUENCE(2)+1')
    wb.save(path);wb.close()
    assert snapshot(path)!=expected

def test_empty_formula_outside_array_rejected(tmp_path):
    path=tmp_path/'invalid.xlsx'
    wb=openpyxl.Workbook();wb.active['A1']='=';wb.save(path);wb.close()
    with pytest.raises(AssertionError,match='Empty formula outside array'):
        snapshot(path)

def _style(obj):
    return (repr(obj.font), repr(obj.fill), repr(obj.border), repr(obj.alignment), obj.number_format, repr(obj.protection))

def _chart_definitions(path):
    # Chart XML without its cached series (numCache/strCache), which Excel refreshes.
    with zipfile.ZipFile(path) as z:
        return {n: re.sub(r'<c:(numCache|strCache)>.*?</c:\1>', '', z.read(n).decode(), flags=re.S)
                for n in z.namelist() if n.startswith('xl/charts/chart')}

def _full_calc_on_load(path):
    with zipfile.ZipFile(path) as z:
        return 'fullCalcOnLoad="1"' in z.read('xl/workbook.xml').decode()

def preservation_view(path):
    """What a write must never change, independent of how Excel serializes cached results.

    Formulas are compared by anchor text (a dynamic array's spill extent is a calculation
    result, not structure). A cell element Excel drops because its style equals its
    column's style is compared through the column's style (same visible formatting).
    """
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        wb=openpyxl.load_workbook(path,data_only=False)
        cached=openpyxl.load_workbook(path,data_only=True)
    sheets={}
    for ws in wb:
        formulas,styles,values,volatile={},{},{},set()
        for cell in ws._cells.values():
            value=cell.value
            if hasattr(value,'text'):
                formulas[cell.coordinate]=value.text
            elif isinstance(value,str) and value.startswith('=') and value!='=':
                formulas[cell.coordinate]=value
                if re.search(r'\b(TODAY|NOW|RAND|RANDBETWEEN)\(',value.upper()):
                    volatile.add(cell.coordinate)
            if cell.has_style:
                styles[cell.coordinate]=_style(cell)
        for cell in cached[ws.title]._cells.values():
            if cell.value is not None and cell.coordinate not in volatile:
                values[cell.coordinate]=cell.value
        sheets[ws.title]={
            'formulas':formulas,'styles':styles,'values':values,
            'column_styles':{k:_style(v) for k,v in ws.column_dimensions.items()},
            'structure':{
                'rows':{k:dict(v) for k,v in ws.row_dimensions.items()},
                'cols':{k:dict(v) for k,v in ws.column_dimensions.items()},
                'merges':str(ws.merged_cells),
                'tables':[openpyxl.xml.functions.tostring(t.to_tree()) for t in ws.tables.values()],
                'conditional':[(str(k),[openpyxl.xml.functions.tostring(r.to_tree()) for r in rules]) for k,rules in ws.conditional_formatting._cf_rules.items()],
                'validation':repr([(d.sqref,d.formula1,d.formula2) for d in ws.data_validations.dataValidation]),
                'state':ws.sheet_state,
            },
        }
    view={'sheets':sheets,'names':sorted((k,v.attr_text) for k,v in wb.defined_names.items()),
          'charts':_chart_definitions(path),'recalculates_on_open':_full_calc_on_load(path)}
    wb.close();cached.close()
    return view

def _effective_style_differences(old,new):
    def effective(view,coord):
        if coord in view['styles']:
            return view['styles'][coord]
        letter=''.join(ch for ch in coord if ch.isalpha())
        return view['column_styles'].get(letter)
    return sorted(c for c in old['styles'].keys()|new['styles'].keys() if effective(old,c)!=effective(new,c))

def assert_write_preserved(before,after,raw_sheet,changed_rows):
    """Only the raw sheet's written rows may change; everything that defines the model stays."""
    assert before['names']==after['names'], 'Defined names changed'
    assert before['charts']==after['charts'], 'Chart definitions changed'
    assert before['sheets'].keys()==after['sheets'].keys(), 'Sheets added or removed'
    for name,old in before['sheets'].items():
        new=after['sheets'][name]
        assert old['formulas']==new['formulas'], f'Formulas changed: {name}'
        assert old['structure']==new['structure'], f'Rows, columns, merges, tables, conditional formats or validation changed: {name}'
        if name==raw_sheet:
            # Raw cells outside the written months keep their values and formatting.
            moved=[c for c in old['values'].keys()|new['values'].keys()
                   if old['values'].get(c)!=new['values'].get(c) and int(''.join(ch for ch in c if ch.isdigit())) not in changed_rows]
            assert not moved, f'Raw values outside the written months changed: {sorted(moved)[:5]}'
            styled=[c for c in _effective_style_differences(old,new) if int(''.join(ch for ch in c if ch.isdigit())) not in changed_rows]
            assert not styled, f'Raw formatting changed: {styled[:5]}'
            continue
        assert not _effective_style_differences(old,new), f'Model formatting changed: {name}'
        if not before['recalculates_on_open']:
            # A real, already-calculated workbook: the write suppresses calculation, so the
            # saved model results are untouched (Excel recalculates when it is next opened).
            # A workbook flagged fullCalcOnLoad (the public copy) is calculated by Excel as
            # it opens, by design, so its cached results are not part of this contract.
            assert old['values']==new['values'], f'Model results changed during the write: {name}'

# CPI_EXCEL_WORKBOOK may name a real private workbook (for example the canonical one);
# it is only copied and read, never written.
@pytest.mark.skipif(os.environ.get('CPI_EXCEL_REGRESSION') != '1', reason='Opt-in desktop Excel test')
def test_canonical_copy_preserves_model(tmp_path):
    canonical=Path(os.environ.get('CPI_EXCEL_WORKBOOK') or ROOT/'files/CPI.xlsx')
    digest=lambda:hashlib.sha256(canonical.read_bytes()).hexdigest()
    initial=digest()
    if not os.environ.get('CPI_EXCEL_WORKBOOK'):
        assert initial in APPROVED_SHA256
    target=tmp_path/'CPI-regression.xlsx'
    shutil.copy2(canonical,target)
    before=preservation_view(target)
    probe=openpyxl.load_workbook(target,read_only=True)
    before_rows=probe['CPI_Downloader'].max_row
    existing_dates=[r[0] for r in probe['CPI_Downloader'].iter_rows(min_row=2,max_col=1,values_only=True)]
    probe.close()
    config=load_config(ROOT/'scripts/config-default.toml')
    rows=[{'date':date(2024,m,1), **{c.id:float(i+m) for i,c in enumerate(config.columns) if c.id!='date'}} for m in (1,2)]
    written_rows={2+[d.date() if hasattr(d,'date') else d for d in existing_dates].index(r['date']) for r in rows}
    try:
        write_to_workbook(rows,target,config)
        assert_write_preserved(before,preservation_view(target),config.sheet_name,written_rows)
        wb=openpyxl.load_workbook(target,data_only=False)
        ws=wb[config.sheet_name]
        assert tuple(ws.cell(1,c).value for c in range(1,20))==config.headers
        dates=[ws.cell(r,1).value for r in range(2,ws.max_row+1)]
        for row in rows:
            index=2+[d.date() if hasattr(d,'date') else d for d in dates].index(row['date'])
            for col,value in enumerate(config.values(row),1):
                actual=ws.cell(index,col).value
                if isinstance(value,date):
                    actual=actual.date() if hasattr(actual,'date') else actual
                assert actual==value
        # Merge: the two downloaded months are replaced, every other month is kept.
        assert ws.max_row == before_rows
        assert tuple(c.id for c in config.columns[15:])==('us_treasury_10y_avg','us_treasury_2y_avg','us_pce_sa','us_core_pce_sa')
        wb.close()
    finally:
        assert digest()==initial, 'Canonical workbook changed'

@pytest.mark.skipif(os.environ.get('CPI_EXCEL_REGRESSION') != '1', reason='Opt-in desktop Excel test')
def test_blank_downloads_keep_stored_values_in_excel(tmp_path):
    """CPI-01 with real Excel: the first three S&P 500 months have left FRED's window.

    The public copy has no S&P 500 values, so the PCE column is left blank too: it proves
    the same rule on both workbooks. Values are never printed.
    """
    source=Path(os.environ.get('CPI_EXCEL_WORKBOOK') or ROOT/'files/CPI.xlsx')
    target=tmp_path/'CPI-blank.xlsx'
    shutil.copy2(source,target)
    config=load_config(ROOT/'scripts/config-default.toml')
    ids=[c.id for c in config.columns]
    kept=[ids.index('us_sp500_eom'),ids.index('us_pce_sa')]
    def raw():
        wb=openpyxl.load_workbook(target,read_only=True,data_only=True)
        rows=[tuple(r) for r in wb[config.sheet_name].iter_rows(min_row=2,max_col=19,values_only=True)]
        wb.close()
        return rows
    before,stored=preservation_view(target),raw()
    months=[date(2016,m,1) for m in (9,10,11)]
    lines=[next(i for i,r in enumerate(stored) if r[0].date()==d) for d in months]
    rows=[{'date':d,**{c:None if i in kept else float(i)+0.5 for i,c in enumerate(ids) if i}} for d in months]
    stats=write_to_workbook(rows,target,config)
    after=raw()
    held=sum(stored[line][i] is not None for line in lines for i in kept)
    assert held>=3 and stats=={'kept':len(stored)-3,'updated':3,'added':0,'preserved':held,'rows':len(stored)}
    changed=sum(after[line][i]!=stored[line][i] for line in lines for i in kept)
    assert changed==0, f'{changed} stored values changed'
    assert all(after[line][i]==i+0.5 for line in lines for i in range(1,19) if i not in kept)
    assert_write_preserved(before,preservation_view(target),config.sheet_name,{line+2 for line in lines})

@pytest.mark.skipif(os.environ.get('CPI_EXCEL_REGRESSION') != '1', reason='Opt-in desktop Excel test')
def test_a_missing_last_day_keeps_the_stored_month_end_in_excel(tmp_path,monkeypatch):
    """CPI-02 from the source's answer to the saved workbook, with real Excel. FRED (mocked) lacks 31 July 2024
    for DFF and the S&P 500 and has 1 August: the value of 30 July, 99.99, must not be written anywhere.
    A value of zero is one and replaces. Stored values are never printed."""
    import cpi_webscraper as app
    import data_sources as ds
    source=Path(os.environ.get('CPI_EXCEL_WORKBOOK') or ROOT/'files/CPI.xlsx')
    initial=hashlib.sha256(source.read_bytes()).hexdigest()
    target=tmp_path/'CPI-last-day.xlsx'
    shutil.copy2(source,target)
    config=load_config(ROOT/'scripts/config-default.toml')
    ids=[c.id for c in config.columns]
    dff,sp500,curve=(ids.index(i) for i in ('us_fed_funds_eom','us_sp500_eom','us_10y2y_eom'))
    lacking=[('2024-06-28','5.33'),('2024-06-30','5.34'),('2024-07-30','99.99'),('2024-07-31','.'),('2024-08-01','5.35')]
    answers={'DFF':lacking,'SP500':[row for row in lacking if row[0]!='2024-06-30'],'T10Y2Y':[('2024-06-28','0.10'),('2024-07-31','0.00')]}
    def answer(url,params,source,*_args,**_kwargs):
        rows=[{'date':d,'value':v} for d,v in answers[params['series_id']] if params['observation_start']<=d<=params['observation_end']]
        return {'count':len(rows),'observations':rows}
    monkeypatch.setattr(app,'load_config',lambda:config)
    monkeypatch.setattr(ds,'request_json',answer)
    monkeypatch.setattr(ds,'fetch_all_statcan',lambda start,end:{k:{m:1.5 for m in ds.month_range(start,end)} for k in ds.STATCAN_VECTORS})
    monkeypatch.setattr(ds,'fetch_fred_monthly',lambda sid,start,end,key:{m:2.5 for m in ds.month_range(start,end)})
    def raw():
        wb=openpyxl.load_workbook(target,read_only=True,data_only=True)
        rows={r[0].date():tuple(r) for r in wb[config.sheet_name].iter_rows(min_row=2,max_col=19,values_only=True)}
        wb.close()
        return rows
    before,stored=preservation_view(target),raw()
    june,july=date(2024,6,1),date(2024,7,1)
    lines={list(stored).index(d)+2 for d in (june,july)}
    _rows,_config,stats=app.download('2024-06','2024-07','placeholder',target,today=date(2026,11,3))
    after=raw()
    assert stats['missing_ends']==[('us_fed_funds_eom','2024-07'),('us_sp500_eom','2024-07')] and stats['pending']==[]
    assert stored[july][dff] is not None and all(after[july][i]==stored[july][i] for i in (dff,sp500)), 'a stored month end changed'
    assert after[july][curve]==0 and after[july][ids.index('us_pce_sa')]==2.5
    assert [after[june][i] for i in (dff,sp500,curve)]==[5.34,5.33,0.1]
    assert not any(99.99 in row for row in after.values()), 'the value of an earlier day was written'
    assert {d:r for d,r in after.items() if d not in (june,july)}=={d:r for d,r in stored.items() if d not in (june,july)}
    assert_write_preserved(before,preservation_view(target),config.sheet_name,lines)
    # Once FRED has the last day, its value replaces what was kept.
    answers['DFF']=[('2024-07-30','99.99'),('2024-07-31','5.33'),('2024-08-01','5.35')]
    answers['SP500']=[('2024-07-30','99.99'),('2024-07-31','5522.3'),('2024-08-01','5446.68')]
    stats=app.download('2024-07','2024-07','placeholder',target,today=date(2026,11,3))[2]
    assert (raw()[july][dff],raw()[july][sp500],stats['missing_ends'],stats['preserved'])==(5.33,5522.3,[],0)
    # Opened again after a write, Excel calculates the model from the new values, by design: its results are not compared.
    assert_write_preserved({**before,'recalculates_on_open':True},preservation_view(target),config.sheet_name,lines)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==initial, 'the workbook the copy was made from changed'

# ---------------------------------------------------------------- text in the raw sheet, real Excel
# A small invented workbook; the texts are harmless arithmetic. Text that looks like a formula,
# a number, a date, a logical value or an error must come back as the same text.
TEXTS=['=1+1','=SUM(1,1)','=',"'=1+1","'quoted",'+1+1','-1+1','@SUM(1,1)',' =1+1','\t=1+1','\uff1d1+1','2024','007','3.10','1e5','10-2','1/2',
       '2024-01-01','Jan 2020','50%','$5','(5)','1,234','TRUE','#N/A','n/a','.',' padded ','two\nlines','x'*32766]
STYLES=('General','@','quotePrefix')

def text_workbook(path,config,texts):
    """Texts stored in every way a workbook can hold them, in a kept cell of a downloaded month
    (column N) and in a month that is not downloaded (column R), beside numbers and blanks."""
    wb=openpyxl.Workbook()
    ws=wb.active
    ws.title=config.sheet_name
    ws.append(config.headers)
    cases=[(t,s) for t in texts for s in STYLES]
    for n,(text,style) in enumerate(cases):
        for k,column in ((2*n,14),(2*n+1,18)):
            row=k+2
            ws.cell(row,1,date(1990+k//12,k%12+1,1))
            for c in range(2,20):
                ws.cell(row,c,None if c==15 else 0 if c==13 else k+c/7)
            cell=ws.cell(row,column)
            cell.value='text'
            cell._value,cell.data_type=text,'s'  # literal text, never a formula
            if style=='quotePrefix': cell.quotePrefix=True
            else: cell.number_format=style
    ws.cell(2*len(cases)+2,1).number_format='yyyy-mm-dd'  # the last month moves down to this row
    ws['U2']='=1+1'  # outside the raw area
    model=wb.create_sheet('Model')
    model['A1']=f"=SUM({config.sheet_name}!B2:B5000)"
    model['A2']=f"=COUNTIF({config.sheet_name}!N2:N5000,\"*\")"
    wb.save(path)
    wb.close()
    return cases

def stored_cells(path,sheet,right=19):
    wb=openpyxl.load_workbook(path)
    rows=[tuple((c.data_type if c.value is not None else None,c.value) for c in row) for row in wb[sheet].iter_rows(max_col=right)]
    formulas={(ws.title,c.coordinate):c.value for ws in wb for row in ws.iter_rows() for c in row if c.data_type=='f'}
    wb.close()
    return rows,formulas

def seen_by_excel(path,sheet,rows):
    """The raw area as Excel itself reads it: (values, does any cell hold a formula)."""
    import gc,pythoncom,win32com.client
    excel=wb=area=None
    pythoncom.CoInitialize()
    try:
        excel=win32com.client.DispatchEx('Excel.Application')
        excel.DisplayAlerts=False
        wb=excel.Workbooks.Open(str(path),UpdateLinks=0,ReadOnly=True,AddToMru=False)
        area=wb.Worksheets(sheet).Range(f'A1:S{rows}')
        return area.Value2,area.HasFormula
    finally:
        area=None
        if wb is not None: wb.Close(SaveChanges=False)
        wb=None
        if excel is not None: excel.Quit()
        excel=None
        gc.collect()
        pythoncom.CoUninitialize()

def months(count,config,skip_even=False,**values):
    return [{'date':date(1990+k//12,k%12+1,1),**{c.id:values.get(c.id,1.5) for c in config.columns if c.id!='date'}} for k in range(0,count,2 if skip_even else 1)]

@pytest.mark.skipif(os.environ.get('CPI_EXCEL_REGRESSION') != '1', reason='Opt-in desktop Excel test')
def test_stored_text_stays_the_same_text_in_excel(tmp_path):
    config=load_config(ROOT/'scripts/config-default.toml')
    path=tmp_path/'text.xlsx'
    cases=text_workbook(path,config,TEXTS)
    before,formulas=stored_cells(path,config.sheet_name)
    # Months with text in N are downloaded without S&P 500 values; December 1989 moves every row down.
    rows=[{**months(1,config)[0],'date':date(1989,12,1)},*months(2*len(cases),config,skip_even=True,us_sp500_eom=None)]
    for repeat in (False,True):
        stats=write_to_workbook(rows,path,config)
        after,now=stored_cells(path,config.sheet_name)
        assert now==formulas and len(formulas)==3, 'no new formula, and the ones outside the raw area unchanged'
        assert stats['preserved']==len(cases) and stats['kept']==len(cases) and stats['rows']==2*len(cases)+1
        wrong=[(cases[k//2],after[k+2][13 if k%2==0 else 17]) for k in range(2*len(cases)) if after[k+2][13 if k%2==0 else 17]!=('s',cases[k//2][0])]
        assert not wrong, [(repr(t)[:30],s,kind,repr(v)[:30]) for (t,s),(kind,v) in wrong]
        # A month that was not downloaded is unchanged as a whole: numbers, zero, blank, date.
        assert after[3::2]==before[2::2]
    values,has_formula=seen_by_excel(path,config.sheet_name,len(after))
    assert has_formula is False
    assert [values[k+2][13 if k%2==0 else 17] for k in range(2*len(cases))]==[cases[k//2][0] for k in range(2*len(cases))]

@pytest.mark.skipif(os.environ.get('CPI_EXCEL_REGRESSION') != '1', reason='Opt-in desktop Excel test')
@pytest.mark.parametrize('replace',[False,True])
def test_configured_headers_stay_text_in_excel(tmp_path,replace):
    # config.toml refuses the first two; the writer itself must not turn them into formulas either.
    names=['=1+1','=SUM(1,1)','2024','10-2','1/2','Jan 2020','TRUE','#N/A',"'quoted",' =2+2','50%','007']
    default=load_config(ROOT/'scripts/config-default.toml')
    config=Config(default.sheet_name,'',tuple(Column(c.id,names[i-1] if 0<i<=len(names) else c.header) for i,c in enumerate(default.columns)))
    path=tmp_path/'headers.xlsx'
    text_workbook(path,default,['n/a'])
    formulas=stored_cells(path,default.sheet_name)[1]
    write_to_workbook(months(2,config),path,config,replace=replace)
    after,now=stored_cells(path,config.sheet_name)
    assert after[0]==tuple(('s',h) for h in config.headers) and now==formulas
    assert write_to_workbook(months(4,config),path,config)['updated']>=2, 'the next merge knows the columns by these headers'
    values,has_formula=seen_by_excel(path,config.sheet_name,len(after))
    assert values[0]==config.headers and has_formula is False

@pytest.mark.skipif(os.environ.get('CPI_EXCEL_REGRESSION') != '1', reason='Opt-in desktop Excel test')
def test_a_refused_workbook_is_byte_for_byte_unchanged_in_excel(tmp_path):
    config=load_config(ROOT/'scripts/config-default.toml')
    path=tmp_path/'refused.xlsx'
    text_workbook(path,config,['x'*32767])
    original=path.read_bytes()
    with pytest.raises(WorkbookError,match='N2 holds text longer than 32,766'):
        write_to_workbook(months(1,config,us_sp500_eom=None),path,config)
    assert path.read_bytes()==original
    wb=openpyxl.load_workbook(path)
    wb[config.sheet_name]['N2']='=1+1'  # a real formula in the raw area is still refused
    wb.save(path)
    wb.close()
    original=path.read_bytes()
    for replace in (False,True):
        with pytest.raises(WorkbookError,match='contains formulas'):
            write_to_workbook(months(1,config),path,config,replace=replace)
    assert path.read_bytes()==original
