"""When a month-end value (DFF, SP500, T10Y2Y) is final. No network; every value is synthetic.

A month being over is not enough: FRED publishes DFF on the next business day and the other two
in the evening. The value counts only once the source has a value for the month's last expected
day (every calendar day for DFF, weekdays for the other two). A value of the next month does not
replace it: it shows that the source has moved on, not what the last day was. The one exception is
a last weekday on which the US markets are closed, Good Friday or Memorial Day: then the day before
it counts, once a later value shows that the holiday will not get one. Expected values are worked
out by hand from the listed observations.
"""
from datetime import date, datetime, timedelta, timezone
import random
from unittest.mock import Mock
import pytest
import data_sources as ds

COLUMN = {sid: key for key, sid in ds.FRED_DAILY_EOM_SERIES.items()}


def source(monkeypatch, series):
    """FRED and Statistics Canada answering from {series id: [(day, text)]}; the rest 1.0 every month."""
    asked = {}

    def get(url, params=None, timeout=None, headers=None):
        response = Mock()
        if 'statcan' in url:
            months = ds.month_range(params['startRefPeriod'][:7], params['endReferencePeriod'][:7])
            points = [{'refPer': m + '-01', 'value': 100.0} for m in months]
            response.json.return_value = [{'status': 'SUCCESS', 'object': {
                'responseStatusCode': 0, 'vectorId': int(params['vectorIds']), 'vectorDataPoint': points}}]
            return response
        start, end = params['observation_start'], params['observation_end']
        asked[params['series_id']] = (start, end)
        rows = series.get(params['series_id'])
        if rows is None:
            rows = [(m + '-01', '1.0') for m in ds.month_range(start[:7], end[:7])]
        rows = [{'date': d, 'value': v} for d, v in rows if start <= d <= end]
        response.json.return_value = {'count': len(rows), 'observations': rows}
        return response
    monkeypatch.setattr(ds.requests, 'get', get)
    return asked


# (what FRED has, month, value or None when it is not final yet)
FINAL_CASES = [
    # October 2026 ends on a Saturday: DFF has a value for it, the weekday series end on Friday 30.
    ('DFF', [('2026-10-28', '3.83'), ('2026-10-29', '3.83')], '2026-10', None),
    ('DFF', [('2026-10-29', '3.83'), ('2026-10-30', '3.87')], '2026-10', None),  # Friday's value; Saturday's is not out
    ('DFF', [('2026-10-29', '3.83'), ('2026-10-30', '3.87'), ('2026-10-31', '3.87')], '2026-10', 3.87),
    ('T10Y2Y', [('2026-10-28', '0.50'), ('2026-10-29', '0.52')], '2026-10', None),
    ('T10Y2Y', [('2026-10-29', '0.52'), ('2026-10-30', '0.47')], '2026-10', 0.47),
    ('SP500', [('2026-11-25', '6833.00'), ('2026-11-26', '.'), ('2026-11-27', '6850.00')], '2026-11', None),
    ('SP500', [('2026-11-27', '6850.00'), ('2026-11-30', '6795.50')], '2026-11', 6795.5),
    # The review's two cases: the last day has no value, and one of November does not make up for it.
    ('DFF', [('2026-10-30', '3.80'), ('2026-10-31', '.'), ('2026-11-01', '3.90')], '2026-10', None),
    ('SP500', [('2026-10-29', '100.00'), ('2026-10-30', '.'), ('2026-11-02', '120.00')], '2026-10', None),
    ('SP500', [('2026-10-29', '100.00'), ('2026-11-02', '120.00')], '2026-10', None),  # the day is not listed at all
    ('T10Y2Y', [('2026-10-29', '0.52'), ('2026-10-30', '.'), ('2026-11-02', '0.48'), ('2026-11-10', '0.40')], '2026-10', None),
    # January 2027 ends on a Sunday: Friday 29 is the last weekday. Zero is a value.
    ('SP500', [('2027-01-28', '7000.00'), ('2027-01-29', '7010.00'), ('2027-02-01', '7020.00')], '2027-01', 7010.0),
    ('T10Y2Y', [('2026-10-29', '0.10'), ('2026-10-30', '0.00')], '2026-10', 0.0),
    # March 2024 ends on Good Friday. "." says there is no value, which can also mean "not yet":
    # only the first value of April shows that Thursday 28 was the last trading day.
    ('SP500', [('2024-03-28', '5254.35'), ('2024-03-29', '.')], '2024-03', None),
    ('SP500', [('2024-03-28', '5254.35'), ('2024-03-29', '.'), ('2024-04-01', '.')], '2024-03', None),
    ('SP500', [('2024-03-28', '5254.35'), ('2024-03-29', '.'), ('2024-04-01', '5243.77')], '2024-03', 5254.35),
    ('T10Y2Y', [('2021-05-27', '1.46'), ('2021-05-28', '1.44'), ('2021-06-01', '1.46')], '2021-05', 1.44),  # Memorial Day, no row
    # The holiday explains one day. With Thursday missing as well, Wednesday is not the month's end.
    ('SP500', [('2024-03-27', '5248.49'), ('2024-03-28', '.'), ('2024-03-29', '.'), ('2024-04-01', '5243.77')], '2024-03', None),
    ('T10Y2Y', [('2021-05-27', '1.46'), ('2021-05-28', '.'), ('2021-05-31', '.'), ('2021-06-01', '1.46')], '2021-05', None),
    # Other holidays are never a last weekday; the last Monday of May 2022 was the 30th.
    ('SP500', [('2022-05-27', '4158.24'), ('2022-05-30', '.'), ('2022-05-31', '.'), ('2022-06-01', '4101.23')], '2022-05', None),
    # DFF has a value for every day, holidays included: nothing explains a missing one, nor the Friday before.
    ('DFF', [('2021-05-28', '0.05'), ('2021-05-29', '.'), ('2021-05-30', '.'), ('2021-05-31', '.'), ('2021-06-01', '0.05')], '2021-05', None),
    ('DFF', [('2021-05-30', '0.05'), ('2021-05-31', '.'), ('2021-06-01', '0.05')], '2021-05', None),
    ('DFF', [('2023-12-29', '5.32'), ('2023-12-30', '5.31'), ('2023-12-31', '.')], '2023-12', None),
    ('DFF', [('2023-12-29', '5.32'), ('2023-12-30', '5.31'), ('2023-12-31', '.'), ('2024-01-01', '5.33')], '2023-12', None),
]


