import importlib
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import PasswordResetToken, Trade, TradingAccount
from .services.email import send_password_reset_email
from .services.password_reset import request_password_reset
from .services.pnl import calculate_trade_metrics
from .services.risk_engine import AccountRuleConfig, evaluate_account_risk


class PnlServiceTests(TestCase):
    def test_eurusd_buy_win_with_fees(self):
        m = calculate_trade_metrics(
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=1.1000,
            exit_price=1.1050,
            stop_loss=1.0975,
            take_profit=1.1050,
            lot_size=1.0,
            commission=7.0,
            swap_fees=3.0,
        )
        self.assertEqual(m.pips, 50.0)
        self.assertEqual(m.profit_loss, 490.0)
        self.assertEqual(m.risk_reward, 2.0)
        self.assertEqual(m.risk_amount, 250.0)
        self.assertTrue(m.is_winner)
        self.assertEqual(m.outcome, 'WIN')

    def test_xauusd_sell_loss(self):
        m = calculate_trade_metrics(
            market_pair='XAUUSD',
            buy_sell='SELL',
            entry_price=2400.0,
            exit_price=2410.0,
            stop_loss=2410.0,
            take_profit=2380.0,
            lot_size=0.5,
        )
        self.assertEqual(m.pips, 100.0)
        self.assertEqual(m.profit_loss, -500.0)
        self.assertEqual(m.risk_reward, 2.0)
        self.assertFalse(m.is_winner)
        self.assertEqual(m.outcome, 'LOSS')

    def test_usdjpy_buy(self):
        m = calculate_trade_metrics(
            market_pair='USDJPY',
            buy_sell='BUY',
            entry_price=150.00,
            exit_price=151.50,
            stop_loss=149.50,
            take_profit=151.50,
            lot_size=1.0,
        )
        self.assertEqual(m.pips, 150.0)
        self.assertGreater(m.profit_loss, 990.0)
        self.assertEqual(m.outcome, 'WIN')

    def test_nas100_breakeven(self):
        m = calculate_trade_metrics(
            market_pair='NAS100',
            buy_sell='BUY',
            entry_price=19000.0,
            exit_price=19000.0,
            stop_loss=18950.0,
            take_profit=19100.0,
            lot_size=1.0,
        )
        self.assertEqual(m.profit_loss, 0.0)
        self.assertEqual(m.outcome, 'BE')


class RiskEngineTests(TestCase):
    def test_trailing_drawdown_and_daily_breach(self):
        today = date(2026, 12, 9)
        yesterday = today - timedelta(days=1)
        rules = AccountRuleConfig(
            account_name='GFT 100K',
            account_type='PROP_FIRM',
            starting_balance=100000.0,
            daily_loss_limit=1000.0,
            max_drawdown_limit=3000.0,
            drawdown_mode='TRAILING',
            profit_target=8000.0,
        )
        trades = [
            {'id': 1, 'trade_date': yesterday, 'profit_loss': 2000.0, 'outcome': 'WIN'},
            {'id': 2, 'trade_date': today, 'profit_loss': -1200.0, 'outcome': 'LOSS'},
        ]
        res = evaluate_account_risk(trades, rules, reference_date=today)
        self.assertEqual(res['peak_equity'], 2000.0)
        self.assertEqual(res['current_equity'], 800.0)
        self.assertEqual(res['max_drawdown'], 1200.0)
        self.assertEqual(res['daily_loss_used'], 1200.0)
        self.assertTrue(res['is_daily_limit_breached'])
        self.assertEqual(res['compliance_status'], 'BREACHED')

    def test_static_drawdown_ignores_profit_pullback(self):
        today = date(2026, 12, 9)
        rules = AccountRuleConfig(
            account_name='Maven 50K',
            account_type='PROP_FIRM',
            daily_loss_limit=2000.0,
            max_drawdown_limit=3000.0,
            drawdown_mode='STATIC',
            profit_target=4000.0,
        )
        trades = [
            {'id': 1, 'trade_date': today - timedelta(days=1), 'profit_loss': 2000.0, 'outcome': 'WIN'},
            {'id': 2, 'trade_date': today, 'profit_loss': -500.0, 'outcome': 'LOSS'},
        ]
        res = evaluate_account_risk(trades, rules, reference_date=today)
        self.assertEqual(res['max_drawdown'], 0.0)
        self.assertEqual(res['compliance_status'], 'COMPLIANT')


class ModularApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='trader1', email='t1@example.com', password='Password123!')
        self.other = User.objects.create_user(username='trader2', email='t2@example.com', password='Password123!')
        self.token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

    def test_trade_creation_autoprovisions_account_and_analytics(self):
        today = date.today()
        payload = {
            'account_type': 'PROP_FIRM',
            'account_name': 'GFT 100K',
            'market_pair': 'EURUSD',
            'buy_sell': 'BUY',
            'entry_price': 1.1000,
            'exit_price': 1.1040,
            'stop_loss': 1.0980,
            'take_profit': 1.1040,
            'lot_size': 1.0,
            'trading_session': 'NY',
            'trade_date': today.isoformat(),
        }
        resp = self.client.post('/api/trades/', payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['profit_loss'], 400.0)
        self.assertIsNotNone(resp.data['account_id'])

        acct = TradingAccount.objects.get(id=resp.data['account_id'])
        self.assertEqual(acct.name, 'GFT 100K')
        self.assertEqual(acct.account_type, 'PROP_FIRM')

        # Update account custom prop limits
        patch_resp = self.client.patch(
            f'/api/accounts/{acct.id}/',
            {'daily_loss_limit': '1500.00', 'profit_target': '8000.00'},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)

        # Risk status reflects custom limits
        risk_resp = self.client.get('/api/analytics/risk-status/', {'account_type': 'PROP_FIRM', 'account_name': 'GFT 100K'})
        self.assertEqual(risk_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(risk_resp.data['daily_loss_limit'], 1500.0)
        self.assertEqual(risk_resp.data['profit_target'], 8000.0)
        self.assertEqual(risk_resp.data['current_equity'], 400.0)

        # Equity curve endpoint
        eq_resp = self.client.get('/api/analytics/equity-curve/', {'timeframe': 'ALL'})
        self.assertEqual(eq_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(eq_resp.data['per_trade']), 1)
        self.assertEqual(eq_resp.data['per_trade'][0]['equity'], 400.0)

        # Calendar endpoint
        cal_resp = self.client.get('/api/analytics/calendar/', {'year': today.year, 'month': today.month})
        self.assertEqual(cal_resp.status_code, status.HTTP_200_OK)
        self.assertIn(today.isoformat(), cal_resp.data['days'])
        self.assertEqual(cal_resp.data['days'][today.isoformat()]['pnl'], 400.0)

        # Accounts summary endpoint
        sum_resp = self.client.get('/api/accounts-summary/')
        self.assertEqual(sum_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(sum_resp.data['combined']['total_pnl'], 400.0)

    def test_cannot_access_other_users_account(self):
        other_acct = TradingAccount.objects.create(
            user=self.other,
            name='Other Account',
            account_type='LIVE',
            daily_loss_limit=Decimal('500.00'),
        )
        resp = self.client.get(f'/api/accounts/{other_acct.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_negative_trade_price_rejected(self):
        resp = self.client.post(
            '/api/trades/',
            {
                'market_pair': 'EURUSD',
                'buy_sell': 'BUY',
                'entry_price': -1.10,
                'exit_price': 1.12,
                'stop_loss': 1.09,
                'take_profit': 1.15,
                'lot_size': 1.0,
                'trade_date': date.today().isoformat(),
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)


class PasswordResetAndAuthTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='sovereign_trader',
            email='trader@edgeforge.test',
            password='OldStrongPassword123!',
        )
        self.token, _ = Token.objects.get_or_create(user=self.user)

    def test_forgot_password_anti_enumeration(self):
        resp = self.client.post(
            '/api/auth/forgot-password/',
            {'email': 'nonexistent@edgeforge.test'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_forgot_and_reset_password_via_otp_and_revokes_tokens(self):
        resp = self.client.post(
            '/api/auth/forgot-password/',
            {'email': self.user.email},
            format='json',
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body

        import re
        code_match = re.search(r'security code:\s*(\d{6})', body)
        self.assertIsNotNone(code_match)
        otp = code_match.group(1)

        # Wrong OTP increments attempts; after 5 failed attempts locks token
        for _ in range(5):
            bad_resp = self.client.post(
                '/api/auth/verify-reset-code/',
                {'email': self.user.email, 'code': '000000'},
                format='json',
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Even valid code should now fail because max attempts exceeded
        locked_resp = self.client.post(
            '/api/auth/verify-reset-code/',
            {'email': self.user.email, 'code': otp},
            format='json',
        )
        self.assertEqual(locked_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Reset cooldown timestamp to test fresh reset via link token
        PasswordResetToken.objects.filter(user=self.user).update(
            created_at=timezone.now() - timedelta(minutes=5)
        )
        mail.outbox.clear()
        self.assertTrue(request_password_reset(self.user.email, origin_header='http://localhost:5173'))
        self.assertEqual(len(mail.outbox), 1)

        link_match = re.search(r'token=([A-Za-z0-9_\-]+)', mail.outbox[0].body)
        self.assertIsNotNone(link_match)
        raw_token = link_match.group(1)

        verify_resp = self.client.post(
            '/api/auth/verify-reset-code/',
            {'token': raw_token},
            format='json',
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(verify_resp.data['valid'])

        reset_resp = self.client.post(
            '/api/auth/reset-password/',
            {'token': raw_token, 'new_password': 'NewInstitutionalPass!99'},
            format='json',
        )
        self.assertEqual(reset_resp.status_code, status.HTTP_200_OK)

        # Old token must be revoked
        self.assertFalse(Token.objects.filter(key=self.token.key).exists())

        # Can login using email + new password
        login_resp = self.client.post(
            '/api/auth/login/',
            {'username': self.user.email, 'password': 'NewInstitutionalPass!99'},
            format='json',
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        self.assertIn('token', login_resp.data)
        self.assertEqual(login_resp.data['username'], self.user.username)

    def test_authenticated_change_password_rotates_token(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        resp = self.client.post(
            '/api/auth/change-password/',
            {
                'current_password': 'OldStrongPassword123!',
                'new_password': 'RotatedPassword!456',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        new_token = resp.data['token']
        self.assertNotEqual(new_token, self.token.key)
        self.assertFalse(Token.objects.filter(key=self.token.key).exists())

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        RESEND_API_KEY='re_test_key_123',
        RESEND_FROM_EMAIL='EdgeForge <onboarding@resend.dev>',
    )
    @patch('trades.services.email.requests.post')
    def test_resend_email_dispatch_payload(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        sent = send_password_reset_email(
            username='sovereign_trader',
            to_email='trader@edgeforge.test',
            reset_url='https://edgeforge-nu.vercel.app/reset-password?token=abc',
            otp_code='654321',
        )
        self.assertTrue(sent)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer re_test_key_123')
        self.assertEqual(kwargs['json']['from'], 'EdgeForge <onboarding@resend.dev>')
        self.assertEqual(kwargs['json']['to'], ['trader@edgeforge.test'])
        self.assertIn('654321', kwargs['json']['html'])
        self.assertIn('token=abc', kwargs['json']['html'])

    def test_profile_preferences_export_logout_and_delete(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

        get_resp = self.client.get('/api/user/')
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        self.assertIn('stats', get_resp.data)
        self.assertEqual(get_resp.data['preferred_currency'], 'USD')

        patch_resp = self.client.patch(
            '/api/user/',
            {
                'display_name': 'Alex Mercer',
                'timezone': 'America/New_York',
                'preferred_currency': 'EUR',
                'default_session': 'LONDON',
                'default_risk_pct': '0.75',
                'bio': 'London breakout only.',
            },
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data['display_name'], 'Alex Mercer')
        self.assertEqual(patch_resp.data['timezone'], 'America/New_York')
        self.assertEqual(patch_resp.data['preferred_currency'], 'EUR')
        self.assertEqual(patch_resp.data['default_session'], 'LONDON')
        self.assertEqual(patch_resp.data['default_risk_pct'], 0.75)

        export_resp = self.client.get('/api/user/export/')
        self.assertEqual(export_resp.status_code, status.HTTP_200_OK)
        self.assertIn('profile', export_resp.data)
        self.assertIn('accounts', export_resp.data)
        self.assertIn('trades', export_resp.data)

        # Wrong password rejected on delete
        bad_del = self.client.post('/api/user/delete-account/', {'password': 'wrong'}, format='json')
        self.assertEqual(bad_del.status_code, status.HTTP_400_BAD_REQUEST)

        # Logout revokes server token
        logout_resp = self.client.post('/api/auth/logout/')
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(Token.objects.filter(key=self.token.key).exists())

        # Re-auth and delete account cleanly
        new_token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {new_token.key}')
        del_resp = self.client.post(
            '/api/user/delete-account/',
            {'password': 'OldStrongPassword123!'},
            format='json',
        )
        self.assertEqual(del_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())


class MigrationRecoveryTests(TransactionTestCase):
    def test_partial_0011_recovery_and_reentrant_0012_0013(self):
        user = User.objects.create_user(username='legacy_trader', password='Password123!')
        TradingAccount.objects.all().delete()

        executor = MigrationExecutor(connection)
        state_0010 = executor.loader.project_state(('trades', '0010_trade_account_name_trade_account_type'))
        state_0011 = executor.loader.project_state(('trades', '0011_tradingaccount_trade_account_and_more'))
        state_0012 = executor.loader.project_state(('trades', '0012_passwordresettoken'))
        state_0013 = executor.loader.project_state(('trades', '0013_userprofile'))

        migration_0011 = importlib.import_module('trades.migrations.0011_tradingaccount_trade_account_and_more')
        migration_0012 = importlib.import_module('trades.migrations.0012_passwordresettoken')
        migration_0013 = importlib.import_module('trades.migrations.0013_userprofile')

        state_0011_trade = state_0011.apps.get_model('trades', 'Trade')
        account_field = state_0011_trade._meta.get_field('account')

        # Simulate TiDB partial 0011 state: trades_tradingaccount exists empty, trades_trade.account_id absent.
        with connection.schema_editor(atomic=False) as schema_editor:
            schema_editor.remove_field(state_0011_trade, account_field)

        try:
            with connection.cursor() as cursor:
                cols_before = {col.name for col in connection.introspection.get_table_description(cursor, 'trades_trade')}
                tables_before = set(connection.introspection.table_names(cursor))
            self.assertIn('trades_tradingaccount', tables_before)
            self.assertNotIn('account_id', cols_before)

            legacy_trade_model = state_0010.apps.get_model('trades', 'Trade')
            t1 = legacy_trade_model.objects.create(
                user_id=user.id,
                account_type='PROP_FIRM',
                account_name='GFT 100K',
                market_pair='EURUSD',
                buy_sell='BUY',
                entry_price=1.1000,
                exit_price=1.1050,
                stop_loss=1.0950,
                take_profit=1.1100,
                lot_size=1.0,
                trade_date=date(2026, 12, 1),
            )
            t2 = legacy_trade_model.objects.create(
                user_id=user.id,
                account_type='LIVE',
                account_name='',
                market_pair='XAUUSD',
                buy_sell='SELL',
                entry_price=2400.0,
                exit_price=2390.0,
                stop_loss=2410.0,
                take_profit=2380.0,
                lot_size=0.5,
                trade_date=date(2026, 12, 2),
            )

            # Re-run 0011 recovery helper: must add account_id, link accounts, and succeed with atomic=False.
            with connection.schema_editor(atomic=False) as schema_editor:
                migration_0011.apply_schema_and_backfill(state_0011.apps, schema_editor)

            with connection.cursor() as cursor:
                cols_after = {col.name for col in connection.introspection.get_table_description(cursor, 'trades_trade')}
            self.assertIn('account_id', cols_after)

            reloaded_t1 = Trade.objects.select_related('account').get(pk=t1.pk)
            reloaded_t2 = Trade.objects.select_related('account').get(pk=t2.pk)
            self.assertEqual(reloaded_t1.account.name, 'GFT 100K')
            self.assertEqual(reloaded_t1.account.account_type, 'PROP_FIRM')
            self.assertEqual(reloaded_t2.account.name, 'Primary Account')
            self.assertEqual(reloaded_t2.account.account_type, 'LIVE')

            # Re-running 0011, 0012, 0013 helpers again must remain idempotent.
            with connection.schema_editor(atomic=False) as schema_editor:
                migration_0011.apply_schema_and_backfill(state_0011.apps, schema_editor)
                migration_0012.create_password_reset_table_if_missing(state_0012.apps, schema_editor)
                migration_0013.create_userprofile_table_if_missing(state_0013.apps, schema_editor)
        finally:
            with connection.cursor() as cursor:
                cols_final = {col.name for col in connection.introspection.get_table_description(cursor, 'trades_trade')}
            if 'account_id' not in cols_final:
                with connection.schema_editor(atomic=False) as schema_editor:
                    migration_0011.apply_schema_and_backfill(state_0011.apps, schema_editor)
