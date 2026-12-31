from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import csv
from datetime import date, datetime, timedelta, timezone as dt_timezone
import io
import json
import lzma
import os
from pathlib import Path
import struct
import tempfile
import threading
from typing import Optional
from urllib.parse import urlparse
import zipfile

try:
    import fcntl
except ImportError:
    fcntl = None

try:
    import msvcrt
except ImportError:
    msvcrt = None

from django.conf import settings
import requests

from .market_data import (
    CRYPTO_QUOTES,
    KNOWN_FIAT_OR_METAL,
    MarketDataError,
    TIMEFRAME_SECONDS,
    fetch_binance_candles,
    filter_fx_market_hours,
    is_fx_or_metal_symbol,
    normalize_timeframe,
    parse_ohlc_csv,
    session_bucket_start,
)

ARCHIVE_TIMEFRAMES: tuple[str, ...] = (
    '1min',
    '5min',
    '15min',
    '30min',
    '1h',
    '4h',
    '1day',
    '1week',
)

DUKASCOPY_SYMBOL_MAP: dict[str, str] = {
    'NAS100': 'USATECHIDXUSD',
    'USTEC': 'USATECHIDXUSD',
    'US30': 'USA30IDXUSD',
    'SPX500': 'USA500IDXUSD',
    'US500': 'USA500IDXUSD',
    'DE30': 'DEUIDXEUR',
    'DE40': 'DEUIDXEUR',
    'GER40': 'DEUIDXEUR',
    'UK100': 'GBRIDXGBP',
}

DUKASCOPY_POINT_DIVISOR: dict[str, float] = {
    'XAUUSD': 1000.0,
    'XAGUSD': 1000.0,
    'USATECHIDXUSD': 1000.0,
    'USA30IDXUSD': 1000.0,
    'USA500IDXUSD': 1000.0,
    'DEUIDXEUR': 1000.0,
    'GBRIDXGBP': 1000.0,
}


def get_archive_root() -> Path:
    root = Path(getattr(settings, 'MARKET_ARCHIVE_DIR', Path(settings.BASE_DIR) / 'market_archive'))
    root.mkdir(parents=True, exist_ok=True)
    return root


def canonical_symbol(symbol: str) -> str:
    raw = (symbol or '').upper().strip().replace(' ', '').replace('/', '').replace('-', '').replace('_', '')
    if not raw or not raw.isalnum() or len(raw) > 24:
        raise MarketDataError(f'Invalid archive symbol: {symbol!r}')
    return raw


def display_symbol(symbol: str) -> str:
    canon = canonical_symbol(symbol)
    if any(canon.endswith(q) and len(canon) > len(q) for q in CRYPTO_QUOTES):
        return canon
    if len(canon) == 6 and canon[:3] in KNOWN_FIAT_OR_METAL and canon[3:] in KNOWN_FIAT_OR_METAL:
        return f'{canon[:3]}/{canon[3:]}'
    return canon


EXNESS_SYMBOL_MAP: dict[str, str] = {
    'NAS100': 'USTEC',
    'NDX': 'USTEC',
    'US100': 'USTEC',
    'SPX500': 'US500',
    'SPX': 'US500',
    'DJ30': 'US30',
    'WS30': 'US30',
    'GER40': 'DE30',
    'GER30': 'DE30',
    'DE40': 'DE30',
    'FTSE100': 'UK100',
    'CAC40': 'FR40',
    'NIKKEI': 'JP225',
    'HSI': 'HK50',
    'ASX200': 'AUS200',
    'EU50': 'STOXX50',
    'WTI': 'USOIL',
    'XTIUSD': 'USOIL',
    'BRENT': 'UKOIL',
    'XBRUSD': 'UKOIL',
    'NATGAS': 'XNGUSD',
    'NGAS': 'XNGUSD',
}

VERIFIED_EXNESS_NON_FX = frozenset({
    'USTEC', 'US30', 'US500', 'DE30', 'UK100', 'FR40', 'JP225', 'HK50', 'AUS200', 'STOXX50', 'DXY',
    'USOIL', 'UKOIL', 'XNGUSD',
    'BTCUSD', 'ETHUSD', 'LTCUSD', 'XRPUSD', 'BCHUSD', 'SOLUSD', 'BNBUSD',
})

HEAVY_TICK_TOKENS = (
    'XAU', 'XAG', 'XPT', 'XPD', 'USTEC', 'NAS', 'NDX', 'US100', 'US30', 'DJ30', 'US500', 'SPX',
    'DE30', 'DE40', 'GER', 'UK100', 'FR40', 'JP225', 'HK50', 'AUS200', 'STOXX', 'DXY',
    'USOIL', 'UKOIL', 'XNG', 'BTC', 'ETH', 'LTC', 'XRP', 'BCH', 'SOL', 'BNB',
)


def is_heavy_tick_symbol(symbol: str) -> bool:
    raw = (symbol or '').upper().replace('/', '').replace('-', '').replace('_', '')
    return any(tok in raw for tok in HEAVY_TICK_TOKENS)


def is_likely_archive_symbol(symbol: str) -> bool:
    """Return True for FX, metals, indices, energy, and crypto (Exness / Binance Vision).

    Short US equity/ETF tickers (e.g. SPY, QQQ, AAPL) return False so they go straight to Twelve Data.
    """
    raw = (symbol or '').upper().strip().replace(' ', '').replace('/', '').replace('-', '').replace('_', '')
    if not raw or not raw.isalnum():
        return False
    if any(raw.endswith(q) and len(raw) > len(q) for q in CRYPTO_QUOTES):
        return True
    if raw in EXNESS_SYMBOL_MAP or raw in VERIFIED_EXNESS_NON_FX:
        return True
    if len(raw) == 6 and raw[:3] in KNOWN_FIAT_OR_METAL and raw[3:] in KNOWN_FIAT_OR_METAL:
        return True
    if len(raw) == 6 and raw.isalpha():
        return True
    return False


def detect_archive_source(symbol: str, requested_source: str = 'AUTO') -> str:
    req = (requested_source or 'AUTO').upper().strip()
    if req in ('BINANCE_VISION', 'BINANCE', 'EXNESS', 'DUKASCOPY', 'HISTDATA', 'CSV_ARCHIVE'):
        return 'BINANCE_VISION' if req == 'BINANCE' else req
    canon = canonical_symbol(symbol)
    if any(canon.endswith(q) and len(canon) > len(q) for q in CRYPTO_QUOTES):
        return 'BINANCE_VISION'
    return 'EXNESS'


