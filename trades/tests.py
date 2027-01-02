import importlib
import io
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import EmailVerification, PasswordResetToken, Trade, TradingAccount, UserProfile
from .services.email import send_password_reset_email
from .services.password_reset import request_password_reset
from .services.pnl import calculate_trade_metrics
from .services.risk_engine import AccountRuleConfig, evaluate_account_risk, resolve_trading_day


def _make_png_upload(name='chart.png', size_px=(10, 10)):
    buf = io.BytesIO()
    img = Image.new('RGB', size_px, color=(16, 185, 129))
    img.save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


class BootstrapAdminCommandTests(TestCase):
    def test_bootstrap_admin_requires_env_vars_and_is_idempotent(self):
        with patch.dict(os.environ, {'BOOTSTRAP_ADMIN_USER': '', 'BOOTSTRAP_ADMIN_PASSWORD': ''}, clear=False):
            with self.assertRaises(CommandError):
                call_command('bootstrap_admin')

        env_vars = {
            'BOOTSTRAP_ADMIN_USER': 'secadmin',
            'BOOTSTRAP_ADMIN_PASSWORD': 'VeryStrongAdminPass!99',
            'BOOTSTRAP_ADMIN_EMAIL': 'secadmin@edgeforge.test',
        }
        with patch.dict(os.environ, env_vars, clear=False):
            call_command('bootstrap_admin')
            admin_user = User.objects.get(username='secadmin')
            self.assertTrue(admin_user.is_superuser)
            self.assertTrue(admin_user.check_password('VeryStrongAdminPass!99'))

            # Subsequent run must NOT overwrite password unless --rotate-password is passed
            with patch.dict(os.environ, {'BOOTSTRAP_ADMIN_PASSWORD': 'DifferentPass!99'}):
                call_command('bootstrap_admin')
                admin_user.refresh_from_db()
                self.assertTrue(admin_user.check_password('VeryStrongAdminPass!99'))


class PnlServiceTests(TestCase):
    def test_eurusd_buy_win_with_fees(self):
        m = calculate_trade_metrics(
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price='1.1000',
            exit_price='1.1050',
            stop_loss='1.0975',
            take_profit='1.1050',
            lot_size='1.00',
            commission='7.00',
            swap_fees='3.00',
        )
        self.assertEqual(m.pips, Decimal('50.00'))
        self.assertEqual(m.profit_loss, Decimal('490.00'))
        self.assertEqual(m.risk_reward, Decimal('2.00'))
        self.assertEqual(m.risk_amount, Decimal('250.00'))
        self.assertTrue(m.is_winner)
        self.assertEqual(m.outcome, 'WIN')

    def test_xauusd_sell_loss(self):
        m = calculate_trade_metrics(
            market_pair='XAUUSD',
            buy_sell='SELL',
            entry_price='2400.0',
            exit_price='2410.0',
            stop_loss='2410.0',
            take_profit='2380.0',
            lot_size='0.50',
        )
        self.assertEqual(m.pips, Decimal('100.00'))
        self.assertEqual(m.profit_loss, Decimal('-500.00'))
        self.assertEqual(m.risk_reward, Decimal('2.00'))
        self.assertFalse(m.is_winner)
        self.assertEqual(m.outcome, 'LOSS')

    def test_usdjpy_buy(self):
        m = calculate_trade_metrics(
            market_pair='USDJPY',
            buy_sell='BUY',
            entry_price='150.00',
            exit_price='151.50',
            stop_loss='149.50',
            take_profit='151.50',
            lot_size='1.00',
        )
        self.assertEqual(m.pips, Decimal('150.00'))
        self.assertGreater(m.profit_loss, Decimal('990.00'))
        self.assertEqual(m.outcome, 'WIN')

    def test_cross_jpy_requires_explicit_conversion_and_values_in_usd(self):
        with self.assertRaises(ValueError):
            calculate_trade_metrics(
                market_pair='EURJPY',
                buy_sell='BUY',
                entry_price='165.00',
                exit_price='166.00',
                stop_loss='164.50',
                take_profit='167.00',
                lot_size='1.00',
            )

        # +1.00 JPY move on 1.00 lot = +100,000 JPY; at USD/JPY = 150 (rate = 1/150), PnL = +$666.67 (not 1/166 = $602.41)
        m = calculate_trade_metrics(
            market_pair='EURJPY',
            buy_sell='BUY',
            entry_price='165.00',
            exit_price='166.00',
            stop_loss='164.50',
            take_profit='167.00',
            lot_size='1.00',
            quote_to_account_rate=Decimal('1') / Decimal('150'),
        )
        self.assertEqual(m.profit_loss, Decimal('666.67'))
        self.assertEqual(m.risk_amount, Decimal('333.33'))

    def test_cfd_custom_contract_size_and_manual_pnl_override(self):
        m = calculate_trade_metrics(
            market_pair='US30',
            buy_sell='BUY',
            entry_price='42000',
            exit_price='42050',
            stop_loss='41975',
            take_profit='42100',
            lot_size='1.00',
            contract_size='10.00',
        )
        self.assertEqual(m.profit_loss, Decimal('500.00'))
        self.assertEqual(m.risk_amount, Decimal('250.00'))

        override = calculate_trade_metrics(
            market_pair='NAS100',
            buy_sell='BUY',
            entry_price='19000',
            exit_price='19000',
            stop_loss='18950',
            take_profit='19100',
            lot_size='1.00',
            manual_pnl_override='-142.37',
        )
        self.assertEqual(override.profit_loss, Decimal('-142.37'))
        self.assertEqual(override.outcome, 'LOSS')


