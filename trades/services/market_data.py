import csv
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal, InvalidOperation
import io
import re
from typing import Optional
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
import requests

from ..models import BacktestCandle, BacktestDataset

NY_TZ = ZoneInfo('America/New_York')

TIMEFRAME_SECONDS = {
    '1min': 60,
    '5min': 300,
    '15min': 900,
    '30min': 1800,
    '1h': 3600,
    '4h': 14400,
    '1day': 86400,
    '1week': 604800,
}

TWELVE_DATA_INTERVALS = {
    '1min': '1min',
    '5min': '5min',
    '15min': '15min',
    '30min': '30min',
    '1h': '1h',
    '4h': '4h',
    '1day': '1day',
    '1week': '1week',
}

BINANCE_INTERVALS = {
    '1min': '1m',
    '5min': '5m',
    '15min': '15m',
    '30min': '30m',
    '1h': '1h',
    '4h': '4h',
    '1day': '1d',
    '1week': '1w',
}

KNOWN_FIAT_OR_METAL = (
    'USD', 'EUR', 'GBP', 'JPY', 'AUD', 'NZD', 'CAD', 'CHF',
    'XAU', 'XAG', 'XPT', 'XPD',
    'MXN', 'ZAR', 'SGD', 'HKD', 'NOK', 'SEK', 'PLN', 'TRY', 'CNH', 'DKK', 'HUF', 'CZK', 'THB',
)
CRYPTO_QUOTES = ('USDT', 'USDC', 'BUSD', 'FDUSD')
CRYPTO_BASES = ('BTC', 'ETH', 'SOL', 'XRP', 'BNB', 'ADA', 'DOG', 'DOGE', 'DOT', 'AVAX', 'LTC', 'BCH', 'LINK', 'MATIC', 'SUI')


def is_fx_or_metal_symbol(symbol: str, provider: str = '') -> bool:
    """Return True for spot FX and precious-metal pairs (e.g. EUR/USD, XAU/USD, GBPJPY).

    Crypto pairs (24/7) and equities/ETFs return False so their session schedules remain intact.
    """
    prov = (provider or '').upper().strip()
    if prov in ('BINANCE', 'BINANCE_VISION'):
        return False
    compact = (symbol or '').upper().strip().replace(' ', '').replace('/', '').replace('-', '').replace('_', '')
    if not compact:
        return False
    if any(compact.endswith(q) and len(compact) > len(q) for q in CRYPTO_QUOTES):
        return False
    if len(compact) == 6 and compact[:3] in KNOWN_FIAT_OR_METAL and compact[3:] in KNOWN_FIAT_OR_METAL:
        return True
    if compact.endswith('USD') and compact[:-3] in CRYPTO_BASES:
        return False
    return False


def is_fx_market_open(unix_ts: int) -> bool:
    """Return True when global spot FX (OANDA / NY-close schedule) is open.

    Closed: Friday 17:00 America/New_York through Sunday 17:00 America/New_York,
    plus Christmas (Dec 24 17:00 ET – Dec 25 17:00 ET) and New Year (Dec 31 17:00 ET – Jan 1 17:00 ET).
    """
    dt_ny = datetime.fromtimestamp(int(unix_ts), tz=NY_TZ)
    wd = dt_ny.weekday()
    hr = dt_ny.hour
    if wd == 5:
        return False
    if wd == 4 and hr >= 17:
        return False
    if wd == 6 and hr < 17:
        return False
    if (dt_ny.month == 12 and dt_ny.day == 24 and hr >= 17) or (dt_ny.month == 12 and dt_ny.day == 25 and hr < 17):
        return False
    if (dt_ny.month == 12 and dt_ny.day == 31 and hr >= 17) or (dt_ny.month == 1 and dt_ny.day == 1 and hr < 17):
        return False
    return True


def filter_fx_market_hours(candles: list[dict], symbol: str, provider: str = '') -> list[dict]:
    """Strip off-hours weekend/holiday indicative quotes from spot FX and metal candles."""
    if not candles or not is_fx_or_metal_symbol(symbol, provider):
        return candles
    return [c for c in candles if is_fx_market_open(int(c['time']))]