@pytest.mark.parametrize('series,rows,month,value', FINAL_CASES)
def test_a_month_end_value_waits_for_the_end_of_its_month(monkeypatch, series, rows, month, value):
    source(monkeypatch, {series: list(reversed(rows))})  # the order of the answer does not matter
    assert ds.fetch_fred_daily_eom(series, month, month, 'placeholder') == ({} if value is None else {month: value})


def test_later_days_are_evidence_and_never_values(monkeypatch):
    asked = source(monkeypatch, {'SP500': [('2024-01-31', '4845.65'), ('2024-02-29', '5096.27'), ('2024-03-01', '5137.08')]})
    assert ds.fetch_fred_daily_eom('SP500', '2024-01', '2024-02', 'placeholder') == {'2024-01': 4845.65, '2024-02': 5096.27}
    start, end = asked['SP500']
    assert start == '2024-01-01' and '2024-03-05' <= end <= '2024-03-31', 'a few days past the last month, not the whole history'
    ds.fetch_fred_monthly('GS10', '2024-01', '2024-02', 'placeholder')
    assert asked['GS10'] == ('2024-01-01', '2024-02-29')


def test_earlier_months_and_other_columns_are_kept(monkeypatch):
    source(monkeypatch, {
        'DFF': [('2026-09-30', '4.08'), ('2026-10-29', '3.83')],
        'SP500': [('2026-09-30', '6650.10'), ('2026-10-30', '6731.42')],
        'T10Y2Y': [('2026-09-30', '0.55'), ('2026-10-29', '0.52')]})
    september, october = ds.build_rows('2026-09', '2026-10', 'placeholder', today=date(2026, 11, 2))
    assert [september[COLUMN[s]] for s in ('DFF', 'SP500', 'T10Y2Y')] == [4.08, 6650.1, 0.55]
    assert [october[COLUMN[s]] for s in ('DFF', 'SP500', 'T10Y2Y')] == [None, 6731.42, None]
    assert october['us_fed_funds_avg'] == 1.0 and october['ca_cpi_headline_nsa'] == 100.0


# Good Fridays and Memorial Days that are the last weekday of their month, from a calendar.
CLOSED_LAST_WEEKDAYS = {'2018-03-30', '2021-05-31', '2024-03-29', '2027-05-31'}


def test_the_only_holidays_that_can_be_a_months_last_weekday():
    # From FRED's own histories: the last weekdays without a value since 1976 (T10Y2Y) are these.
    known = ['1982-05-31', '1991-03-29', '1993-05-31', '1999-05-31', '2002-03-29', '2004-05-31', '2010-05-31', '2013-03-29',
             '2018-03-30', '2021-05-31', '2024-03-29', '2027-05-31', '2029-03-30']
    ends = [ds.last_expected_day('SP500', month) for month in ds.month_range('1976-06', '2029-12')]
    assert [d.isoformat() for d in ends if ds.closed_at_month_end(d)] == known