MAX_EXNESS_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_EXNESS_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_BINANCE_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_BINANCE_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_DUKASCOPY_DOWNLOAD_BYTES = 32 * 1024 * 1024
MAX_DUKASCOPY_UNCOMPRESSED_BYTES = 32 * 1024 * 1024
MAX_ARCHIVE_ZIP_RATIO = 50
_ZIP_RATIO_FLOOR_BYTES = 4096
_SYMBOL_LOCKS_GUARD = threading.Lock()
_SYMBOL_LOCKS: dict[str, threading.RLock] = {}
_LOCK_DEPTH = threading.local()


def _assert_within_root(path: Path, root: Path) -> Path:
    resolved_path = path.resolve()
    resolved_root = root.resolve()
    if not resolved_path.is_relative_to(resolved_root):
        raise MarketDataError('Archive path escapes configured archive root directory.')
    return resolved_path


def _ensure_https_url(url: str) -> str:
    parsed = urlparse((url or '').strip())
    if parsed.scheme != 'https' or not parsed.hostname:
        raise MarketDataError('External market data provider URLs must use HTTPS.')
    return url


def _is_safe_flat_member_name(name: str) -> bool:
    if not name or '\x00' in name or name.startswith(('/', '\\')):
        return False
    if '/' in name or '\\' in name or '..' in name:
        return False
    return True


def _validate_single_csv_zip(zf: zipfile.ZipFile) -> zipfile.ZipInfo:
    members = [info for info in zf.infolist() if not info.is_dir()]
    if not members:
        raise MarketDataError('Archive ZIP contains no CSV file.')
    if len(members) != 1:
        raise MarketDataError('Archive ZIP must contain exactly one CSV member.')
    target = members[0]
    if not _is_safe_flat_member_name(target.filename) or not target.filename.lower().endswith('.csv'):
        raise MarketDataError(f'Archive ZIP contains disallowed member path: {target.filename!r}')
    return target


def _stream_zip_member_to_writer(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    write_chunk,
    *,
    compressed_size_actual: int,
    max_uncompressed: int,
    max_ratio: int = MAX_ARCHIVE_ZIP_RATIO,
) -> int:
    total_out = 0
    comp_base = max(1, int(compressed_size_actual))
    with zf.open(info, 'r') as src:
        while True:
            chunk = src.read(64 * 1024)
            if not chunk:
                break
            total_out += len(chunk)
            if total_out > max_uncompressed:
                raise MarketDataError(
                    f'Archive member exceeded uncompressed limit of {max_uncompressed // (1024 * 1024)} MB.'
                )
            if total_out > _ZIP_RATIO_FLOOR_BYTES and total_out > comp_base * max_ratio:
                raise MarketDataError('Archive member exceeded maximum allowed compression ratio.')
            write_chunk(chunk)
    return total_out


def _stream_response_bytes(resp, max_bytes: int) -> bytes:
    cl = resp.headers.get('Content-Length') if hasattr(resp, 'headers') and resp.headers else None
    if cl is not None:
        try:
            if int(cl) > max_bytes:
                raise MarketDataError(f'Remote download exceeded {max_bytes // (1024 * 1024)} MB limit.')
        except (TypeError, ValueError):
            pass
    buf = io.BytesIO()
    total = 0
    for chunk in resp.iter_content(chunk_size=64 * 1024):
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise MarketDataError(f'Remote download exceeded {max_bytes // (1024 * 1024)} MB limit.')
        buf.write(chunk)
    return buf.getvalue()


@contextmanager
def _symbol_write_lock(canon: str):
    """Per-symbol re-entrant thread + cross-process advisory file lock."""
    with _SYMBOL_LOCKS_GUARD:
        tlock = _SYMBOL_LOCKS.setdefault(canon, threading.RLock())
    depths = getattr(_LOCK_DEPTH, 'counts', None)
    if depths is None:
        depths = {}
        _LOCK_DEPTH.counts = depths

    with tlock:
        depth = depths.get(canon, 0)
        if depth > 0:
            depths[canon] = depth + 1
            try:
                yield
            finally:
                depths[canon] -= 1
            return

        lock_path = _assert_within_root(get_symbol_dir(canon) / '.write.lock', get_archive_root())
        fh = lock_path.open('a+b')
        acquired_os_lock = False
        try:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                acquired_os_lock = True
            elif msvcrt is not None:
                fh.seek(0)
                if fh.read(1) == b'':
                    fh.write(b'0')
                    fh.flush()
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                acquired_os_lock = True
            depths[canon] = 1
            yield
        finally:
            depths.pop(canon, None)
            if acquired_os_lock:
                try:
                    if fcntl is not None:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                    elif msvcrt is not None:
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            fh.close()


def get_symbol_dir(symbol: str) -> Path:
    root = get_archive_root()
    d = _assert_within_root(root / canonical_symbol(symbol), root)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parquet_path(symbol: str, timeframe: str) -> Path:
    tf = normalize_timeframe(timeframe)
    root = get_archive_root()
    return _assert_within_root(get_symbol_dir(symbol) / f'{tf}.parquet', root)


def _meta_path(symbol: str) -> Path:
    root = get_archive_root()
    return _assert_within_root(get_symbol_dir(symbol) / 'meta.json', root)


def _dukascopy_pair(canon: str) -> str:
    return DUKASCOPY_SYMBOL_MAP.get(canon, canon)


def _dukascopy_divisor(dk_pair: str) -> float:
    if dk_pair in DUKASCOPY_POINT_DIVISOR:
        return DUKASCOPY_POINT_DIVISOR[dk_pair]
    if dk_pair.endswith('JPY') or 'XAU' in dk_pair or 'XAG' in dk_pair:
        return 1000.0
    return 100000.0


def _import_duckdb_pyarrow():
    try:
        import duckdb
        import pyarrow as pa
        import pyarrow.parquet as pq
        return duckdb, pa, pq
    except ImportError as exc:
        raise MarketDataError(
            'DuckDB and PyArrow are required for local Parquet archives. Install with: pip install duckdb pyarrow'
        ) from exc


def _sql_quote_path(path: Path) -> str:
    return str(path.resolve()).replace('\\', '/').replace("'", "''")


