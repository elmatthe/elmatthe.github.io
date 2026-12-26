"""Published economic series; no interpolation or substitute history."""
from datetime import date, datetime, timedelta, timezone
from dateutil.easter import easter
from dateutil.relativedelta import relativedelta
from dateutil.tz import gettz
from itertools import groupby
import math
import re
import time
import requests
from cpi_config import SUPPORTED_IDS, VERSION

MIN_YM = "1913-01"
STATCAN_WDS_BASE = "https://www150.statcan.gc.ca/t1/wds/rest"
FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
STATCAN_VECTORS = {
    'ca_cpi_headline_nsa': '41690973', 'ca_cpi_headline_sa': '41690914',
    'ca_cpi_core_nsa': '41691233', 'ca_cpi_core_sa': '41690924',
    'ca_cpi_alberta_nsa': '41692327',
}
FRED_MONTHLY_SERIES = {
    'us_cpi_headline_nsa': 'CPIAUCNS', 'us_cpi_headline_sa': 'CPIAUCSL',
    'us_cpi_core_nsa': 'CPILFENS', 'us_cpi_core_sa': 'CPILFESL',
    'us_unemployment_sa': 'UNRATE', 'us_fed_funds_avg': 'FEDFUNDS',
    'us_treasury_10y_avg': 'GS10', 'us_treasury_2y_avg': 'GS2',
    'us_pce_sa': 'PCEPI', 'us_core_pce_sa': 'PCEPILFE',
}
FRED_DAILY_EOM_SERIES = {
    'us_fed_funds_eom': 'DFF', 'us_sp500_eom': 'SP500', 'us_10y2y_eom': 'T10Y2Y',
}
# DFF has a value for every calendar day, the other two for weekdays.
FRED_SEVEN_DAY_SERIES = {'DFF'}
# Daily series are requested this many days past the last month: a value there shows that the
# source has moved on, so a last weekday that was a holiday will not get a value any more.
DAYS_PAST_THE_MONTH = 10
EXPECTED_STARTS = {
    'ca_cpi_headline_nsa': '1914-01', 'ca_cpi_headline_sa': '1992-01',
    'ca_cpi_core_nsa': '1961-01', 'ca_cpi_core_sa': '1992-01', 'ca_cpi_alberta_nsa': '1978-09',
    'us_cpi_headline_nsa': '1913-01', 'us_cpi_headline_sa': '1947-01',
    'us_cpi_core_nsa': '1957-01', 'us_cpi_core_sa': '1957-01',
    'us_unemployment_sa': '1948-01', 'us_fed_funds_avg': '1954-07',
    'us_fed_funds_eom': '1954-07', 'us_sp500_eom': None, 'us_10y2y_eom': '1976-06',
    'us_treasury_10y_avg': '1953-04', 'us_treasury_2y_avg': '1976-06',
    'us_pce_sa': '1959-01', 'us_core_pce_sa': '1959-01',
}
# In the real histories no gap is longer than one month (October 2025, when US agencies were
# closed). A year without a single value is a fault of the source, not its coverage.
LONG_GAP_MONTHS = 12
YAHOO_CHART_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC'
YAHOO_ERROR = 'Optional Yahoo historical backfill is unavailable or inconsistent; workbook was not touched.'
# FRED publishes SP500 to 0.01 index points. 120 completed live overlap months
# differed by at most 0.000234375 points (Yahoo binary float representation).
# Allow half of FRED's last published decimal place, with no relative tolerance.
SP500_ABSOLUTE_TOLERANCE = 0.005

class SourceError(ValueError):
    """Sanitized error: HTTP exception strings can contain an API key."""


class Cancelled(SourceError):
    """The user cancelled the download; nothing was written."""


# Optional hooks set by build_rows for the GUI: progress(done, total, source) before
# each request, and cancel() -> True to stop before the next request.
_HOOKS = {'progress': None, 'cancel': None, 'done': 0, 'total': 0}
# Daily series reduced to one end-of-month value (DFF, SP500, T10Y2Y): the current,
# unfinished month is left blank instead of showing a mid-month value as month-end.
INCOMPLETE_MONTH_NOTE = ('End-of-month columns (DFF, S&P 500, 10Y-2Y) are left blank for the current month '
                         'until it ends and its last day is published, so a mid-month value is never written as a month-end value.')