def test_no_provisional_value_whatever_has_been_published(monkeypatch):
    """Random histories cut at random days: every value given is the one of the complete history."""
    rng = random.Random(20261225)
    checked = blank = 0
    for _ in range(150):
        series = rng.choice(sorted(COLUMN))
        first = date(rng.randint(2017, 2026), rng.randint(1, 12), 1)
        days = [first + timedelta(days=i) for i in range(110)]
        rows = [(d, None if rng.random() < 0.06 else round(rng.uniform(1, 9), 2)) for d in days if series == 'DFF' or d.weekday() < 5]
        months = sorted({d.isoformat()[:7] for d in days})[:3]
        # Reference: the value of each month's last day in the complete history and from when it is
        # known; for a last weekday that is a holiday, the day before, once a later day has a value.
        truth = {}
        for month in months:
            inside = [(d, v) for d, v in rows if d.isoformat().startswith(month)]
            (before, value_before), (end, value_end) = inside[-2:]
            truth[month] = (end, value_end) if value_end is not None else (end, None)
            if value_end is None and series != 'DFF' and end.isoformat() in CLOSED_LAST_WEEKDAYS and value_before is not None:
                truth[month] = (min((d for d, v in rows if d > end and v is not None), default=date.max), value_before)
        cut = first + timedelta(days=rng.randint(20, 109))
        source(monkeypatch, {series: [(d.isoformat(), '.' if v is None else str(v)) for d, v in rows if d <= cut]})
        end = rng.choice(months)
        got = ds.fetch_fred_daily_eom(series, months[0], end, 'placeholder')
        for month in [m for m in months if m <= end]:
            known_from, value = truth[month]
            if value is not None and known_from <= cut:
                checked += 1
                assert got.get(month) == value, (series, month, cut)
            else:
                blank += 1
                assert month not in got, (series, month, cut, 'its last day has no value')
    assert checked > 150 and blank > 50


def test_the_date_is_new_yorks():
    utc = lambda *a: datetime(*a, tzinfo=timezone.utc)
    # 1 December 05:00 in Tokyo is 30 November 15:00 in New York, before the close.
    assert ds.eastern_today(utc(2026, 11, 30, 20, 0)) == date(2026, 11, 30)
    assert ds.eastern_today(utc(2026, 12, 1, 4, 59)) == date(2026, 11, 30)
    assert ds.eastern_today(utc(2026, 12, 1, 5, 0)) == date(2026, 12, 1)
    # Daylight saving time: midnight in New York is 04:00 UTC.
    assert ds.eastern_today(utc(2026, 7, 1, 3, 59)) == date(2026, 6, 30)
    assert ds.eastern_today(utc(2026, 7, 1, 4, 0)) == date(2026, 7, 1)


def test_every_default_date_is_new_yorks(monkeypatch):
    monkeypatch.setattr(ds, 'eastern_today', lambda now=None: date(2031, 5, 31))
    assert ds.current_month() == '2031-05'
    assert ds.normalize_range('2031-01', '2031-12') == ('2031-01', '2031-05')
    with pytest.raises(ValueError, match='New York'):
        ds.normalize_range('2031-06', '2031-06')
    source(monkeypatch, {})
    rows = ds.build_rows('2031-05', '2031-06', 'placeholder')
    assert [row['date'] for row in rows] == [date(2031, 5, 1)] and rows[0]['us_fed_funds_eom'] is None


def test_the_values_still_waited_for_are_reported(monkeypatch):
    source(monkeypatch, {
        'DFF': [('2026-10-29', '3.83'), ('2026-10-30', '3.87')],
        'SP500': [('2026-10-30', '6731.42')],
        'T10Y2Y': [('2026-10-29', '0.52')]})
    pending = []
    ds.build_rows('2026-10', '2026-10', 'placeholder', today=date(2026, 11, 2), pending=pending)
    assert pending == [('us_fed_funds_eom', '2026-10'), ('us_10y2y_eom', '2026-10')]
    note = ds.pending_note(pending)
    assert note.startswith('Not final yet: DFF, 10Y-2Y for 2026-10.')
    assert 'left blank' in note and 'already stored' in note and 'again' in note
    # The month the calendar is in has its own note and is not listed.
    pending = []
    ds.build_rows('2026-10', '2026-10', 'placeholder', today=date(2026, 10, 30), pending=pending)
    assert pending == []


