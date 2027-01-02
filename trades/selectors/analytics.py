from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import logging
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.cache import cache
from django.db import NotSupportedError, OperationalError, ProgrammingError
from django.db.models import Avg, Case, Count, DecimalField, F, Max, Min, Q, Sum, When, Window
from django.db.models.functions import Coalesce, TruncMonth

from ..cache import get_user_analytics_cache_version
from ..middleware import get_current_request_id
from ..models import EconomicEvent, MistakeTag, ShareLink, Strategy, Trade, TradingAccount, UserProfile
from ..services.habit_audit import run_habit_audit
from ..services.pnl import get_instrument_spec
from ..services.risk_engine import AccountRuleConfig, evaluate_account_risk, resolve_trading_day

logger = logging.getLogger(__name__)
BOOTSTRAP_CACHE_SCHEMA_VER = 2


def _round2(val) -> float:
    return float(Decimal(str(val or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def _round1(val) -> float:
    return float(Decimal(str(val or 0)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))


def _filtered_trades(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
):
    qs = Trade.objects.filter(user=user).select_related('account')
    if account_id:
        qs = qs.filter(account_id=account_id)
    if account_type and account_type.upper() != 'ALL':
        qs = qs.filter(account__account_type=account_type.strip())
    if account_name and account_name.upper() != 'ALL':
        qs = qs.filter(account__name__iexact=account_name.strip())
    return qs


def _calc_profit_factor(win_amount, loss_amount) -> float:
    win_dec = Decimal(str(win_amount or 0))
    loss_dec = Decimal(str(loss_amount or 0))
    if loss_dec != 0:
        return _round2(abs(win_dec / loss_dec))
    return _round2(win_dec)


def _compute_streak(trades_qs) -> dict:
    recent = list(
        trades_qs.order_by('-trade_date', '-executed_at', '-id')
        .values('outcome', 'profit_loss')[:50]
    )
    if not recent:
        return {'type': 'none', 'count': 0}

    first = recent[0]
    first_outcome = first['outcome'] or (
        'WIN' if (first['profit_loss'] or 0) > 0 else 'LOSS' if (first['profit_loss'] or 0) < 0 else 'BE'
    )
    if first_outcome == 'BE':
        return {'type': 'neutral', 'count': 0}

    count = 0
    for item in recent:
        outcome = item['outcome'] or (
            'WIN' if (item['profit_loss'] or 0) > 0 else 'LOSS' if (item['profit_loss'] or 0) < 0 else 'BE'
        )
        if outcome == first_outcome:
            count += 1
        else:
            break

    return {'type': 'win' if first_outcome == 'WIN' else 'loss', 'count': count}


def get_overview_stats(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> dict:
    trades = _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
    total_trades = trades.count()

    if total_trades == 0:
        return {
            'total_pnl': 0.0,
            'total_pips': 0.0,
            'win_rate': 0.0,
            'win_loss_record': '0W / 0L',
            'wins': 0,
            'losses': 0,
            'be': 0,
            'avg_win': 0.0,
            'avg_loss': 0.0,
            'avg_rr': 0.0,
            'profit_factor': 0.0,
            'total_trades': 0,
            'best_trade': 0.0,
            'worst_trade': 0.0,
            'avg_hold_minutes': 0.0,
            'streak': {'type': 'none', 'count': 0},
        }

    dec_zero = Decimal('0.00')
    dec_field = DecimalField(max_digits=16, decimal_places=2)
    stats = trades.aggregate(
        total_pnl=Sum('profit_loss'),
        total_pips=Sum('pips'),
        avg_rr=Avg('risk_reward'),
        winning_trades=Count(Case(When(profit_loss__gt=0, then=1))),
        losing_trades=Count(Case(When(profit_loss__lt=0, then=1))),
        be_trades=Count(Case(When(profit_loss=0, then=1))),
        total_win_amount=Sum(Case(When(profit_loss__gt=0, then='profit_loss'), default=dec_zero, output_field=dec_field)),
        total_loss_amount=Sum(Case(When(profit_loss__lt=0, then='profit_loss'), default=dec_zero, output_field=dec_field)),
        avg_win=Avg(Case(When(profit_loss__gt=0, then='profit_loss'), output_field=dec_field)),
        avg_loss=Avg(Case(When(profit_loss__lt=0, then='profit_loss'), output_field=dec_field)),
        best_trade=Max('profit_loss'),
        worst_trade=Min('profit_loss'),
        avg_hold_minutes=Avg('hold_duration_minutes'),
    )

    wins = stats['winning_trades'] or 0
    losses = stats['losing_trades'] or 0
    be = stats['be_trades'] or 0
    win_rate = round((wins / total_trades) * 100, 2)
    profit_factor = _calc_profit_factor(stats['total_win_amount'], stats['total_loss_amount'])

    return {
        'total_pnl': _round2(stats['total_pnl']),
        'total_pips': _round2(stats['total_pips']),
        'win_rate': win_rate,
        'win_loss_record': f'{wins}W / {losses}L',
        'wins': wins,
        'losses': losses,
        'be': be,
        'avg_win': _round2(stats['avg_win']),
        'avg_loss': _round2(stats['avg_loss']),
        'avg_rr': _round2(stats['avg_rr']),
        'profit_factor': profit_factor,
        'total_trades': total_trades,
        'best_trade': _round2(stats['best_trade']),
        'worst_trade': _round2(stats['worst_trade']),
        'avg_hold_minutes': _round1(stats['avg_hold_minutes']),
        'streak': _compute_streak(trades),
    }


def get_statistics(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> dict:
    trades = _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)

    sessions = trades.values('trading_session').annotate(
        trades=Count('id'),
        total_pnl=Sum('profit_loss'),
        wins=Count(Case(When(profit_loss__gt=0, then=1))),
    )
    session_breakdown = []
    for s in sessions:
        if s['trading_session']:
            count = s['trades'] or 0
            session_breakdown.append({
                'session': s['trading_session'],
                'trades': count,
                'total_pnl': _round2(s['total_pnl']),
                'win_rate': round(((s['wins'] or 0) / count) * 100, 2) if count else 0.0,
            })

    monthly_stats = (
        trades.annotate(month=TruncMonth('trade_date'))
        .values('month')
        .annotate(total_pnl=Sum('profit_loss'))
        .order_by('month')
    )
    monthly_pnl = [
        {
            'month': m['month'].strftime('%Y-%m'),
            'total_pnl': _round2(m['total_pnl']),
        }
        for m in monthly_stats
        if m['month'] is not None
    ]

    pair_rows = (
        trades.values('market_pair')
        .annotate(
            pnl=Sum('profit_loss'),
            trades=Count('id'),
            wins=Count(Case(When(profit_loss__gt=0, then=1))),
            losses=Count(Case(When(profit_loss__lt=0, then=1))),
        )
        .order_by('-pnl')[:5]
    )
    pair_leaderboard = [
        {
            'pair': row['market_pair'],
            'pnl': _round2(row['pnl']),
            'trades': row['trades'],
            'wins': row['wins'],
            'losses': row['losses'],
        }
        for row in pair_rows
    ]

    return {
        'session_breakdown': session_breakdown,
        'monthly_pnl': monthly_pnl,
        'pair_leaderboard': pair_leaderboard,
    }


def _timeframe_cutoff(timeframe: str, user_tz: str = 'America/New_York') -> Optional[date]:
    tf = (timeframe or 'ALL').upper()
    today = resolve_trading_day(user_tz=user_tz, rollover_hour=0)
    if tf == '30D':
        return today - timedelta(days=30)
    if tf == '90D':
        return today - timedelta(days=90)
    if tf == 'YTD':
        return date(today.year, 1, 1)
    return None


def _compute_per_trade_running_equity_python(trades_qs) -> list[dict]:
    """Ordered Python Decimal fallback when SQL window functions are unavailable on the DB engine."""
    ordered_rows = trades_qs.order_by('trade_date', 'executed_at', 'id').values(
        'id', 'trade_date', 'market_pair', 'buy_sell',
        'trading_session', 'outcome', 'profit_loss',
    )
    running = Decimal('0.00')
    per_trade = []
    for idx, t in enumerate(ordered_rows, start=1):
        pnl_dec = Decimal(str(t['profit_loss'] or 0))
        running += pnl_dec
        pnl = _round2(pnl_dec)
        equity = _round2(running)
        date_str = t['trade_date'].strftime('%b %d') if t['trade_date'] else f'T#{idx}'
        per_trade.append({
            'index': idx,
            'label': f'Trade #{idx} ({date_str})',
            'date': date_str,
            'pair': t['market_pair'],
            'buy_sell': t['buy_sell'],
            'session': t['trading_session'],
            'outcome': t['outcome'] or ('WIN' if pnl > 0 else 'LOSS' if pnl < 0 else 'BE'),
            'pnl': pnl,
            'equity': equity,
        })
    return per_trade


def get_equity_curve(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
    timeframe: str = 'ALL',
) -> dict:
    """Compute monthly and per-trade cumulative equity series using SQL window functions with safe fallback."""
    profile = UserProfile.objects.filter(user=user).only('timezone').first()
    user_tz = profile.timezone if profile else 'America/New_York'
    trades = _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
    cutoff = _timeframe_cutoff(timeframe, user_tz=user_tz)
    if cutoff is not None:
        filtered = trades.filter(trade_date__gte=cutoff)
        if filtered.exists():
            trades = filtered

    monthly_rows = list(
        trades.annotate(month=TruncMonth('trade_date'))
        .values('month')
        .annotate(total_pnl=Sum('profit_loss'))
        .order_by('month')
    )
    monthly = []
    cum_monthly = Decimal('0.00')
    for row in monthly_rows:
        if row['month'] is None:
            continue
        pnl_dec = Decimal(str(row['total_pnl'] or 0))
        cum_monthly += pnl_dec
        label = row['month'].strftime('%Y-%m')
        monthly.append({
            'month': label,
            'label': label,
            'pnl': _round2(pnl_dec),
            'equity': _round2(cum_monthly),
        })

    try:
        per_trade_qs = list(
            trades.order_by('trade_date', 'executed_at', 'id')
            .annotate(
                running_equity=Coalesce(
                    Window(
                        expression=Sum('profit_loss'),
                        order_by=[F('trade_date').asc(), F('executed_at').asc(), F('id').asc()],
                    ),
                    Decimal('0.00'),
                    output_field=DecimalField(max_digits=16, decimal_places=2),
                )
            )
            .values(
                'id', 'trade_date', 'market_pair', 'buy_sell',
                'trading_session', 'outcome', 'profit_loss', 'running_equity',
            )
        )
        per_trade = []
        for idx, t in enumerate(per_trade_qs, start=1):
            pnl = _round2(t['profit_loss'])
            equity = _round2(t['running_equity'])
            date_str = t['trade_date'].strftime('%b %d') if t['trade_date'] else f'T#{idx}'
            per_trade.append({
                'index': idx,
                'label': f'Trade #{idx} ({date_str})',
                'date': date_str,
                'pair': t['market_pair'],
                'buy_sell': t['buy_sell'],
                'session': t['trading_session'],
                'outcome': t['outcome'] or ('WIN' if pnl > 0 else 'LOSS' if pnl < 0 else 'BE'),
                'pnl': pnl,
                'equity': equity,
            })
    except (OperationalError, ProgrammingError, NotSupportedError) as exc:
        logger.warning(
            'equity_curve_window_fallback request_id=%s error_type=%s db_code=%s',
            get_current_request_id(),
            type(exc).__name__,
            exc.args[0] if exc.args and isinstance(exc.args[0], int) else None,
        )
        per_trade = _compute_per_trade_running_equity_python(trades)

    return {
        'timeframe': (timeframe or 'ALL').upper(),
        'monthly': monthly,
        'per_trade': per_trade,
    }


def get_calendar_summary(
    user,
    year: int,
    month: int,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> dict:
    """Return full month daily aggregations and trades without client-side pagination limits."""
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])

    grid_start = first_day - timedelta(days=first_day.weekday())
    grid_end = last_day + timedelta(days=(6 - last_day.weekday()))

    trades_qs = (
        _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
        .filter(trade_date__gte=grid_start, trade_date__lte=grid_end)
        .prefetch_related('strategies')
        .order_by('trade_date', 'executed_at', 'id')
    )

    from ..api.serializers import TradeSerializer
    serialized_trades = TradeSerializer(trades_qs, many=True).data

    days_map = defaultdict(lambda: {
        'pnl': Decimal('0.00'), 'pips': Decimal('0.00'),
        'wins': 0, 'losses': 0, 'be': 0, 'trades_count': 0,
    })
    for t in serialized_trades:
        key = str(t['trade_date']).split('T')[0]
        pnl = Decimal(str(t.get('profit_loss') or 0))
        pips = Decimal(str(t.get('pips') or 0))
        bucket = days_map[key]
        bucket['pnl'] += pnl
        bucket['pips'] += pips
        bucket['trades_count'] += 1
        if pnl > 0:
            bucket['wins'] += 1
        elif pnl < 0:
            bucket['losses'] += 1
        else:
            bucket['be'] += 1

    formatted_days = {
        k: {
            'pnl': _round2(v['pnl']),
            'pips': _round2(v['pips']),
            'wins': v['wins'],
            'losses': v['losses'],
            'be': v['be'],
            'trades_count': v['trades_count'],
        }
        for k, v in days_map.items()
    }

    return {
        'year': year,
        'month': month,
        'grid_start': grid_start.isoformat(),
        'grid_end': grid_end.isoformat(),
        'days': formatted_days,
        'trades': serialized_trades,
    }


def _acct_to_rule_config(acct: TradingAccount) -> AccountRuleConfig:
    return AccountRuleConfig(
        account_name=acct.name,
        account_type=acct.account_type,
        starting_balance=acct.starting_balance,
        daily_loss_limit=acct.daily_loss_limit,
        max_drawdown_limit=acct.max_drawdown_limit,
        drawdown_mode=acct.drawdown_mode,
        profit_target=acct.profit_target,
        currency=acct.currency,
        rollover_hour=acct.rollover_hour,
        consistency_target_pct=acct.consistency_target_pct,
        min_trading_days=acct.min_trading_days,
        max_lot_size=acct.max_lot_size,
    )


def _resolve_account_rules(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> AccountRuleConfig:
    qs = TradingAccount.objects.filter(user=user, is_active=True)
    if account_id:
        acct = qs.filter(id=account_id).first()
        if acct:
            return _acct_to_rule_config(acct)

    if account_type and account_type.upper() != 'ALL':
        qs = qs.filter(account_type=account_type.strip())
    if account_name and account_name.upper() != 'ALL':
        acct = qs.filter(name__iexact=account_name.strip()).first()
        if acct:
            return _acct_to_rule_config(acct)

    accounts = list(qs)
    if len(accounts) == 1:
        return _acct_to_rule_config(accounts[0])

    if len(accounts) > 1:
        label = (
            account_name
            if (account_name and account_name.upper() != 'ALL')
            else (account_type if (account_type and account_type.upper() != 'ALL') else 'All Accounts')
        )
        max_lots = [a.max_lot_size for a in accounts if a.max_lot_size is not None]
        cons_targets = [a.consistency_target_pct for a in accounts if a.consistency_target_pct and a.consistency_target_pct > 0]
        return AccountRuleConfig(
            account_name=label,
            account_type=account_type or 'ALL',
            starting_balance=sum((a.starting_balance for a in accounts), Decimal('0.00')),
            daily_loss_limit=sum((a.daily_loss_limit for a in accounts), Decimal('0.00')),
            max_drawdown_limit=sum((a.max_drawdown_limit for a in accounts), Decimal('0.00')),
            drawdown_mode='TRAILING',
            profit_target=sum((a.profit_target for a in accounts), Decimal('0.00')),
            currency=accounts[0].currency,
            rollover_hour=accounts[0].rollover_hour,
            consistency_target_pct=min(cons_targets) if cons_targets else Decimal('0.00'),
            min_trading_days=max((a.min_trading_days for a in accounts), default=0),
            max_lot_size=max(max_lots) if max_lots else None,
        )

    return AccountRuleConfig(
        account_name=(account_name if (account_name and account_name.upper() != 'ALL') else account_type or 'Institutional Rule Engine'),
        account_type=account_type or 'PROP_FIRM',
    )


def get_prop_risk_status(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> dict:
    """Compute timezone-aware prop-firm risk status backed by SQL-aggregated & cached reads."""
    profile = UserProfile.objects.filter(user=user).only('timezone').first()
    user_tz = profile.timezone if profile and profile.timezone else 'America/New_York'
    rules = _resolve_account_rules(
        user,
        account_type=account_type,
        account_name=account_name,
        account_id=account_id,
    )
    ref_day = resolve_trading_day(user_tz=user_tz, rollover_hour=rules.rollover_hour)

    ver = get_user_analytics_cache_version(user.id)
    filter_sig = hashlib.sha256(
        f"{account_id or 0}:{account_type or 'ALL'}:{account_name or 'ALL'}:{ref_day.isoformat()}".encode('utf-8')
    ).hexdigest()[:16]
    cache_key = f"edgeforge:risk:v{ver}:u{user.id}:{filter_sig}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    trades_qs = _filtered_trades(
        user,
        account_type=account_type,
        account_name=account_name,
        account_id=account_id,
    ).order_by('trade_date', 'executed_at', 'id').values(
        'id', 'trade_date', 'executed_at', 'profit_loss', 'lot_size', 'outcome', 'created_at'
    )

    result = evaluate_account_risk(
        trades_qs,
        rules,
        reference_date=ref_day,
        user_tz=user_tz,
        rollover_hour=rules.rollover_hour,
    )
    cache.set(cache_key, result, timeout=300)
    return result


def _format_agg_metrics(row: dict) -> dict:
    count = row['trades_count'] or 0
    wins = row['wins'] or 0
    losses = row['losses'] or 0
    be = row['be'] or 0
    return {
        'trades_count': count,
        'wins': wins,
        'losses': losses,
        'be': be,
        'total_pnl': _round2(row['total_pnl']),
        'total_pips': _round1(row['total_pips']),
        'win_rate': round((wins / count) * 100, 1) if count else 0.0,
        'profit_factor': _calc_profit_factor(row['total_win_amount'], row['total_loss_amount']),
        'avg_win': _round2(row['avg_win']),
        'avg_loss': _round2(row['avg_loss']),
        'avg_rr': _round2(row['avg_rr']),
        'best_trade': _round2(row['best_trade']),
        'worst_trade': _round2(row['worst_trade']),
    }


def get_accounts_summary(user) -> dict:
    """Aggregate all trading accounts using SQL GROUP BY over normalized TradingAccount FKs."""
    trades = Trade.objects.filter(user=user).select_related('account')
    dec_zero = Decimal('0.00')
    dec_field = DecimalField(max_digits=16, decimal_places=2)

    grouped_rows = list(
        trades.values('account__account_type', 'account__name').annotate(
            trades_count=Count('id'),
            total_pnl=Sum('profit_loss'),
            total_pips=Sum('pips'),
            wins=Count(Case(When(profit_loss__gt=0, then=1))),
            losses=Count(Case(When(profit_loss__lt=0, then=1))),
            be=Count(Case(When(profit_loss=0, then=1))),
            total_win_amount=Sum(Case(When(profit_loss__gt=0, then='profit_loss'), default=dec_zero, output_field=dec_field)),
            total_loss_amount=Sum(Case(When(profit_loss__lt=0, then='profit_loss'), default=dec_zero, output_field=dec_field)),
            avg_win=Avg(Case(When(profit_loss__gt=0, then='profit_loss'), output_field=dec_field)),
            avg_loss=Avg(Case(When(profit_loss__lt=0, then='profit_loss'), output_field=dec_field)),
            avg_rr=Avg('risk_reward'),
            best_trade=Max('profit_loss'),
            worst_trade=Min('profit_loss'),
        )
    )

    configured_accounts = {
        (a.account_type, a.name.lower()): a
        for a in TradingAccount.objects.filter(user=user)
    }

    by_type = {
        code: {
            'account_type': code,
            'label': label,
            'trades_count': 0,
            'wins': 0,
            'losses': 0,
            'be': 0,
            'total_pnl': 0.0,
            'total_pips': 0.0,
            'win_rate': 0.0,
            'profit_factor': 0.0,
            'avg_win': 0.0,
            'avg_loss': 0.0,
            'avg_rr': 0.0,
            'best_trade': 0.0,
            'worst_trade': 0.0,
            'account_names': [],
            'sub_accounts': [],
            '_win_sum': Decimal('0.00'),
            '_loss_sum': Decimal('0.00'),
            '_avg_win_acc': Decimal('0.00'),
            '_avg_loss_acc': Decimal('0.00'),
            '_rr_sum': Decimal('0.00'),
            '_has_trades': False,
        }
        for code, label in TradingAccount.ACCOUNT_TYPE_CHOICES
    }

    seen_sub_keys = set()

    for row in grouped_rows:
        code = row['account__account_type']
        if code not in by_type:
            continue
        bucket = by_type[code]
        metrics = _format_agg_metrics(row)
        sub_name = (row['account__name'] or '').strip()

        bucket['trades_count'] += metrics['trades_count']
        bucket['wins'] += metrics['wins']
        bucket['losses'] += metrics['losses']
        bucket['be'] += metrics['be']
        bucket['total_pnl'] = _round2(Decimal(str(bucket['total_pnl'])) + Decimal(str(metrics['total_pnl'])))
        bucket['total_pips'] = _round1(Decimal(str(bucket['total_pips'])) + Decimal(str(metrics['total_pips'])))
        bucket['_win_sum'] += Decimal(str(row['total_win_amount'] or 0))
        bucket['_loss_sum'] += Decimal(str(row['total_loss_amount'] or 0))
        bucket['_avg_win_acc'] += Decimal(str(row['avg_win'] or 0)) * (row['wins'] or 0)
        bucket['_avg_loss_acc'] += Decimal(str(row['avg_loss'] or 0)) * (row['losses'] or 0)
        bucket['_rr_sum'] += Decimal(str(row['avg_rr'] or 0)) * (row['trades_count'] or 0)

        if not bucket['_has_trades']:
            bucket['best_trade'] = metrics['best_trade']
            bucket['worst_trade'] = metrics['worst_trade']
            bucket['_has_trades'] = True
        else:
            bucket['best_trade'] = max(bucket['best_trade'], metrics['best_trade'])
            bucket['worst_trade'] = min(bucket['worst_trade'], metrics['worst_trade'])

        if sub_name:
            acct_obj = configured_accounts.get((code, sub_name.lower()))
            seen_sub_keys.add((code, sub_name.lower()))
            bucket['account_names'].append(sub_name)
            sub_entry = {
                'id': acct_obj.id if acct_obj else None,
                'name': sub_name,
                'account_type': code,
                'daily_loss_limit': float(acct_obj.daily_loss_limit) if acct_obj else 2500.0,
                'max_drawdown_limit': float(acct_obj.max_drawdown_limit) if acct_obj else 5000.0,
                'profit_target': float(acct_obj.profit_target) if acct_obj else 5000.0,
                'starting_balance': float(acct_obj.starting_balance) if acct_obj else 100000.0,
                'drawdown_mode': acct_obj.drawdown_mode if acct_obj else 'TRAILING',
                **metrics,
            }
            bucket['sub_accounts'].append(sub_entry)

    for (code, key_name), acct_obj in configured_accounts.items():
        if (code, key_name) in seen_sub_keys or code not in by_type:
            continue
        bucket = by_type[code]
        bucket['account_names'].append(acct_obj.name)
        bucket['sub_accounts'].append({
            'id': acct_obj.id,
            'name': acct_obj.name,
            'account_type': code,
            'daily_loss_limit': float(acct_obj.daily_loss_limit),
            'max_drawdown_limit': float(acct_obj.max_drawdown_limit),
            'profit_target': float(acct_obj.profit_target),
            'starting_balance': float(acct_obj.starting_balance),
            'drawdown_mode': acct_obj.drawdown_mode,
            'trades_count': 0,
            'wins': 0,
            'losses': 0,
            'be': 0,
            'total_pnl': 0.0,
            'total_pips': 0.0,
            'win_rate': 0.0,
            'profit_factor': 0.0,
            'avg_win': 0.0,
            'avg_loss': 0.0,
            'avg_rr': 0.0,
            'best_trade': 0.0,
            'worst_trade': 0.0,
        })

    individual = []
    comb_count = 0
    comb_wins = 0
    comb_losses = 0
    comb_be = 0
    comb_pnl = Decimal('0.00')
    comb_pips = Decimal('0.0')
    comb_win_sum = Decimal('0.00')
    comb_loss_sum = Decimal('0.00')
    comb_avg_win_acc = Decimal('0.00')
    comb_avg_loss_acc = Decimal('0.00')
    comb_rr_sum = Decimal('0.00')
    comb_best = None
    comb_worst = None

    for code, _ in TradingAccount.ACCOUNT_TYPE_CHOICES:
        b = by_type[code]
        cnt = b['trades_count']
        if cnt > 0:
            b['win_rate'] = round((b['wins'] / cnt) * 100, 1)
            b['profit_factor'] = _calc_profit_factor(b['_win_sum'], b['_loss_sum'])
            b['avg_win'] = _round2(b['_avg_win_acc'] / b['wins']) if b['wins'] else 0.0
            b['avg_loss'] = _round2(b['_avg_loss_acc'] / b['losses']) if b['losses'] else 0.0
            b['avg_rr'] = _round2(b['_rr_sum'] / cnt)

            comb_count += cnt
            comb_wins += b['wins']
            comb_losses += b['losses']
            comb_be += b['be']
            comb_pnl += Decimal(str(b['total_pnl']))
            comb_pips += Decimal(str(b['total_pips']))
            comb_win_sum += b['_win_sum']
            comb_loss_sum += b['_loss_sum']
            comb_avg_win_acc += b['_avg_win_acc']
            comb_avg_loss_acc += b['_avg_loss_acc']
            comb_rr_sum += b['_rr_sum']
            comb_best = b['best_trade'] if comb_best is None else max(comb_best, b['best_trade'])
            comb_worst = b['worst_trade'] if comb_worst is None else min(comb_worst, b['worst_trade'])

        for tmp_key in ('_win_sum', '_loss_sum', '_avg_win_acc', '_avg_loss_acc', '_rr_sum', '_has_trades'):
            b.pop(tmp_key, None)
        individual.append(b)

    combined = {
        'account_type': 'ALL',
        'label': 'All Accounts (Combined)',
        'trades_count': comb_count,
        'wins': comb_wins,
        'losses': comb_losses,
        'be': comb_be,
        'total_pnl': _round2(comb_pnl),
        'total_pips': _round1(comb_pips),
        'win_rate': round((comb_wins / comb_count) * 100, 1) if comb_count else 0.0,
        'profit_factor': _calc_profit_factor(comb_win_sum, comb_loss_sum) if comb_count else 0.0,
        'avg_win': _round2(comb_avg_win_acc / comb_wins) if comb_wins else 0.0,
        'avg_loss': _round2(comb_avg_loss_acc / comb_losses) if comb_losses else 0.0,
        'avg_rr': _round2(comb_rr_sum / comb_count) if comb_count else 0.0,
        'best_trade': _round2(comb_best) if comb_best is not None else 0.0,
        'worst_trade': _round2(comb_worst) if comb_worst is not None else 0.0,
    }

    return {
        'individual': individual,
        'combined': combined,
        'summary': individual,
    }


def get_dashboard_bootstrap(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
    timeframe: str = 'ALL',
) -> dict:
    """Return complete dashboard snapshot in a single cached read."""
    ver = get_user_analytics_cache_version(user.id)
    tf = (timeframe or 'ALL').upper()
    filter_sig = hashlib.sha256(
        f"{account_id or 0}:{account_type or 'ALL'}:{account_name or 'ALL'}:{tf}".encode('utf-8')
    ).hexdigest()[:16]
    cache_key = f"edgeforge:bootstrap:s{BOOTSTRAP_CACHE_SCHEMA_VER}:v{ver}:u{user.id}:{filter_sig}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    from ..api.serializers import TradeSerializer

    stages = [
        (
            'overview',
            lambda: get_overview_stats(
                user, account_type=account_type, account_name=account_name, account_id=account_id
            ),
        ),
        (
            'statistics',
            lambda: get_statistics(
                user, account_type=account_type, account_name=account_name, account_id=account_id
            ),
        ),
        (
            'equity_curve',
            lambda: get_equity_curve(
                user,
                account_type=account_type,
                account_name=account_name,
                account_id=account_id,
                timeframe=tf,
            ),
        ),
        ('accounts_summary', lambda: get_accounts_summary(user)),
        (
            'risk_status',
            lambda: get_prop_risk_status(
                user, account_type=account_type, account_name=account_name, account_id=account_id
            ),
        ),
        (
            'recent_trades',
            lambda: TradeSerializer(
                _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
                .prefetch_related('strategies')
                .order_by('-trade_date', '-executed_at', '-id')[:5],
                many=True,
            ).data,
        ),
    ]

    payload = {}
    for stage_name, fn in stages:
        try:
            payload[stage_name] = fn()
        except Exception as exc:
            db_code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
            logger.error(
                'dashboard_bootstrap_stage_failed stage=%s request_id=%s error_type=%s db_code=%s',
                stage_name,
                get_current_request_id(),
                type(exc).__name__,
                db_code,
            )
            raise

    cache.set(cache_key, payload, timeout=180)
    return payload


def _duration_bucket(minutes: Optional[int]) -> str:
    if minutes is None:
        return 'Unspecified'
    if minutes < 15:
        return '< 15m'
    if minutes < 60:
        return '15m - 1h'
    if minutes < 240:
        return '1h - 4h'
    if minutes < 1440:
        return '4h - 1d'
    return '> 1d'


def get_execution_insights(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> dict:
    """Advanced TradeZella-grade execution analytics: R/expectancy, MAE/MFE, Edge Score, mistakes, heatmaps, playbooks, news violations."""
    profile = UserProfile.objects.filter(user=user).only('timezone').first()
    try:
        user_tz = ZoneInfo((profile.timezone if profile else 'America/New_York') or 'America/New_York')
    except (ZoneInfoNotFoundError, ValueError):
        user_tz = ZoneInfo('UTC')

    trades = list(
        _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
        .prefetch_related('strategies', 'mistakes')
        .order_by('trade_date', 'executed_at', 'id')
    )

    total = len(trades)
    wins = [t for t in trades if t.profit_loss > 0]
    losses = [t for t in trades if t.profit_loss < 0]
    win_rate = (len(wins) / total) if total else 0.0
    loss_rate = (len(losses) / total) if total else 0.0
    avg_win = sum((t.profit_loss for t in wins), Decimal('0.00')) / len(wins) if wins else Decimal('0.00')
    avg_loss = sum((abs(t.profit_loss) for t in losses), Decimal('0.00')) / len(losses) if losses else Decimal('0.00')
    expectancy = _round2((Decimal(str(win_rate)) * avg_win) - (Decimal(str(loss_rate)) * avg_loss))

    total_win_amt = sum((t.profit_loss for t in wins), Decimal('0.00'))
    total_loss_amt = sum((abs(t.profit_loss) for t in losses), Decimal('0.00'))
    profit_factor = _calc_profit_factor(total_win_amt, total_loss_amt)

    r_vals = [t.realized_r for t in trades if t.realized_r is not None]
    mae_vals = [t.mae_pips for t in trades if t.mae_pips is not None]
    mfe_vals = [t.mfe_pips for t in trades if t.mfe_pips is not None]
    dur_vals = [t.hold_duration_minutes for t in trades if t.hold_duration_minutes is not None]
    adh_vals = [t.adherence_score for t in trades if t.adherence_score is not None]

    avg_r = _round2(sum(r_vals, Decimal('0.00')) / len(r_vals)) if r_vals else 0.0
    avg_mae = _round2(sum(mae_vals, Decimal('0.00')) / len(mae_vals)) if mae_vals else 0.0
    avg_mfe = _round2(sum(mfe_vals, Decimal('0.00')) / len(mfe_vals)) if mfe_vals else 0.0
    avg_hold = round(sum(dur_vals) / len(dur_vals), 1) if dur_vals else 0.0
    avg_adherence = _round2(sum(adh_vals, Decimal('0.00')) / len(adh_vals)) if adh_vals else 0.0

    # Mistakes & Cost of Mistakes
    mistake_map: dict[int, dict] = {}
    trades_with_mistakes = 0
    total_mistake_cost = Decimal('0.00')
    for t in trades:
        t_mistakes = list(t.mistakes.all())
        if t_mistakes:
            trades_with_mistakes += 1
            if t.profit_loss < 0:
                total_mistake_cost += abs(t.profit_loss)
            for m in t_mistakes:
                entry = mistake_map.setdefault(m.id, {
                    'id': m.id,
                    'name': m.name,
                    'category': m.category,
                    'severity': m.severity,
                    'trades_count': 0,
                    'net_pnl': Decimal('0.00'),
                    'loss_cost': Decimal('0.00'),
                })
                entry['trades_count'] += 1
                entry['net_pnl'] += t.profit_loss
                if t.profit_loss < 0:
                    entry['loss_cost'] += abs(t.profit_loss)

    mistake_breakdown = [
        {
            'id': v['id'],
            'name': v['name'],
            'category': v['category'],
            'severity': v['severity'],
            'trades_count': v['trades_count'],
            'net_pnl': _round2(v['net_pnl']),
            'loss_cost': _round2(v['loss_cost']),
        }
        for v in sorted(mistake_map.values(), key=lambda x: x['loss_cost'], reverse=True)
    ]

    # Hourly, Weekday, Duration breakdowns
    hour_buckets = {h: {'hour': h, 'label': f'{h:02d}:00', 'trades': 0, 'wins': 0, 'pnl': Decimal('0.00')} for h in range(24)}
    weekday_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    weekday_buckets = {i: {'weekday': i, 'label': weekday_names[i], 'trades': 0, 'wins': 0, 'pnl': Decimal('0.00')} for i in range(7)}
    duration_order = ['< 15m', '15m - 1h', '1h - 4h', '4h - 1d', '> 1d', 'Unspecified']
    dur_buckets = {lbl: {'bucket': lbl, 'trades': 0, 'wins': 0, 'pnl': Decimal('0.00')} for lbl in duration_order}

    mfe_mae_points = []
    daily_totals: dict[str, Decimal] = defaultdict(lambda: Decimal('0.00'))

    for t in trades:
        local_dt = t.executed_at.astimezone(user_tz) if t.executed_at else None
        if local_dt:
            hb = hour_buckets[local_dt.hour]
            hb['trades'] += 1
            hb['pnl'] += t.profit_loss
            if t.profit_loss > 0:
                hb['wins'] += 1
            wb = weekday_buckets[local_dt.weekday()]
            wb['trades'] += 1
            wb['pnl'] += t.profit_loss
            if t.profit_loss > 0:
                wb['wins'] += 1

        db = dur_buckets[_duration_bucket(t.hold_duration_minutes)]
        db['trades'] += 1
        db['pnl'] += t.profit_loss
        if t.profit_loss > 0:
            db['wins'] += 1

        daily_totals[t.trade_date.isoformat()] += t.profit_loss

        if t.mae_pips is not None or t.mfe_pips is not None:
            mfe_mae_points.append({
                'id': t.id,
                'pair': t.market_pair,
                'mae_pips': float(t.mae_pips or 0),
                'mfe_pips': float(t.mfe_pips or 0),
                'pnl': _round2(t.profit_loss),
                'realized_r': float(t.realized_r) if t.realized_r is not None else 0.0,
                'outcome': t.outcome or 'BE',
            })

    hourly_breakdown = [
        {
            'hour': b['hour'],
            'label': b['label'],
            'trades': b['trades'],
            'win_rate': round((b['wins'] / b['trades']) * 100, 1) if b['trades'] else 0.0,
            'pnl': _round2(b['pnl']),
        }
        for b in hour_buckets.values()
        if b['trades'] > 0
    ]
    weekday_breakdown = [
        {
            'weekday': b['weekday'],
            'label': b['label'],
            'trades': b['trades'],
            'win_rate': round((b['wins'] / b['trades']) * 100, 1) if b['trades'] else 0.0,
            'pnl': _round2(b['pnl']),
        }
        for b in weekday_buckets.values()
    ]
    duration_breakdown = [
        {
            'bucket': b['bucket'],
            'trades': b['trades'],
            'win_rate': round((b['wins'] / b['trades']) * 100, 1) if b['trades'] else 0.0,
            'pnl': _round2(b['pnl']),
        }
        for b in dur_buckets.values()
        if b['trades'] > 0
    ]

    # Playbook breakdown with per-strategy equity curve
    playbook_map: dict[int, dict] = {}
    for strat in Strategy.objects.filter(user=user):
        playbook_map[strat.id] = {
            'id': strat.id,
            'name': strat.name,
            'category': strat.category,
            'trades': 0,
            'wins': 0,
            'total_pnl': Decimal('0.00'),
            'adherence_vals': [],
            'equity_curve': [],
            '_cum': Decimal('0.00'),
        }
    for t in trades:
        for s in t.strategies.all():
            pb = playbook_map.get(s.id)
            if not pb:
                continue
            pb['trades'] += 1
            pb['total_pnl'] += t.profit_loss
            pb['_cum'] += t.profit_loss
            if t.profit_loss > 0:
                pb['wins'] += 1
            if t.adherence_score is not None:
                pb['adherence_vals'].append(t.adherence_score)
            pb['equity_curve'].append({'date': t.trade_date.isoformat(), 'equity': _round2(pb['_cum'])})

    playbook_breakdown = [
        {
            'id': pb['id'],
            'name': pb['name'],
            'category': pb['category'],
            'trades': pb['trades'],
            'win_rate': round((pb['wins'] / pb['trades']) * 100, 1) if pb['trades'] else 0.0,
            'total_pnl': _round2(pb['total_pnl']),
            'avg_adherence': _round2(sum(pb['adherence_vals'], Decimal('0.00')) / len(pb['adherence_vals'])) if pb['adherence_vals'] else 0.0,
            'equity_curve': pb['equity_curve'],
        }
        for pb in playbook_map.values()
    ]

    # High-impact news window violations
    high_events = list(
        EconomicEvent.objects.filter(Q(user=user) | Q(user__isnull=True), impact='HIGH')
    )
    news_violations = []
    for t in trades:
        if not t.executed_at or not high_events:
            continue
        spec = get_instrument_spec(t.market_pair)
        currencies = {spec.base_currency.upper(), spec.quote_currency.upper()}
        for ev in high_events:
            if ev.currency.upper() not in currencies:
                continue
            delta_min = abs((t.executed_at - ev.event_time).total_seconds()) / 60.0
            if delta_min <= float(ev.buffer_minutes or 5):
                news_violations.append({
                    'trade_id': t.id,
                    'pair': t.market_pair,
                    'trade_time': t.executed_at.isoformat(),
                    'event_title': ev.title,
                    'event_currency': ev.currency,
                    'event_time': ev.event_time.isoformat(),
                    'minutes_from_event': round(delta_min, 1),
                })

    # EdgeForge multi-factor score (0..100 each axis)
    wr_score = min(round(win_rate * 100, 1), 100.0)
    pf_score = min(round((profit_factor / 3.0) * 100, 1), 100.0) if total else 0.0
    r_score = min(max(round(((avg_r + 1.0) / 4.0) * 100, 1), 0.0), 100.0) if total else 0.0
    net_total = sum(daily_totals.values(), Decimal('0.00'))
    best_day = max(daily_totals.values(), default=Decimal('0.00'))
    if net_total > 0 and best_day > 0:
        conc = float(best_day / net_total)
        consistency_score = max(min(round((1.0 - max(conc - 0.2, 0.0)) * 100, 1), 100.0), 0.0)
    else:
        consistency_score = 50.0 if total else 0.0
    if adh_vals:
        discipline_score = float(avg_adherence)
    elif total:
        discipline_score = round(((total - trades_with_mistakes) / total) * 100, 1)
    else:
        discipline_score = 0.0
    overall_score = round((wr_score * 0.2 + pf_score * 0.25 + r_score * 0.2 + consistency_score * 0.15 + discipline_score * 0.2), 1)

    return {
        'total_trades': total,
        'expectancy': expectancy,
        'avg_realized_r': avg_r,
        'avg_mae_pips': avg_mae,
        'avg_mfe_pips': avg_mfe,
        'avg_hold_minutes': avg_hold,
        'avg_adherence_score': avg_adherence,
        'edge_score': {
            'overall': overall_score,
            'axes': [
                {'metric': 'Win Rate', 'score': wr_score},
                {'metric': 'Profit Factor', 'score': pf_score},
                {'metric': 'Avg R', 'score': r_score},
                {'metric': 'Consistency', 'score': consistency_score},
                {'metric': 'Discipline', 'score': discipline_score},
            ],
        },
        'mistake_cost': {
            'total_cost': _round2(total_mistake_cost),
            'trades_with_mistakes': trades_with_mistakes,
            'breakdown': mistake_breakdown,
        },
        'hourly_breakdown': hourly_breakdown,
        'weekday_breakdown': weekday_breakdown,
        'duration_breakdown': duration_breakdown,
        'mfe_mae_points': mfe_mae_points[:200],
        'playbook_breakdown': playbook_breakdown,
        'news_violations': news_violations,
    }


def _series_metrics(pnls: list[Decimal]) -> tuple[float, float, float, float]:
    total = len(pnls)
    if total == 0:
        return 0.0, 0.0, 0.0, 0.0
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    win_sum = sum(wins, Decimal('0.00'))
    loss_sum = sum((abs(p) for p in losses), Decimal('0.00'))
    cum = Decimal('0.00')
    peak = Decimal('0.00')
    max_dd = Decimal('0.00')
    for p in pnls:
        cum += p
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd:
            max_dd = dd
    return (
        _round2(cum),
        round((len(wins) / total) * 100, 1),
        _calc_profit_factor(win_sum, loss_sum),
        _round2(max_dd),
    )


def simulate_what_if(
    user,
    *,
    exclude_mistake_ids: Optional[list[int]] = None,
    exclude_pairs: Optional[list[str]] = None,
    exclude_sessions: Optional[list[str]] = None,
    exclude_weekdays: Optional[list[int]] = None,
    fixed_risk_pct: Optional[Decimal] = None,
    starting_balance: Decimal = Decimal('100000.00'),
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
) -> dict:
    """Compare actual equity curve against a rule-filtered / fixed-risk simulated curve."""
    profile = UserProfile.objects.filter(user=user).only('timezone').first()
    try:
        user_tz = ZoneInfo((profile.timezone if profile else 'America/New_York') or 'America/New_York')
    except (ZoneInfoNotFoundError, ValueError):
        user_tz = ZoneInfo('UTC')

    mistake_set = {int(i) for i in (exclude_mistake_ids or [])}
    pair_set = {p.strip().upper() for p in (exclude_pairs or []) if p.strip()}
    session_set = {s.strip().upper() for s in (exclude_sessions or []) if s.strip()}
    weekday_set = {int(d) for d in (exclude_weekdays or [])}

    trades = list(
        _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
        .prefetch_related('mistakes')
        .order_by('trade_date', 'executed_at', 'id')
    )

    actual_pnls: list[Decimal] = []
    sim_pnls: list[Decimal] = []
    actual_cum = Decimal('0.00')
    sim_cum = Decimal('0.00')
    curve = []
    kept = 0
    filtered = 0

    for idx, t in enumerate(trades, start=1):
        actual_pnls.append(t.profit_loss)
        actual_cum += t.profit_loss

        t_mistake_ids = {m.id for m in t.mistakes.all()}
        t_weekday = t.executed_at.astimezone(user_tz).weekday() if t.executed_at else t.trade_date.weekday()
        is_excluded = (
            bool(t_mistake_ids & mistake_set)
            or (t.market_pair.upper() in pair_set)
            or ((t.trading_session or '').upper() in session_set)
            or (t_weekday in weekday_set)
        )
        if is_excluded:
            filtered += 1
        else:
            kept += 1
            if fixed_risk_pct is not None and fixed_risk_pct > 0 and t.realized_r is not None:
                risk_dollars = (starting_balance + sim_cum) * (fixed_risk_pct / Decimal('100'))
                sim_pnl = (risk_dollars * t.realized_r).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            else:
                sim_pnl = t.profit_loss
            sim_pnls.append(sim_pnl)
            sim_cum += sim_pnl

        curve.append({
            'index': idx,
            'date': t.trade_date.isoformat(),
            'pair': t.market_pair,
            'actual_equity': _round2(actual_cum),
            'simulated_equity': _round2(sim_cum),
        })

    a_pnl, a_wr, a_pf, a_dd = _series_metrics(actual_pnls)
    s_pnl, s_wr, s_pf, s_dd = _series_metrics(sim_pnls)

    return {
        'actual_pnl': a_pnl,
        'simulated_pnl': s_pnl,
        'delta_pnl': _round2(Decimal(str(s_pnl)) - Decimal(str(a_pnl))),
        'actual_win_rate': a_wr,
        'simulated_win_rate': s_wr,
        'actual_profit_factor': a_pf,
        'simulated_profit_factor': s_pf,
        'actual_max_drawdown': a_dd,
        'simulated_max_drawdown': s_dd,
        'trades_kept': kept,
        'trades_filtered': filtered,
        'curve': curve,
    }


def get_habit_audit(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
    max_daily_trades: int = 5,
    revenge_window_minutes: int = 30,
) -> dict:
    trades = list(
        _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
        .order_by('trade_date', 'executed_at', 'id')
    )
    events = list(EconomicEvent.objects.filter(Q(user=user) | Q(user__isnull=True), impact='HIGH'))
    return run_habit_audit(
        trades,
        events,
        max_daily_trades=max(1, min(100, int(max_daily_trades or 5))),
        revenge_window_minutes=max(1, min(240, int(revenge_window_minutes or 30))),
    )


def get_public_share_payload(share_link: ShareLink) -> dict:
    """Serialize read-only verified track record honoring share link privacy toggles."""
    qs = Trade.objects.filter(user=share_link.user).select_related('account').order_by('trade_date', 'executed_at', 'id')
    if share_link.account_id:
        qs = qs.filter(account_id=share_link.account_id)

    trades = list(qs)
    total = len(trades)
    wins = sum(1 for t in trades if t.profit_loss > 0)
    losses = sum(1 for t in trades if t.profit_loss < 0)
    win_amt = sum((t.profit_loss for t in trades if t.profit_loss > 0), Decimal('0.00'))
    loss_amt = sum((abs(t.profit_loss) for t in trades if t.profit_loss < 0), Decimal('0.00'))

    cum_pnl = Decimal('0.00')
    cum_r = Decimal('0.00')
    curve = []
    public_trades = []
    for idx, t in enumerate(trades, start=1):
        r_val = t.realized_r if t.realized_r is not None else Decimal('0.00')
        cum_pnl += t.profit_loss
        cum_r += r_val
        point = {
            'index': idx,
            'date': t.trade_date.isoformat(),
            'pair': t.market_pair,
            'cumulative_r': _round2(cum_r),
        }
        if not share_link.hide_dollar_amounts:
            point['cumulative_pnl'] = _round2(cum_pnl)
        curve.append(point)

        item = {
            'id': t.id,
            'date': t.trade_date.isoformat(),
            'pair': t.market_pair,
            'buy_sell': t.buy_sell,
            'session': t.trading_session,
            'outcome': t.outcome or 'BE',
        }
        if share_link.show_r_multiples:
            item['realized_r'] = float(r_val)
        if not share_link.hide_dollar_amounts:
            item['profit_loss'] = _round2(t.profit_loss)
        if share_link.show_trade_notes:
            item['reflection'] = t.reflection
        public_trades.append(item)

    payload = {
        'title': share_link.title,
        'trader_alias': share_link.user.username,
        'account_label': share_link.account.name if share_link.account_id else 'All Accounts',
        'hide_dollar_amounts': share_link.hide_dollar_amounts,
        'show_r_multiples': share_link.show_r_multiples,
        'total_trades': total,
        'wins': wins,
        'losses': losses,
        'win_rate': round((wins / total) * 100, 1) if total else 0.0,
        'profit_factor': _calc_profit_factor(win_amt, loss_amt),
        'total_r': _round2(cum_r) if share_link.show_r_multiples else None,
        'curve': curve,
        'trades': public_trades[-100:],
    }
    if not share_link.hide_dollar_amounts:
        payload['total_pnl'] = _round2(cum_pnl)
    return payload
