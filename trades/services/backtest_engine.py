from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

from django.db import transaction

MAX_LOT_SIZE = Decimal('1000')
MAX_RISK_PCT = Decimal('100')


def _to_finite_decimal(val, field_name: str) -> Decimal:
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f'{field_name} must be a valid finite number.') from exc
    if not dec.is_finite():
        raise ValueError(f'{field_name} must be a valid finite number.')
    return dec

from ..models import BacktestCandle, BacktestOrder, BacktestSession, BacktestTrade
from .market_archive import (
    query_archive_candle_at_or_before,
    query_archive_range_bars,
    query_archive_step_target,
)
from .market_data import normalize_timeframe
from .pnl import get_instrument_spec


class _BarProxy:
    """Lightweight candle object compatible with `place_order`, `close_order_manual`, and `_check_candle_fills`."""
    __slots__ = ('time', 'open', 'high', 'low', 'close', 'volume')

    def __init__(self, row: dict):
        self.time = int(row['time'])
        self.open = Decimal(str(row['open']))
        self.high = Decimal(str(row['high']))
        self.low = Decimal(str(row['low']))
        self.close = Decimal(str(row['close']))
        self.volume = Decimal(str(row.get('volume') or '0'))


def is_archive_session(session: BacktestSession) -> bool:
    return session.dataset.provider == 'ARCHIVE'


def get_current_bar(session: BacktestSession):
    if is_archive_session(session):
        ts = int(session.current_time or session.dataset.start_time or 0)
        row = query_archive_candle_at_or_before(session.symbol, ts)
        return _BarProxy(row) if row else None
    candles = get_session_candles(session)
    if not candles:
        return None
    return candles[max(0, min(len(candles) - 1, int(session.cursor_index)))]


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _q6(val: Decimal) -> Decimal:
    return val.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)


def _half_spread_price(session: BacktestSession) -> Decimal:
    spec = get_instrument_spec(session.symbol)
    if not session.spread_pips or session.spread_pips <= 0:
        return Decimal('0')
    return (Decimal(str(session.spread_pips)) / Decimal('2')) / spec.pip_multiplier


def _effective_contract_size(session: BacktestSession) -> Decimal:
    if session.contract_size_override and session.contract_size_override > 0:
        return Decimal(str(session.contract_size_override))
    return get_instrument_spec(session.symbol).contract_size


def _effective_quote_rate(session: BacktestSession, exit_price: Decimal) -> Decimal:
    rate = Decimal(str(session.quote_to_account_rate or '1'))
    spec = get_instrument_spec(session.symbol)
    if rate == Decimal('1') and spec.is_jpy_quote and exit_price > 0:
        return Decimal('1') / exit_price
    return rate


def calc_position_pnl(
    session: BacktestSession,
    side: str,
    lot_size: Decimal,
    entry_price: Decimal,
    exit_price: Decimal,
    commission: Decimal = Decimal('0.00'),
) -> tuple[Decimal, Decimal]:
    """Return `(pips, net_pnl)` using Decimal math consistent with pnl.py."""
    spec = get_instrument_spec(session.symbol)
    diff = (exit_price - entry_price) if side == 'BUY' else (entry_price - exit_price)
    pips = _q2(diff * spec.pip_multiplier)
    contract_size = _effective_contract_size(session)
    rate = _effective_quote_rate(session, exit_price)
    gross_pnl = diff * lot_size * contract_size * rate
    return pips, _q2(gross_pnl - commission)


def calc_risk_amount(
    session: BacktestSession,
    side: str,
    lot_size: Decimal,
    entry_price: Decimal,
    stop_loss: Optional[Decimal],
) -> Decimal:
    if stop_loss is None or stop_loss <= 0:
        return Decimal('0.00')
    sl_diff = (entry_price - stop_loss) if side == 'BUY' else (stop_loss - entry_price)
    if sl_diff <= 0:
        return Decimal('0.00')
    contract_size = _effective_contract_size(session)
    rate = _effective_quote_rate(session, stop_loss)
    return _q2(sl_diff * lot_size * contract_size * rate)