EOM_NAMES = {'us_fed_funds_eom': 'DFF', 'us_sp500_eom': 'S&P 500', 'us_10y2y_eom': '10Y-2Y'}


class MonthEnds(dict):
    """{month: month-end value}; `pending` is the month the source is still in, or None, and
    `missing` the months whose last day has no value although later days have one."""
    def __init__(self, values=(), pending=None, missing=()):
        super().__init__(values)
        self.pending = pending
        self.missing = list(missing)


def _by_month(blanks):
    months = {}
    for key, ym in blanks:
        months.setdefault(ym, []).append(EOM_NAMES[key])
    return '; '.join(f"{', '.join(names)} for {ym}" for ym, names in sorted(months.items()))


def pending_note(pending):
    """What to say about month-end values left blank although their month is over."""
    return (f'Not final yet: {_by_month(pending)}. The month is over, but FRED has not published a value for its last day or a later one, '
            'so the month-end value was left blank. When months are merged, a value already stored there is kept; it may not be '
            'the final one. Download the month again in a day or two.')


def missing_end_note(missing):
    """What to say about month-end values left blank because their last day has no value for good, as it seems."""
    return (f'No month-end value: {_by_month(missing)}. FRED has later values but none for the last day of the month, and no US market '
            'holiday explains it. The latest value it does have is from an earlier day, so the month-end value was left blank. When months are '
            'merged, a value already stored there is kept. Download the month again later; if it stays blank, check the series on FRED.')


def eastern_today(now=None):
    """The date in New York, whose days FRED's daily series are dated by. (Statistics Canada
    publishes in Eastern time too.) East of it the PC's own date is already the next day while
    New York is still trading."""
    return (now or datetime.now(timezone.utc)).astimezone(gettz('America/New_York')).date()