def parse_date_to_utc(value: str | date | datetime | int | float, end_of_day: bool = False) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(dt_timezone.utc) if value.tzinfo else value.replace(tzinfo=dt_timezone.utc)
    if isinstance(value, date):
        if end_of_day:
            return datetime(value.year, value.month, value.day, 23, 59, 59, tzinfo=dt_timezone.utc)
        return datetime(value.year, value.month, value.day, 0, 0, 0, tzinfo=dt_timezone.utc)
    if isinstance(value, (int, float)):
        ts = value / 1000.0 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(ts, tz=dt_timezone.utc)

    txt = str(value or '').strip()
    if not txt:
        raise MarketDataError('Date value is empty.')
    if txt.isdigit():
        return parse_date_to_utc(int(txt), end_of_day=end_of_day)
    if len(txt) == 10 and txt[4] == '-' and txt[7] == '-':
        d = date.fromisoformat(txt)
        return parse_date_to_utc(d, end_of_day=end_of_day)
    norm = txt.replace('Z', '+00:00')
    try:
        dt = datetime.fromisoformat(norm)
        return dt.astimezone(dt_timezone.utc) if dt.tzinfo else dt.replace(tzinfo=dt_timezone.utc)
    except ValueError as exc:
        raise MarketDataError(f'Unrecognized date format: {value!r}') from exc


def _atomic_write_parquet(symbol: str, timeframe: str, rows: list[dict]) -> int:
    duckdb, pa, pq = _import_duckdb_pyarrow()
    canon = canonical_symbol(symbol)
    tf = normalize_timeframe(timeframe)
    with _symbol_write_lock(canon):
        out_path = _parquet_path(canon, tf)

        schema = pa.schema([
            ('time', pa.int64()),
            ('open', pa.float64()),
            ('high', pa.float64()),
            ('low', pa.float64()),
            ('close', pa.float64()),
            ('volume', pa.float64()),
        ])

        by_time: dict[int, tuple[float, float, float, float, float]] = {}
        if out_path.exists():
            con = duckdb.connect()
            try:
                existing = con.execute(
                    f"SELECT time, open, high, low, close, volume FROM read_parquet('{_sql_quote_path(out_path)}')"
                ).fetchall()
                for t, o, h, lo, c, v in existing:
                    by_time[int(t)] = (float(o), float(h), float(lo), float(c), float(v))
            finally:
                con.close()

        for r in rows:
            ts = int(r['time'])
            o = float(r['open'])
            h = float(r['high'])
            lo = float(r['low'])
            c = float(r['close'])
            v = float(r.get('volume') or 0.0)
            if o <= 0 or h <= 0 or lo <= 0 or c <= 0:
                continue
            by_time[ts] = (o, max(h, o, c, lo), min(lo, o, c, h), c, max(0.0, v))

        if not by_time:
            return 0

        sorted_times = sorted(by_time.keys())
        table = pa.table(
            {
                'time': sorted_times,
                'open': [by_time[t][0] for t in sorted_times],
                'high': [by_time[t][1] for t in sorted_times],
                'low': [by_time[t][2] for t in sorted_times],
                'close': [by_time[t][3] for t in sorted_times],
                'volume': [by_time[t][4] for t in sorted_times],
            },
            schema=schema,
        )
        fd, tmp_name = tempfile.mkstemp(dir=out_path.parent, suffix='.parquet.tmp')
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            pq.write_table(table, tmp_path, compression='zstd')
            os.replace(tmp_path, out_path)
        finally:
            tmp_path.unlink(missing_ok=True)
        return len(sorted_times)


def _duckdb_bucket_expr(tf: str, symbol: str, source: str = '') -> str:
    tf_norm = normalize_timeframe(tf)
    if is_fx_or_metal_symbol(symbol, source) and tf_norm in ('4h', '1day', '1week'):
        shifted = "(timezone('America/New_York', to_timestamp(time)) + INTERVAL 7 HOUR)"
        if tf_norm == '4h':
            b_shift = f"(date_trunc('day', {shifted}) + to_hours((CAST(extract('hour' FROM {shifted}) AS BIGINT) // 4) * 4))"
        elif tf_norm == '1day':
            b_shift = f"date_trunc('day', {shifted})"
        else:
            b_shift = f"date_trunc('week', {shifted})"
        return f"CAST(epoch(({b_shift} - INTERVAL 7 HOUR)::TIMESTAMP AT TIME ZONE 'America/New_York') AS BIGINT)"
    if tf_norm == '1week':
        return '((time + 259200) // 604800) * 604800 - 259200'
    return f'(time // {TIMEFRAME_SECONDS[tf_norm]}) * {TIMEFRAME_SECONDS[tf_norm]}'