def compute_lot_size_for_risk(
    session: BacktestSession,
    risk_pct: Decimal,
    entry_price: Decimal,
    stop_loss: Decimal,
) -> Decimal:
    risk_pct = _to_finite_decimal(risk_pct, 'risk_pct')
    entry_price = _to_finite_decimal(entry_price, 'entry_price')
    stop_loss = _to_finite_decimal(stop_loss, 'stop_loss')
    if risk_pct > MAX_RISK_PCT:
        raise ValueError(f'risk_pct must not exceed {MAX_RISK_PCT}.')
    if risk_pct <= 0 or entry_price <= 0 or stop_loss <= 0:
        return Decimal('0.10')
    distance = abs(entry_price - stop_loss)
    if distance == 0:
        return Decimal('0.10')
    risk_dollars = Decimal(str(session.current_balance)) * (risk_pct / Decimal('100'))
    contract_size = _effective_contract_size(session)
    rate = _effective_quote_rate(session, stop_loss)
    per_lot_risk = distance * contract_size * rate
    if per_lot_risk <= 0:
        return Decimal('0.10')
    lots = (risk_dollars / per_lot_risk).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return min(MAX_LOT_SIZE, max(Decimal('0.01'), lots))


def get_session_candles(session: BacktestSession) -> list[BacktestCandle]:
    return list(BacktestCandle.objects.filter(dataset=session.dataset).order_by('time'))


def _validate_order_levels(side: str, entry: Decimal, sl: Optional[Decimal], tp: Optional[Decimal]) -> None:
    entry = _to_finite_decimal(entry, 'entry_price')
    if entry <= 0:
        raise ValueError('Entry price must be greater than 0.')
    if sl is not None:
        sl = _to_finite_decimal(sl, 'stop_loss')
        if sl > 0:
            if side == 'BUY' and sl >= entry:
                raise ValueError('Stop loss must be below entry price for a BUY order.')
            if side == 'SELL' and sl <= entry:
                raise ValueError('Stop loss must be above entry price for a SELL order.')
    if tp is not None:
        tp = _to_finite_decimal(tp, 'take_profit')
        if tp > 0:
            if side == 'BUY' and tp <= entry:
                raise ValueError('Take profit must be above entry price for a BUY order.')
            if side == 'SELL' and tp >= entry:
                raise ValueError('Take profit must be below entry price for a SELL order.')


def _close_order_slice(
    session: BacktestSession,
    order: BacktestOrder,
    exit_price: Decimal,
    close_time: int,
    close_lots: Decimal,
    reason: str,
) -> BacktestTrade:
    full_close = close_lots >= order.lot_size
    actual_lots = order.lot_size if full_close else close_lots
    comm = _q2(Decimal(str(session.commission_per_lot or '0')) * actual_lots)
    pips, net_pnl = calc_position_pnl(session, order.side, actual_lots, order.entry_price, exit_price, comm)

    slice_risk = calc_risk_amount(session, order.side, actual_lots, order.entry_price, order.stop_loss)
    realized_r = _q2(net_pnl / slice_risk) if slice_risk > 0 else None
    outcome = 'WIN' if net_pnl > 0 else 'LOSS' if net_pnl < 0 else 'BE'

    trade = BacktestTrade.objects.create(
        session=session,
        order=order,
        symbol=session.symbol,
        side=order.side,
        lot_size=actual_lots,
        entry_price=_q6(order.entry_price),
        exit_price=_q6(exit_price),
        stop_loss=order.stop_loss,
        take_profit=order.take_profit,
        opened_at_time=order.opened_at_time or close_time,
        closed_at_time=close_time,
        pips=pips,
        commission=comm,
        profit_loss=net_pnl,
        realized_r=realized_r,
        close_reason=reason,
        outcome=outcome,
    )

    order.commission_paid = _q2(order.commission_paid + comm)
    order.realized_pnl = _q2(order.realized_pnl + net_pnl)
    if full_close:
        order.lot_size = Decimal('0.0000')
        order.status = 'CLOSED'
        order.exit_price = _q6(exit_price)
        order.closed_at_time = close_time
        order.close_reason = reason
        if order.risk_amount and order.risk_amount > 0:
            order.realized_r = _q2(order.realized_pnl / order.risk_amount)
    else:
        order.lot_size = (order.lot_size - actual_lots).quantize(Decimal('0.0001'))
        order.close_reason = 'PARTIAL'
    order.save()

    session.current_balance = _q2(Decimal(str(session.current_balance)) + net_pnl)
    session.save(update_fields=['current_balance', 'updated_at'])
    return trade