class RiskEngineTests(TestCase):
    def test_trailing_drawdown_and_daily_breach(self):
        today = date(2026, 12, 9)
        yesterday = today - timedelta(days=1)
        rules = AccountRuleConfig(
            account_name='GFT 100K',
            account_type='PROP_FIRM',
            starting_balance=Decimal('100000.00'),
            daily_loss_limit=Decimal('1000.00'),
            max_drawdown_limit=Decimal('3000.00'),
            drawdown_mode='TRAILING',
            profit_target=Decimal('8000.00'),
        )
        trades = [
            {'id': 1, 'trade_date': yesterday, 'profit_loss': Decimal('2000.00'), 'outcome': 'WIN'},
            {'id': 2, 'trade_date': today, 'profit_loss': Decimal('-1200.00'), 'outcome': 'LOSS'},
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
            daily_loss_limit=Decimal('2000.00'),
            max_drawdown_limit=Decimal('3000.00'),
            drawdown_mode='STATIC',
            profit_target=Decimal('4000.00'),
        )
        trades = [
            {'id': 1, 'trade_date': today - timedelta(days=1), 'profit_loss': Decimal('2000.00'), 'outcome': 'WIN'},
            {'id': 2, 'trade_date': today, 'profit_loss': Decimal('-500.00'), 'outcome': 'LOSS'},
        ]
        res = evaluate_account_risk(trades, rules, reference_date=today)
        self.assertEqual(res['max_drawdown'], 0.0)
        self.assertEqual(res['compliance_status'], 'COMPLIANT')

    def test_resolve_trading_day_2330_utc_vs_1830_est_rollover_boundaries(self):
        # 2026-12-09 21:30 UTC == 16:30 EST (before 17:00 NY prop rollover -> Dec 9)
        pre_rollover = datetime(2026, 12, 9, 21, 30, tzinfo=dt_timezone.utc)
        # 2026-12-09 23:30 UTC == 18:30 EST (after 17:00 NY prop rollover -> Dec 10 session)
        post_rollover = datetime(2026, 12, 9, 23, 30, tzinfo=dt_timezone.utc)
        # 2026-12-10 01:00 UTC == 20:00 EST Dec 9 (still inside Dec 10 prop session)
        evening_est = datetime(2026, 12, 10, 1, 0, tzinfo=dt_timezone.utc)

        self.assertEqual(resolve_trading_day('America/New_York', 17, pre_rollover), date(2026, 12, 9))
        self.assertEqual(resolve_trading_day('America/New_York', 17, post_rollover), date(2026, 12, 10))
        self.assertEqual(resolve_trading_day('America/New_York', 17, evening_est), date(2026, 12, 10))

        # Calendar midnight boundary (rollover_hour=0): 01:00 UTC Dec 10 is Dec 9 in NY vs Dec 10 in UTC
        self.assertEqual(resolve_trading_day('America/New_York', 0, evening_est), date(2026, 12, 9))
        self.assertEqual(resolve_trading_day('UTC', 0, evening_est), date(2026, 12, 10))

        rules = AccountRuleConfig(
            account_name='Topstep 50K',
            account_type='PROP_FIRM',
            daily_loss_limit=Decimal('1000.00'),
            max_drawdown_limit=Decimal('2000.00'),
            rollover_hour=17,
        )
        trades = [
            {'id': 1, 'trade_date': date(2026, 12, 9), 'executed_at': post_rollover, 'profit_loss': Decimal('-600.00'), 'outcome': 'LOSS'},
            {'id': 2, 'trade_date': date(2026, 12, 10), 'executed_at': evening_est, 'profit_loss': Decimal('-500.00'), 'outcome': 'LOSS'},
        ]
        risk = evaluate_account_risk(
            trades,
            rules,
            reference_date=date(2026, 12, 10),
            user_tz='America/New_York',
            rollover_hour=17,
        )
        self.assertEqual(risk['daily_loss_used'], 1100.0)
        self.assertTrue(risk['is_daily_limit_breached'])