def session_bucket_start(unix_ts: int, timeframe: str, symbol: str = '', provider: str = '') -> int:
    """Return canonical bucket open timestamp (UTC epoch seconds).

    Spot FX/metals align 4h/1day/1week buckets to 17:00 America/New_York (OANDA / TradingView NY close,
    yielding 5 daily bars per week). Crypto and other instruments align to 00:00 UTC (Monday for 1week).
    """
    tf = normalize_timeframe(timeframe)
    ts = int(unix_ts)
    tf_sec = TIMEFRAME_SECONDS.get(tf, 900)
    if not is_fx_or_metal_symbol(symbol, provider) or tf_sec <= 3600:
        if tf == '1week':
            return ((ts + 259200) // 604800) * 604800 - 259200
        return (ts // tf_sec) * tf_sec

    dt_ny = datetime.fromtimestamp(ts, tz=NY_TZ)
    # Shift by +7h so 17:00 America/New_York maps to 00:00 of the trading session date
    shifted = datetime(dt_ny.year, dt_ny.month, dt_ny.day, dt_ny.hour, dt_ny.minute, dt_ny.second) + timedelta(hours=7)
    if tf == '4h':
        b_shift = datetime(shifted.year, shifted.month, shifted.day, (shifted.hour // 4) * 4)
    elif tf == '1day':
        b_shift = datetime(shifted.year, shifted.month, shifted.day)
    elif tf == '1week':
        mon = shifted - timedelta(days=shifted.weekday())
        b_shift = datetime(mon.year, mon.month, mon.day)
    else:
        return (ts // tf_sec) * tf_sec
    return int((b_shift - timedelta(hours=7)).replace(tzinfo=NY_TZ).timestamp())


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
        '1w': '1week', 'w1': '1week', 'w': '1week', '1week': '1week',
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

    for fmt in (
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%d',
        '%Y.%m.%d %H:%M:%S',
        '%Y.%m.%d %H:%M',
        '%d.%m.%Y %H:%M:%S.%f',
        '%d.%m.%Y %H:%M:%S',
        '%Y%m%d %H%M%S',
        '%Y%m%d %H%M',
    ):
        try:
            dt = datetime.strptime(txt, fmt).replace(tzinfo=dt_timezone.utc)
            return int(dt.timestamp())
        except ValueError:
            continue
    return None


def _parse_ny_to_unix(value: str) -> Optional[int]:
    """Parse a naive America/New_York timestamp (handles EST/EDT DST automatically) into UTC epoch seconds."""
    ts_as_utc = _parse_iso_to_unix(value)
    if ts_as_utc is None:
        return None
    dt_naive = datetime.fromtimestamp(ts_as_utc, tz=dt_timezone.utc).replace(tzinfo=None)
    return int(dt_naive.replace(tzinfo=NY_TZ).timestamp())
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
    candles = filter_fx_market_hours(candles, td_symbol, 'TWELVE_DATA')
    if not candles:
        raise MarketDataError(f'No market-session candles returned by Twelve Data for {td_symbol} ({tf}).')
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


SYMBOL_CATEGORIES = (
    {'key': 'all', 'label': 'All'},
    {'key': 'fx_majors', 'label': 'FX Majors'},
    {'key': 'fx_crosses', 'label': 'FX Crosses'},
    {'key': 'fx_exotics', 'label': 'FX Exotics'},
    {'key': 'metals', 'label': 'Metals'},
    {'key': 'indices', 'label': 'Indices'},
    {'key': 'energy', 'label': 'Energy'},
    {'key': 'crypto', 'label': 'Crypto'},
    {'key': 'stocks', 'label': 'Stocks / ETFs'},
)


def _fx_pair_item(raw6: str, name: str, category: str) -> dict:
    return {
        'symbol': f'{raw6[:3]}/{raw6[3:]}',
        'instrument_name': name,
        'instrument_type': category.replace('_', ' ').title(),
        'category': category,
        'provider': 'EXNESS',
    }


def _build_verified_catalog() -> list[dict]:
    items: list[dict] = []
    # All 28 G8 FX pairs (verified HTTP 200 on Exness tick archive)
    majors = [
        ('EURUSD', 'Euro / US Dollar'),
        ('GBPUSD', 'British Pound / US Dollar'),
        ('USDJPY', 'US Dollar / Japanese Yen'),
        ('USDCHF', 'US Dollar / Swiss Franc'),
        ('AUDUSD', 'Australian Dollar / US Dollar'),
        ('USDCAD', 'US Dollar / Canadian Dollar'),
        ('NZDUSD', 'New Zealand Dollar / US Dollar'),
    ]
    crosses = [
        ('EURGBP', 'Euro / British Pound'), ('EURAUD', 'Euro / Australian Dollar'),
        ('EURNZD', 'Euro / New Zealand Dollar'), ('EURCAD', 'Euro / Canadian Dollar'),
        ('EURCHF', 'Euro / Swiss Franc'), ('EURJPY', 'Euro / Japanese Yen'),
        ('GBPAUD', 'British Pound / Australian Dollar'), ('GBPNZD', 'British Pound / New Zealand Dollar'),
        ('GBPCAD', 'British Pound / Canadian Dollar'), ('GBPCHF', 'British Pound / Swiss Franc'),
        ('GBPJPY', 'British Pound / Japanese Yen'), ('AUDNZD', 'Australian Dollar / New Zealand Dollar'),
        ('AUDCAD', 'Australian Dollar / Canadian Dollar'), ('AUDCHF', 'Australian Dollar / Swiss Franc'),
        ('AUDJPY', 'Australian Dollar / Japanese Yen'), ('NZDCAD', 'New Zealand Dollar / Canadian Dollar'),
        ('NZDCHF', 'New Zealand Dollar / Swiss Franc'), ('NZDJPY', 'New Zealand Dollar / Japanese Yen'),
        ('CADCHF', 'Canadian Dollar / Swiss Franc'), ('CADJPY', 'Canadian Dollar / Japanese Yen'),
        ('CHFJPY', 'Swiss Franc / Japanese Yen'),
    ]
    exotics = [
        ('USDMXN', 'US Dollar / Mexican Peso'), ('USDZAR', 'US Dollar / South African Rand'),
        ('USDSGD', 'US Dollar / Singapore Dollar'), ('USDHKD', 'US Dollar / Hong Kong Dollar'),
        ('USDNOK', 'US Dollar / Norwegian Krone'), ('USDSEK', 'US Dollar / Swedish Krona'),
        ('USDPLN', 'US Dollar / Polish Zloty'), ('USDTRY', 'US Dollar / Turkish Lira'),
        ('USDCNH', 'US Dollar / Offshore Chinese Yuan'), ('USDDKK', 'US Dollar / Danish Krone'),
        ('USDHUF', 'US Dollar / Hungarian Forint'), ('USDCZK', 'US Dollar / Czech Koruna'),
        ('USDTHB', 'US Dollar / Thai Baht'),
        ('EURSEK', 'Euro / Swedish Krona'), ('EURNOK', 'Euro / Norwegian Krone'),
        ('EURPLN', 'Euro / Polish Zloty'), ('EURTRY', 'Euro / Turkish Lira'),
        ('EURZAR', 'Euro / South African Rand'), ('EURSGD', 'Euro / Singapore Dollar'),
        ('EURMXN', 'Euro / Mexican Peso'), ('EURHKD', 'Euro / Hong Kong Dollar'),
        ('EURDKK', 'Euro / Danish Krone'), ('EURHUF', 'Euro / Hungarian Forint'),
        ('EURCZK', 'Euro / Czech Koruna'),
        ('GBPSEK', 'British Pound / Swedish Krona'), ('GBPNOK', 'British Pound / Norwegian Krone'),
        ('GBPSGD', 'British Pound / Singapore Dollar'), ('GBPZAR', 'British Pound / South African Rand'),
        ('GBPPLN', 'British Pound / Polish Zloty'), ('GBPTRY', 'British Pound / Turkish Lira'),
        ('GBPMXN', 'British Pound / Mexican Peso'),
        ('AUDSGD', 'Australian Dollar / Singapore Dollar'), ('NZDSGD', 'New Zealand Dollar / Singapore Dollar'),
        ('CHFSGD', 'Swiss Franc / Singapore Dollar'),
        ('SGDJPY', 'Singapore Dollar / Japanese Yen'), ('ZARJPY', 'South African Rand / Japanese Yen'),
        ('MXNJPY', 'Mexican Peso / Japanese Yen'), ('TRYJPY', 'Turkish Lira / Japanese Yen'),
        ('NOKJPY', 'Norwegian Krone / Japanese Yen'), ('SEKJPY', 'Swedish Krona / Japanese Yen'),
    ]
    metals = [
        ('XAUUSD', 'Gold / US Dollar'), ('XAGUSD', 'Silver / US Dollar'),
        ('XPTUSD', 'Platinum / US Dollar'), ('XPDUSD', 'Palladium / US Dollar'),
        ('XAUEUR', 'Gold / Euro'), ('XAUGBP', 'Gold / British Pound'),
        ('XAUAUD', 'Gold / Australian Dollar'), ('XAGEUR', 'Silver / Euro'),
    ]
    indices = [
        ('NAS100', 'Nasdaq 100 Index (USTEC)', 'USTEC'),
        ('US30', 'Dow Jones 30 Index', 'US30'),
        ('SPX500', 'S&P 500 Index (US500)', 'US500'),
        ('DE30', 'Germany DAX Index (DE40/GER40)', 'DE30'),
        ('UK100', 'UK FTSE 100 Index', 'UK100'),
        ('FR40', 'France CAC 40 Index', 'FR40'),
        ('JP225', 'Japan Nikkei 225 Index', 'JP225'),
        ('HK50', 'Hong Kong Hang Seng 50', 'HK50'),
        ('AUS200', 'Australia ASX 200 Index', 'AUS200'),
        ('STOXX50', 'Euro Stoxx 50 Index', 'STOXX50'),
        ('DXY', 'US Dollar Index', 'DXY'),
    ]
    energy = [
        ('USOIL', 'WTI Crude Oil', 'WTI'),
        ('UKOIL', 'Brent Crude Oil', 'BRENT'),
        ('XNGUSD', 'Natural Gas / US Dollar', 'NATGAS'),
    ]
    exness_crypto = [
        ('BTC/USD', 'Bitcoin / US Dollar (Exness)'),
        ('ETH/USD', 'Ethereum / US Dollar (Exness)'),
        ('LTC/USD', 'Litecoin / US Dollar (Exness)'),
        ('XRP/USD', 'Ripple / US Dollar (Exness)'),
        ('BCH/USD', 'Bitcoin Cash / US Dollar (Exness)'),
        ('SOL/USD', 'Solana / US Dollar (Exness)'),
        ('BNB/USD', 'BNB / US Dollar (Exness)'),
    ]
    binance_core = [
        ('BTCUSDT', 'Bitcoin / Tether (Binance Vision)'),
        ('ETHUSDT', 'Ethereum / Tether (Binance Vision)'),
        ('SOLUSDT', 'Solana / Tether (Binance Vision)'),
        ('XRPUSDT', 'Ripple / Tether (Binance Vision)'),
        ('BNBUSDT', 'BNB / Tether (Binance Vision)'),
        ('ADAUSDT', 'Cardano / Tether (Binance Vision)'),
        ('DOGEUSDT', 'Dogecoin / Tether (Binance Vision)'),
        ('AVAXUSDT', 'Avalanche / Tether (Binance Vision)'),
        ('LINKUSDT', 'Chainlink / Tether (Binance Vision)'),
        ('DOTUSDT', 'Polkadot / Tether (Binance Vision)'),
        ('LTCUSDT', 'Litecoin / Tether (Binance Vision)'),
        ('SUIUSDT', 'Sui / Tether (Binance Vision)'),
    ]
    stocks = [
        ('SPY', 'SPDR S&P 500 ETF Trust', 'ETF'),
        ('QQQ', 'Invesco QQQ Trust (Nasdaq-100)', 'ETF'),
        ('DIA', 'SPDR Dow Jones ETF', 'ETF'),
        ('IWM', 'iShares Russell 2000 ETF', 'ETF'),
        ('AAPL', 'Apple Inc.', 'Stock'),
        ('MSFT', 'Microsoft Corporation', 'Stock'),
        ('NVDA', 'NVIDIA Corporation', 'Stock'),
        ('TSLA', 'Tesla Inc.', 'Stock'),
        ('AMZN', 'Amazon.com Inc.', 'Stock'),
        ('GOOGL', 'Alphabet Inc.', 'Stock'),
        ('META', 'Meta Platforms Inc.', 'Stock'),
    ]

    for sym, name in majors:
        items.append(_fx_pair_item(sym, name, 'fx_majors'))
    for sym, name in crosses:
        items.append(_fx_pair_item(sym, name, 'fx_crosses'))
    for sym, name in exotics:
        items.append(_fx_pair_item(sym, name, 'fx_exotics'))
    for sym, name in metals:
        items.append(_fx_pair_item(sym, name, 'metals'))
    for sym, name, alias in indices:
        items.append({'symbol': sym, 'instrument_name': name, 'instrument_type': 'Index', 'category': 'indices', 'exchange': alias, 'provider': 'EXNESS'})
    for sym, name, alias in energy:
        items.append({'symbol': sym, 'instrument_name': name, 'instrument_type': 'Energy', 'category': 'energy', 'exchange': alias, 'provider': 'EXNESS'})
    for sym, name in exness_crypto:
        items.append({'symbol': sym, 'instrument_name': name, 'instrument_type': 'Crypto', 'category': 'crypto', 'provider': 'EXNESS'})
    for sym, name in binance_core:
        items.append({'symbol': sym, 'instrument_name': name, 'instrument_type': 'Crypto', 'category': 'crypto', 'provider': 'BINANCE'})
    for sym, name, itype in stocks:
        items.append({'symbol': sym, 'instrument_name': name, 'instrument_type': itype, 'category': 'stocks', 'provider': 'TWELVE_DATA'})
    return items


VERIFIED_SYMBOL_CATALOG = _build_verified_catalog()


def _get_binance_spot_usdt_symbols(fetch_live: bool = True) -> list[str]:
    cache_key = 'edgeforge:binance_spot_usdt_pairs:v1'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    if not fetch_live:
        return []
    base_url = getattr(settings, 'BINANCE_BASE_URL', 'https://api.binance.com').rstrip('/')
    try:
        resp = requests.get(f'{base_url}/api/v3/exchangeInfo', params={'permissions': 'SPOT'}, timeout=5)
        if resp.status_code != 200:
            return []
        symbols = sorted(
            s['symbol']
            for s in (resp.json().get('symbols') or [])
            if s.get('status') == 'TRADING' and s.get('quoteAsset') == 'USDT'
        )
        if symbols:
            cache.set(cache_key, symbols, timeout=86400)
        return symbols
    except (requests.RequestException, ValueError):
        return []


def search_symbols(query: str, category: str = 'all', fetch_live: bool = False) -> list[dict]:
    """Return verified Exness (97 pairs), live Binance spot USDT (500+), and Twelve Data stocks/ETFs."""
    q = (query or '').strip()
    cat = (category or 'all').strip().lower()
    if cat == '':
        cat = 'all'

    results: list[dict] = list(VERIFIED_SYMBOL_CATALOG)
    seen = {r['symbol'].upper().replace('/', '') for r in results}

    # Append all live Binance spot USDT pairs (cached 24h) when browsing All or Crypto
    if cat in ('all', 'crypto'):
        for bn_sym in _get_binance_spot_usdt_symbols(fetch_live=fetch_live):
            key = bn_sym.upper()
            if key in seen:
                continue
            base = bn_sym[:-4] if bn_sym.endswith('USDT') else bn_sym
            results.append({
                'symbol': bn_sym,
                'instrument_name': f'{base} / Tether (Binance Vision)',
                'instrument_type': 'Crypto',
                'category': 'crypto',
                'provider': 'BINANCE',
            })
            seen.add(key)

    # Filter by category
    if cat != 'all':
        results = [r for r in results if r.get('category') == cat]

    if not q:
        return results

    q_low = q.lower().replace('/', '').replace('-', '').replace(' ', '')
    filtered = [
        r for r in results
        if q_low in r['symbol'].lower().replace('/', '')
        or q_low in (r.get('instrument_name') or '').lower().replace('/', '').replace(' ', '')
        or q_low in (r.get('exchange') or '').lower()
    ]

    # When querying stocks/ETFs with Twelve Data configured, augment with live Twelve Data symbol search
    api_key = getattr(settings, 'TWELVE_DATA_API_KEY', '').strip()
    if fetch_live and api_key and cat in ('all', 'stocks'):
        base_url = getattr(settings, 'TWELVE_DATA_BASE_URL', 'https://api.twelvedata.com').rstrip('/')
        existing = {r['symbol'].upper().replace('/', '') for r in filtered}
        try:
            resp = requests.get(f'{base_url}/symbol_search', params={'symbol': q, 'outputsize': 15, 'apikey': api_key}, timeout=6)
            if resp.status_code == 200:
                for row in (resp.json().get('data') or [])[:15]:
                    sym = row.get('symbol')
                    if not sym:
                        continue
                    norm = sym.upper().replace('/', '')
                    if norm in existing:
                        continue
                    itype = row.get('instrument_type') or ''
                    filtered.append({
                        'symbol': sym,
                        'instrument_name': row.get('instrument_name') or '',
                        'instrument_type': itype,
                        'category': 'stocks',
                        'exchange': row.get('exchange') or '',
                        'provider': 'TWELVE_DATA',
                    })
                    existing.add(norm)
        except (requests.RequestException, ValueError):
            pass

    return filtered[:200]


def parse_ohlc_csv(content: str) -> list[dict]:
    """Parse TradingView, generic CSV, Dukascopy CSV, HistData Generic ASCII, or MT4/MT5 OHLC text."""
    raw = (content or '').strip().lstrip('\ufeff')
    if not raw:
        raise MarketDataError('CSV content is empty.')

    first_line = raw.splitlines()[0].strip()
    if '\t' in first_line:
        delim = '\t'
    elif first_line.count(';') > first_line.count(','):
        delim = ';'
    else:
        delim = ','

    first_cells = [c.strip() for c in first_line.split(delim)]
    has_header = any(re.search(r'[a-zA-Z]', cell) for cell in first_cells)
    candles_by_time: dict[int, dict] = {}

    if not has_header:
        # Headerless HistData Generic ASCII (`YYYYMMDD HHMMSS;O;H;L;C;V`) or MT4/MT5 (`YYYY.MM.DD,HH:MM,O,H,L,C,V`).
        # HistData FX files follow America/New_York 17:00 session open/close year-round (EST in winter, EDT in summer).
        reader = csv.reader(io.StringIO(raw), delimiter=delim)
        for cells in reader:
            row = [c.strip() for c in cells]
            if len(row) >= 7 and re.fullmatch(r'\d{4}[.\-/]\d{2}[.\-/]\d{2}', row[0]):
                raw_ts = f'{row[0]} {row[1]}'
                o, h, low, c = _to_dec(row[2]), _to_dec(row[3]), _to_dec(row[4]), _to_dec(row[5])
                vol = _to_dec(row[6] or '0')
                ts = _parse_ny_to_unix(raw_ts)
            elif len(row) >= 5 and re.fullmatch(r'\d{8}\s+\d{4,6}', row[0]):
                o, h, low, c = _to_dec(row[1]), _to_dec(row[2]), _to_dec(row[3]), _to_dec(row[4])
                vol = _to_dec(row[5] if len(row) >= 6 else '0')
                ts = _parse_ny_to_unix(row[0])
            elif len(row) >= 5:
                o, h, low, c = _to_dec(row[1]), _to_dec(row[2]), _to_dec(row[3]), _to_dec(row[4])
                vol = _to_dec(row[5] if len(row) >= 6 else '0')
                ts = _parse_iso_to_unix(row[0])
            else:
                continue
            if ts is None or o <= 0 or h <= 0 or low <= 0 or c <= 0:
                continue
            candles_by_time[ts] = {
                'time': ts,
                'open': o,
                'high': max(h, o, c, low),
                'low': min(low, o, c, h),
                'close': c,
                'volume': max(vol, Decimal('0')),
            }
    else:
        reader = csv.DictReader(io.StringIO(raw), delimiter=delim)
        for row in reader:
            norm = {str(k).strip().lower().strip('<>'): (v or '').strip() for k, v in row.items() if k is not None}
            if 'date' in norm and 'time' in norm and norm['date'] and norm['time']:
                ts = _parse_iso_to_unix(f"{norm['date']} {norm['time']}")
            else:
                raw_ts = (
                    norm.get('time')
                    or norm.get('gmt time')
                    or norm.get('datetime')
                    or norm.get('timestamp')
                    or norm.get('date')
                    or ''
                )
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


def prepend_earlier_candles(session, count: int = 1500, target_timeframe: Optional[str] = None) -> int:
    """Fetch older historical candles before dataset.start_time for any timeframe.

    - For the session's base timeframe, shifts `session.cursor_index` forward by `added` so the replay stays anchored.
    - For a separate MTF timeframe dataset, extends that cached dataset backward without shifting `session.cursor_index`.
    """
    base_dataset = session.dataset
    if base_dataset.provider == 'CSV':
        raise MarketDataError('Upload a larger CSV file to add earlier history to a CSV dataset.')

    base_tf = normalize_timeframe(session.base_timeframe)
    tf = normalize_timeframe(target_timeframe or base_tf)
    is_base = (tf == base_tf)

    if is_base:
        dataset = base_dataset
    else:
        dataset = BacktestDataset.objects.filter(
            user=session.user,
            provider=base_dataset.provider,
            symbol=session.symbol,
            timeframe=tf,
        ).order_by('-candles_count', '-created_at').first()
        if dataset is None:
            # Initialize the MTF dataset up to the current replay candle first
            cutoff_candle = BacktestCandle.objects.filter(dataset=base_dataset).order_by('time')[max(0, int(session.cursor_index)):max(0, int(session.cursor_index)) + 1]
            cutoff_ts = cutoff_candle[0].time if cutoff_candle else base_dataset.end_time
            if not cutoff_ts:
                raise MarketDataError('Dataset has no timestamp anchor.')
            end_dt_str = datetime.fromtimestamp(int(cutoff_ts), tz=dt_timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
            batch = max(250, min(5000, int(count or 1500)))
            if base_dataset.provider == 'BINANCE':
                _, fetched = fetch_binance_candles(session.symbol, tf, limit=batch, end_date=end_dt_str)
            else:
                _, fetched = fetch_twelve_data_candles(session.symbol, tf, outputsize=batch, end_date=end_dt_str)
            dataset = _upsert_mtf_dataset(session.user, base_dataset.provider, session.symbol, tf, fetched)
            return len(fetched) if dataset is not None else 0

    earliest_ts = dataset.start_time
    if not earliest_ts:
        raise MarketDataError('Dataset has no start timestamp.')

    end_dt_str = datetime.fromtimestamp(int(earliest_ts) - 1, tz=dt_timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    batch = max(100, min(5000, int(count or 1500)))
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
            if is_base:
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
        target_size = max(50, min(int(outputsize or 500), 5000))
        # Spot FX feeds drop ~30% weekend/holiday bars after cleaning, so match cache proportionately
        min_cached = int(target_size * 0.65) if is_fx_or_metal_symbol(norm_symbol, resolved_provider) else max(50, target_size - 5)
        cached = BacktestDataset.objects.filter(
            user=user,
            provider=resolved_provider,
            symbol=norm_symbol,
            timeframe=tf,
            candles_count__gte=min_cached,
        ).order_by('-created_at').first()
        if cached is not None:
            return cached, True

    if resolved_provider == 'BINANCE':
        sym, candles = fetch_binance_candles(norm_symbol, tf, limit=outputsize, start_date=start_date, end_date=end_date)
    else:
        sym, candles = fetch_twelve_data_candles(norm_symbol, tf, outputsize=outputsize, start_date=start_date, end_date=end_date)

    return store_dataset_candles(user, resolved_provider, sym, tf, candles), False


def aggregate_candles(
    candles: list[dict],
    target_timeframe: str,
    symbol: str = '',
    provider: str = '',
) -> list[dict]:
    """Aggregate lower-timeframe candles into a higher timeframe aligned to FX NY-close (or UTC for crypto)."""
    tf = normalize_timeframe(target_timeframe)
    if not candles:
        return []

    aggregated: list[dict] = []
    cur_bucket: Optional[int] = None
    cur: Optional[dict] = None
    for c in candles:
        t = int(c['time'])
        b = session_bucket_start(t, tf, symbol=symbol, provider=provider)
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


def _upsert_mtf_dataset(user, provider: str, symbol: str, timeframe: str, candles: list[dict]) -> Optional[BacktestDataset]:
    """Create or extend a user's cached dataset for `(provider, symbol, timeframe)`."""
    if not candles:
        return None
    tf = normalize_timeframe(timeframe)
    with transaction.atomic():
        dataset = BacktestDataset.objects.filter(
            user=user,
            provider=provider,
            symbol=symbol[:32],
            timeframe=tf,
        ).order_by('-candles_count', '-created_at').first()
        if dataset is None:
            return store_dataset_candles(user, provider, symbol, tf, candles, label=f'{symbol} {tf} ({provider} MTF)')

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
                for c in candles
            ],
            batch_size=500,
            ignore_conflicts=True,
        )
        qs = BacktestCandle.objects.filter(dataset=dataset).order_by('time')
        first_c = qs.first()
        last_c = qs.last()
        dataset.start_time = first_c.time if first_c else dataset.start_time
        dataset.end_time = last_c.time if last_c else dataset.end_time
        dataset.candles_count = qs.count()
        dataset.save(update_fields=['start_time', 'end_time', 'candles_count'])
    return dataset


def get_mtf_candles_for_session(
    session,
    target_timeframe: str,
    revealed_base_candles: list[dict],
    allow_fetch: bool = False,
    target_bars: int = 500,
) -> tuple[list[dict], str]:
    """Return full, zero-future-leakage candles for ANY timeframe ending at the current replay bar.

    Returns `(candles, source)` where `source` is one of `'base'`, `'mtf_cache'`, `'mtf_fetched'`, or `'aggregated'`.
    """
    tf = normalize_timeframe(target_timeframe)
    base_tf = normalize_timeframe(session.base_timeframe)
    if not revealed_base_candles:
        return [], 'base'
    if tf == base_tf:
        return revealed_base_candles, 'base'

    provider = session.dataset.provider
    cutoff_ts = int(revealed_base_candles[-1]['time'])
    tf_sec = TIMEFRAME_SECONDS.get(tf, 900)
    base_sec = TIMEFRAME_SECONDS.get(base_tf, 900)

    def _slice_cached() -> list[dict]:
        ds = BacktestDataset.objects.filter(
            user=session.user,
            provider=provider,
            symbol=session.symbol,
            timeframe=tf,
        ).order_by('-candles_count', '-created_at').first()
        if ds is None:
            return []
        rows = BacktestCandle.objects.filter(dataset=ds, time__lte=cutoff_ts).order_by('time')
        return [
            {
                'time': int(c.time),
                'open': float(c.open),
                'high': float(c.high),
                'low': float(c.low),
                'close': float(c.close),
                'volume': float(c.volume),
            }
            for c in rows
        ]

    cached = _slice_cached()
    source = 'mtf_cache'
    max_gap = max(tf_sec, base_sec) * 2
    if is_fx_or_metal_symbol(session.symbol, provider):
        # Allow normal Fri 17:00 ET -> Sun 17:00 ET (~48h) weekend closure without redundant refetches
        max_gap = max(max_gap, 52 * 3600)
    covers_cursor = bool(cached) and (cutoff_ts - cached[-1]['time']) <= max_gap

    if provider != 'CSV' and allow_fetch and (len(cached) < 120 or not covers_cursor):
        end_dt_str = datetime.fromtimestamp(cutoff_ts, tz=dt_timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        try:
            fetch_count = max(250, min(1000, int(target_bars or 500)))
            if provider == 'BINANCE':
                _, fetched = fetch_binance_candles(session.symbol, tf, limit=fetch_count, end_date=end_dt_str)
            else:
                _, fetched = fetch_twelve_data_candles(session.symbol, tf, outputsize=fetch_count, end_date=end_dt_str)
            _upsert_mtf_dataset(session.user, provider, session.symbol, tf, fetched)
            cached = _slice_cached()
            source = 'mtf_fetched'
        except MarketDataError:
            pass

    if cached and len(cached) >= max(5, len(revealed_base_candles) if tf_sec < base_sec else 1):
        # Strictly stitch any newer revealed base bars into higher-TF tail so replay stays live without future leakage
        if tf_sec > base_sec:
            last_cached_ts = cached[-1]['time']
            newer_base = [r for r in revealed_base_candles if int(r['time']) >= last_cached_ts]
            if newer_base:
                tail = aggregate_candles(newer_base, tf, symbol=session.symbol, provider=provider)
                if tail:
                    merged = [c for c in cached if c['time'] < tail[0]['time']]
                    merged.extend(tail)
                    return merged, source
        return cached, source

    if tf_sec > base_sec:
        return aggregate_candles(revealed_base_candles, tf, symbol=session.symbol, provider=provider), 'aggregated'
    return revealed_base_candles, 'base'