def place_order(
    session: BacktestSession,
    *,
    side: str,
    order_type: str,
    current_candle: BacktestCandle,
    lot_size: Optional[Decimal] = None,
    risk_pct: Optional[Decimal] = None,
    entry_price: Optional[Decimal] = None,
    stop_loss: Optional[Decimal] = None,
    take_profit: Optional[Decimal] = None,
    notes: str = '',
) -> BacktestOrder:
    side_u = side.upper()
    otype_u = order_type.upper()
    if side_u not in ('BUY', 'SELL'):
        raise ValueError('Side must be BUY or SELL.')
    if otype_u not in ('MARKET', 'LIMIT', 'STOP'):
        raise ValueError('Order type must be MARKET, LIMIT, or STOP.')

    half_spread = _half_spread_price(session)
    if otype_u == 'MARKET':
        base_px = Decimal(str(current_candle.close))
        fill_px = _q6(base_px + half_spread if side_u == 'BUY' else max(Decimal('0.000001'), base_px - half_spread))
        status_val = 'OPEN'
        opened_time = int(current_candle.time)
    else:
        if entry_price is None:
            raise ValueError('Pending LIMIT/STOP orders require a positive entry_price.')
        ep_dec = _to_finite_decimal(entry_price, 'entry_price')
        if ep_dec <= 0:
            raise ValueError('Pending LIMIT/STOP orders require a positive entry_price.')
        fill_px = _q6(ep_dec)
        status_val = 'PENDING'
        opened_time = None

    sl_dec = _to_finite_decimal(stop_loss, 'stop_loss') if stop_loss not in (None, '') else None
    tp_dec = _to_finite_decimal(take_profit, 'take_profit') if take_profit not in (None, '') else None
    sl_val = _q6(sl_dec) if sl_dec is not None and sl_dec > 0 else None
    tp_val = _q6(tp_dec) if tp_dec is not None and tp_dec > 0 else None
    _validate_order_levels(side_u, fill_px, sl_val, tp_val)

    lot_dec = _to_finite_decimal(lot_size, 'lot_size') if lot_size not in (None, '') else None
    risk_dec = _to_finite_decimal(risk_pct, 'risk_pct') if risk_pct not in (None, '') else None
    if risk_dec is not None and risk_dec > MAX_RISK_PCT:
        raise ValueError(f'risk_pct must not exceed {MAX_RISK_PCT}.')
    if (lot_dec is None or lot_dec <= 0) and risk_dec is not None and risk_dec > 0 and sl_val:
        lots = compute_lot_size_for_risk(session, risk_dec, fill_px, sl_val)
    else:
        lots = lot_dec if lot_dec is not None else Decimal('0')
    if lots <= 0:
        raise ValueError('lot_size must be positive (or provide risk_pct with stop_loss).')
    if lots > MAX_LOT_SIZE:
        raise ValueError(f'lot_size must not exceed {MAX_LOT_SIZE}.')

    lots = lots.quantize(Decimal('0.0001'))
    risk_amt = calc_risk_amount(session, side_u, lots, fill_px, sl_val)

    return BacktestOrder.objects.create(
        session=session,
        side=side_u,
        order_type=otype_u,
        status=status_val,
        lot_size=lots,
        initial_lot_size=lots,
        entry_price=fill_px,
        stop_loss=sl_val,
        take_profit=tp_val,
        opened_at_time=opened_time,
        risk_amount=risk_amt,
        notes=(notes or '')[:1000],
    )


