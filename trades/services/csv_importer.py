import csv
from dataclasses import dataclass
from datetime import datetime, time, timezone as dt_timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import io
import re
from typing import Optional

from django.db import transaction

from ..models import ImportBatch, Trade, TradingAccount
from .pnl import calculate_trade_metrics, requires_quote_conversion
from .trade_service import ensure_user_defaults


PRESET_COLUMN_MAPS = {
    'GENERIC': {
        'ticket': ('ticket', 'order', 'order_id', 'id', 'position_id', 'external_ticket'),
        'pair': ('market_pair', 'pair', 'symbol', 'instrument'),
        'side': ('buy_sell', 'side', 'type', 'direction', 'action'),
        'entry': ('entry_price', 'open_price', 'entry', 'price_open', 'avg_entry'),
        'exit': ('exit_price', 'close_price', 'exit', 'price_close', 'avg_exit'),
        'sl': ('stop_loss', 'sl', 's/l'),
        'tp': ('take_profit', 'tp', 't/p'),
        'lots': ('lot_size', 'lots', 'volume', 'size', 'qty', 'quantity'),
        'open_time': ('executed_at', 'open_time', 'opened_at', 'entry_time', 'trade_date', 'date', 'time'),
        'close_time': ('closed_at', 'close_time', 'exit_time'),
        'commission': ('commission', 'comm', 'fee', 'fees'),
        'swap': ('swap_fees', 'swap', 'rollover'),
        'pnl': ('profit_loss', 'profit', 'pnl', 'net_pnl', 'net_profit', 'gross_pnl'),
        'session': ('trading_session', 'session'),
        'notes': ('reflection', 'notes', 'comment', 'description'),
    },
    'MT4_MT5': {
        'ticket': ('position', 'ticket', 'order', 'deal'),
        'pair': ('symbol', 'item'),
        'side': ('type', 'direction'),
        'entry': ('open price', 'price', 'entry'),
        'exit': ('close price', 'price.1', 'exit'),
        'sl': ('s / l', 's/l', 'sl'),
        'tp': ('t / p', 't/p', 'tp'),
        'lots': ('volume', 'size', 'lots'),
        'open_time': ('time', 'open time'),
        'close_time': ('close time', 'time.1'),
        'commission': ('commission',),
        'swap': ('swap',),
        'pnl': ('profit',),
        'session': ('session',),
        'notes': ('comment',),
    },
    'CTRADER': {
        'ticket': ('position id', 'deal id', 'label'),
        'pair': ('symbol',),
        'side': ('opening direction', 'direction', 'side'),
        'entry': ('entry price', 'opening price'),
        'exit': ('closing price', 'exit price'),
        'sl': ('stop loss', 'sl'),
        'tp': ('take profit', 'tp'),
        'lots': ('quantity', 'volume', 'lots', 'closing quantity'),
        'open_time': ('opening time', 'entry time', 'created'),
        'close_time': ('closing time', 'exit time'),
        'commission': ('commission',),
        'swap': ('swap', 'swaps'),
        'pnl': ('net usd', 'gross usd', 'net profit', 'profit'),
        'session': ('session',),
        'notes': ('comment', 'label'),
    },
    'TRADINGVIEW': {
        'ticket': ('trade #', 'order id', 'id'),
        'pair': ('symbol', 'instrument', 'contract'),
        'side': ('type', 'side', 'action'),
        'entry': ('entry price', 'price'),
        'exit': ('exit price', 'closing price'),
        'sl': ('stop loss', 'sl'),
        'tp': ('take profit', 'tp'),
        'lots': ('contracts', 'qty', 'quantity', 'size', 'lots'),
        'open_time': ('date/time', 'entry time', 'time'),
        'close_time': ('exit time', 'close time'),
        'commission': ('commission', 'fees'),
        'swap': ('swap',),
        'pnl': ('profit usd', 'profit', 'pnl', 'realized p&l'),
        'session': ('session',),
        'notes': ('signal', 'comment'),
    },
}


MAX_IMPORT_TEXT_BYTES = 10 * 1024 * 1024
MAX_IMPORT_ROWS = 20_000


class _HtmlTableParser(HTMLParser):
    """Minimal stdlib HTML table extractor for MT4/MT5 exported HTML statements."""

    def __init__(self, max_rows: int = MAX_IMPORT_ROWS + 50):
        super().__init__()
        self.in_row = False
        self.in_cell = False
        self.rows: list[list[str]] = []
        self._max_rows = max_rows
        self._current_row: list[str] = []
        self._current_cell: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.in_row = True
            self._current_row = []
        elif tag in ('td', 'th') and self.in_row:
            self.in_cell = True
            self._current_cell = []

    def handle_data(self, data):
        if self.in_cell:
            self._current_cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.in_cell:
            self.in_cell = False
            self._current_row.append(' '.join(''.join(self._current_cell).split()))
        elif tag == 'tr' and self.in_row:
            self.in_row = False
            if any(cell for cell in self._current_row):
                if len(self.rows) >= self._max_rows:
                    raise ValueError(f'HTML statement exceeds maximum allowed row count ({MAX_IMPORT_ROWS}).')
                self.rows.append(self._current_row)