@override_settings(SECURE_SSL_REDIRECT=False)
class ModularApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='trader1', email='t1@example.com', password='Password123!')
        self.other = User.objects.create_user(username='trader2', email='t2@example.com', password='Password123!')
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_trade_creation_autoprovisions_account_bootstrap_and_rename(self):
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
        resp = self.client.post('/api/v1/trades/', payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['profit_loss'], 400.0)
        self.assertIsNotNone(resp.data['account_id'])

        acct = TradingAccount.objects.get(id=resp.data['account_id'])
        self.assertEqual(acct.name, 'GFT 100K')
        self.assertEqual(acct.account_type, 'PROP_FIRM')

        # Renaming TradingAccount immediately updates serialized trade account_name
        patch_resp = self.client.patch(
            f'/api/v1/accounts/{acct.id}/',
            {'name': 'GFT Funded Phase 2', 'daily_loss_limit': '1500.00', 'profit_target': '8000.00'},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)

        trade_get = self.client.get(f"/api/v1/trades/{resp.data['id']}/")
        self.assertEqual(trade_get.data['account_name'], 'GFT Funded Phase 2')

        boot_resp = self.client.get('/api/v1/dashboard/bootstrap/', {'account_type': 'PROP_FIRM', 'account_name': 'GFT Funded Phase 2'})
        self.assertEqual(boot_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(boot_resp.data['overview']['total_pnl'], 400.0)
        self.assertEqual(boot_resp.data['risk_status']['daily_loss_limit'], 1500.0)
        self.assertEqual(boot_resp.data['equity_curve']['per_trade'][0]['equity'], 400.0)

        cal_resp = self.client.get('/api/v1/analytics/calendar/', {'year': today.year, 'month': today.month})
        self.assertEqual(cal_resp.status_code, status.HTTP_200_OK)
        self.assertIn(today.isoformat(), cal_resp.data['days'])
        self.assertEqual(cal_resp.data['days'][today.isoformat()]['pnl'], 400.0)

    def test_directional_sl_tp_validation_and_trailed_sl(self):
        today = date.today().isoformat()
        bad_buy_sl = {
            'market_pair': 'EURUSD',
            'buy_sell': 'BUY',
            'entry_price': 1.1000,
            'exit_price': 1.1040,
            'stop_loss': 1.1010,  # invalid: SL above entry on BUY
            'take_profit': 1.1050,
            'lot_size': 1.0,
            'trade_date': today,
        }
        r1 = self.client.post('/api/v1/trades/', bad_buy_sl, format='json')
        self.assertEqual(r1.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('stop_loss', r1.data)

        bad_sell_tp = {
            'market_pair': 'EURUSD',
            'buy_sell': 'SELL',
            'entry_price': 1.1000,
            'exit_price': 1.0950,
            'stop_loss': 1.1020,
            'take_profit': 1.1010,  # invalid: TP above entry on SELL
            'lot_size': 1.0,
            'trade_date': today,
        }
        r2 = self.client.post('/api/v1/trades/', bad_sell_tp, format='json')
        self.assertEqual(r2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('take_profit', r2.data)

        trailed_buy = {**bad_buy_sl, 'allow_trailed_sl': True}
        r3 = self.client.post('/api/v1/trades/', trailed_buy, format='json')
        self.assertEqual(r3.status_code, status.HTTP_201_CREATED)

    def test_cross_pair_api_validation(self):
        today = date.today().isoformat()
        missing_rate = {
            'market_pair': 'GBPJPY',
            'buy_sell': 'BUY',
            'entry_price': 190.00,
            'exit_price': 191.00,
            'stop_loss': 189.50,
            'take_profit': 192.00,
            'lot_size': 1.0,
            'trade_date': today,
        }
        r1 = self.client.post('/api/v1/trades/', missing_rate, format='json')
        self.assertEqual(r1.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('quote_to_account_rate', r1.data)

        with_rate = {**missing_rate, 'quote_to_account_rate': '0.006667'}
        r2 = self.client.post('/api/v1/trades/', with_rate, format='json')
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)

    def test_screenshot_validation_and_cleanup_on_delete(self):
        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(
                STORAGES={
                    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage', 'OPTIONS': {'location': media_dir}},
                    'staticfiles': settings.STORAGES['staticfiles'],
                }
            ):
                bad_file = SimpleUploadedFile('evil.txt', b'not-an-image', content_type='text/plain')
                resp_bad = self.client.post(
                    '/api/v1/trades/',
                    {
                        'market_pair': 'EURUSD',
                        'buy_sell': 'BUY',
                        'entry_price': '1.1000',
                        'exit_price': '1.1050',
                        'stop_loss': '1.0980',
                        'take_profit': '1.1060',
                        'lot_size': '1.00',
                        'trade_date': date.today().isoformat(),
                        'screenshot': bad_file,
                    },
                    format='multipart',
                )
                self.assertEqual(resp_bad.status_code, status.HTTP_400_BAD_REQUEST)

                good_png = _make_png_upload()
                resp_ok = self.client.post(
                    '/api/v1/trades/',
                    {
                        'market_pair': 'EURUSD',
                        'buy_sell': 'BUY',
                        'entry_price': '1.1000',
                        'exit_price': '1.1050',
                        'stop_loss': '1.0980',
                        'take_profit': '1.1060',
                        'lot_size': '1.00',
                        'trade_date': date.today().isoformat(),
                        'screenshot': good_png,
                    },
                    format='multipart',
                )
                self.assertEqual(resp_ok.status_code, status.HTTP_201_CREATED)
                trade_obj = Trade.objects.get(pk=resp_ok.data['id'])
                saved_rel_path = trade_obj.screenshot.name
                saved_abs_path = os.path.join(media_dir, saved_rel_path)
                self.assertTrue(os.path.exists(saved_abs_path))

                del_resp = self.client.delete(f'/api/v1/trades/{trade_obj.id}/')
                self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
                self.assertFalse(os.path.exists(saved_abs_path))

    def test_cannot_access_other_users_account(self):
        other_acct = TradingAccount.objects.create(
            user=self.other,
            name='Other Account',
            account_type='LIVE',
            daily_loss_limit=Decimal('500.00'),
        )
        resp = self.client.get(f'/api/v1/accounts/{other_acct.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_negative_trade_price_rejected(self):
        resp = self.client.post(
            '/api/v1/trades/',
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


@override_settings(SECURE_SSL_REDIRECT=False)
class PasswordResetAndAuthTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='sovereign_trader',
            email='trader@edgeforge.test',
            password='OldStrongPassword123!',
        )

    def test_forgot_password_anti_enumeration(self):
        resp = self.client.post(
            '/api/v1/auth/forgot-password/',
            {'email': 'nonexistent@edgeforge.test'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_forgot_and_reset_password_via_otp_and_revokes_refresh_tokens(self):
        login_resp = self.client.post(
            '/api/v1/auth/login/',
            {'username': self.user.username, 'password': 'OldStrongPassword123!'},
            format='json',
        )
        old_refresh = login_resp.cookies[settings.JWT_REFRESH_COOKIE_NAME].value

        resp = self.client.post(
            '/api/v1/auth/forgot-password/',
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

        for _ in range(5):
            bad_resp = self.client.post(
                '/api/v1/auth/verify-reset-code/',
                {'email': self.user.email, 'code': '000000'},
                format='json',
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

        locked_resp = self.client.post(
            '/api/v1/auth/verify-reset-code/',
            {'email': self.user.email, 'code': otp},
            format='json',
        )
        self.assertEqual(locked_resp.status_code, status.HTTP_400_BAD_REQUEST)

        PasswordResetToken.objects.filter(user=self.user).update(
            created_at=timezone.now() - timedelta(minutes=5)
        )
        mail.outbox.clear()
        self.assertTrue(request_password_reset(self.user.email, origin_header='http://localhost:5173'))
        self.assertEqual(len(mail.outbox), 1)

        link_match = re.search(r'token=([A-Za-z0-9_\-]+)', mail.outbox[0].body)
        self.assertIsNotNone(link_match)
        raw_token = link_match.group(1)

        reset_resp = self.client.post(
            '/api/v1/auth/reset-password/',
            {'token': raw_token, 'new_password': 'NewInstitutionalPass!99'},
            format='json',
        )
        self.assertEqual(reset_resp.status_code, status.HTTP_200_OK)

        # Prior refresh cookie must now be blacklisted
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = old_refresh
        refresh_after_reset = self.client.post('/api/v1/auth/refresh/')
        self.assertEqual(refresh_after_reset.status_code, status.HTTP_401_UNAUTHORIZED)

        relogin_resp = self.client.post(
            '/api/v1/auth/login/',
            {'username': self.user.email, 'password': 'NewInstitutionalPass!99'},
            format='json',
        )
        self.assertEqual(relogin_resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', relogin_resp.data)

    def test_authenticated_change_password_rotates_jwt_and_blacklists_old_refresh(self):
        login_resp = self.client.post(
            '/api/v1/auth/login/',
            {'username': self.user.username, 'password': 'OldStrongPassword123!'},
            format='json',
        )
        old_refresh = login_resp.cookies[settings.JWT_REFRESH_COOKIE_NAME].value
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_resp.data['access']}")

        resp = self.client.post(
            '/api/v1/auth/change-password/',
            {
                'current_password': 'OldStrongPassword123!',
                'new_password': 'RotatedPassword!456',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)
        self.assertNotEqual(resp.cookies[settings.JWT_REFRESH_COOKIE_NAME].value, old_refresh)

        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = old_refresh
        self.assertEqual(self.client.post('/api/v1/auth/refresh/').status_code, status.HTTP_401_UNAUTHORIZED)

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
        self.assertIn('654321', kwargs['json']['html'])

    def test_profile_preferences_streaming_export_and_logout(self):
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = str(refresh)

        get_resp = self.client.get('/api/v1/user/')
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        self.assertIn('stats', get_resp.data)

        bad_tz = self.client.patch('/api/v1/user/', {'timezone': 'Mars/Olympus'}, format='json')
        self.assertEqual(bad_tz.status_code, status.HTTP_400_BAD_REQUEST)

        patch_resp = self.client.patch(
            '/api/v1/user/',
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
        self.assertEqual(patch_resp.data['timezone'], 'America/New_York')
        self.assertEqual(patch_resp.data['default_risk_pct'], 0.75)

        export_resp = self.client.get('/api/v1/user/export/')
        self.assertEqual(export_resp.status_code, status.HTTP_200_OK)
        exported = json.loads(b''.join(export_resp.streaming_content))
        self.assertIn('profile', exported)
        self.assertIn('accounts', exported)
        self.assertIn('trades', exported)

        logout_resp = self.client.post('/api/v1/auth/logout/')
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)


class MigrationSafetyTests(TransactionTestCase):
    def test_reentrant_migration_helpers_and_decimal_storage(self):
        executor = MigrationExecutor(connection)
        state_0012 = executor.loader.project_state(('trades', '0012_passwordresettoken'))
        state_0013 = executor.loader.project_state(('trades', '0013_userprofile'))
        migration_0012 = importlib.import_module('trades.migrations.0012_passwordresettoken')
        migration_0013 = importlib.import_module('trades.migrations.0013_userprofile')
        migration_0014 = importlib.import_module('trades.migrations.0014_normalize_trade_decimals_timezone_fk')

        with connection.schema_editor(atomic=False) as schema_editor:
            migration_0012.create_password_reset_table_if_missing(state_0012.apps, schema_editor)
            migration_0013.create_userprofile_table_if_missing(state_0013.apps, schema_editor)
            migration_0014._drop_legacy_index_if_exists(executor.loader.project_state(('trades', '0014_normalize_trade_decimals_timezone_fk')).apps, schema_editor)

        user = User.objects.create_user(username='decimal_trader', password='Password123!')
        acct = TradingAccount.objects.create(user=user, name='FTMO 100K', account_type='PROP_FIRM')
        trade = Trade.objects.create(
            user=user,
            account=acct,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.101000'),
            stop_loss=Decimal('1.099000'),
            take_profit=Decimal('1.102000'),
            lot_size=Decimal('0.10'),
            trade_date=date(2026, 12, 1),
        )
        self.assertIsInstance(trade.profit_loss, Decimal)
        self.assertEqual(trade.profit_loss, Decimal('10.00'))


@override_settings(SECURE_SSL_REDIRECT=False)
class MultiUserIsolationAndRecoveryTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user_a = User.objects.create_user(
            username='alpha_trader',
            email='alpha@edgeforge.test',
            password='StrongPasswordA!9',
        )
        self.user_b = User.objects.create_user(
            username='beta_trader',
            email='beta@edgeforge.test',
            password='StrongPasswordB!9',
        )

    def _auth_as(self, user):
        refresh = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        return refresh

    def test_user_defaults_provisioned_on_create_and_register(self):
        self.assertTrue(UserProfile.objects.filter(user=self.user_a).exists())
        self.assertTrue(TradingAccount.objects.filter(user=self.user_a).exists())

        reg_resp = self.client.post(
            '/api/v1/auth/register/',
            {
                'username': 'gamma_trader',
                'email': 'gamma@edgeforge.test',
                'password': 'StrongPasswordG!9',
            },
            format='json',
        )
        self.assertEqual(reg_resp.status_code, status.HTTP_201_CREATED)
        gamma = User.objects.get(username='gamma_trader')
        self.assertTrue(UserProfile.objects.filter(user=gamma).exists())
        self.assertTrue(TradingAccount.objects.filter(user=gamma).exists())

    def test_two_users_strict_isolation_across_trades_accounts_and_analytics(self):
        from .models import Strategy

        acct_a = TradingAccount.objects.create(
            user=self.user_a,
            name='Alpha FTMO',
            account_type='PROP_FIRM',
            daily_loss_limit=Decimal('2000.00'),
        )
        acct_b = TradingAccount.objects.create(
            user=self.user_b,
            name='Beta Live',
            account_type='LIVE',
            daily_loss_limit=Decimal('5000.00'),
        )
        strat_a = Strategy.objects.create(user=self.user_a, name='Alpha Breakout')
        strat_b = Strategy.objects.create(user=self.user_b, name='Beta MeanRev')

        trade_a = Trade.objects.create(
            user=self.user_a,
            account=acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.105000'),
            stop_loss=Decimal('1.097500'),
            take_profit=Decimal('1.106000'),
            lot_size=Decimal('1.00'),
            trading_session='NY',
            trade_date=date(2026, 12, 10),
        )
        trade_b = Trade.objects.create(
            user=self.user_b,
            account=acct_b,
            market_pair='XAUUSD',
            buy_sell='SELL',
            entry_price=Decimal('2600.000000'),
            exit_price=Decimal('2610.000000'),
            stop_loss=Decimal('2615.000000'),
            take_profit=Decimal('2570.000000'),
            lot_size=Decimal('1.00'),
            trading_session='LONDON',
            trade_date=date(2026, 12, 10),
        )

        self._auth_as(self.user_a)
        a_trades = self.client.get('/api/v1/trades/')
        self.assertEqual(a_trades.status_code, status.HTTP_200_OK)
        self.assertEqual(a_trades.data['count'], 1)
        self.assertEqual(a_trades.data['results'][0]['id'], trade_a.id)

        a_accounts = self.client.get('/api/v1/accounts/')
        self.assertEqual({a['id'] for a in a_accounts.data}, {a.id for a in TradingAccount.objects.filter(user=self.user_a)})

        a_strats = self.client.get('/api/v1/strategies/')
        strat_a_items = a_strats.data.get('results', a_strats.data)
        self.assertEqual([s['id'] for s in strat_a_items], [strat_a.id])

        a_boot = self.client.get('/api/v1/dashboard/bootstrap/')
        self.assertEqual(a_boot.status_code, status.HTTP_200_OK)
        self.assertEqual(a_boot.data['overview']['total_trades'], 1)
        self.assertEqual(a_boot.data['overview']['total_pnl'], 500.0)
        self.assertEqual(a_boot.data['statistics']['pair_leaderboard'][0]['pair'], 'EURUSD')
        self.assertEqual(a_boot.data['equity_curve']['per_trade'][0]['pair'], 'EURUSD')

        a_cal = self.client.get('/api/v1/analytics/calendar/', {'year': 2026, 'month': 12})
        self.assertEqual(len(a_cal.data['trades']), 1)
        self.assertEqual(a_cal.data['trades'][0]['id'], trade_a.id)

        a_risk = self.client.get('/api/v1/analytics/risk-status/', {'account_id': acct_a.id})
        self.assertEqual(a_risk.data['account_name'], 'Alpha FTMO')

        a_profile = self.client.get('/api/v1/user/')
        self.assertEqual(a_profile.data['username'], 'alpha_trader')
        self.assertEqual(a_profile.data['stats']['total_trades'], 1)

        a_export = json.loads(b''.join(self.client.get('/api/v1/user/export/').streaming_content))
        self.assertEqual(len(a_export['trades']), 1)
        self.assertEqual(a_export['trades'][0]['id'], trade_a.id)

        # User A cannot read, mutate, or reference User B's resources
        self.assertEqual(self.client.get(f'/api/v1/trades/{trade_b.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.patch(f'/api/v1/trades/{trade_b.id}/', {'reflection': 'hijack'}, format='json').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.delete(f'/api/v1/trades/{trade_b.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/v1/accounts/{acct_b.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/v1/strategies/{strat_b.id}/').status_code, status.HTTP_404_NOT_FOUND)

        bulk_del = self.client.post('/api/v1/trades/bulk-delete/', {'ids': [trade_b.id]}, format='json')
        self.assertEqual(bulk_del.status_code, status.HTTP_200_OK)
        self.assertEqual(bulk_del.data['deleted_count'], 0)
        self.assertTrue(Trade.objects.filter(pk=trade_b.id).exists())

        cross_acct = self.client.patch(
            f'/api/v1/trades/{trade_a.id}/',
            {'account_id': acct_b.id},
            format='json',
        )
        self.assertEqual(cross_acct.status_code, status.HTTP_400_BAD_REQUEST)

        cross_strat = self.client.patch(
            f'/api/v1/trades/{trade_a.id}/',
            {'strategies': [strat_b.id]},
            format='json',
        )
        self.assertEqual(cross_strat.status_code, status.HTTP_400_BAD_REQUEST)

        # User B sees only User B's trades
        self._auth_as(self.user_b)
        b_trades = self.client.get('/api/v1/trades/')
        self.assertEqual(b_trades.data['count'], 1)
        self.assertEqual(b_trades.data['results'][0]['id'], trade_b.id)
        b_boot = self.client.get('/api/v1/dashboard/bootstrap/')
        self.assertEqual(b_boot.data['overview']['total_pnl'], -1000.0)

    def test_recover_legacy_trades_sqlite_import_is_idempotent(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp_dir:
            sqlite_file = os.path.join(tmp_dir, 'legacy.sqlite3')
            conn = sqlite3.connect(sqlite_file)
            conn.executescript(
                """
                CREATE TABLE auth_user (id INTEGER PRIMARY KEY, username TEXT, email TEXT);
                CREATE TABLE trades_trade (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    market_pair TEXT,
                    buy_sell TEXT,
                    entry_price REAL,
                    exit_price REAL,
                    stop_loss REAL,
                    take_profit REAL,
                    lot_size REAL,
                    trading_session TEXT,
                    trade_date TEXT,
                    reflection TEXT,
                    commission REAL,
                    swap_fees REAL,
                    profit_loss REAL
                );
                INSERT INTO auth_user (id, username, email) VALUES (1, 'alpha_trader', 'alpha@edgeforge.test');
                INSERT INTO trades_trade VALUES (10, 1, 'EURUSD', 'BUY', 1.1000, 1.1030, 1.0980, 1.1040, 1.0, 'NY', '2026-02-28', 'Legacy win', 0, 0, 300.0);
                """
            )
            conn.commit()
            conn.close()

            call_command('recover_legacy_trades', '--import-sqlite', sqlite_file)
            self.assertEqual(Trade.objects.filter(user=self.user_a, market_pair='EURUSD').count(), 1)

            # Second run must skip duplicate safely without duplicating trades
            call_command('recover_legacy_trades', '--import-sqlite', sqlite_file)
            self.assertEqual(Trade.objects.filter(user=self.user_a, market_pair='EURUSD').count(), 1)

    def test_logout_succeeds_even_with_expired_bearer_token(self):
        refresh = RefreshToken.for_user(self.user_a)
        access = refresh.access_token
        access.set_exp(lifetime=-timedelta(minutes=5))
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = str(refresh)

        resp = self.client.post('/api/v1/auth/logout/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post('/api/v1/auth/refresh/').status_code, status.HTTP_401_UNAUTHORIZED)


from .auth_tests import AuthSecurityTests  # noqa: E402,F401
from .platform_tests import TradeZillaPlatformTests  # noqa: E402,F401
from .security_tests import (  # noqa: E402,F401
    ApiSecurityHardeningTests,
    ArchiveDecompressionAndDownloadSecurityTests,
    DeployReadinessAndAnalyticsFallbackTests,
    PartialTrades0016RepairTests,
    SsrfAndWebhookSecurityTests,
)