def test_a_missing_last_day_is_named_and_is_not_the_same_as_waiting(monkeypatch):
    source(monkeypatch, {
        'DFF': [('2026-09-29', '4.08'), ('2026-09-30', '.'), ('2026-10-30', '3.87')],
        'SP500': [('2026-09-30', '6688.46'), ('2026-10-29', '6702.10'), ('2026-10-30', '.'), ('2026-11-02', '6740.00')],
        'T10Y2Y': [('2026-09-30', '0.55'), ('2026-10-30', '0.47')]})
    pending, missing = [], []
    september, october = ds.build_rows('2026-09', '2026-10', 'placeholder', today=date(2026, 11, 3), pending=pending, missing=missing)
    assert [september[COLUMN[s]] for s in ('DFF', 'SP500', 'T10Y2Y')] == [None, 6688.46, 0.55]
    assert [october[COLUMN[s]] for s in ('DFF', 'SP500', 'T10Y2Y')] == [None, None, 0.47]
    assert pending == [('us_fed_funds_eom', '2026-10')], 'Saturday 31 October is not published yet'
    assert missing == [('us_fed_funds_eom', '2026-09'), ('us_sp500_eom', '2026-10')], 'later values exist, the last day has none'
    note = ds.missing_end_note(missing)
    assert note.startswith('No month-end value: DFF for 2026-09; S&P 500 for 2026-10.')
    assert 'left blank' in note and 'already stored there is kept' in note and 'again later' in note


def test_one_old_month_without_its_last_day_does_not_stop_the_download(monkeypatch):
    """The source answered, only the month's end is not known: that is no empty answer."""
    source(monkeypatch, {'SP500': [('2024-07-30', '5436.44'), ('2024-07-31', '.'), ('2024-08-01', '5446.68')],
                         'DFF': [('2024-07-31', '5.33')], 'T10Y2Y': [('2024-07-31', '-0.20')]})
    missing = []
    (july,) = ds.build_rows('2024-07', '2024-07', 'placeholder', today=date(2026, 11, 3), missing=missing)
    assert [july[COLUMN[s]] for s in ('DFF', 'SP500', 'T10Y2Y')] == [5.33, None, -0.2] and july['us_fed_funds_avg'] == 1.0
    assert missing == [('us_sp500_eom', '2024-07')]
    # Nothing at all still stops it.
    source(monkeypatch, {'SP500': [('2024-07-30', '.'), ('2024-07-31', '.')], 'DFF': [('2024-07-31', '5.33')], 'T10Y2Y': [('2024-07-31', '-0.20')]})
    with pytest.raises(ds.SourceError, match='no observations in an established historical interval'):
        ds.build_rows('2024-07', '2024-07', 'placeholder', today=date(2026, 11, 3))


def test_the_optional_backfill_does_not_replace_a_missing_last_day(monkeypatch):
    fred = [('2026-07-31', '6339.39'), ('2026-08-31', '6460.26'), ('2026-09-29', '6661.21'), ('2026-09-30', '.'), ('2026-10-30', '6731.42')]
    source(monkeypatch, {'SP500': fred})
    yahoo = {'1927-12': 17.66, '2026-07': 6339.39, '2026-08': 6460.26, '2026-09': 6661.21, '2026-10': 6731.42}
    monkeypatch.setattr(ds, 'fetch_yahoo_sp500', lambda start, end: yahoo)
    result = ds.fetch_sp500('1927-12', '2026-10', 'placeholder', True, date(2026, 11, 2))
    assert result == {m: v for m, v in yahoo.items() if m != '2026-09'} and result.missing == ['2026-09']


def test_the_optional_backfill_leaves_a_waiting_month_to_fred(monkeypatch):
    """Yahoo has a close for October, but FRED, which takes precedence, is not there yet."""
    months = ['2026-07', '2026-08', '2026-09']
    fred = [('2026-07-31', '6339.39'), ('2026-08-31', '6460.26'), ('2026-09-30', '6688.46'), ('2026-10-29', '6702.10')]
    source(monkeypatch, {'SP500': fred})
    yahoo = {'1927-12': 17.66, '2026-07': 6339.39, '2026-08': 6460.26, '2026-09': 6688.46, '2026-10': 6731.42}
    monkeypatch.setattr(ds, 'fetch_yahoo_sp500', lambda start, end: yahoo)
    result = ds.fetch_sp500('1927-12', '2026-10', 'placeholder', True, date(2026, 11, 2))
    assert result == {m: v for m, v in yahoo.items() if m != '2026-10'}
    assert set(months) <= set(result)