def _normalize_header(h: str) -> str:
    return re.sub(r'\s+', ' ', (h or '').strip().lower().lstrip('\ufeff'))


def _parse_dec(raw: Optional[str], default: Optional[Decimal] = None) -> Optional[Decimal]:
    if raw is None:
        return default
    cleaned = str(raw).strip().replace(',', '').replace('$', '').replace(' ', '')
    if not cleaned or cleaned in ('-', '—', 'N/A', 'n/a'):
        return default
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return default


def _parse_datetime(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    formats = (
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y.%m.%d %H:%M:%S',
        '%Y.%m.%d %H:%M',
        '%Y-%m-%dT%H:%M:%S',
        '%Y-%m-%dT%H:%M:%SZ',
        '%Y-%m-%d',
        '%Y.%m.%d',
        '%m/%d/%Y %H:%M:%S',
        '%m/%d/%Y %H:%M',
        '%m/%d/%Y',
        '%d/%m/%Y %H:%M:%S',
        '%d/%m/%Y',
    )
    iso_candidate = text.replace('Z', '+00:00')
    try:
        dt = datetime.fromisoformat(iso_candidate)
        return dt if dt.tzinfo else dt.replace(tzinfo=dt_timezone.utc)
    except ValueError:
        pass
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=dt_timezone.utc)
        except ValueError:
            continue
    return None


def _parse_side(raw: Optional[str]) -> Optional[str]:
    val = (raw or '').strip().upper()
    if val in ('BUY', 'LONG', 'ENTER LONG', 'B'):
        return 'BUY'
    if val in ('SELL', 'SHORT', 'ENTER SHORT', 'S'):
        return 'SELL'
    if 'BUY' in val or 'LONG' in val:
        return 'BUY'
    if 'SELL' in val or 'SHORT' in val:
        return 'SELL'
    return None


def _infer_session(dt: datetime) -> str:
    hour = dt.astimezone(dt_timezone.utc).hour
    if 0 <= hour < 7:
        return 'ASIA'
    if 7 <= hour < 13:
        return 'LONDON'
    return 'NY'


def _extract_rows_from_content(content: str, filename: str = '') -> list[dict[str, str]]:
    if len(content.encode('utf-8')) > MAX_IMPORT_TEXT_BYTES:
        raise ValueError('Import content must not exceed 10 MB.')
    trimmed = content.strip()
    if not trimmed:
        return []

    lower_name = (filename or '').lower()
    if lower_name.endswith(('.html', '.htm')) or '<table' in trimmed.lower():
        parser = _HtmlTableParser()
        parser.feed(trimmed)
        if not parser.rows:
            return []
        header_idx = None
        for idx, row in enumerate(parser.rows):
            norm = [_normalize_header(c) for c in row]
            if any(c in ('symbol', 'pair', 'item') for c in norm) and any(
                c in ('type', 'side', 'volume', 'profit') for c in norm
            ):
                header_idx = idx
                break
        if header_idx is None:
            return []
        headers = [_normalize_header(c) for c in parser.rows[header_idx]]
        seen: dict[str, int] = {}
        unique_headers = []
        for h in headers:
            cnt = seen.get(h, 0)
            unique_headers.append(h if cnt == 0 else f"{h}.{cnt}")
            seen[h] = cnt + 1
        result = []
        for row in parser.rows[header_idx + 1:]:
            if len(row) < 3:
                continue
            if len(result) >= MAX_IMPORT_ROWS:
                raise ValueError(f'Import exceeds maximum allowed row count ({MAX_IMPORT_ROWS}).')
            item = {unique_headers[i]: row[i] for i in range(min(len(unique_headers), len(row)))}
            result.append(item)
        return result

    sample = trimmed[:2048]
    delimiter = '\t' if '\t' in sample else (';' if sample.count(';') > sample.count(',') else ',')
    reader = csv.DictReader(io.StringIO(trimmed), delimiter=delimiter)
    rows = []
    for raw_row in reader:
        normalized = {_normalize_header(k): (v or '').strip() for k, v in raw_row.items() if k is not None}
        if any(normalized.values()):
            if len(rows) >= MAX_IMPORT_ROWS:
                raise ValueError(f'Import exceeds maximum allowed row count ({MAX_IMPORT_ROWS}).')
            rows.append(normalized)
    return rows


