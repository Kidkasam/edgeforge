import csv
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal, InvalidOperation
import io
import re
from typing import Optional

from django.conf import settings
from django.db import transaction
import requests

from ..models import BacktestCandle, BacktestDataset

TIMEFRAME_SECONDS = {
    '1min': 60,
    '5min': 300,
    '15min': 900,
    '30min': 1800,
    '1h': 3600,
    '4h': 14400,
    '1day': 86400,
}

TWELVE_DATA_INTERVALS = {
    '1min': '1min',
    '5min': '5min',
    '15min': '15min',
    '30min': '30min',
    '1h': '1h',
    '4h': '4h',
    '1day': '1day',
}

BINANCE_INTERVALS = {
    '1min': '1m',
    '5min': '5m',
    '15min': '15m',
    '30min': '30m',
    '1h': '1h',
    '4h': '4h',
    '1day': '1d',
}

KNOWN_FIAT_OR_METAL = ('USD', 'EUR', 'GBP', 'JPY', 'AUD', 'NZD', 'CAD', 'CHF', 'XAU', 'XAG', 'XPT', 'XPD')
CRYPTO_QUOTES = ('USDT', 'USDC', 'BUSD', 'FDUSD')


class MarketDataError(Exception):
    """Raised when an upstream market data provider or CSV upload fails."""


def normalize_timeframe(tf: str) -> str:
    cleaned = (tf or '15min').strip().lower()
    aliases = {
        '1m': '1min', 'm1': '1min', '1min': '1min',
        '5m': '5min', 'm5': '5min', '5min': '5min',
        '15m': '15min', 'm15': '15min', '15min': '15min',
        '30m': '30min', 'm30': '30min', '30min': '30min',
        '1h': '1h', '60m': '1h', 'h1': '1h',
        '4h': '4h', '240m': '4h', 'h4': '4h',
        '1d': '1day', 'd1': '1day', 'd': '1day', '1day': '1day',
    }
    return aliases.get(cleaned, '15min')


def detect_provider_for_symbol(symbol: str, requested_provider: str = 'AUTO') -> str:
    req = (requested_provider or 'AUTO').strip().upper()
    if req in ('TWELVE_DATA', 'BINANCE', 'CSV'):
        return req
    raw = (symbol or '').upper().strip().replace(' ', '')
    compact = raw.replace('/', '').replace('-', '')
    if any(compact.endswith(q) and len(compact) > len(q) for q in CRYPTO_QUOTES):
        return 'BINANCE'
    return 'TWELVE_DATA'


def normalize_symbol_for_provider(symbol: str, provider: str) -> str:
    raw = (symbol or '').upper().strip().replace(' ', '')
    if not raw:
        raise MarketDataError('Symbol is required.')

    if provider == 'BINANCE':
        compact = raw.replace('/', '').replace('-', '')
        if compact.endswith('USD') and not compact.endswith('USDT') and compact[:3] in ('BTC', 'ETH', 'SOL', 'XRP', 'BNB', 'ADA', 'DOG', 'DOT', 'AVAX', 'LTC'):
            compact = f'{compact}T'
        return compact

    if provider == 'TWELVE_DATA':
        if '/' in raw:
            return raw
        compact = raw.replace('-', '')
        if len(compact) == 6 and compact[:3] in KNOWN_FIAT_OR_METAL and compact[3:] in KNOWN_FIAT_OR_METAL:
            return f'{compact[:3]}/{compact[3:]}'
        if compact.endswith('USD') and len(compact) in (6, 7):
            return f'{compact[:-3]}/USD'
        return compact

    return raw


def _parse_iso_to_unix(value: str) -> Optional[int]:
    txt = (value or '').strip()
    if not txt:
        return None
    if re.fullmatch(r'-?\d+(\.\d+)?', txt):
        num = float(txt)
        if num > 10_000_000_000:
            num = num / 1000.0
        return int(num)

    normalized = txt.replace('.', '-').replace('/', '-') if re.match(r'^\d{4}\.\d{2}\.\d{2}', txt) else txt
    candidates = [
        normalized.replace('Z', '+00:00'),
        normalized,
    ]
    for cand in candidates:
        try:
            dt = datetime.fromisoformat(cand)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=dt_timezone.utc)
            return int(dt.timestamp())
        except ValueError:
            pass

    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d', '%Y.%m.%d %H:%M:%S', '%Y.%m.%d %H:%M', '%d.%m.%Y %H:%M:%S'):
        try:
            dt = datetime.strptime(txt, fmt).replace(tzinfo=dt_timezone.utc)
            return int(dt.timestamp())
        except ValueError:
            continue
    return None