def ym_to_date(ym):
    if not isinstance(ym, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", ym):
        raise ValueError('Use a valid YYYY-MM date.')
    try:
        return date.fromisoformat(ym + '-01')
    except ValueError:
        raise ValueError('Use a valid YYYY-MM date (month 01 to 12).') from None


def current_month(today=None):
    return (today or eastern_today()).isoformat()[:7]


def month_range(start_ym, end_ym):
    cur, end = ym_to_date(start_ym), ym_to_date(end_ym)
    if cur > end:
        raise ValueError('End date must not precede start date.')
    while cur <= end:
        yield cur.isoformat()[:7]
        cur += relativedelta(months=1)


def normalize_range(start, end, single=False, today=None):
    """Clamp to January 1913 .. the current month (no requests for months that cannot exist yet)."""
    ym_to_date(start); ym_to_date(end)
    if end < start:
        raise ValueError('End date must not precede start date.')
    start = max(start, MIN_YM)
    if single:
        end = start
    if end < start:
        raise ValueError('The range ends before January 1913.')
    latest = current_month(today)
    if start > latest:
        raise ValueError(f'The start month {start} is in the future; the latest possible month is {latest} (the date in New York).')
    return start, min(end, latest)


def last_day_of_month(d):
    return d.replace(day=1) + relativedelta(months=1, days=-1)


def request_json(url, params, source, max_retries=3, headers=None):
    if not 1 <= max_retries <= 5:
        raise ValueError('Retry count must be between 1 and 5.')
    for attempt in range(max_retries):
        _before_request(source)
        response = None
        try:
            response = requests.get(url, params=params, timeout=60, headers=headers)
            response.raise_for_status()
        except requests.HTTPError:
            status = getattr(response, 'status_code', None)
            status = status if isinstance(status, int) else None
            # A rejected request (bad key, unknown series) will not succeed on retry.
            if status is not None and 400 <= status < 500 and status not in (409, 429):
                raise SourceError(client_error_message(source, status)) from None
            if attempt + 1 == max_retries:
                raise SourceError(retry_error_message(source, status)) from None
            time.sleep(2 ** attempt)
            continue
        except requests.RequestException:
            if attempt + 1 == max_retries:
                raise SourceError(f'{source}: request failed after bounded retries. Check connection and credentials; workbook was not touched.') from None
            time.sleep(2 ** attempt)
            continue
        try:
            return response.json()
        except ValueError:
            raise SourceError(f'{source}: invalid JSON response; workbook was not touched.') from None


def _before_request(source):
    cancel, progress = _HOOKS['cancel'], _HOOKS['progress']
    if cancel is not None and cancel():
        raise Cancelled('Download cancelled; workbook was not touched.')
    if progress is not None:
        _HOOKS['done'] += 1
        progress(_HOOKS['done'], max(_HOOKS['total'], _HOOKS['done']), source)


def client_error_message(source, status):
    if source.startswith('FRED') and status in (400, 401, 403):
        return f'{source}: FRED rejected the request (HTTP {status}). Check that your FRED API key is correct; workbook was not touched.'
    if status == 404:
        return f'{source}: the series was not found (HTTP 404); workbook was not touched.'
    return f'{source}: the request was rejected (HTTP {status}); workbook was not touched.'


def retry_error_message(source, status):
    if status == 409 and source.startswith('Statistics Canada'):
        return ('Statistics Canada is updating its tables (HTTP 409; this usually happens between 00:00 and 08:30 Eastern time). '
                'Try again later; workbook was not touched.')
    if status == 429:
        return f'{source}: too many requests (HTTP 429). Wait a few minutes and try again; workbook was not touched.'
    return f'{source}: request failed after bounded retries (HTTP {status}). Check connection and credentials; workbook was not touched.'


def request_count(start_ym, end_ym):
    """Requests build_rows makes: 5 StatCan vectors in 120-month chunks, plus 13 FRED series."""
    months = len(list(month_range(start_ym, end_ym)))
    return 5 * math.ceil(months / 120) + len(FRED_MONTHLY_SERIES) + len(FRED_DAILY_EOM_SERIES)


def numeric(value):
    if isinstance(value, bool):
        raise ValueError
    result = float(value)
    if not math.isfinite(result):
        raise ValueError
    return result


def reduce_daily_eom(observations):
    """Select the latest valid trading date, independent of response ordering."""
    seen, latest = set(), {}
    for d, value in observations:
        if type(d) is not date or d in seen:
            raise ValueError('Invalid or duplicate daily observation date.')
        seen.add(d)
        if value is None:
            continue
        value = numeric(value)
        ym = d.isoformat()[:7]
        if ym not in latest or d > latest[ym][0]:
            latest[ym] = (d, value)
    return {ym: value for ym, (_, value) in latest.items()}


def last_expected_day(series_id, ym):
    """The last calendar day of a month, or its last weekday for a series without weekends."""
    last = last_day_of_month(ym_to_date(ym))
    return last if series_id in FRED_SEVEN_DAY_SERIES else last - timedelta(days=max(0, last.weekday() - 4))


def closed_at_month_end(day):
    """Whether the last weekday of a month is a US market holiday. Only two can be: Good Friday and
    Memorial Day (the last Monday of May). In FRED's histories since 1976 no other is without a value."""
    return day == easter(day.year) - timedelta(days=2) or (day.month, day.day, day.weekday()) == (5, 31, 0)


def month_end_values(observations, series_id, end_ym):
    """Daily observations -> the month-end values up to `end_ym` that are final.

    A month's end is known only once its last expected day has a value, however long ago the month
    ended. A '.' is no proof: it stands for a day that is not published yet, for one the source
    lacks and for a holiday. A value of the next month says that the source has moved on, not
    what the last day was. So a missing last day is explained by one thing only: the day is a US
    market holiday, the trading day before it has a value and a later value exists.
    """
    values = reduce_daily_eom(observations)
    latest = {}
    for d in sorted(d for d, value in observations if value is not None):
        latest[d.isoformat()[:7]] = newest = d
    ends = MonthEnds()
    for ym, value in sorted(values.items()):
        if ym > end_ym:
            continue
        end = last_expected_day(series_id, ym)
        moved_on = newest > end
        holiday = series_id not in FRED_SEVEN_DAY_SERIES and closed_at_month_end(end)
        before = end - timedelta(days=3 if end.weekday() == 0 else 1)
        if latest[ym] >= end or (moved_on and holiday and latest[ym] == before):
            ends[ym] = value
        elif moved_on:
            ends.missing.append(ym)
        else:
            ends.pending = ym
    return ends


def parse_yahoo_daily(payload, start, end):
    """Raw daily Close only; exchange-local dates, including pre-1970 Windows."""
    try:
        chart = payload['chart']
        if chart['error'] is not None or not isinstance(chart['result'], list) or len(chart['result']) != 1:
            raise ValueError
        result = chart['result'][0]
        meta = result['meta']
        if meta['symbol'] != '^GSPC' or meta['exchangeTimezoneName'] != 'America/New_York' or meta['dataGranularity'] != '1d':
            raise ValueError
        exchange_tz = gettz(meta['exchangeTimezoneName'])
        quotes = result['indicators']['quote']
        if exchange_tz is None or not isinstance(quotes, list) or len(quotes) != 1:
            raise ValueError
        stamps, closes = result['timestamp'], quotes[0]['close']
        if not isinstance(stamps, list) or not isinstance(closes, list) or len(stamps) != len(closes) or not stamps:
            raise ValueError
        seen, daily = set(), []
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        for stamp, close in zip(stamps, closes):
            if type(stamp) is not int:
                raise ValueError
            d = (epoch + timedelta(seconds=stamp)).astimezone(exchange_tz).date()
            if d in seen or not start <= d <= end:
                raise ValueError
            seen.add(d)
            if close is None:
                continue
            if type(close) not in (int, float) or not math.isfinite(close) or close <= 0:
                raise ValueError
            daily.append((d, float(close)))
        if not daily:
            raise ValueError
        return daily
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        raise SourceError(YAHOO_ERROR) from None


def fetch_yahoo_sp500(start_ym, end_ym):
    start, end = ym_to_date(start_ym), last_day_of_month(ym_to_date(end_ym))
    # Local-midnight bounds match Yahoo's exchange-local daily timestamps.
    exchange_tz = gettz('America/New_York')
    if exchange_tz is None:
        raise SourceError(YAHOO_ERROR)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    def seconds(d):
        local = datetime(d.year, d.month, d.day, tzinfo=exchange_tz)
        return int((local.astimezone(timezone.utc) - epoch).total_seconds())
    params = {'period1': seconds(start), 'period2': seconds(end + timedelta(days=1)), 'interval': '1d'}
    try:
        payload = request_json(YAHOO_CHART_URL, params, 'Yahoo', headers={
            'User-Agent': f'CPI-Webscraper/{VERSION}', 'Accept': 'application/json'})
        return reduce_daily_eom(parse_yahoo_daily(payload, start, end))
    except SourceError:
        raise SourceError(YAHOO_ERROR) from None


def validate_sp500_overlap(fred, yahoo, months):
    if not 3 <= len(months) <= 6 or len(set(months)) != len(months):
        raise SourceError(YAHOO_ERROR)
    for month in months:
        if month not in fred or month not in yahoo:
            raise SourceError(YAHOO_ERROR)
        a, b = fred[month], yahoo[month]
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in (a,b)) or abs(a-b) > SP500_ABSOLUTE_TOLERANCE:
            raise SourceError(YAHOO_ERROR)