def _check_candle_fills(session: BacktestSession, candle: BacktestCandle) -> None:
    high = Decimal(str(candle.high))
    low = Decimal(str(candle.low))
    ts = int(candle.time)

    # 1. Trigger eligible pending orders
    for order in list(BacktestOrder.objects.filter(session=session, status='PENDING')):
        entry = Decimal(str(order.entry_price))
        triggered = False
        if order.order_type == 'LIMIT':
            if order.side == 'BUY' and low <= entry:
                triggered = True
            elif order.side == 'SELL' and high >= entry:
                triggered = True
        elif order.order_type == 'STOP':
            if order.side == 'BUY' and high >= entry:
                triggered = True
            elif order.side == 'SELL' and low <= entry:
                triggered = True
        if triggered:
            order.status = 'OPEN'
            order.opened_at_time = ts
            order.save(update_fields=['status', 'opened_at_time'])

    # 2. Check open positions for SL/TP (conservative rule: SL wins if both hit in same candle!)
    for order in list(BacktestOrder.objects.filter(session=session, status='OPEN')):
        sl = Decimal(str(order.stop_loss)) if order.stop_loss else None
        tp = Decimal(str(order.take_profit)) if order.take_profit else None

        sl_hit = False
        tp_hit = False
        if order.side == 'BUY':
            if sl and low <= sl:
                sl_hit = True
            if tp and high >= tp:
                tp_hit = True
        else:
            if sl and high >= sl:
                sl_hit = True
            if tp and low <= tp:
                tp_hit = True

        if sl_hit:
            _close_order_slice(session, order, sl, ts, order.lot_size, 'SL')
        elif tp_hit:
            _close_order_slice(session, order, tp, ts, order.lot_size, 'TP')


def advance_session_to(session: BacktestSession, target_cursor_index: int) -> BacktestSession:
    candles = get_session_candles(session)
    if not candles:
        raise ValueError('Dataset has no candles.')
    clamped = max(0, min(len(candles) - 1, int(target_cursor_index)))
    if clamped <= session.cursor_index:
        return session

    with transaction.atomic():
        for idx in range(session.cursor_index + 1, clamped + 1):
            _check_candle_fills(session, candles[idx])
        session.cursor_index = clamped
        session.save(update_fields=['cursor_index', 'updated_at'])
    return session


def advance_archive_session_by(session: BacktestSession, steps: int = 1, timeframe: Optional[str] = None) -> BacktestSession:
    cur_ts = int(session.current_time or session.dataset.start_time or 0)
    tf = normalize_timeframe(timeframe or session.base_timeframe)
    target_ts = query_archive_step_target(session.symbol, tf, cur_ts, max(1, min(1000, int(steps or 1))))
    if target_ts is None or target_ts <= cur_ts:
        return session
    return jump_archive_session_to(session, target_ts)


def rewind_archive_session_by(session: BacktestSession, steps: int = 1, timeframe: Optional[str] = None) -> BacktestSession:
    cur_ts = int(session.current_time or session.dataset.start_time or 0)
    tf = normalize_timeframe(timeframe or session.base_timeframe)
    target_ts = query_archive_step_target(session.symbol, tf, cur_ts, -max(1, min(1000, int(steps or 1))))
    if target_ts is None or target_ts >= cur_ts:
        return session
    return jump_archive_session_to(session, target_ts)


def jump_archive_session_to(session: BacktestSession, target_time: int) -> BacktestSession:
    """Move an ARCHIVE session clock forward (simulating every base 1m fill!) or backward (clean rewind)."""
    start_ts = int(session.dataset.start_time or 0)
    end_ts = int(session.dataset.end_time or target_time)
    clamped_ts = max(start_ts, min(end_ts, int(target_time)))
    cur_ts = int(session.current_time or start_ts)
    if clamped_ts == cur_ts:
        return session

    if clamped_ts > cur_ts:
        # Simulate fills across every underlying base bar (e.g. 1min) in (cur_ts, clamped_ts]
        # Stream in 7-day chunks to stay memory-flat even for multi-year jumps!
        chunk_sec = 7 * 86400
        with transaction.atomic():
            chunk_start = cur_ts
            while chunk_start < clamped_ts:
                chunk_end = min(clamped_ts, chunk_start + chunk_sec)
                if BacktestOrder.objects.filter(session=session, status__in=['PENDING', 'OPEN']).exists():
                    bars = query_archive_range_bars(session.symbol, chunk_start, chunk_end)
                    for row in bars:
                        _check_candle_fills(session, _BarProxy(row))
                chunk_start = chunk_end
            session.current_time = clamped_ts
            session.save(update_fields=['current_time', 'updated_at'])
        return session

    # Rewind cleanly to `clamped_ts`
    with transaction.atomic():
        BacktestTrade.objects.filter(session=session, closed_at_time__gt=clamped_ts).delete()
        BacktestOrder.objects.filter(session=session, opened_at_time__gt=clamped_ts).delete()
        for order in BacktestOrder.objects.filter(session=session, closed_at_time__gt=clamped_ts):
            remaining_closures = list(order.closures.all())
            closed_lots = sum((Decimal(str(c.lot_size)) for c in remaining_closures), Decimal('0'))
            order.lot_size = max(Decimal('0'), Decimal(str(order.initial_lot_size)) - closed_lots)
            order.status = 'OPEN' if order.lot_size > 0 else 'CLOSED'
            if order.status == 'OPEN':
                order.exit_price = None
                order.closed_at_time = None
                order.close_reason = 'PARTIAL' if remaining_closures else ''
            order.realized_pnl = sum((Decimal(str(c.profit_loss)) for c in remaining_closures), Decimal('0.00'))
            order.commission_paid = sum((Decimal(str(c.commission)) for c in remaining_closures), Decimal('0.00'))
            order.save()

        realized_total = sum(
            (Decimal(str(t.profit_loss)) for t in BacktestTrade.objects.filter(session=session)),
            Decimal('0.00'),
        )
        session.current_balance = _q2(Decimal(str(session.starting_balance)) + realized_total)
        session.current_time = clamped_ts
        session.save(update_fields=['current_balance', 'current_time', 'updated_at'])
    return session


