from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from django.db.models import Avg, Case, Count, FloatField, Max, Min, Sum, When
from django.db.models.functions import TruncMonth

from ..models import Trade, TradingAccount
from ..services.risk_engine import AccountRuleConfig, evaluate_account_risk


def _filtered_trades(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
):
    qs = Trade.objects.filter(user=user)
    if account_id:
        qs = qs.filter(account_id=account_id)
    if account_type and account_type.upper() != 'ALL':
        qs = qs.filter(account_type=account_type.strip())
    if account_name and account_name.upper() != 'ALL':
        qs = qs.filter(account_name__iexact=account_name.strip())
    return qs


def _calc_profit_factor(win_amount: float, loss_amount: float) -> float:
    if loss_amount != 0:
        return round(abs(win_amount / loss_amount), 2)
    return round(win_amount or 0.0, 2)


def _compute_streak(trades_qs) -> dict:
    recent = list(
        trades_qs.order_by('-trade_date', '-created_at', '-id')
        .values('outcome', 'profit_loss')[:50]
    )
    if not recent:
        return {'type': 'none', 'count': 0}

    first = recent[0]
    first_outcome = first['outcome'] or ('WIN' if (first['profit_loss'] or 0) > 0 else 'LOSS' if (first['profit_loss'] or 0) < 0 else 'BE')
    if first_outcome == 'BE':
        return {'type': 'neutral', 'count': 0}

    count = 0
    for item in recent:
        outcome = item['outcome'] or ('WIN' if (item['profit_loss'] or 0) > 0 else 'LOSS' if (item['profit_loss'] or 0) < 0 else 'BE')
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
            'total_pnl': 0,
            'total_pips': 0,
            'win_rate': 0,
            'win_loss_record': '0W / 0L',
            'wins': 0,
            'losses': 0,
            'be': 0,
            'avg_win': 0,
            'avg_loss': 0,
            'avg_rr': 0,
            'profit_factor': 0,
            'total_trades': 0,
            'best_trade': 0,
            'worst_trade': 0,
            'streak': {'type': 'none', 'count': 0},
        }

    stats = trades.aggregate(
        total_pnl=Sum('profit_loss'),
        total_pips=Sum('pips'),
        avg_rr=Avg('risk_reward'),
        winning_trades=Count(Case(When(profit_loss__gt=0, then=1))),
        losing_trades=Count(Case(When(profit_loss__lt=0, then=1))),
        be_trades=Count(Case(When(profit_loss=0, then=1))),
        total_win_amount=Sum(Case(When(profit_loss__gt=0, then='profit_loss'), default=0, output_field=FloatField())),
        total_loss_amount=Sum(Case(When(profit_loss__lt=0, then='profit_loss'), default=0, output_field=FloatField())),
        avg_win=Avg(Case(When(profit_loss__gt=0, then='profit_loss'))),
        avg_loss=Avg(Case(When(profit_loss__lt=0, then='profit_loss'))),
        best_trade=Max('profit_loss'),
        worst_trade=Min('profit_loss'),
    )

    wins = stats['winning_trades'] or 0
    losses = stats['losing_trades'] or 0
    be = stats['be_trades'] or 0
    win_rate = round((wins / total_trades) * 100, 2)
    profit_factor = _calc_profit_factor(stats['total_win_amount'] or 0, stats['total_loss_amount'] or 0)

    return {
        'total_pnl': round(stats['total_pnl'] or 0, 2),
        'total_pips': round(stats['total_pips'] or 0, 2),
        'win_rate': win_rate,
        'win_loss_record': f'{wins}W / {losses}L',
        'wins': wins,
        'losses': losses,
        'be': be,
        'avg_win': round(stats['avg_win'] or 0, 2),
        'avg_loss': round(stats['avg_loss'] or 0, 2),
        'avg_rr': round(stats['avg_rr'] or 0, 2),
        'profit_factor': profit_factor,
        'total_trades': total_trades,
        'best_trade': round(stats['best_trade'] or 0, 2),
        'worst_trade': round(stats['worst_trade'] or 0, 2),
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
                'total_pnl': round(s['total_pnl'] or 0, 2),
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
            'total_pnl': round(m['total_pnl'] or 0, 2),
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
            'pnl': round(row['pnl'] or 0, 2),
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


def _timeframe_cutoff(timeframe: str) -> Optional[date]:
    tf = (timeframe or 'ALL').upper()
    today = date.today()
    if tf == '30D':
        return today - timedelta(days=30)
    if tf == '90D':
        return today - timedelta(days=90)
    if tf == 'YTD':
        return date(today.year, 1, 1)
    return None


def get_equity_curve(
    user,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
    account_id: Optional[int] = None,
    timeframe: str = 'ALL',
) -> dict:
    trades = _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
    cutoff = _timeframe_cutoff(timeframe)
    if cutoff is not None:
        filtered = trades.filter(trade_date__gte=cutoff)
        if filtered.exists():
            trades = filtered

    monthly_rows = (
        trades.annotate(month=TruncMonth('trade_date'))
        .values('month')
        .annotate(total_pnl=Sum('profit_loss'))
        .order_by('month')
    )
    monthly = []
    cum_monthly = 0.0
    for row in monthly_rows:
        if row['month'] is None:
            continue
        pnl = round(row['total_pnl'] or 0.0, 2)
        cum_monthly = round(cum_monthly + pnl, 2)
        label = row['month'].strftime('%Y-%m')
        monthly.append({
            'month': label,
            'label': label,
            'pnl': pnl,
            'equity': cum_monthly,
        })

    per_trade_rows = list(
        trades.order_by('trade_date', 'created_at', 'id').values(
            'id', 'trade_date', 'market_pair', 'buy_sell', 'trading_session', 'outcome', 'profit_loss'
        )
    )
    per_trade = []
    cum_trade = 0.0
    for idx, t in enumerate(per_trade_rows, start=1):
        pnl = round(t['profit_loss'] or 0.0, 2)
        cum_trade = round(cum_trade + pnl, 2)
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
            'equity': cum_trade,
        })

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

    # Include adjacent calendar grid padding days (up to 6 days before/after)
    grid_start = first_day - timedelta(days=first_day.weekday())
    grid_end = last_day + timedelta(days=(6 - last_day.weekday()))

    trades_qs = (
        _filtered_trades(user, account_type=account_type, account_name=account_name, account_id=account_id)
        .filter(trade_date__gte=grid_start, trade_date__lte=grid_end)
        .prefetch_related('strategies')
        .order_by('trade_date', 'created_at', 'id')
    )

    from ..api.serializers import TradeSerializer
    serialized_trades = TradeSerializer(trades_qs, many=True).data

    days_map = defaultdict(lambda: {'pnl': 0.0, 'pips': 0.0, 'wins': 0, 'losses': 0, 'be': 0, 'trades_count': 0})
    for t in serialized_trades:
        key = str(t['trade_date']).split('T')[0]
        pnl = float(t.get('profit_loss') or 0)
        pips = float(t.get('pips') or 0)
        bucket = days_map[key]
        bucket['pnl'] = round(bucket['pnl'] + pnl, 2)
        bucket['pips'] = round(bucket['pips'] + pips, 2)
        bucket['trades_count'] += 1
        if pnl > 0:
            bucket['wins'] += 1
        elif pnl < 0:
            bucket['losses'] += 1
        else:
            bucket['be'] += 1

    return {
        'year': year,
        'month': month,
        'grid_start': grid_start.isoformat(),
        'grid_end': grid_end.isoformat(),
        'days': dict(days_map),
        'trades': serialized_trades,
    }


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
            return AccountRuleConfig(
                account_name=acct.name,
                account_type=acct.account_type,
                starting_balance=float(acct.starting_balance),
                daily_loss_limit=float(acct.daily_loss_limit),
                max_drawdown_limit=float(acct.max_drawdown_limit),
                drawdown_mode=acct.drawdown_mode,
                profit_target=float(acct.profit_target),
                currency=acct.currency,
            )

    if account_type and account_type.upper() != 'ALL':
        qs = qs.filter(account_type=account_type.strip())
    if account_name and account_name.upper() != 'ALL':
        acct = qs.filter(name__iexact=account_name.strip()).first()
        if acct:
            return AccountRuleConfig(
                account_name=acct.name,
                account_type=acct.account_type,
                starting_balance=float(acct.starting_balance),
                daily_loss_limit=float(acct.daily_loss_limit),
                max_drawdown_limit=float(acct.max_drawdown_limit),
                drawdown_mode=acct.drawdown_mode,
                profit_target=float(acct.profit_target),
                currency=acct.currency,
            )

    accounts = list(qs)
    if len(accounts) == 1:
        acct = accounts[0]
        return AccountRuleConfig(
            account_name=acct.name,
            account_type=acct.account_type,
            starting_balance=float(acct.starting_balance),
            daily_loss_limit=float(acct.daily_loss_limit),
            max_drawdown_limit=float(acct.max_drawdown_limit),
            drawdown_mode=acct.drawdown_mode,
            profit_target=float(acct.profit_target),
            currency=acct.currency,
        )

    if len(accounts) > 1:
        label = (
            account_name
            if (account_name and account_name.upper() != 'ALL')
            else (account_type if (account_type and account_type.upper() != 'ALL') else 'All Accounts')
        )
        return AccountRuleConfig(
            account_name=label,
            account_type=account_type or 'ALL',
            starting_balance=sum(float(a.starting_balance) for a in accounts),
            daily_loss_limit=sum(float(a.daily_loss_limit) for a in accounts),
            max_drawdown_limit=sum(float(a.max_drawdown_limit) for a in accounts),
            drawdown_mode='TRAILING',
            profit_target=sum(float(a.profit_target) for a in accounts),
            currency=accounts[0].currency,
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
    trades_qs = _filtered_trades(
        user,
        account_type=account_type,
        account_name=account_name,
        account_id=account_id,
    ).order_by('trade_date', 'created_at', 'id').values('id', 'trade_date', 'profit_loss', 'outcome', 'created_at')

    rules = _resolve_account_rules(
        user,
        account_type=account_type,
        account_name=account_name,
        account_id=account_id,
    )
    return evaluate_account_risk(trades_qs, rules)


def _format_agg_metrics(row: dict) -> dict:
    count = row['trades_count'] or 0
    wins = row['wins'] or 0
    losses = row['losses'] or 0
    be = row['be'] or 0
    total_win = row['total_win_amount'] or 0.0
    total_loss = row['total_loss_amount'] or 0.0
    return {
        'trades_count': count,
        'wins': wins,
        'losses': losses,
        'be': be,
        'total_pnl': round(row['total_pnl'] or 0.0, 2),
        'total_pips': round(row['total_pips'] or 0.0, 1),
        'win_rate': round((wins / count) * 100, 1) if count else 0.0,
        'profit_factor': _calc_profit_factor(total_win, total_loss),
        'avg_win': round(row['avg_win'] or 0.0, 2),
        'avg_loss': round(row['avg_loss'] or 0.0, 2),
        'avg_rr': round(row['avg_rr'] or 0.0, 2),
        'best_trade': round(row['best_trade'] or 0.0, 2),
        'worst_trade': round(row['worst_trade'] or 0.0, 2),
    }


def get_accounts_summary(user) -> dict:
    """Aggregate all trading accounts using a single SQL GROUP BY query + TradingAccount metadata."""
    trades = Trade.objects.filter(user=user)

    grouped_rows = list(
        trades.values('account_type', 'account_name').annotate(
            trades_count=Count('id'),
            total_pnl=Sum('profit_loss'),
            total_pips=Sum('pips'),
            wins=Count(Case(When(profit_loss__gt=0, then=1))),
            losses=Count(Case(When(profit_loss__lt=0, then=1))),
            be=Count(Case(When(profit_loss=0, then=1))),
            total_win_amount=Sum(Case(When(profit_loss__gt=0, then='profit_loss'), default=0, output_field=FloatField())),
            total_loss_amount=Sum(Case(When(profit_loss__lt=0, then='profit_loss'), default=0, output_field=FloatField())),
            avg_win=Avg(Case(When(profit_loss__gt=0, then='profit_loss'))),
            avg_loss=Avg(Case(When(profit_loss__lt=0, then='profit_loss'))),
            avg_rr=Avg('risk_reward'),
            best_trade=Max('profit_loss'),
            worst_trade=Min('profit_loss'),
        )
    )

    configured_accounts = {
        (a.account_type, a.name.lower()): a
        for a in TradingAccount.objects.filter(user=user)
    }

    type_labels = dict(Trade.ACCOUNT_TYPE_CHOICES)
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
            '_win_sum': 0.0,
            '_loss_sum': 0.0,
            '_avg_win_acc': 0.0,
            '_avg_loss_acc': 0.0,
            '_rr_sum': 0.0,
            '_has_trades': False,
        }
        for code, label in Trade.ACCOUNT_TYPE_CHOICES
    }

    seen_sub_keys = set()

    for row in grouped_rows:
        code = row['account_type']
        if code not in by_type:
            continue
        bucket = by_type[code]
        metrics = _format_agg_metrics(row)
        sub_name = (row['account_name'] or '').strip()

        bucket['trades_count'] += metrics['trades_count']
        bucket['wins'] += metrics['wins']
        bucket['losses'] += metrics['losses']
        bucket['be'] += metrics['be']
        bucket['total_pnl'] = round(bucket['total_pnl'] + metrics['total_pnl'], 2)
        bucket['total_pips'] = round(bucket['total_pips'] + metrics['total_pips'], 1)
        bucket['_win_sum'] += row['total_win_amount'] or 0.0
        bucket['_loss_sum'] += row['total_loss_amount'] or 0.0
        bucket['_avg_win_acc'] += (row['avg_win'] or 0.0) * (row['wins'] or 0)
        bucket['_avg_loss_acc'] += (row['avg_loss'] or 0.0) * (row['losses'] or 0)
        bucket['_rr_sum'] += (row['avg_rr'] or 0.0) * (row['trades_count'] or 0)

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

    # Also include configured TradingAccount rows with 0 trades yet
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
    comb_pnl = 0.0
    comb_pips = 0.0
    comb_win_sum = 0.0
    comb_loss_sum = 0.0
    comb_avg_win_acc = 0.0
    comb_avg_loss_acc = 0.0
    comb_rr_sum = 0.0
    comb_best = None
    comb_worst = None

    for code, _ in Trade.ACCOUNT_TYPE_CHOICES:
        b = by_type[code]
        cnt = b['trades_count']
        if cnt > 0:
            b['win_rate'] = round((b['wins'] / cnt) * 100, 1)
            b['profit_factor'] = _calc_profit_factor(b['_win_sum'], b['_loss_sum'])
            b['avg_win'] = round(b['_avg_win_acc'] / b['wins'], 2) if b['wins'] else 0.0
            b['avg_loss'] = round(b['_avg_loss_acc'] / b['losses'], 2) if b['losses'] else 0.0
            b['avg_rr'] = round(b['_rr_sum'] / cnt, 2)

            comb_count += cnt
            comb_wins += b['wins']
            comb_losses += b['losses']
            comb_be += b['be']
            comb_pnl = round(comb_pnl + b['total_pnl'], 2)
            comb_pips = round(comb_pips + b['total_pips'], 1)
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
        'total_pnl': comb_pnl,
        'total_pips': comb_pips,
        'win_rate': round((comb_wins / comb_count) * 100, 1) if comb_count else 0.0,
        'profit_factor': _calc_profit_factor(comb_win_sum, comb_loss_sum) if comb_count else 0.0,
        'avg_win': round(comb_avg_win_acc / comb_wins, 2) if comb_wins else 0.0,
        'avg_loss': round(comb_avg_loss_acc / comb_losses, 2) if comb_losses else 0.0,
        'avg_rr': round(comb_rr_sum / comb_count, 2) if comb_count else 0.0,
        'best_trade': round(comb_best, 2) if comb_best is not None else 0.0,
        'worst_trade': round(comb_worst, 2) if comb_worst is not None else 0.0,
    }

    return {
        'individual': individual,
        'combined': combined,
        'summary': individual,
    }