def merge_sp500_history(fred, yahoo, start_ym, end_ym):
    # Only genuine observations fill missing months. FRED always takes precedence.
    return {**{m: v for m, v in yahoo.items() if start_ym <= m <= end_ym}, **fred}


def fetch_sp500(start_ym, end_ym, api_key, add_missing_data=False, today=None):
    fred = fetch_fred_daily_eom('SP500', start_ym, end_ym, api_key)
    if not add_missing_data:
        return fred
    today = today or eastern_today()
    this_month = current_month(today)
    reference = dict(fred)
    completed = sorted(m for m in reference if m < this_month)
    if len(completed) < 3:
        # Historical-only/single-month runs still need an observed FRED boundary
        # and enough completed overlap months to authenticate the cash-index scale.
        previous = (today.replace(day=1) - timedelta(days=1)).isoformat()[:7]
        reference = {**fetch_fred_daily_eom('SP500', MIN_YM, previous, api_key), **fred}
        completed = sorted(m for m in reference if m < this_month)
    if len(completed) < 3:
        raise SourceError(YAHOO_ERROR)
    boundary = min(reference)  # Actual returned FRED window; never a fixed year.
    sample = completed[:6]
    yahoo = fetch_yahoo_sp500(min(start_ym, boundary), max(end_ym, sample[-1]))
    validate_sp500_overlap(reference, yahoo, sample)
    # A month whose end FRED has not published, or lacks, is not a gap to fill: it stays blank and is named.
    pending, missing = getattr(fred, 'pending', None), getattr(fred, 'missing', [])
    return MonthEnds(merge_sp500_history(fred, {m: v for m, v in yahoo.items() if m != pending and m not in missing}, start_ym, end_ym), pending, missing)