def rewind_session_to(session: BacktestSession, target_cursor_index: int) -> BacktestSession:
    candles = get_session_candles(session)
    if not candles:
        raise ValueError('Dataset has no candles.')
    clamped = max(0, min(len(candles) - 1, int(target_cursor_index)))
    cutoff_time = int(candles[clamped].time)

    with transaction.atomic():
        # Remove trades closed after cutoff & orders opened after cutoff
        BacktestTrade.objects.filter(session=session, closed_at_time__gt=cutoff_time).delete()
        BacktestOrder.objects.filter(session=session, opened_at_time__gt=cutoff_time).delete()

        # Re-open orders whose exit occurred after cutoff
        for order in BacktestOrder.objects.filter(session=session, closed_at_time__gt=cutoff_time):
            remaining_closures = list(order.closures.all())
            closed_lots = sum((Decimal(str(c.lot_size)) for c in remaining_closures), Decimal('0'))
            order.lot_size = max(Decimal('0'), Decimal(str(order.initial_lot_size)) - closed_lots)
            order.status = 'OPEN' if order.lot_size > 0 else 'CLOSED'
            if order.status == 'OPEN':
                order.exit_price = None
                order.closed_at_time = None
                order.close_reason = 'PARTIAL' if remaining_closures else ''
            order.realized_pnl = sum((Decimal(str(c.profit_loss)) for c in remaining_closures), Decimal('0.00'))
            order.commission_paid = sum((Decimal(str(c.commission)) for c in remaining_closures), Decimal('0.00'))
            order.save()

        realized_total = sum(
            (Decimal(str(t.profit_loss)) for t in BacktestTrade.objects.filter(session=session)),
            Decimal('0.00'),
        )
        session.current_balance = _q2(Decimal(str(session.starting_balance)) + realized_total)
        session.cursor_index = clamped
        session.save(update_fields=['current_balance', 'cursor_index', 'updated_at'])
    return session


def close_order_manual(
    session: BacktestSession,
    order: BacktestOrder,
    current_candle: BacktestCandle,
    close_lots: Optional[Decimal] = None,
) -> BacktestTrade:
    if order.status != 'OPEN':
        raise ValueError('Only OPEN positions can be closed.')
    half_spread = _half_spread_price(session)
    base_px = Decimal(str(current_candle.close))
    exit_px = _q6(max(Decimal('0.000001'), base_px - half_spread) if order.side == 'BUY' else base_px + half_spread)

    close_dec = _to_finite_decimal(close_lots, 'close_lots') if close_lots not in (None, '') else None
    lots_to_close = close_dec if close_dec is not None and close_dec > 0 else order.lot_size
    if lots_to_close > MAX_LOT_SIZE:
        raise ValueError(f'close_lots must not exceed {MAX_LOT_SIZE}.')
    if lots_to_close > order.lot_size:
        lots_to_close = order.lot_size
    reason = 'PARTIAL' if lots_to_close < order.lot_size else 'MANUAL'
    with transaction.atomic():
        return _close_order_slice(session, order, exit_px, int(current_candle.time), lots_to_close, reason)


