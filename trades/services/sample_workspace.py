from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from decimal import Decimal
from django.db import transaction

from ..models import DailyJournalEntry, EconomicEvent, MistakeTag, Strategy, Trade
from .trade_service import ensure_user_defaults


@transaction.atomic
def seed_sample_workspace(user) -> dict:
    """Create clearly flagged is_sample=True onboarding records for exploring EdgeForge features."""
    if Trade.objects.filter(user=user, is_sample=True).exists():
        return {'created_trades': 0, 'message': 'Sample workspace is already active.'}

    _, account = ensure_user_defaults(user)

    strat_breakout, _ = Strategy.objects.get_or_create(
        user=user,
        name='London Open Breakout',
        defaults={
            'category': 'Intraday',
            'market_conditions': 'Trending FX & Gold during London/NY overlap',
            'description': 'Break and retest of Asian range extremes with HTF alignment.',
            'rules': ['HTF bias aligned', 'Asian sweep confirmed', 'Risk <= 1%', 'No high-impact news within 5m'],
        },
    )
    strat_rev, _ = Strategy.objects.get_or_create(
        user=user,
        name='NY Liquidity Reversal',
        defaults={
            'category': 'Reversal',
            'market_conditions': 'Mean-reverting session highs/lows',
            'description': 'Reclaim entry after stop-hunt outside session range.',
            'rules': ['Prior session extreme swept', 'MSS on 5m', 'Minimum 2R target'],
        },
    )

    mistake_fomo, _ = MistakeTag.objects.get_or_create(
        user=user,
        name='Chased Entry (FOMO)',
        defaults={'category': 'Psychology', 'severity': 'HIGH', 'description': 'Entered after candle expansion without retest.'},
    )
    mistake_moved_sl, _ = MistakeTag.objects.get_or_create(
        user=user,
        name='Early Exit',
        defaults={'category': 'Execution', 'severity': 'MEDIUM', 'description': 'Closed winner prematurely ahead of planned target.'},
    )

    today = date.today()
    samples = [
        dict(pair='EURUSD', side='BUY', entry='1.085000', exit='1.089000', sl='1.083000', tp='1.089000', mae='1.084400', mfe='1.089600', lots='1.00', days_ago=6, hour=8, dur_min=95, session='LONDON', strat=strat_breakout, mistakes=[], rules={'HTF bias aligned': True, 'Asian sweep confirmed': True, 'Risk <= 1%': True, 'No high-impact news within 5m': True}, note='Clean Asian low sweep and London expansion.'),
        dict(pair='GBPUSD', side='SELL', entry='1.268000', exit='1.269500', sl='1.269500', tp='1.264000', mae='1.269600', mfe='1.267200', lots='1.00', days_ago=5, hour=14, dur_min=35, session='NY', strat=strat_rev, mistakes=[mistake_fomo], rules={'Prior session extreme swept': False, 'MSS on 5m': False, 'Minimum 2R target': True}, note='Chased breakdown before MSS confirmation.'),
        dict(pair='XAUUSD', side='BUY', entry='2640.000000', exit='2652.000000', sl='2634.000000', tp='2658.000000', mae='2638.500000', mfe='2659.000000', lots='0.50', days_ago=4, hour=13, dur_min=180, session='NY', strat=strat_breakout, mistakes=[mistake_moved_sl], rules={'HTF bias aligned': True, 'Asian sweep confirmed': True, 'Risk <= 1%': True, 'No high-impact news within 5m': True}, note='Exited early ahead of TP; price reached +19 pts.'),
        dict(pair='USDJPY', side='BUY', entry='152.000000', exit='152.600000', sl='151.700000', tp='152.600000', mae='151.900000', mfe='152.720000', lots='1.00', days_ago=2, hour=2, dur_min=240, session='ASIA', strat=strat_breakout, mistakes=[], rules={'HTF bias aligned': True, 'Asian sweep confirmed': True, 'Risk <= 1%': True, 'No high-impact news within 5m': True}, note='Steady Tokyo breakout holding structure.'),
        dict(pair='EURUSD', side='SELL', entry='1.091000', exit='1.092800', sl='1.092800', tp='1.087000', mae='1.093000', mfe='1.090200', lots='1.00', days_ago=1, hour=13, dur_min=20, session='NY', strat=strat_rev, mistakes=[mistake_fomo], rules={'Prior session extreme swept': True, 'MSS on 5m': False, 'Minimum 2R target': True}, note='Shorted directly into CPI volatility spike.'),
        dict(pair='GBPUSD', side='BUY', entry='1.262000', exit='1.266500', sl='1.260000', tp='1.266500', mae='1.261400', mfe='1.267000', lots='1.00', days_ago=0, hour=9, dur_min=120, session='LONDON', strat=strat_breakout, mistakes=[], rules={'HTF bias aligned': True, 'Asian sweep confirmed': True, 'Risk <= 1%': True, 'No high-impact news within 5m': True}, note='Full plan execution hitting 2.25R target.'),
    ]

    created = 0
    for s in samples:
        d = today - timedelta(days=s['days_ago'])
        exec_dt = datetime.combine(d, time(s['hour'], 30), tzinfo=dt_timezone.utc)
        close_dt = exec_dt + timedelta(minutes=s['dur_min'])
        trade = Trade.objects.create(
            user=user,
            account=account,
            market_pair=s['pair'],
            buy_sell=s['side'],
            entry_price=Decimal(s['entry']),
            exit_price=Decimal(s['exit']),
            stop_loss=Decimal(s['sl']),
            take_profit=Decimal(s['tp']),
            mae_price=Decimal(s['mae']),
            mfe_price=Decimal(s['mfe']),
            lot_size=Decimal(s['lots']),
            trading_session=s['session'],
            trade_date=d,
            executed_at=exec_dt,
            closed_at=close_dt,
            reflection=s['note'],
            rule_checks=s['rules'],
            is_sample=True,
        )
        trade.strategies.add(s['strat'])
        for m in s['mistakes']:
            trade.mistakes.add(m)
        created += 1

    DailyJournalEntry.objects.get_or_create(
        user=user,
        entry_date=today,
        defaults={
            'pre_market_bias': 'Bullish EUR/GBP above Asian lows while DXY stalls below prior day high.',
            'key_levels': 'EURUSD 1.0840 support, GBPUSD 1.2615 demand, XAUUSD 2635 pivot.',
            'macro_notes': 'Watch US session high-impact releases; stand flat +/- 5 minutes.',
            'end_of_day_review': 'Followed checklist cleanly on London setup.',
            'mood': 'FOCUSED',
            'sleep_hours': Decimal('7.5'),
            'discipline_score': 5,
        },
    )

    event_dt = datetime.combine(today - timedelta(days=1), time(13, 30), tzinfo=dt_timezone.utc)
    EconomicEvent.objects.get_or_create(
        user=user,
        title='US CPI (Sample)',
        currency='USD',
        event_time=event_dt,
        defaults={'impact': 'HIGH', 'forecast': '2.6%', 'previous': '2.5%', 'buffer_minutes': 5},
    )
    return {'created_trades': created, 'message': f'Seeded {created} sample demo trades.'}


@transaction.atomic
def clear_sample_workspace(user) -> int:
    deleted_count, _ = Trade.objects.filter(user=user, is_sample=True).delete()
    EconomicEvent.objects.filter(user=user, title__endswith='(Sample)').delete()
    return deleted_count