def rebuild_rollups(symbol: str, source: str = 'ARCHIVE', base_tf: str = '1min') -> dict:
    """Build higher-timeframe Parquet rollups directly from the finest available Parquet file via DuckDB."""
    duckdb, _, _ = _import_duckdb_pyarrow()
    canon = canonical_symbol(symbol)
    base_norm = normalize_timeframe(base_tf)
    with _symbol_write_lock(canon):
        base_path = _parquet_path(canon, base_norm)
        if not base_path.exists():
            raise MarketDataError(f'No base Parquet file found for {canon} ({base_norm}).')

        base_sec = TIMEFRAME_SECONDS[base_norm]
        con = duckdb.connect()
        try:
            base_sql = _sql_quote_path(base_path)
            for tf in ARCHIVE_TIMEFRAMES:
                tf_sec = TIMEFRAME_SECONDS[tf]
                if tf_sec <= base_sec:
                    continue
                out_path = _parquet_path(canon, tf)
                fd, tmp_name = tempfile.mkstemp(dir=out_path.parent, suffix='.parquet.tmp')
                os.close(fd)
                tmp_path = Path(tmp_name)
                try:
                    tmp_sql = _sql_quote_path(tmp_path)
                    bucket_expr = _duckdb_bucket_expr(tf, canon, source)
                    con.execute(
                        f"""
                        COPY (
                            SELECT
                                {bucket_expr} AS time,
                                arg_min(open, time) AS open,
                                max(high) AS high,
                                min(low) AS low,
                                arg_max(close, time) AS close,
                                sum(volume) AS volume
                            FROM read_parquet('{base_sql}')
                            GROUP BY 1
                            ORDER BY 1
                        ) TO '{tmp_sql}' (FORMAT PARQUET, COMPRESSION ZSTD)
                        """
                    )
                    os.replace(tmp_path, out_path)
                finally:
                    tmp_path.unlink(missing_ok=True)

            counts: dict[str, int] = {}
            start_time: Optional[int] = None
            end_time: Optional[int] = None
            available: list[str] = []
            total_bytes = 0
            for tf in ARCHIVE_TIMEFRAMES:
                p = _parquet_path(canon, tf)
                if not p.exists():
                    continue
                total_bytes += p.stat().st_size
                cnt, mn, mx = con.execute(
                    f"SELECT count(*), min(time), max(time) FROM read_parquet('{_sql_quote_path(p)}')"
                ).fetchone()
                counts[tf] = int(cnt or 0)
                available.append(tf)
                if tf == base_norm:
                    start_time = int(mn) if mn is not None else None
                    end_time = int(mx) if mx is not None else None
        finally:
            con.close()

        meta = {
            'canonical': canon,
            'symbol': display_symbol(canon),
            'source': source,
            'base_timeframe': base_norm,
            'available_timeframes': available,
            'start_time': start_time,
            'end_time': end_time,
            'counts': counts,
            'size_mb': round(total_bytes / (1024 * 1024), 2),
            'updated_at': datetime.now(tz=dt_timezone.utc).isoformat(),
        }
        meta_file = _meta_path(canon)
        fd, tmp_meta_name = tempfile.mkstemp(dir=meta_file.parent, suffix='.json.tmp')
        os.close(fd)
        tmp_meta = Path(tmp_meta_name)
        try:
            tmp_meta.write_text(json.dumps(meta, indent=2), encoding='utf-8')
            os.replace(tmp_meta, meta_file)
        finally:
            tmp_meta.unlink(missing_ok=True)
        return meta


def write_candles_to_archive(symbol: str, candles: list[dict], source: str = 'ARCHIVE', base_tf: str = '1min') -> dict:
    if not candles:
        raise MarketDataError('No valid candles provided to write to archive.')
    canon = canonical_symbol(symbol)
    tf = normalize_timeframe(base_tf)
    with _symbol_write_lock(canon):
        _atomic_write_parquet(canon, tf, candles)
        return rebuild_rollups(canon, source=source, base_tf=tf)