def modify_order(
    session: BacktestSession,
    order: BacktestOrder,
    *,
    stop_loss: Optional[Decimal] = None,
    take_profit: Optional[Decimal] = None,
    breakeven: bool = False,
) -> BacktestOrder:
    if order.status not in ('OPEN', 'PENDING'):
        raise ValueError('Only OPEN or PENDING orders can be modified.')

    sl_dec = _to_finite_decimal(stop_loss, 'stop_loss') if stop_loss not in (None, '') else None
    tp_dec = _to_finite_decimal(take_profit, 'take_profit') if take_profit not in (None, '') else None
    new_sl = order.entry_price if breakeven else (
        _q6(sl_dec) if sl_dec is not None and sl_dec > 0 else None
        if stop_loss is not None else order.stop_loss
    )
    new_tp = (
        _q6(tp_dec) if tp_dec is not None and tp_dec > 0 else None
        if take_profit is not None else order.take_profit
    )
    if not breakeven:
        _validate_order_levels(order.side, order.entry_price, new_sl, new_tp)

    order.stop_loss = new_sl
    order.take_profit = new_tp
    order.risk_amount = calc_risk_amount(session, order.side, order.lot_size, order.entry_price, order.stop_loss)
    order.save(update_fields=['stop_loss', 'take_profit', 'risk_amount'])
    return order


def get_session_analytics(session: BacktestSession, current_candle: Optional[BacktestCandle] = None) -> dict:
    trades = list(BacktestTrade.objects.filter(session=session).order_by('closed_at_time', 'id'))
    open_orders = list(BacktestOrder.objects.filter(session=session, status='OPEN'))

    starting = Decimal(str(session.starting_balance))
    balance = Decimal(str(session.current_balance))

    floating = Decimal('0.00')
    if current_candle is not None:
        mark = Decimal(str(current_candle.close))
        for o in open_orders:
            _, pnl = calc_position_pnl(session, o.side, o.lot_size, o.entry_price, mark, Decimal('0.00'))
            floating += pnl

    wins = [t for t in trades if t.profit_loss > 0]
    losses = [t for t in trades if t.profit_loss < 0]
    be = [t for t in trades if t.profit_loss == 0]
    total = len(trades)
    win_rate = round((len(wins) / total) * 100, 2) if total else 0.0

    gross_win = sum((t.profit_loss for t in wins), Decimal('0.00'))
    gross_loss = sum((abs(t.profit_loss) for t in losses), Decimal('0.00'))
    profit_factor = float(_q2(gross_win / gross_loss)) if gross_loss > 0 else float(_q2(gross_win))

    r_vals = [t.realized_r for t in trades if t.realized_r is not None]
    avg_r = float(_q2(sum(r_vals, Decimal('0.00')) / len(r_vals))) if r_vals else 0.0

    net_pnl = balance - starting
    return_pct = float(_q2((net_pnl / starting) * Decimal('100'))) if starting > 0 else 0.0

    running = starting
    peak = starting
    max_dd = Decimal('0.00')
    curve = [{'index': 0, 'time': session.dataset.start_time or 0, 'equity': float(_q2(starting))}]
    for i, t in enumerate(trades, start=1):
        running += t.profit_loss
        if running > peak:
            peak = running
        dd = peak - running
        if dd > max_dd:
            max_dd = dd
        curve.append({'index': i, 'time': int(t.closed_at_time), 'equity': float(_q2(running))})

    max_dd_pct = float(_q2((max_dd / peak) * Decimal('100'))) if peak > 0 else 0.0

    return {
        'starting_balance': float(_q2(starting)),
        'current_balance': float(_q2(balance)),
        'floating_pnl': float(_q2(floating)),
        'equity': float(_q2(balance + floating)),
        'net_pnl': float(_q2(net_pnl)),
        'return_pct': return_pct,
        'total_trades': total,
        'wins': len(wins),
        'losses': len(losses),
        'be': len(be),
        'win_rate': win_rate,
        'profit_factor': profit_factor,
        'avg_r': avg_r,
        'max_drawdown': float(_q2(max_dd)),
        'max_drawdown_pct': max_dd_pct,
        'equity_curve': curve,
    }