def fetch_statcan_vector_range(vector_id, start_ym, end_ym, max_retries=3):
    months = list(month_range(start_ym, end_ym))
    out = {}
    for offset in range(0, len(months), 120):
        chunk = months[offset:offset+120]
        obj = request_json(STATCAN_WDS_BASE + '/getDataFromVectorByReferencePeriodRange', {
            'vectorIds':str(vector_id), 'startRefPeriod':chunk[0]+'-01',
            'endReferencePeriod':chunk[-1]+'-01'}, 'Statistics Canada', max_retries)
        try:
            if not isinstance(obj, list) or len(obj) != 1 or obj[0]['status'] != 'SUCCESS':
                raise ValueError
            data = obj[0]['object']
            if data['responseStatusCode'] != 0 or str(data['vectorId']) != str(vector_id) or not isinstance(data['vectorDataPoint'], list):
                raise ValueError
            for point in data['vectorDataPoint']:
                d = date.fromisoformat(point['refPer'])
                ym = d.isoformat()[:7]
                if d.day != 1 or ym not in chunk or ym in out:
                    raise ValueError
                value = point['value']
                out[ym] = None if value is None else numeric(value)
        except (ValueError, TypeError, KeyError, IndexError):
            raise SourceError('Statistics Canada: malformed or unsuccessful vector response; workbook was not touched.') from None
    return {k:v for k,v in out.items() if v is not None}


def fetch_all_statcan(start_ym, end_ym):
    return {key:fetch_statcan_vector_range(vector,start_ym,end_ym) for key,vector in STATCAN_VECTORS.items()}


def fetch_fred(series_id, start_ym, end_ym, api_key, daily=False, max_retries=3):
    if not api_key.strip():
        raise ValueError('Please enter your FRED API key.')
    start, end = ym_to_date(start_ym), last_day_of_month(ym_to_date(end_ym))
    if daily:
        end += timedelta(days=DAYS_PAST_THE_MONTH)
    params = {'series_id':series_id, 'api_key':api_key, 'file_type':'json',
              'observation_start':start.isoformat(), 'observation_end':end.isoformat(),
              'limit':100000, 'sort_order':'asc'}
    # Native monthly series need no frequency conversion. Daily series are reduced locally.
    payload = request_json(FRED_OBS_URL, params, 'FRED ' + series_id, max_retries)
    try:
        observations = payload['observations']
        if not isinstance(observations, list) or type(payload['count']) is not int or payload['count'] != len(observations):
            raise ValueError
        seen, daily_values = set(), []
        for obs in observations:
            d = date.fromisoformat(obs['date'])
            if d in seen or not start <= d <= end or (not daily and d.day != 1):
                raise ValueError
            seen.add(d)
            value = obs['value']
            daily_values.append((d, None if value == '.' else numeric(value)))
        return month_end_values(daily_values, series_id, end_ym) if daily else reduce_daily_eom(daily_values)
    except (ValueError, TypeError, KeyError):
        raise SourceError('FRED ' + series_id + ': malformed or incomplete observations; workbook was not touched.') from None


def fetch_fred_monthly(series_id, start_ym, end_ym, api_key, max_retries=3):
    return fetch_fred(series_id,start_ym,end_ym,api_key,False,max_retries)


def fetch_fred_daily_eom(series_id, start_ym, end_ym, api_key, max_retries=3):
    return fetch_fred(series_id,start_ym,end_ym,api_key,True,max_retries)