def get_archive_meta(symbol: str) -> Optional[dict]:
    try:
        meta_file = _meta_path(symbol)
    except MarketDataError:
        return None
    if not meta_file.exists():
        return None
    try:
        return json.loads(meta_file.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def list_archived_symbols() -> list[dict]:
    root = get_archive_root()
    items: list[dict] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        meta_file = child / 'meta.json'
        if not meta_file.exists():
            continue
        try:
            items.append(json.loads(meta_file.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    return items


def _resolve_archive_tf_file(symbol: str, timeframe: str) -> tuple[Path, str]:
    canon = canonical_symbol(symbol)
    tf = normalize_timeframe(timeframe)
    exact = _parquet_path(canon, tf)
    if exact.exists():
        return exact, tf
    meta = get_archive_meta(canon)
    if meta:
        base_tf = normalize_timeframe(meta.get('base_timeframe') or '1min')
        base_path = _parquet_path(canon, base_tf)
        if base_path.exists():
            return base_path, base_tf
    raise MarketDataError(f'No local archive found for {canon}. Run sync_history first.')


def query_archive_candles(
    symbol: str,
    timeframe: str = '15min',
    *,
    end_time: Optional[int] = None,
    before_time: Optional[int] = None,
    start_time: Optional[int] = None,
    limit: int = 1500,
    include_forming_from_base: bool = True,
) -> tuple[list[dict], bool]:
    """Query candles from Parquet via DuckDB. Returns `(candles_asc, has_more_left)`."""
    duckdb, _, _ = _import_duckdb_pyarrow()
    canon = canonical_symbol(symbol)
    target_tf = normalize_timeframe(timeframe)
    tf_path, resolved_tf = _resolve_archive_tf_file(canon, target_tf)
    meta = get_archive_meta(canon) or {}
    base_tf = normalize_timeframe(meta.get('base_timeframe') or '1min')
    base_path = _parquet_path(canon, base_tf)

    tf_sec = TIMEFRAME_SECONDS[target_tf]
    base_sec = TIMEFRAME_SECONDS[base_tf]
    max_rows = max(1, min(10000, int(limit or 1500)))

    # When querying closed bars strictly before the live forming bucket, stitch the forming bar from base_tf
    use_forming = (
        include_forming_from_base
        and resolved_tf == target_tf
        and end_time is not None
        and before_time is None
        and tf_sec > base_sec
        and base_path.exists()
    )

    if end_time is not None:
        forming_bucket = session_bucket_start(int(end_time), target_tf, symbol=canon, provider=str(meta.get('source') or ''))
    else:
        forming_bucket = None

    clauses: list[str] = []
    params: list = []
    if use_forming and forming_bucket is not None:
        clauses.append('time < ?')
        params.append(forming_bucket)
    elif end_time is not None:
        clauses.append('time <= ?')
        params.append(int(end_time))
    if before_time is not None:
        clauses.append('time < ?')
        params.append(int(before_time))
    if start_time is not None:
        clauses.append('time >= ?')
        params.append(int(start_time))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"""
            SELECT time, open, high, low, close, volume
            FROM read_parquet('{_sql_quote_path(tf_path)}')
            {where_sql}
            ORDER BY time DESC
            LIMIT {max_rows + 1}
            """,
            params,
        ).fetchall()
        has_more = len(rows) > max_rows
        rows = rows[:max_rows]
        rows.reverse()

        candles = [
            {
                'time': int(t),
                'open': float(o),
                'high': float(h),
                'low': float(lo),
                'close': float(c),
                'volume': float(v),
            }
            for t, o, h, lo, c, v in rows
        ]

        if use_forming and forming_bucket is not None and end_time is not None:
            forming = con.execute(
                f"""
                SELECT
                    arg_min(open, time),
                    max(high),
                    min(low),
                    arg_max(close, time),
                    sum(volume)
                FROM read_parquet('{_sql_quote_path(base_path)}')
                WHERE time >= ? AND time <= ?
                """,
                [forming_bucket, int(end_time)],
            ).fetchone()
            if forming and forming[0] is not None:
                candles.append({
                    'time': int(forming_bucket),
                    'open': float(forming[0]),
                    'high': float(forming[1]),
                    'low': float(forming[2]),
                    'close': float(forming[3]),
                    'volume': float(forming[4] or 0.0),
                })
    finally:
        con.close()

    return candles, has_more


def query_archive_candle_at_or_before(symbol: str, target_time: int, timeframe: Optional[str] = None) -> Optional[dict]:
    meta = get_archive_meta(symbol)
    if not meta:
        return None
    tf = normalize_timeframe(timeframe or meta.get('base_timeframe') or '1min')
    candles, _ = query_archive_candles(symbol, tf, end_time=int(target_time), limit=1, include_forming_from_base=False)
    if candles:
        return candles[-1]
    # Fallback to earliest available candle if target_time precedes archive start
    duckdb, _, _ = _import_duckdb_pyarrow()
    path, _ = _resolve_archive_tf_file(symbol, tf)
    con = duckdb.connect()
    try:
        row = con.execute(
            f"SELECT time, open, high, low, close, volume FROM read_parquet('{_sql_quote_path(path)}') ORDER BY time ASC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        return {
            'time': int(row[0]),
            'open': float(row[1]),
            'high': float(row[2]),
            'low': float(row[3]),
            'close': float(row[4]),
            'volume': float(row[5]),
        }
    finally:
        con.close()


def _bucket_start(ts: int, timeframe: str, symbol: str = '', source: str = '') -> int:
    return session_bucket_start(int(ts), timeframe, symbol=symbol, provider=source)


def _bucket_close_ts(con, base_path: Path, bucket_start: int, tf_sec: int, fallback_end: Optional[int]) -> int:
    row = con.execute(
        f"SELECT max(time) FROM read_parquet('{_sql_quote_path(base_path)}') WHERE time >= ? AND time < ?",
        [int(bucket_start), int(bucket_start + tf_sec)],
    ).fetchone()
    if row and row[0] is not None:
        return int(row[0])
    if fallback_end is not None:
        return min(int(fallback_end), int(bucket_start + tf_sec - 1))
    return int(bucket_start)


def query_archive_step_target(symbol: str, timeframe: str, current_time: int, steps: int) -> Optional[int]:
    """Return the target timestamp moving `steps` bars forward (>0) or backward (<0) on `timeframe`.

    When stepping on a higher timeframe than the archive's base (e.g. 4h over 1min),
    each step lands on the last available base bar of the target bucket so every step
    reveals a complete candle and simulates every underlying base-bar fill inside it.
    """
    duckdb, _, _ = _import_duckdb_pyarrow()
    tf = normalize_timeframe(timeframe)
    tf_path, resolved_tf = _resolve_archive_tf_file(symbol, tf)
    meta = get_archive_meta(symbol) or {}
    base_tf = normalize_timeframe(meta.get('base_timeframe') or '1min')
    base_path = _parquet_path(symbol, base_tf)
    tf_sec = TIMEFRAME_SECONDS[resolved_tf]
    base_sec = TIMEFRAME_SECONDS[base_tf]
    use_bucket_close = resolved_tf == tf and tf_sec > base_sec and base_path.exists()
    archive_end = meta.get('end_time')

    n = int(steps)
    cur_ts = int(current_time)
    if n == 0:
        return cur_ts

    con = duckdb.connect()
    try:
        sql_path = _sql_quote_path(tf_path)
        if not use_bucket_close:
            if n > 0:
                rows = con.execute(
                    f"SELECT time FROM read_parquet('{sql_path}') WHERE time > ? ORDER BY time ASC LIMIT ?",
                    [cur_ts, n],
                ).fetchall()
            else:
                rows = con.execute(
                    f"SELECT time FROM read_parquet('{sql_path}') WHERE time < ? ORDER BY time DESC LIMIT ?",
                    [cur_ts, abs(n)],
                ).fetchall()
            if not rows:
                return cur_ts
            return int(rows[-1][0])

        cur_bucket = _bucket_start(cur_ts, resolved_tf, symbol=symbol, source=str(meta.get('source') or ''))
        cur_close = _bucket_close_ts(con, base_path, cur_bucket, tf_sec, archive_end)
        if n > 0:
            # If sitting mid-candle, the first step finishes the current candle cleanly
            if cur_ts < cur_close:
                if n == 1:
                    return cur_close
                remaining = n - 1
            else:
                remaining = n
            rows = con.execute(
                f"SELECT time FROM read_parquet('{sql_path}') WHERE time > ? ORDER BY time ASC LIMIT ?",
                [cur_bucket, remaining],
            ).fetchall()
            if not rows:
                return cur_close
            target_bucket = int(rows[-1][0])
            return _bucket_close_ts(con, base_path, target_bucket, tf_sec, archive_end)

        # Stepping backward lands on the close of the previous completed bucket
        rows = con.execute(
            f"SELECT time FROM read_parquet('{sql_path}') WHERE time < ? ORDER BY time DESC LIMIT ?",
            [cur_bucket, abs(n)],
        ).fetchall()
        if not rows:
            first_row = con.execute(
                f"SELECT min(time) FROM read_parquet('{_sql_quote_path(base_path)}')"
            ).fetchone()
            return int(first_row[0]) if first_row and first_row[0] is not None else cur_ts
        target_bucket = int(rows[-1][0])
        return _bucket_close_ts(con, base_path, target_bucket, tf_sec, archive_end)
    finally:
        con.close()


def query_archive_range_bars(symbol: str, start_exclusive: int, end_inclusive: int, timeframe: Optional[str] = None) -> list[dict]:
    """Return exact ascending bars in `(start_exclusive, end_inclusive]` for accurate order fill simulation."""
    duckdb, _, _ = _import_duckdb_pyarrow()
    meta = get_archive_meta(symbol) or {}
    tf = normalize_timeframe(timeframe or meta.get('base_timeframe') or '1min')
    path, _ = _resolve_archive_tf_file(symbol, tf)
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"""
            SELECT time, open, high, low, close, volume
            FROM read_parquet('{_sql_quote_path(path)}')
            WHERE time > ? AND time <= ?
            ORDER BY time ASC
            """,
            [int(start_exclusive), int(end_inclusive)],
        ).fetchall()
        return [
            {
                'time': int(t),
                'open': float(o),
                'high': float(h),
                'low': float(lo),
                'close': float(c),
                'volume': float(v),
            }
            for t, o, h, lo, c, v in rows
        ]
    finally:
        con.close()


def count_archive_bounds(symbol: str, timeframe: str, current_time: int) -> tuple[bool, bool]:
    """Return `(can_rewind, can_advance)` for an archive session."""
    meta = get_archive_meta(symbol)
    if not meta:
        return False, False
    start_ts = meta.get('start_time')
    end_ts = meta.get('end_time')
    can_rewind = start_ts is not None and int(current_time) > int(start_ts)
    can_advance = end_ts is not None and int(current_time) < int(end_ts)
    return can_rewind, can_advance


# ─── Free Zero-Key Historical Downloaders ──────────────────────────────────────

def _iter_months(start_dt: datetime, end_dt: datetime):
    y, m = start_dt.year, start_dt.month
    end_ym = (end_dt.year, end_dt.month)
    while (y, m) <= end_ym:
        yield y, m
        if m == 12:
            y += 1
            m = 1
        else:
            m += 1


def _parse_binance_zip_bytes(raw_bytes: bytes, start_ts: int, end_ts: int) -> list[dict]:
    if len(raw_bytes) > MAX_BINANCE_DOWNLOAD_BYTES:
        raise MarketDataError('Binance Vision ZIP exceeded maximum allowed download size.')
    out: list[dict] = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            csv_info = _validate_single_csv_zip(zf)
            csv_buf = io.BytesIO()
            _stream_zip_member_to_writer(
                zf,
                csv_info,
                csv_buf.write,
                compressed_size_actual=len(raw_bytes),
                max_uncompressed=MAX_BINANCE_UNCOMPRESSED_BYTES,
                max_ratio=MAX_ARCHIVE_ZIP_RATIO,
            )
    except zipfile.BadZipFile as exc:
        raise MarketDataError('Binance Vision archive is invalid or corrupted.') from exc

    csv_buf.seek(0)
    reader = csv.reader(io.TextIOWrapper(csv_buf, encoding='utf-8', errors='replace'))
    for row in reader:
        if len(row) < 6 or not row[0].isdigit():
            continue
        raw_ms = int(row[0])
        # Binance Vision switched some 2025+ files to microseconds!
        ts = raw_ms // 1_000_000 if raw_ms > 10_000_000_000_000 else raw_ms // 1000
        if ts < start_ts or ts > end_ts:
            continue
        out.append({
            'time': ts,
            'open': float(row[1]),
            'high': float(row[2]),
            'low': float(row[3]),
            'close': float(row[4]),
            'volume': float(row[5]),
        })
    return out


def sync_binance_vision_1m(
    symbol: str,
    start_date: str | date | datetime,
    end_date: Optional[str | date | datetime] = None,
) -> dict:
    """Download free bulk 1m crypto candles from Binance Vision monthly ZIPs (+ API tail for current month)."""
    canon = canonical_symbol(symbol)
    start_dt = parse_date_to_utc(start_date, end_of_day=False)
    end_dt = parse_date_to_utc(end_date, end_of_day=True) if end_date else datetime.now(tz=dt_timezone.utc)
    if end_dt < start_dt:
        raise MarketDataError('end_date must be after start_date.')

    base_url = _ensure_https_url(getattr(settings, 'BINANCE_VISION_BASE_URL', 'https://data.binance.vision').rstrip('/'))
    start_ts = int(start_dt.timestamp())
    end_ts = int(end_dt.timestamp())
    collected: list[dict] = []
    last_zip_ts = start_ts

    for y, m in _iter_months(start_dt, end_dt):
        url = _ensure_https_url(f'{base_url}/data/spot/monthly/klines/{canon}/1m/{canon}-1m-{y:04d}-{m:02d}.zip')
        try:
            resp = requests.get(url, stream=True, timeout=30, allow_redirects=False)
        except requests.RequestException:
            continue
        try:
            if resp.status_code != 200:
                continue
            zip_bytes = _stream_response_bytes(resp, MAX_BINANCE_DOWNLOAD_BYTES)
        except requests.RequestException:
            continue
        finally:
            resp.close()
        month_rows = _parse_binance_zip_bytes(zip_bytes, start_ts, end_ts)
        if month_rows:
            collected.extend(month_rows)
            last_zip_ts = max(last_zip_ts, max(r['time'] for r in month_rows))

    # Fill current partial month or short range via public Binance klines endpoint
    if end_ts > last_zip_ts + 60:
        tail_start = datetime.fromtimestamp(max(start_ts, last_zip_ts - 60), tz=dt_timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        tail_end = datetime.fromtimestamp(end_ts, tz=dt_timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        try:
            _, tail_rows = fetch_binance_candles(canon, '1min', limit=5000, start_date=tail_start, end_date=tail_end)
            collected.extend(
                {
                    'time': int(c['time']),
                    'open': float(c['open']),
                    'high': float(c['high']),
                    'low': float(c['low']),
                    'close': float(c['close']),
                    'volume': float(c['volume']),
                }
                for c in tail_rows
            )
        except MarketDataError:
            pass

    if not collected:
        raise MarketDataError(f'No Binance Vision 1m candles found for {canon} in that date range.')
    return write_candles_to_archive(canon, collected, source='BINANCE_VISION', base_tf='1min')


def _decode_dukascopy_bi5(raw_bytes: bytes, hour_start_ts: int, divisor: float) -> list[dict]:
    """Decode a Dukascopy hourly LZMA tick `.bi5` payload straight into 1-minute midpoint OHLCV bars."""
    if not raw_bytes:
        return []
    if len(raw_bytes) > MAX_DUKASCOPY_DOWNLOAD_BYTES:
        raise MarketDataError('Dukascopy BI5 payload exceeded maximum download size.')
    decompressor = lzma.LZMADecompressor()
    try:
        unpacked = decompressor.decompress(raw_bytes, max_length=MAX_DUKASCOPY_UNCOMPRESSED_BYTES + 1)
    except lzma.LZMAError as exc:
        raise MarketDataError('Dukascopy BI5 payload is invalid or corrupted.') from exc
    if len(unpacked) > MAX_DUKASCOPY_UNCOMPRESSED_BYTES:
        raise MarketDataError('Dukascopy BI5 payload exceeded uncompressed size limit.')
    if not decompressor.eof:
        raise MarketDataError('Dukascopy BI5 payload was truncated or exceeded decompression limit.')
    record_size = 20
    count = len(unpacked) // record_size
    if count == 0:
        return []

    buckets: dict[int, list[float]] = {}
    for i in range(count):
        ms_off, ask_i, bid_i, ask_vol, bid_vol = struct.unpack_from('>IIIff', unpacked, i * record_size)
        mid = ((ask_i + bid_i) * 0.5) / divisor
        if mid <= 0:
            continue
        ts_sec = hour_start_ts + (ms_off // 1000)
        b = (ts_sec // 60) * 60
        vol = max(0.0, float(ask_vol) + float(bid_vol))
        if b not in buckets:
            buckets[b] = [mid, mid, mid, mid, vol]
        else:
            row = buckets[b]
            if mid > row[1]:
                row[1] = mid
            if mid < row[2]:
                row[2] = mid
            row[3] = mid
            row[4] += vol

    return [
        {'time': b, 'open': row[0], 'high': row[1], 'low': row[2], 'close': row[3], 'volume': row[4]}
        for b, row in sorted(buckets.items())
    ]


def _fetch_dukascopy_hour(base_url: str, dk_pair: str, hour_dt: datetime, divisor: float) -> tuple[list[dict], Optional[int]]:
    month_zero = hour_dt.month - 1
    url = _ensure_https_url(
        f'{base_url}/{dk_pair}/{hour_dt.year:04d}/{month_zero:02d}/{hour_dt.day:02d}/{hour_dt.hour:02d}h_ticks.bi5'
    )
    try:
        resp = requests.get(url, stream=True, timeout=15, allow_redirects=False)
    except requests.RequestException:
        return [], None
    try:
        if resp.status_code == 429:
            return [], 429
        if resp.status_code != 200:
            return [], resp.status_code
        payload = _stream_response_bytes(resp, MAX_DUKASCOPY_DOWNLOAD_BYTES)
    except (requests.RequestException, MarketDataError):
        return [], None
    finally:
        resp.close()
    if not payload:
        return [], 200
    return _decode_dukascopy_bi5(payload, int(hour_dt.timestamp()), divisor), 200


def sync_dukascopy_1m(
    symbol: str,
    start_date: str | date | datetime,
    end_date: Optional[str | date | datetime] = None,
    max_workers: int = 2,
) -> dict:
    """Download free Dukascopy tick `.bi5` files and aggregate straight into 1m Parquet + all rollups."""
    canon = canonical_symbol(symbol)
    dk_pair = _dukascopy_pair(canon)
    divisor = _dukascopy_divisor(dk_pair)
    base_url = _ensure_https_url(getattr(settings, 'DUKASCOPY_DATAFEED_URL', 'https://datafeed.dukascopy.com/datafeed').rstrip('/'))

    start_dt = parse_date_to_utc(start_date, end_of_day=False).replace(minute=0, second=0, microsecond=0)
    raw_end = parse_date_to_utc(end_date, end_of_day=True) if end_date else datetime.now(tz=dt_timezone.utc)
    end_dt = min(raw_end, datetime.now(tz=dt_timezone.utc)).replace(minute=0, second=0, microsecond=0)
    if end_dt < start_dt:
        raise MarketDataError('end_date must be after start_date.')

    hours: list[datetime] = []
    cur = start_dt
    while cur <= end_dt:
        # Skip Saturday UTC (FX markets closed most of Friday 22:00 UTC -> Sunday 21:00 UTC)
        if cur.weekday() != 5:
            hours.append(cur)
        cur += timedelta(hours=1)

    collected: list[dict] = []
    rate_limited = False
    workers = max(1, min(4, int(max_workers or 2)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_fetch_dukascopy_hour, base_url, dk_pair, h, divisor) for h in hours]
        for fut in as_completed(futures):
            bars, status_code = fut.result()
            if status_code == 429:
                rate_limited = True
                for pending in futures:
                    pending.cancel()
                break
            if bars:
                collected.extend(bars)

    if rate_limited and not collected:
        raise MarketDataError(
            f'Dukascopy returned HTTP 429 (Too Many Requests) for {dk_pair}. '
            'Retry later with a shorter range, or import a HistData/MT5/TradingView CSV using --csv or the Upload CSV button.'
        )
    if not collected:
        raise MarketDataError(f'No Dukascopy tick data returned for {dk_pair} in that date range.')
    collected = filter_fx_market_hours(collected, canon, 'DUKASCOPY')
    if not collected:
        raise MarketDataError(f'No market-session Dukascopy tick data returned for {dk_pair} in that date range.')
    return write_candles_to_archive(canon, collected, source='DUKASCOPY', base_tf='1min')


def import_csv_to_archive(symbol: str, content: str, base_tf: str = '1min', source: str = 'CSV_ARCHIVE') -> dict:
    """Import HistData / MT5 / TradingView / generic OHLC CSV directly into Parquet + all rollups."""
    candles = parse_ohlc_csv(content)
    rows = [
        {
            'time': int(c['time']),
            'open': float(c['open']),
            'high': float(c['high']),
            'low': float(c['low']),
            'close': float(c['close']),
            'volume': float(c['volume']),
        }
        for c in candles
    ]
    return write_candles_to_archive(symbol, rows, source=source, base_tf=base_tf)


def _aggregate_exness_tick_zip_file_to_1m(zip_path: Path, start_ts: int, end_ts: int) -> list[dict]:
    """Stream an Exness tick ZIP from disk into DuckDB and aggregate Bid ticks to 1m OHLCV."""
    duckdb, _, _ = _import_duckdb_pyarrow()
    zip_size = zip_path.stat().st_size
    if zip_size > MAX_EXNESS_DOWNLOAD_BYTES:
        raise MarketDataError('Exness tick ZIP exceeded maximum allowed download size.')
    with tempfile.TemporaryDirectory() as tmpdir:
        csv_path = Path(tmpdir) / 'ticks.csv'
        try:
            with zipfile.ZipFile(zip_path) as zf:
                csv_info = _validate_single_csv_zip(zf)
                with csv_path.open('wb') as dst:
                    _stream_zip_member_to_writer(
                        zf,
                        csv_info,
                        dst.write,
                        compressed_size_actual=zip_size,
                        max_uncompressed=MAX_EXNESS_UNCOMPRESSED_BYTES,
                        max_ratio=MAX_ARCHIVE_ZIP_RATIO,
                    )
        except zipfile.BadZipFile as exc:
            raise MarketDataError('Exness tick ZIP archive is invalid or corrupted.') from exc

        con = duckdb.connect()
        try:
            rows = con.execute(
                f"""
                WITH parsed AS (
                    SELECT
                        CAST(epoch(CAST("Timestamp" AS TIMESTAMPTZ)) * 1000 AS BIGINT) AS ts_ms,
                        (CAST(floor(epoch(CAST("Timestamp" AS TIMESTAMPTZ))) AS BIGINT) // 60) * 60 AS minute_ts,
                        CAST("Bid" AS DOUBLE) AS bid
                    FROM read_csv_auto('{_sql_quote_path(csv_path)}', header=true)
                    WHERE CAST("Bid" AS DOUBLE) > 0
                )
                SELECT
                    minute_ts AS time,
                    arg_min(bid, ts_ms) AS open,
                    max(bid) AS high,
                    min(bid) AS low,
                    arg_max(bid, ts_ms) AS close,
                    CAST(count(*) AS DOUBLE) AS volume
                FROM parsed
                WHERE minute_ts >= ? AND minute_ts <= ?
                GROUP BY minute_ts
                ORDER BY minute_ts
                """,
                [int(start_ts), int(end_ts)],
            ).fetchall()
        finally:
            con.close()

    return [
        {
            'time': int(t),
            'open': float(o),
            'high': float(h),
            'low': float(lo),
            'close': float(c),
            'volume': float(v),
        }
        for t, o, h, lo, c, v in rows
    ]


def _aggregate_exness_tick_zip_to_1m(raw_bytes: bytes, start_ts: int, end_ts: int) -> list[dict]:
    """Aggregate an official Exness monthly tick ZIP (`Timestamp,Bid,Ask`) into 1m Bid OHLCV via DuckDB."""
    with tempfile.TemporaryDirectory() as tmpdir:
        zpath = Path(tmpdir) / 'exness.zip'
        zpath.write_bytes(raw_bytes)
        return _aggregate_exness_tick_zip_file_to_1m(zpath, start_ts, end_ts)


def sync_exness_ticks_1m(
    symbol: str,
    start_date: str | date | datetime,
    end_date: Optional[str | date | datetime] = None,
) -> dict:
    """Download official Exness monthly Bid/Ask tick ZIPs (`ticks.ex2archive.com`) and roll into 1m..1W Parquet."""
    canon = canonical_symbol(symbol)
    ex_sym = EXNESS_SYMBOL_MAP.get(canon, canon)
    start_dt = parse_date_to_utc(start_date, end_of_day=False)
    end_dt = parse_date_to_utc(end_date, end_of_day=True) if end_date else datetime.now(tz=dt_timezone.utc)
    if end_dt < start_dt:
        raise MarketDataError('end_date must be after start_date.')

    base_url = _ensure_https_url(getattr(settings, 'EXNESS_TICKS_BASE_URL', 'https://ticks.ex2archive.com').rstrip('/'))
    start_ts = int(start_dt.timestamp())
    end_ts = int(end_dt.timestamp())
    collected: list[dict] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        for y, m in _iter_months(start_dt, end_dt):
            url = _ensure_https_url(f'{base_url}/ticks/{ex_sym}/{y:04d}/{m:02d}/Exness_{ex_sym}_{y:04d}_{m:02d}.zip')
            zpath = Path(tmpdir) / f'{ex_sym}_{y:04d}_{m:02d}.zip'
            downloaded = False
            for attempt in range(2):
                resp = None
                try:
                    resp = requests.get(url, stream=True, timeout=(15, 120), allow_redirects=False)
                    if resp.status_code == 404:
                        break
                    if resp.status_code != 200:
                        if attempt == 0:
                            continue
                        break
                    cl = resp.headers.get('Content-Length') if hasattr(resp, 'headers') and resp.headers else None
                    if cl is not None:
                        try:
                            if int(cl) > MAX_EXNESS_DOWNLOAD_BYTES:
                                raise MarketDataError('Exness tick download exceeded 100 MB limit.')
                        except (TypeError, ValueError):
                            pass
                    written = 0
                    with zpath.open('wb') as dst:
                        for chunk in resp.iter_content(chunk_size=1024 * 1024):
                            if not chunk:
                                continue
                            written += len(chunk)
                            if written > MAX_EXNESS_DOWNLOAD_BYTES:
                                raise MarketDataError('Exness tick download exceeded 100 MB limit.')
                            dst.write(chunk)
                    downloaded = True
                    break
                except MarketDataError:
                    zpath.unlink(missing_ok=True)
                    raise
                except requests.RequestException:
                    zpath.unlink(missing_ok=True)
                    if attempt == 1:
                        break
                finally:
                    if resp is not None:
                        resp.close()
            if not downloaded or not zpath.exists() or zpath.stat().st_size < 4:
                continue
            with zpath.open('rb') as check:
                if check.read(2) != b'PK':
                    continue
            month_rows = _aggregate_exness_tick_zip_file_to_1m(zpath, start_ts, end_ts)
            if month_rows:
                collected.extend(month_rows)
            zpath.unlink(missing_ok=True)

    if not collected:
        raise MarketDataError(f'No Exness tick archives found for {ex_sym} in that date range.')
    collected = filter_fx_market_hours(collected, canon, 'EXNESS')
    if not collected:
        raise MarketDataError(f'No market-session Exness bars found for {ex_sym} in that date range.')
    return write_candles_to_archive(canon, collected, source='EXNESS', base_tf='1min')


def sync_archive_history(
    symbol: str,
    start_date: str | date | datetime,
    end_date: Optional[str | date | datetime] = None,
    source: str = 'AUTO',
) -> dict:
    req = (source or 'AUTO').upper().strip()
    resolved = detect_archive_source(symbol, req)
    if resolved == 'BINANCE_VISION':
        return sync_binance_vision_1m(symbol, start_date, end_date)
    if resolved == 'EXNESS':
        try:
            return sync_exness_ticks_1m(symbol, start_date, end_date)
        except MarketDataError:
            if req != 'AUTO':
                raise
            return sync_dukascopy_1m(symbol, start_date, end_date)
    return sync_dukascopy_1m(symbol, start_date, end_date)