def _to_dec(val, fallback: Decimal = Decimal('0')) -> Decimal:
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError, TypeError):
        return fallback


def fetch_twelve_data_candles(
    symbol: str,
    timeframe: str = '15min',
    outputsize: int = 500,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> tuple[str, list[dict]]:
    api_key = getattr(settings, 'TWELVE_DATA_API_KEY', '').strip()
    if not api_key:
        raise MarketDataError('TWELVE_DATA_API_KEY is not configured on the server. Add it to .env or upload a CSV.')

    tf = normalize_timeframe(timeframe)
    td_symbol = normalize_symbol_for_provider(symbol, 'TWELVE_DATA')
    base_url = getattr(settings, 'TWELVE_DATA_BASE_URL', 'https://api.twelvedata.com').rstrip('/')

    params: dict = {
        'symbol': td_symbol,
        'interval': TWELVE_DATA_INTERVALS[tf],
        'outputsize': max(50, min(5000, int(outputsize or 500))),
        'timezone': 'UTC',
        'order': 'asc',
        'apikey': api_key,
    }
    if start_date:
        params['start_date'] = start_date
    if end_date:
        params['end_date'] = end_date

    try:
        resp = requests.get(f'{base_url}/time_series', params=params, timeout=20)
        payload = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise MarketDataError(f'Twelve Data request failed: {exc}') from exc

    if resp.status_code != 200 or payload.get('status') == 'error':
        msg = payload.get('message') or f'HTTP {resp.status_code}'
        raise MarketDataError(f'Twelve Data error for {td_symbol}: {msg}')

    values = payload.get('values') or []
    candles: list[dict] = []
    for row in values:
        ts = _parse_iso_to_unix(str(row.get('datetime') or ''))
        if ts is None:
            continue
        candles.append({
            'time': ts,
            'open': _to_dec(row.get('open')),
            'high': _to_dec(row.get('high')),
            'low': _to_dec(row.get('low')),
            'close': _to_dec(row.get('close')),
            'volume': _to_dec(row.get('volume')),
        })
    candles.sort(key=lambda c: c['time'])
    if not candles:
        raise MarketDataError(f'No candles returned by Twelve Data for {td_symbol} ({tf}).')
    return td_symbol, candles


def fetch_binance_candles(
    symbol: str,
    timeframe: str = '15min',
    limit: int = 1000,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> tuple[str, list[dict]]:
    tf = normalize_timeframe(timeframe)
    bn_symbol = normalize_symbol_for_provider(symbol, 'BINANCE')
    base_url = getattr(settings, 'BINANCE_BASE_URL', 'https://api.binance.com').rstrip('/')
    target_total = max(50, min(5000, int(limit or 1000)))
    start_ms = (_parse_iso_to_unix(start_date) * 1000) if start_date and _parse_iso_to_unix(start_date) is not None else None
    end_ms = (_parse_iso_to_unix(end_date) * 1000) if end_date and _parse_iso_to_unix(end_date) is not None else None

    candles_by_time: dict[int, dict] = {}
    cursor_end = end_ms
    try:
        while len(candles_by_time) < target_total:
            batch_size = min(1000, target_total - len(candles_by_time))
            params: dict = {
                'symbol': bn_symbol,
                'interval': BINANCE_INTERVALS[tf],
                'limit': batch_size,
            }
            if start_ms is not None:
                params['startTime'] = start_ms
            if cursor_end is not None:
                params['endTime'] = cursor_end
            resp = requests.get(f'{base_url}/api/v3/klines', params=params, timeout=15)
            payload = resp.json()
            if resp.status_code != 200 or not isinstance(payload, list):
                msg = payload.get('msg') if isinstance(payload, dict) else f'HTTP {resp.status_code}'
                raise MarketDataError(f'Binance error for {bn_symbol}: {msg}')
            if not payload:
                break
            earliest_ms = None
            for k in payload:
                if len(k) < 6:
                    continue
                ms = int(k[0])
                ts = ms // 1000
                earliest_ms = ms if earliest_ms is None else min(earliest_ms, ms)
                candles_by_time[ts] = {
                    'time': ts,
                    'open': _to_dec(k[1]),
                    'high': _to_dec(k[2]),
                    'low': _to_dec(k[3]),
                    'close': _to_dec(k[4]),
                    'volume': _to_dec(k[5]),
                }
            if len(payload) < batch_size or earliest_ms is None:
                break
            cursor_end = earliest_ms - 1
            if start_ms is not None and cursor_end <= start_ms:
                break
    except (requests.RequestException, ValueError) as exc:
        raise MarketDataError(f'Binance request failed: {exc}') from exc

    candles = sorted(candles_by_time.values(), key=lambda c: c['time'])
    if not candles:
        raise MarketDataError(f'No candles returned by Binance for {bn_symbol} ({tf}).')
    return bn_symbol, candles


def search_symbols(query: str) -> list[dict]:
    """Search symbols via Twelve Data when configured, falling back to curated cross-asset list."""
    q = (query or '').strip()
    curated = [
        {'symbol': 'EUR/USD', 'instrument_name': 'Euro / US Dollar', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'GBP/USD', 'instrument_name': 'British Pound / US Dollar', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'USD/JPY', 'instrument_name': 'US Dollar / Japanese Yen', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'GBP/JPY', 'instrument_name': 'British Pound / Japanese Yen', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'EUR/JPY', 'instrument_name': 'Euro / Japanese Yen', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'XAU/USD', 'instrument_name': 'Gold Spot / US Dollar', 'instrument_type': 'Precious Metal', 'provider': 'TWELVE_DATA'},
        {'symbol': 'XAG/USD', 'instrument_name': 'Silver Spot / US Dollar', 'instrument_type': 'Precious Metal', 'provider': 'TWELVE_DATA'},
        {'symbol': 'USD/CAD', 'instrument_name': 'US Dollar / Canadian Dollar', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'AUD/USD', 'instrument_name': 'Australian Dollar / US Dollar', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'NZD/USD', 'instrument_name': 'New Zealand Dollar / US Dollar', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'USD/CHF', 'instrument_name': 'US Dollar / Swiss Franc', 'instrument_type': 'Physical Currency', 'provider': 'TWELVE_DATA'},
        {'symbol': 'SPY', 'instrument_name': 'SPDR S&P 500 ETF Trust', 'instrument_type': 'ETF', 'provider': 'TWELVE_DATA'},
        {'symbol': 'QQQ', 'instrument_name': 'Invesco QQQ Trust (Nasdaq-100)', 'instrument_type': 'ETF', 'provider': 'TWELVE_DATA'},
        {'symbol': 'BTCUSDT', 'instrument_name': 'Bitcoin / Tether (Binance)', 'instrument_type': 'Crypto', 'provider': 'BINANCE'},
        {'symbol': 'ETHUSDT', 'instrument_name': 'Ethereum / Tether (Binance)', 'instrument_type': 'Crypto', 'provider': 'BINANCE'},
        {'symbol': 'SOLUSDT', 'instrument_name': 'Solana / Tether (Binance)', 'instrument_type': 'Crypto', 'provider': 'BINANCE'},
    ]
    if not q:
        return curated

    api_key = getattr(settings, 'TWELVE_DATA_API_KEY', '').strip()
    results: list[dict] = []
    if api_key:
        base_url = getattr(settings, 'TWELVE_DATA_BASE_URL', 'https://api.twelvedata.com').rstrip('/')
        try:
            resp = requests.get(f'{base_url}/symbol_search', params={'symbol': q, 'outputsize': 20, 'apikey': api_key}, timeout=10)
            if resp.status_code == 200:
                for row in (resp.json().get('data') or [])[:20]:
                    sym = row.get('symbol')
                    if not sym:
                        continue
                    results.append({
                        'symbol': sym,
                        'instrument_name': row.get('instrument_name') or '',
                        'instrument_type': row.get('instrument_type') or '',
                        'exchange': row.get('exchange') or '',
                        'provider': 'TWELVE_DATA',
                    })
        except (requests.RequestException, ValueError):
            pass

    q_low = q.lower().replace('/', '')
    seen = {r['symbol'].upper() for r in results}
    for item in curated:
        if (q_low in item['symbol'].lower().replace('/', '') or q_low in item['instrument_name'].lower()) and item['symbol'].upper() not in seen:
            results.append(item)
            seen.add(item['symbol'].upper())
    return results[:25]


def parse_ohlc_csv(content: str) -> list[dict]:
    """Parse TradingView, generic CSV, or MT5 History Center OHLC text."""
    raw = (content or '').strip().lstrip('\ufeff')
    if not raw:
        raise MarketDataError('CSV content is empty.')

    first_line = raw.splitlines()[0]
    if '\t' in first_line:
        delim = '\t'
    elif first_line.count(';') > first_line.count(','):
        delim = ';'
    else:
        delim = ','

    reader = csv.DictReader(io.StringIO(raw), delimiter=delim)
    candles_by_time: dict[int, dict] = {}
    for row in reader:
        norm = {str(k).strip().lower().strip('<>'): (v or '').strip() for k, v in row.items() if k is not None}
        if 'date' in norm and 'time' in norm and norm['date'] and norm['time']:
            ts = _parse_iso_to_unix(f"{norm['date']} {norm['time']}")
        else:
            raw_ts = norm.get('time') or norm.get('datetime') or norm.get('timestamp') or norm.get('date') or ''
            ts = _parse_iso_to_unix(raw_ts)
        if ts is None:
            continue

        o = _to_dec(norm.get('open'))
        h = _to_dec(norm.get('high'))
        low = _to_dec(norm.get('low'))
        c = _to_dec(norm.get('close'))
        vol = _to_dec(norm.get('tickvol') or norm.get('volume') or norm.get('vol') or '0')
        if o <= 0 or h <= 0 or low <= 0 or c <= 0:
            continue

        candles_by_time[ts] = {
            'time': ts,
            'open': o,
            'high': max(h, o, c, low),
            'low': min(low, o, c, h),
            'close': c,
            'volume': max(vol, Decimal('0')),
        }

    candles = sorted(candles_by_time.values(), key=lambda x: x['time'])
    if not candles:
        raise MarketDataError('No valid OHLC candles found in CSV. Expected columns: time/datetime, open, high, low, close.')
    return candles


def store_dataset_candles(
    user,
    provider: str,
    symbol: str,
    timeframe: str,
    candles: list[dict],
    label: str = '',
) -> BacktestDataset:
    if not candles:
        raise MarketDataError('Cannot create a dataset with zero candles.')

    tf = normalize_timeframe(timeframe)
    with transaction.atomic():
        dataset = BacktestDataset.objects.create(
            user=user,
            provider=provider,
            symbol=symbol[:32],
            timeframe=tf,
            label=(label or f'{symbol} {tf} ({provider})')[:120],
            start_time=candles[0]['time'],
            end_time=candles[-1]['time'],
            candles_count=len(candles),
        )
        objs = [
            BacktestCandle(
                dataset=dataset,
                time=int(c['time']),
                open=Decimal(str(c['open'])),
                high=Decimal(str(c['high'])),
                low=Decimal(str(c['low'])),
                close=Decimal(str(c['close'])),
                volume=Decimal(str(c.get('volume') or '0')),
            )
            for c in candles
        ]
        BacktestCandle.objects.bulk_create(objs, batch_size=500, ignore_conflicts=True)
        actual_count = BacktestCandle.objects.filter(dataset=dataset).count()
        if actual_count != dataset.candles_count:
            dataset.candles_count = actual_count
            dataset.save(update_fields=['candles_count'])
    return dataset


def prepend_earlier_candles(session, count: int = 1000) -> int:
    """Fetch older historical candles before dataset.start_time and shift session.cursor_index cleanly."""
    dataset = session.dataset
    if dataset.provider == 'CSV':
        raise MarketDataError('Upload a larger CSV file to add earlier history to a CSV dataset.')
    earliest_ts = dataset.start_time
    if not earliest_ts:
        raise MarketDataError('Dataset has no start timestamp.')

    end_dt_str = datetime.fromtimestamp(int(earliest_ts) - 1, tz=dt_timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    batch = max(100, min(5000, int(count or 1000)))
    if dataset.provider == 'BINANCE':
        _, fetched = fetch_binance_candles(dataset.symbol, dataset.timeframe, limit=batch, end_date=end_dt_str)
    else:
        _, fetched = fetch_twelve_data_candles(dataset.symbol, dataset.timeframe, outputsize=batch, end_date=end_dt_str)

    older = [c for c in fetched if int(c['time']) < int(earliest_ts)]
    if not older:
        return 0

    with transaction.atomic():
        before_count = BacktestCandle.objects.filter(dataset=dataset).count()
        BacktestCandle.objects.bulk_create(
            [
                BacktestCandle(
                    dataset=dataset,
                    time=int(c['time']),
                    open=Decimal(str(c['open'])),
                    high=Decimal(str(c['high'])),
                    low=Decimal(str(c['low'])),
                    close=Decimal(str(c['close'])),
                    volume=Decimal(str(c.get('volume') or '0')),
                )
                for c in older
            ],
            batch_size=500,
            ignore_conflicts=True,
        )
        after_count = BacktestCandle.objects.filter(dataset=dataset).count()
        added = max(0, after_count - before_count)
        if added > 0:
            first_candle = BacktestCandle.objects.filter(dataset=dataset).order_by('time').first()
            dataset.start_time = first_candle.time if first_candle else dataset.start_time
            dataset.candles_count = after_count
            dataset.save(update_fields=['start_time', 'candles_count'])
            session.cursor_index = int(session.cursor_index) + added
            session.save(update_fields=['cursor_index', 'updated_at'])
    return added


def fetch_or_get_dataset(
    user,
    symbol: str,
    timeframe: str = '15min',
    provider: str = 'AUTO',
    outputsize: int = 500,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> tuple[BacktestDataset, bool]:
    """Return `(dataset, from_cache)` reusing an existing identical cached dataset for the user."""
    tf = normalize_timeframe(timeframe)
    resolved_provider = detect_provider_for_symbol(symbol, provider)
    norm_symbol = normalize_symbol_for_provider(symbol, resolved_provider)

    if not start_date and not end_date:
        cached = BacktestDataset.objects.filter(
            user=user,
            provider=resolved_provider,
            symbol=norm_symbol,
            timeframe=tf,
            candles_count__gte=max(50, min(int(outputsize or 500), 5000) - 5),
        ).order_by('-created_at').first()
        if cached is not None:
            return cached, True

    if resolved_provider == 'BINANCE':
        sym, candles = fetch_binance_candles(norm_symbol, tf, limit=outputsize, start_date=start_date, end_date=end_date)
    else:
        sym, candles = fetch_twelve_data_candles(norm_symbol, tf, outputsize=outputsize, start_date=start_date, end_date=end_date)

    return store_dataset_candles(user, resolved_provider, sym, tf, candles), False


def aggregate_candles(candles: list[dict], target_timeframe: str) -> list[dict]:
    """Aggregate lower-timeframe candles into a higher timeframe without refetching."""
    tf = normalize_timeframe(target_timeframe)
    bucket = TIMEFRAME_SECONDS.get(tf, 900)
    if not candles:
        return []

    aggregated: list[dict] = []
    cur_bucket: Optional[int] = None
    cur: Optional[dict] = None
    for c in candles:
        t = int(c['time'])
        b = (t // bucket) * bucket
        if cur_bucket != b:
            if cur is not None:
                aggregated.append(cur)
            cur_bucket = b
            cur = {
                'time': b,
                'open': float(c['open']),
                'high': float(c['high']),
                'low': float(c['low']),
                'close': float(c['close']),
                'volume': float(c.get('volume') or 0),
            }
        else:
            cur['high'] = max(cur['high'], float(c['high']))
            cur['low'] = min(cur['low'], float(c['low']))
            cur['close'] = float(c['close'])
            cur['volume'] += float(c.get('volume') or 0)
    if cur is not None:
        aggregated.append(cur)
    return aggregated