def established_months(key, start, end, today):
    """(first, last) month of start..end in which a series is certainly published, or None: after
    it began and more than three months ago (release lag). FRED's S&P 500 begins ten years back."""
    lag_boundary = (today.replace(day=1) - relativedelta(months=3)).isoformat()[:7]
    first = EXPECTED_STARTS[key] or (today - relativedelta(years=10, months=-1)).isoformat()[:7]
    start, end = max(start, first), min(end, lag_boundary)
    return (start, end) if start <= end else None


def long_gaps(rows, today=None):
    """[(column id, first month, last month)]: a year or more without a value although the series is
    published. The source answered, but left those months out."""
    today = today or eastern_today()
    months = [row['date'].isoformat()[:7] for row in rows]
    gaps = []
    for key in SUPPORTED_IDS[1:]:
        span = established_months(key, months[0], months[-1], today) if months else None
        if span is None:
            continue
        inside = [(ym, row[key] is None) for ym, row in zip(months, rows) if span[0] <= ym <= span[1]]
        for blank, run in groupby(inside, key=lambda item: item[1]):
            run = [ym for ym, _ in run]
            if blank and len(run) >= LONG_GAP_MONTHS:
                gaps.append((key, run[0], run[-1]))
    return gaps


def gap_note(gaps, headers):
    """What to say about long_gaps; `headers` is {column id: header}."""
    which = '; '.join(f'{headers[key]} for {first} to {last}' for key, first, last in gaps)
    return (f'Missing although the series is published: {which}. The source answered without these months. When months are '
            'merged, values already stored there are kept. Try again later.')


def validate_sources(data, start, end, today=None):
    if set(data) != set(SUPPORTED_IDS[1:]):
        raise SourceError('Incomplete source collection; workbook was not touched.')
    # An empty historical interval after inception is suspicious; allow recent release lag.
    # Uses the same "today" as the range clamp and the unfinished-month blanking.
    today = today or eastern_today()
    for key, observations in data.items():
        if not isinstance(observations, dict):
            raise SourceError('Invalid source collection; workbook was not touched.')
        for ym, value in observations.items():
            ym_to_date(ym)
            if not start <= ym <= end:
                raise SourceError('Source returned dates outside the requested range.')
            numeric(value)
        # A month whose last day alone is missing was answered: it stays blank and is named.
        if not observations and not getattr(observations, 'missing', None) and established_months(key, start, end, today):
            raise SourceError('A required source returned no observations in an established historical interval; workbook was not touched.')


def build_rows(start_ym, end_ym, api_key, add_missing_data=False, progress=None, cancel=None, today=None, pending=None, missing=None):
    """One row per month. Two lists receive (column id, month) of month-end values left blank although
    their month is over: `pending` those whose end is not published yet, `missing` those whose last
    day has no value although later days have one."""
    # One "today" (New York's) for the whole download, so a run that crosses midnight cannot
    # clamp, blank and validate against different months.
    today = today or eastern_today()
    start_ym, end_ym = normalize_range(start_ym,end_ym,today=today)
    if not api_key.strip():
        raise ValueError('Please enter your FRED API key.')
    _HOOKS.update(progress=progress, cancel=cancel, done=0, total=request_count(start_ym, end_ym))
    try:
        data = fetch_all_statcan(start_ym,end_ym)
        data.update({key:fetch_fred_monthly(sid,start_ym,end_ym,api_key) for key,sid in FRED_MONTHLY_SERIES.items()})
        data.update({key:fetch_fred_daily_eom(sid,start_ym,end_ym,api_key) for key,sid in FRED_DAILY_EOM_SERIES.items() if key != 'us_sp500_eom'})
        data['us_sp500_eom'] = fetch_sp500(start_ym, end_ym, api_key, add_missing_data, today)
    finally:
        _HOOKS.update(progress=None, cancel=None)
    unfinished = current_month(today)
    for key in FRED_DAILY_EOM_SERIES:
        data[key].pop(unfinished, None)
        waiting = getattr(data[key], 'pending', None)
        if pending is not None and waiting is not None and waiting != unfinished:
            pending.append((key, waiting))
        if missing is not None:
            missing.extend((key, ym) for ym in getattr(data[key], 'missing', []))
    validate_sources(data,start_ym,end_ym,today)
    return [{'date':ym_to_date(ym), **{key:data[key].get(ym) for key in SUPPORTED_IDS[1:]}} for ym in month_range(start_ym,end_ym)]