def _resolve_col(row: dict[str, str], field: str, preset_map: dict, custom_map: dict) -> Optional[str]:
    if custom_map and custom_map.get(field):
        target = _normalize_header(custom_map[field])
        if target in row:
            return row[target]
    for candidate in preset_map.get(field, ()):
        if candidate in row:
            return row[candidate]
    return None


@dataclass
class ImportResult:
    batch_id: Optional[int]
    source_format: str
    dry_run: bool
    total_rows: int
    imported_count: int
    duplicate_count: int
    error_count: int
    preview: list[dict]
    errors: list[dict]


def import_trades_from_text(
    *,
    user,
    content: str,
    source_format: str = 'GENERIC',
    account: Optional[TradingAccount] = None,
    filename: str = '',
    column_mapping: Optional[dict] = None,
    dry_run: bool = False,
) -> ImportResult:
    fmt = (source_format or 'GENERIC').upper()
    if fmt not in PRESET_COLUMN_MAPS:
        fmt = 'GENERIC'
    preset_map = PRESET_COLUMN_MAPS[fmt]
    custom_map = column_mapping or {}

    if account is not None and account.user_id != user.id:
        raise ValueError('Target trading account does not belong to this user.')
    if account is None:
        _, account = ensure_user_defaults(user)

    raw_rows = _extract_rows_from_content(content, filename=filename)
    preview: list[dict] = []
    errors: list[dict] = []
    to_create: list[dict] = []
    duplicate_count = 0

    for row_num, row in enumerate(raw_rows, start=1):
        pair_raw = (_resolve_col(row, 'pair', preset_map, custom_map) or '').upper().replace('/', '').strip()
        side = _parse_side(_resolve_col(row, 'side', preset_map, custom_map))
        entry_p = _parse_dec(_resolve_col(row, 'entry', preset_map, custom_map))
        exit_p = _parse_dec(_resolve_col(row, 'exit', preset_map, custom_map))
        sl_p = _parse_dec(_resolve_col(row, 'sl', preset_map, custom_map))
        tp_p = _parse_dec(_resolve_col(row, 'tp', preset_map, custom_map))
        lots = _parse_dec(_resolve_col(row, 'lots', preset_map, custom_map))
        open_dt = _parse_datetime(_resolve_col(row, 'open_time', preset_map, custom_map))
        close_dt = _parse_datetime(_resolve_col(row, 'close_time', preset_map, custom_map))
        comm = _parse_dec(_resolve_col(row, 'commission', preset_map, custom_map), Decimal('0.00')) or Decimal('0.00')
        swap = _parse_dec(_resolve_col(row, 'swap', preset_map, custom_map), Decimal('0.00')) or Decimal('0.00')
        broker_pnl = _parse_dec(_resolve_col(row, 'pnl', preset_map, custom_map))
        ticket = (_resolve_col(row, 'ticket', preset_map, custom_map) or '').strip()[:100]
        session_raw = (_resolve_col(row, 'session', preset_map, custom_map) or '').upper().strip()
        notes = (_resolve_col(row, 'notes', preset_map, custom_map) or '').strip()

        if not pair_raw or not side or entry_p is None or entry_p <= 0 or lots is None or lots <= 0:
            errors.append({'row': row_num, 'error': 'Missing or invalid pair, direction, entry price, or lot size.'})
            continue
        if exit_p is None or exit_p <= 0:
            errors.append({'row': row_num, 'error': f'{pair_raw}: missing or invalid exit price.'})
            continue
        if open_dt is None:
            errors.append({'row': row_num, 'error': f'{pair_raw}: missing or unparseable execution timestamp.'})
            continue

        # Broker exports frequently omit SL/TP on closed fills; default symmetrically around entry if omitted.
        if sl_p is None or sl_p <= 0:
            sl_p = (entry_p * Decimal('0.995')) if side == 'BUY' else (entry_p * Decimal('1.005'))
        if tp_p is None or tp_p <= 0:
            tp_p = (entry_p * Decimal('1.01')) if side == 'BUY' else (entry_p * Decimal('0.99'))

        allow_trailed = (side == 'BUY' and sl_p >= entry_p) or (side == 'SELL' and sl_p <= entry_p)
        trade_date = open_dt.date()
        session = session_raw if session_raw in ('ASIA', 'LONDON', 'NY') else _infer_session(open_dt)
        comm_abs = abs(comm)
        swap_abs = swap

        # Resolve PnL safely, honoring broker-provided net PnL when available (especially cross pairs / indices)
        manual_override = None
        if broker_pnl is not None:
            manual_override = broker_pnl
        elif requires_quote_conversion(pair_raw, account.currency):
            errors.append({
                'row': row_num,
                'error': f'{pair_raw}: cross pair requires broker PnL column in CSV for {account.currency} valuation.',
            })
            continue

        try:
            calc = calculate_trade_metrics(
                market_pair=pair_raw[:15],
                buy_sell=side,
                entry_price=entry_p,
                exit_price=exit_p,
                stop_loss=sl_p,
                take_profit=tp_p,
                lot_size=lots,
                commission=comm_abs,
                swap_fees=swap_abs,
                account_currency=account.currency,
                manual_pnl_override=manual_override,
            )
        except ValueError as exc:
            errors.append({'row': row_num, 'error': f'{pair_raw}: {exc}'})
            continue

        dup_qs = Trade.objects.filter(user=user)
        if ticket:
            is_dup = dup_qs.filter(external_ticket=ticket).exists()
        else:
            is_dup = dup_qs.filter(
                market_pair=pair_raw[:15],
                buy_sell=side,
                trade_date=trade_date,
                entry_price=entry_p,
                exit_price=exit_p,
                lot_size=lots,
                profit_loss=calc.profit_loss,
            ).exists()

        if is_dup:
            duplicate_count += 1
            continue

        record = {
            'row': row_num,
            'external_ticket': ticket,
            'market_pair': pair_raw[:15],
            'buy_sell': side,
            'entry_price': entry_p,
            'exit_price': exit_p,
            'stop_loss': sl_p,
            'take_profit': tp_p,
            'lot_size': lots,
            'commission': comm_abs,
            'swap_fees': swap_abs,
            'manual_pnl_override': manual_override,
            'allow_trailed_sl': allow_trailed,
            'trading_session': session,
            'trade_date': trade_date,
            'executed_at': open_dt,
            'closed_at': close_dt if (close_dt and close_dt >= open_dt) else None,
            'reflection': notes,
            'profit_loss': calc.profit_loss,
            'pips': calc.pips,
            'outcome': calc.outcome,
        }
        to_create.append(record)
        preview.append({
            'row': row_num,
            'external_ticket': ticket,
            'market_pair': record['market_pair'],
            'buy_sell': side,
            'trade_date': trade_date.isoformat(),
            'entry_price': float(entry_p),
            'exit_price': float(exit_p),
            'lot_size': float(lots),
            'profit_loss': float(calc.profit_loss),
            'outcome': calc.outcome,
        })

    if dry_run:
        return ImportResult(
            batch_id=None,
            source_format=fmt,
            dry_run=True,
            total_rows=len(raw_rows),
            imported_count=len(to_create),
            duplicate_count=duplicate_count,
            error_count=len(errors),
            preview=preview[:50],
            errors=errors[:50],
        )

    with transaction.atomic():
        batch = ImportBatch.objects.create(
            user=user,
            account=account,
            source_format=fmt,
            filename=(filename or '')[:255],
            status='COMPLETED',
            imported_count=len(to_create),
            duplicate_count=duplicate_count,
            error_count=len(errors),
            errors=errors[:50],
        )
        for item in to_create:
            Trade.objects.create(
                user=user,
                account=account,
                import_batch=batch,
                external_ticket=item['external_ticket'],
                market_pair=item['market_pair'],
                buy_sell=item['buy_sell'],
                entry_price=item['entry_price'],
                exit_price=item['exit_price'],
                stop_loss=item['stop_loss'],
                take_profit=item['take_profit'],
                lot_size=item['lot_size'],
                commission=item['commission'],
                swap_fees=item['swap_fees'],
                manual_pnl_override=item['manual_pnl_override'],
                allow_trailed_sl=item['allow_trailed_sl'],
                trading_session=item['trading_session'],
                trade_date=item['trade_date'],
                executed_at=item['executed_at'] or datetime.combine(item['trade_date'], time(12, 0), tzinfo=dt_timezone.utc),
                closed_at=item['closed_at'],
                reflection=item['reflection'],
            )

    return ImportResult(
        batch_id=batch.id,
        source_format=fmt,
        dry_run=False,
        total_rows=len(raw_rows),
        imported_count=len(to_create),
        duplicate_count=duplicate_count,
        error_count=len(errors),
        preview=preview[:50],
        errors=errors[:50],
    )


@transaction.atomic
def rollback_import_batch(batch: ImportBatch) -> int:
    if batch.status == 'ROLLED_BACK':
        return 0
    deleted_count, _ = batch.trades.all().delete()
    batch.status = 'ROLLED_BACK'
    batch.save(update_fields=['status'])
    return deleted_count
