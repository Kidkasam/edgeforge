from datetime import datetime, time, timezone as dt_timezone
from decimal import Decimal
import os
import sqlite3

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ...models import Trade, TradingAccount
from ...services.pnl import calculate_trade_metrics
from ...services.trade_service import ensure_user_defaults


class Command(BaseCommand):
    help = (
        'Idempotently ensure UserProfile and default TradingAccount exist for all users, '
        'link any orphan Trade.account rows, and optionally import historical SQLite trades.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--import-sqlite',
            dest='sqlite_path',
            default='',
            help='Optional read-only path to a legacy db.sqlite3 file whose trades should be imported non-destructively.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Report actions without writing database changes.',
        )

    def handle(self, *args, **options):
        User = get_user_model()
        dry_run = options['dry_run']
        sqlite_path = (options.get('sqlite_path') or '').strip()

        provisioned_accounts = 0
        relinked_trades = 0

        for user in User.objects.all().iterator(chunk_size=200):
            had_acct = TradingAccount.objects.filter(user=user).exists()
            if not dry_run:
                _, default_acct = ensure_user_defaults(user)
            else:
                default_acct = TradingAccount.objects.filter(user=user).order_by('id').first()
            if not had_acct:
                provisioned_accounts += 1

            orphans = Trade.objects.filter(user=user, account__isnull=True)
            orphan_cnt = orphans.count()
            if orphan_cnt:
                relinked_trades += orphan_cnt
                if not dry_run and default_acct is not None:
                    orphans.update(account=default_acct)

        imported_trades = 0
        skipped_duplicates = 0
        unmatched_users = set()

        if sqlite_path:
            abs_path = os.path.abspath(sqlite_path)
            if not os.path.exists(abs_path):
                raise CommandError(f'SQLite file not found: {abs_path}')
            uri = f'file:{abs_path}?mode=ro'
            conn = sqlite3.connect(uri, uri=True)
            conn.row_factory = sqlite3.Row
            try:
                cur = conn.cursor()
                cur.execute('SELECT id, username, email FROM auth_user')
                sqlite_users = {row['id']: dict(row) for row in cur.fetchall()}

                cur.execute('PRAGMA table_info(trades_trade)')
                trade_cols = {row['name'] for row in cur.fetchall()}

                cur.execute('SELECT * FROM trades_trade ORDER BY id')
                rows = cur.fetchall()
            finally:
                conn.close()

            for row in rows:
                row_dict = dict(row)
                src_user = sqlite_users.get(row_dict['user_id'])
                if not src_user:
                    continue

                target_user = User.objects.filter(username__iexact=src_user['username']).first()
                if target_user is None and src_user.get('email'):
                    target_user = User.objects.filter(email__iexact=src_user['email']).first()
                if target_user is None:
                    unmatched_users.add(src_user['username'])
                    continue

                acct_type = (row_dict.get('account_type') or 'PROP_FIRM').strip() or 'PROP_FIRM'
                acct_name = (row_dict.get('account_name') or '').strip() or 'Primary Account'

                if dry_run:
                    target_acct = TradingAccount.objects.filter(
                        user=target_user, account_type=acct_type, name__iexact=acct_name
                    ).first()
                else:
                    with transaction.atomic():
                        _, default_acct = ensure_user_defaults(target_user)
                        target_acct = TradingAccount.objects.filter(
                            user=target_user, account_type=acct_type, name__iexact=acct_name
                        ).first()
                        if target_acct is None:
                            target_acct = (
                                default_acct
                                if acct_name == 'Primary Account' and default_acct.account_type == acct_type
                                else TradingAccount.objects.create(
                                    user=target_user,
                                    account_type=acct_type,
                                    name=acct_name,
                                    firm_or_broker=acct_name if acct_type == 'PROP_FIRM' else '',
                                )
                            )

                trade_date_val = row_dict['trade_date']
                if isinstance(trade_date_val, str):
                    trade_date_parsed = datetime.fromisoformat(trade_date_val.split('T')[0]).date()
                else:
                    trade_date_parsed = trade_date_val

                entry_dec = Decimal(str(row_dict['entry_price']))
                exit_dec = Decimal(str(row_dict['exit_price']))
                sl_dec = Decimal(str(row_dict['stop_loss']))
                tp_dec = Decimal(str(row_dict['take_profit']))
                lot_dec = Decimal(str(row_dict['lot_size']))
                comm_dec = Decimal(str(row_dict.get('commission') or '0'))
                swap_dec = Decimal(str(row_dict.get('swap_fees') or '0'))
                stored_pnl = Decimal(str(row_dict.get('profit_loss') or '0')).quantize(Decimal('0.01'))

                duplicate_exists = Trade.objects.filter(
                    user=target_user,
                    market_pair=row_dict['market_pair'],
                    buy_sell=row_dict['buy_sell'],
                    trade_date=trade_date_parsed,
                    entry_price=entry_dec,
                    exit_price=exit_dec,
                    lot_size=lot_dec,
                    profit_loss=stored_pnl,
                ).exists()
                if duplicate_exists:
                    skipped_duplicates += 1
                    continue

                if not dry_run:
                    executed_dt = datetime.combine(trade_date_parsed, time(12, 0), tzinfo=dt_timezone.utc)
                    allow_trailed = (
                        (row_dict['buy_sell'] == 'BUY' and sl_dec >= entry_dec)
                        or (row_dict['buy_sell'] == 'SELL' and sl_dec <= entry_dec)
                    )
                    # Preserve historical PnL accurately if formula assumptions changed over versions
                    try:
                        calc = calculate_trade_metrics(
                            market_pair=row_dict['market_pair'],
                            buy_sell=row_dict['buy_sell'],
                            entry_price=entry_dec,
                            exit_price=exit_dec,
                            stop_loss=sl_dec,
                            take_profit=tp_dec,
                            lot_size=lot_dec,
                            commission=comm_dec,
                            swap_fees=swap_dec,
                        )
                        needs_override = abs(calc.profit_loss - stored_pnl) > Decimal('0.02')
                    except ValueError:
                        needs_override = True

                    manual_override = (
                        (stored_pnl + comm_dec + swap_dec) if needs_override else None
                    )
                    Trade.objects.create(
                        user=target_user,
                        account=target_acct,
                        market_pair=row_dict['market_pair'],
                        buy_sell=row_dict['buy_sell'],
                        entry_price=entry_dec,
                        exit_price=exit_dec,
                        stop_loss=sl_dec,
                        take_profit=tp_dec,
                        lot_size=lot_dec,
                        manual_pnl_override=manual_override,
                        allow_trailed_sl=allow_trailed,
                        trading_session=row_dict.get('trading_session') or 'NY',
                        trade_date=trade_date_parsed,
                        executed_at=executed_dt,
                        reflection=row_dict.get('reflection') or '',
                        commission=comm_dec,
                        swap_fees=swap_dec,
                        screenshot=row_dict.get('screenshot') if 'screenshot' in trade_cols else None,
                    )
                imported_trades += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Recovery complete (dry_run={dry_run}): "
                f"provisioned_accounts={provisioned_accounts}, "
                f"relinked_trades={relinked_trades}, "
                f"imported_sqlite_trades={imported_trades}, "
                f"skipped_duplicates={skipped_duplicates}"
                + (f", unmatched_users={sorted(unmatched_users)}" if unmatched_users else '')
            )
        )
