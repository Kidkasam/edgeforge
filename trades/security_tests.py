import csv
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
import hashlib
import hmac
import io
import json
import lzma
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import MagicMock, patch
import zipfile

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .api.features import BrokerWebhookThrottle
from .api.serializers import UserProfileUpdateSerializer, _validate_image_upload
from .models import (
    BacktestDataset,
    BrokerSyncKey,
    EconomicEvent,
    PasswordResetToken,
    Trade,
    TradingAccount,
    UserProfile,
)
from .services import csv_importer, market_archive, notifications
from .services.market_data import MarketDataError
from .services.password_reset import MAX_OTP_ATTEMPTS, PasswordResetError, resolve_frontend_base_url, verify_reset_credentials


def _make_zip_bytes(entries: dict[str, bytes], compression=zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=compression) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_jpeg_with_exif() -> SimpleUploadedFile:
    img = Image.new('RGB', (32, 32), color=(40, 120, 200))
    exif = Image.Exif()
    exif[270] = 'Secret GPS description'  # ImageDescription tag
    exif[305] = 'TestCamera 1.0'  # Software tag
    buf = io.BytesIO()
    img.save(buf, format='JPEG', exif=exif.tobytes())
    return SimpleUploadedFile('photo.jpg', buf.getvalue(), content_type='image/jpeg')


class ArchiveDecompressionAndDownloadSecurityTests(TestCase):
    def test_exness_and_binance_zip_reject_multi_member_traversal_and_ratio_bomb(self):
        now_ts = int(datetime(2026, 12, 1, 0, 0, tzinfo=dt_timezone.utc).timestamp())

        multi_zip = _make_zip_bytes({'a.csv': b'x', 'b.csv': b'y'})
        with self.assertRaises(MarketDataError):
            market_archive._parse_binance_zip_bytes(multi_zip, now_ts - 60, now_ts + 60)
        with self.assertRaises(MarketDataError):
            market_archive._aggregate_exness_tick_zip_to_1m(multi_zip, now_ts - 60, now_ts + 60)

        traversal_zip = _make_zip_bytes({'../evil.csv': b'x'})
        with self.assertRaises(MarketDataError):
            market_archive._parse_binance_zip_bytes(traversal_zip, now_ts - 60, now_ts + 60)
        with self.assertRaises(MarketDataError):
            market_archive._aggregate_exness_tick_zip_to_1m(traversal_zip, now_ts - 60, now_ts + 60)

        # Ratio bomb: 200 KB of zeros compresses to < 1 KB (> 200x compression ratio)
        bomb_zip = _make_zip_bytes({'bomb.csv': b'0' * (200 * 1024)})
        with self.assertRaisesMessage(MarketDataError, 'compression ratio'):
            market_archive._parse_binance_zip_bytes(bomb_zip, now_ts - 60, now_ts + 60)
        with self.assertRaisesMessage(MarketDataError, 'compression ratio'):
            market_archive._aggregate_exness_tick_zip_to_1m(bomb_zip, now_ts - 60, now_ts + 60)

    def test_exness_and_binance_uncompressed_and_download_caps(self):
        now_ts = int(datetime(2026, 12, 1, 0, 0, tzinfo=dt_timezone.utc).timestamp())
        stored_zip = _make_zip_bytes({'ticks.csv': b'A' * 8192}, compression=zipfile.ZIP_STORED)
        with patch.object(market_archive, 'MAX_BINANCE_UNCOMPRESSED_BYTES', 4096):
            with self.assertRaisesMessage(MarketDataError, 'uncompressed limit'):
                market_archive._parse_binance_zip_bytes(stored_zip, now_ts - 60, now_ts + 60)

        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.headers = {}
        fake_resp.iter_content.return_value = [b'X' * 1024, b'Y' * 1024]
        with self.assertRaisesMessage(MarketDataError, 'limit'):
            market_archive._stream_response_bytes(fake_resp, 1500)

        # Exness streaming download aborts when chunk total exceeds cap
        ex_resp = MagicMock()
        ex_resp.status_code = 200
        ex_resp.headers = {}
        ex_resp.iter_content.return_value = [b'P' * 1024, b'K' * 1024]
        with patch.object(market_archive, 'MAX_EXNESS_DOWNLOAD_BYTES', 1500):
            with patch('trades.services.market_archive.requests.get', return_value=ex_resp):
                with self.assertRaisesMessage(MarketDataError, 'limit'):
                    market_archive.sync_exness_ticks_1m('EURUSD', '2026-12-01', '2026-12-01')

    def test_dukascopy_bi5_rejects_oversized_and_truncated_lzma(self):
        hour_ts = int(datetime(2026, 12, 1, 10, 0, tzinfo=dt_timezone.utc).timestamp())
        payload = struct.pack('>IIIff', 1000, 110020, 110000, 1.0, 1.0) * 100
        compressed = lzma.compress(payload)

        with patch.object(market_archive, 'MAX_DUKASCOPY_UNCOMPRESSED_BYTES', 100):
            with self.assertRaises(MarketDataError):
                market_archive._decode_dukascopy_bi5(compressed, hour_ts, 100000.0)

        with self.assertRaises(MarketDataError):
            market_archive._decode_dukascopy_bi5(compressed[: max(10, len(compressed) // 2)], hour_ts, 100000.0)

    def test_archive_path_containment_and_https_only(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with self.assertRaises(MarketDataError):
                market_archive._assert_within_root(root.parent / 'escape.parquet', root)

        with self.assertRaises(MarketDataError):
            market_archive._ensure_https_url('http://ticks.ex2archive.com/ticks')

    def test_csv_and_html_importer_limits(self):
        huge_html = '<table>' + ('<tr><td>EURUSD</td></tr>' * 10) + '</table>'
        with patch.object(csv_importer, 'MAX_IMPORT_TEXT_BYTES', 50):
            with self.assertRaisesMessage(ValueError, '10 MB'):
                csv_importer._extract_rows_from_content(huge_html, filename='stmt.html')

        with patch.object(csv_importer, 'MAX_IMPORT_ROWS', 3):
            csv_text = 'symbol,type,open price,close price,volume,time\n' + '\n'.join(
                f'EURUSD,buy,1.1,1.2,1,2026-12-0{i} 10:00:00' for i in range(1, 6)
            )
            with self.assertRaisesMessage(ValueError, 'row count'):
                csv_importer._extract_rows_from_content(csv_text, filename='trades.csv')

            html_rows = ''.join(
                f'<tr><td>EURUSD</td><td>buy</td><td>1.1</td><td>1.2</td><td>1</td><td>2026-12-0{i}</td></tr>'
                for i in range(1, 6)
            )
            html_text = f'<table><tr><th>Symbol</th><th>Type</th><th>Open</th><th>Close</th><th>Volume</th><th>Time</th></tr>{html_rows}</table>'
            with self.assertRaisesMessage(ValueError, 'row count'):
                csv_importer._extract_rows_from_content(html_text, filename='trades.html')


class SsrfAndWebhookSecurityTests(TestCase):
    def test_rejects_unsafe_schemes_userinfo_ports_and_non_public_ips(self):
        self.assertFalse(notifications._is_safe_webhook_url('http://hooks.example.com/alert'))
        self.assertFalse(notifications._is_safe_webhook_url('https://user:pass@hooks.example.com/alert'))
        self.assertFalse(notifications._is_safe_webhook_url('https://hooks.example.com:8443/alert'))

        bad_ips = [
            '127.0.0.1',
            '10.0.0.5',
            '172.16.0.1',
            '192.168.1.1',
            '169.254.169.254',
            '0.0.0.0',
            '224.0.0.1',
            '::1',
            '::',
            '::ffff:127.0.0.1',
            '::ffff:8.8.8.8',
        ]
        for bad_ip in bad_ips:
            with patch(
                'trades.services.notifications.socket.getaddrinfo',
                return_value=[(2, 1, 6, '', (bad_ip, 443))],
            ):
                self.assertFalse(
                    notifications._is_safe_webhook_url('https://hooks.example.com/alert'),
                    msg=f'Expected rejection for IP {bad_ip}',
                )

        # Save-time serializer applies identical SSRF check
        with patch(
            'trades.services.notifications.socket.getaddrinfo',
            return_value=[(2, 1, 6, '', ('::ffff:169.254.169.254', 443))],
        ):
            ser = UserProfileUpdateSerializer(data={'alert_webhook_url': 'https://hooks.example.com/alert'})
            self.assertFalse(ser.is_valid())
            self.assertIn('alert_webhook_url', ser.errors)

    def test_dispatch_webhook_pins_validated_ip_and_does_not_follow_redirects(self):
        user = User.objects.create_user(username='wh_user', email='wh@test.com', password='StrongPassword!9')
        UserProfile.objects.filter(user=user).update(alert_webhook_url='https://hooks.example.com/hook?a=1')

        mock_resp = MagicMock()
        mock_resp.status = 302
        mock_resp.read.return_value = b''
        mock_conn = MagicMock()
        mock_conn.getresponse.return_value = mock_resp

        with patch(
            'trades.services.notifications.socket.getaddrinfo',
            return_value=[(2, 1, 6, '', ('93.184.216.34', 443))],
        ):
            with patch('trades.services.notifications._PinnedIPHTTPSConnection', return_value=mock_conn) as mock_cls:
                notifications._dispatch_webhook(user, 'Test Title', 'Test Msg', 'CAUTION')
                mock_cls.assert_called_once_with(
                    pinned_ip='93.184.216.34',
                    server_hostname='hooks.example.com',
                    port=443,
                    timeout=4.0,
                )
                mock_conn.request.assert_called_once()
                args, kwargs = mock_conn.request.call_args
                self.assertEqual(args[0], 'POST')
                self.assertEqual(args[1], '/hook?a=1')
                self.assertEqual(kwargs['headers']['Host'], 'hooks.example.com')
                mock_conn.close.assert_called_once()


@override_settings(SECURE_SSL_REDIRECT=False)
class ApiSecurityHardeningTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user_a = User.objects.create_user(username='sec_a', email='seca@edgeforge.test', password='StrongPasswordA!9')
        self.user_b = User.objects.create_user(username='sec_b', email='secb@edgeforge.test', password='StrongPasswordB!9')
        self.acct_a = TradingAccount.objects.create(user=self.user_a, name='Acct A', account_type='PROP_FIRM')
        self.acct_a2 = TradingAccount.objects.create(user=self.user_a, name='Acct A2', account_type='LIVE')
        self._auth(self.user_a)

    def _auth(self, user):
        refresh = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        return refresh

    def test_backtest_upload_zip_bomb_and_json_cap(self):
        bomb = _make_zip_bytes({'data.csv': b'0' * (200 * 1024)})
        up = SimpleUploadedFile('bomb.zip', bomb, content_type='application/zip')
        r1 = self.client.post('/api/v1/backtest/datasets/upload-csv/', {'file': up}, format='multipart')
        self.assertEqual(r1.status_code, status.HTTP_400_BAD_REQUEST)

        many = _make_zip_bytes({f'f{i}.csv': b'a,b\n1,2\n' for i in range(12)})
        r2 = self.client.post(
            '/api/v1/backtest/datasets/upload-csv/',
            {'file': SimpleUploadedFile('many.zip', many, content_type='application/zip')},
            format='multipart',
        )
        self.assertEqual(r2.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('trades.api.backtest.MAX_BACKTEST_JSON_CONTENT_BYTES', 32):
            r3 = self.client.post(
                '/api/v1/backtest/datasets/upload-csv/',
                {'content': 'x' * 100},
                format='json',
            )
            self.assertEqual(r3.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archive_sync_max_days_enforced_for_missing_end_date_binance_and_session_create(self):
        old_start = (datetime.now(tz=dt_timezone.utc) - timedelta(days=500)).strftime('%Y-%m-%d')

        with patch('trades.api.backtest.sync_archive_history') as mock_sync:
            # Missing end_date must still enforce max_days
            r_missing_end = self.client.post(
                '/api/v1/backtest/archive/sync/',
                {'symbol': 'EURUSD', 'source': 'EXNESS', 'start_date': old_start},
                format='json',
            )
            self.assertEqual(r_missing_end.status_code, status.HTTP_400_BAD_REQUEST)

            # BINANCE_VISION > 370 days must be rejected
            r_binance = self.client.post(
                '/api/v1/backtest/archive/sync/',
                {'symbol': 'BTCUSDT', 'source': 'BINANCE_VISION', 'start_date': '2024-01-01', 'end_date': '2026-01-01'},
                format='json',
            )
            self.assertEqual(r_binance.status_code, status.HTTP_400_BAD_REQUEST)

            # Session auto-sync must enforce max_days too
            r_sess = self.client.post(
                '/api/v1/backtest/sessions/',
                {'symbol': 'EUR/USD', 'provider': 'EXNESS', 'start_date': old_start},
                format='json',
            )
            self.assertEqual(r_sess.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(mock_sync.call_count, 0)

    def test_archive_sync_throttle_scope(self):
        # 5 requests/minute allowed on archive_sync; 6th returns 429
        for _ in range(5):
            r = self.client.post('/api/v1/backtest/archive/sync/', {}, format='json')
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        throttled = self.client.post('/api/v1/backtest/archive/sync/', {}, format='json')
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_economic_event_and_trade_import_bounds_and_bad_account_id(self):
        with patch('trades.api.features.MAX_ECONOMIC_CSV_BYTES', 32):
            r_big = self.client.post('/api/v1/economic-events/import-csv/', {'content': 'x' * 64}, format='json')
            self.assertEqual(r_big.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('trades.api.features.MAX_ECONOMIC_CSV_ROWS', 2):
            ev_csv = (
                'title,currency,impact,event_time,buffer_minutes\n'
                'CPI,USD,HIGH,2026-12-10T13:30:00Z,bad\n'
                'NFP,USD,HIGH,2026-12-11T13:30:00Z,99999\n'
                'PPI,USD,LOW,2026-12-12T13:30:00Z,5\n'
            )
            r_rows = self.client.post('/api/v1/economic-events/import-csv/', {'content': ev_csv}, format='json')
            self.assertEqual(r_rows.status_code, status.HTTP_400_BAD_REQUEST)

        valid_ev = (
            'title,currency,impact,event_time,buffer_minutes\n'
            'CPI,USD,HIGH,2026-12-10T13:30:00Z,notanint\n'
            'NFP,USD,HIGH,2026-12-11T13:30:00Z,99999\n'
        )
        r_ok = self.client.post('/api/v1/economic-events/import-csv/', {'content': valid_ev}, format='json')
        self.assertEqual(r_ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r_ok.data['created_count'], 2)
        self.assertEqual(EconomicEvent.objects.get(user=self.user_a, title='CPI').buffer_minutes, 5)
        self.assertEqual(EconomicEvent.objects.get(user=self.user_a, title='NFP').buffer_minutes, 1440)

        bad_acct = self.client.post(
            '/api/v1/trades-import/',
            {'account_id': 'abc', 'content': 'pair,side,entry,exit,lots,date\nEURUSD,BUY,1.1,1.2,1,2026-12-01'},
            format='json',
        )
        self.assertEqual(bad_acct.status_code, status.HTTP_400_BAD_REQUEST)

        with patch('trades.api.features.MAX_TRADE_IMPORT_BYTES', 32):
            big_json = self.client.post('/api/v1/trades-import/', {'content': 'a' * 64}, format='json')
            self.assertEqual(big_json.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(
        CORS_ALLOWED_ORIGINS=['https://edgeforge-nu.vercel.app'],
        CORS_ALLOWED_ORIGIN_REGEXES=[r'^https://edgeforge-[a-z0-9-]+-kidkasams-projects\.vercel\.app$'],
    )
    def test_refresh_and_logout_origin_checks_inactive_user_and_scoped_logout(self):
        self.client.credentials()
        r_login1 = self.client.post(
            '/api/v1/auth/login/',
            {'username': 'sec_a', 'password': 'StrongPasswordA!9'},
            format='json',
        )
        token_1 = r_login1.cookies[settings.JWT_REFRESH_COOKIE_NAME].value
        access_1 = r_login1.data['access']

        r_login2 = self.client.post(
            '/api/v1/auth/login/',
            {'username': 'sec_a', 'password': 'StrongPasswordA!9'},
            format='json',
        )
        token_2 = r_login2.cookies[settings.JWT_REFRESH_COOKIE_NAME].value

        # Suffix bypass attack blocked by re.fullmatch
        self.assertEqual(
            resolve_frontend_base_url('https://edgeforge-pr1-kidkasams-projects.vercel.app.evil.com'),
            settings.FRONTEND_URL.rstrip('/'),
        )

        # Mismatched Origin and Referer rejected with 403 on refresh & logout
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = token_1
        self.assertEqual(
            self.client.post('/api/v1/auth/refresh/', HTTP_ORIGIN='https://evil.example.com').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post('/api/v1/auth/refresh/', HTTP_REFERER='https://evil.example.com/attack').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post('/api/v1/auth/logout/', HTTP_ORIGIN='https://evil.example.com').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Normal logout revokes ONLY token_1; token_2 remains valid
        out_one = self.client.post('/api/v1/auth/logout/', HTTP_ORIGIN='https://edgeforge-nu.vercel.app')
        self.assertEqual(out_one.status_code, status.HTTP_200_OK)

        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = token_2
        ok_two = self.client.post('/api/v1/auth/refresh/', HTTP_ORIGIN='https://edgeforge-nu.vercel.app')
        self.assertEqual(ok_two.status_code, status.HTTP_200_OK)
        rotated_two = ok_two.cookies[settings.JWT_REFRESH_COOKIE_NAME].value

        # Explicit logout_all with valid Bearer token revokes ALL remaining tokens
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {ok_two.data['access']}")
        out_all = self.client.post(
            '/api/v1/auth/logout/',
            {'logout_all': True},
            format='json',
            HTTP_ORIGIN='https://edgeforge-nu.vercel.app',
        )
        self.assertEqual(out_all.status_code, status.HTTP_200_OK)
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = rotated_two
        self.assertEqual(self.client.post('/api/v1/auth/refresh/').status_code, status.HTTP_401_UNAUTHORIZED)

        # Inactive user rejected on refresh and cookie cleared
        r_login3 = self.client.post(
            '/api/v1/auth/login/',
            {'username': 'sec_a', 'password': 'StrongPasswordA!9'},
            format='json',
        )
        self.user_a.is_active = False
        self.user_a.save(update_fields=['is_active'])
        self.client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = r_login3.cookies[settings.JWT_REFRESH_COOKIE_NAME].value
        r_inactive = self.client.post('/api/v1/auth/refresh/')
        self.assertEqual(r_inactive.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(r_inactive.cookies[settings.JWT_REFRESH_COOKIE_NAME].value, '')
        self.assertTrue(access_1)

    @override_settings(STRIPE_WEBHOOK_SECRET='whsec_rotate_test')
    def test_stripe_webhook_replay_multi_sig_and_idempotency(self):
        self.client.credentials()
        now_ts = int(time.time())
        body = json.dumps({'id': 'evt_test_001', 'type': 'invoice.paid'}).encode('utf-8')

        # Replay timestamp rejected
        old_ts = now_ts - 600
        old_sig = hmac.new(b'whsec_rotate_test', f'{old_ts}.'.encode() + body, hashlib.sha256).hexdigest()
        r_old = self.client.post(
            '/api/v1/billing/stripe-webhook/',
            data=body,
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE=f't={old_ts},v1={old_sig}',
        )
        self.assertEqual(r_old.status_code, status.HTTP_400_BAD_REQUEST)

        # Multi-signature rotation: first v1 invalid, second v1 valid -> 200
        good_sig = hmac.new(b'whsec_rotate_test', f'{now_ts}.'.encode() + body, hashlib.sha256).hexdigest()
        hdr = f't={now_ts},v1=deadbeef,v1={good_sig}'
        r_ok = self.client.post(
            '/api/v1/billing/stripe-webhook/',
            data=body,
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE=hdr,
        )
        self.assertEqual(r_ok.status_code, status.HTTP_200_OK)
        self.assertFalse(r_ok.data.get('duplicate', False))

        # Re-delivering same event ID returns duplicate=True idempotently
        r_dup = self.client.post(
            '/api/v1/billing/stripe-webhook/',
            data=body,
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE=hdr,
        )
        self.assertEqual(r_dup.status_code, status.HTTP_200_OK)
        self.assertTrue(r_dup.data.get('duplicate', False))

    def test_server_csv_export_neutralizes_formula_injection(self):
        Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.095000'),
            stop_loss=Decimal('1.094000'),
            take_profit=Decimal('1.110000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 10),
            external_ticket='=CMD|calc!A0',
            reflection='@SUM(1+1)',
        )
        resp = self.client.get('/api/v1/user/export/?export_format=csv')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        rows = list(csv.reader(io.StringIO(b''.join(resp.streaming_content).decode('utf-8'))))
        self.assertEqual(len(rows), 2)
        header = rows[0]
        data = dict(zip(header, rows[1]))
        self.assertTrue(data['external_ticket'].startswith("'=CMD"))
        self.assertTrue(data['reflection'].startswith("'@SUM"))
        self.assertTrue(data['profit_loss'].startswith("'-"))

    def test_broker_webhook_rejects_non_dict_and_enforces_account_isolation(self):
        key_resp = self.client.post('/api/v1/sync-keys/', {'account': self.acct_a.id, 'label': 'EA-1'}, format='json')
        raw_key = key_resp.data['raw_key']
        other_trade = Trade.objects.create(
            user=self.user_a,
            account=self.acct_a2,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.102000'),
            stop_loss=Decimal('1.098000'),
            take_profit=Decimal('1.105000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 10),
            external_ticket='TICKET-SHARED',
            reflection='Acct A2 original',
        )

        self.client.credentials()
        # Non-dict JSON body -> 400
        r_arr = self.client.post(
            '/api/v1/integrations/webhook/',
            data=json.dumps([1, 2, 3]),
            content_type='application/json',
            HTTP_X_EDGEFORGE_SYNC_KEY=raw_key,
        )
        self.assertEqual(r_arr.status_code, status.HTTP_400_BAD_REQUEST)

        # Key for Account A cannot overwrite/move Account A2 trade with same ticket
        r_iso = self.client.post(
            '/api/v1/integrations/webhook/',
            {
                'external_ticket': 'TICKET-SHARED',
                'market_pair': 'EURUSD',
                'buy_sell': 'BUY',
                'entry_price': 1.1000,
                'exit_price': 1.1040,
                'stop_loss': 1.0980,
                'take_profit': 1.1060,
                'lot_size': 1.0,
                'trade_date': '2026-12-10',
                'reflection': 'Acct A row',
            },
            format='json',
            HTTP_X_EDGEFORGE_SYNC_KEY=raw_key,
        )
        self.assertEqual(r_iso.status_code, status.HTTP_201_CREATED)
        other_trade.refresh_from_db()
        self.assertEqual(other_trade.account_id, self.acct_a2.id)
        self.assertEqual(other_trade.reflection, 'Acct A2 original')

        # Empty ticket creates distinct rows instead of upserting empty string
        for idx in range(2):
            r_empty = self.client.post(
                '/api/v1/integrations/webhook/',
                {
                    'external_ticket': '',
                    'market_pair': 'EURUSD',
                    'buy_sell': 'BUY',
                    'entry_price': 1.1000,
                    'exit_price': 1.1010 + idx * 0.0005,
                    'stop_loss': 1.0980,
                    'take_profit': 1.1040,
                    'lot_size': 1.0,
                    'trade_date': '2026-12-10',
                },
                format='json',
                HTTP_X_EDGEFORGE_SYNC_KEY=raw_key,
            )
            self.assertEqual(r_empty.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Trade.objects.filter(user=self.user_a, account=self.acct_a, external_ticket='').count(), 2)

        # Throttle keys differ per sync key hash
        throttle = BrokerWebhookThrottle()
        req1 = MagicMock(headers={'X-EdgeForge-Sync-Key': 'key-one'}, META={'REMOTE_ADDR': '1.2.3.4'})
        req2 = MagicMock(headers={'X-EdgeForge-Sync-Key': 'key-two'}, META={'REMOTE_ADDR': '1.2.3.4'})
        self.assertNotEqual(throttle.get_cache_key(req1, None), throttle.get_cache_key(req2, None))

    def test_ohlc_validation_and_backtest_numeric_bool_validation(self):
        trade = Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.102000'),
            stop_loss=Decimal('1.098000'),
            take_profit=Decimal('1.104000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 10),
        )
        # NaN / invalid high<low / boolean prices rejected with 400
        for bad_candles in [
            [{'time': 1735689600, 'open': 'NaN', 'high': 1.2, 'low': 1.0, 'close': 1.1}],
            [{'time': 1735689600, 'open': 1.1, 'high': 1.05, 'low': 1.0, 'close': 1.1}],
            [{'time': True, 'open': 1.1, 'high': 1.2, 'low': 1.0, 'close': 1.1}],
            [{'time': 'not-a-date', 'open': 1.1, 'high': 1.2, 'low': 1.0, 'close': 1.1}],
        ]:
            resp = self.client.post(f'/api/v1/trades/{trade.id}/ohlc/', {'candles': bad_candles}, format='json')
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Backtest NaN/Inf, lot/risk bounds, and string "false" breakeven
        ds = BacktestDataset.objects.create(
            user=self.user_a, provider='CSV', symbol='EUR/USD', timeframe='15min', candles_count=1,
        )
        from .models import BacktestCandle
        BacktestCandle.objects.create(
            dataset=ds,
            time=1735689600,
            open=Decimal('1.100000'),
            high=Decimal('1.101000'),
            low=Decimal('1.099000'),
            close=Decimal('1.100500'),
            volume=Decimal('10'),
        )
        s_resp = self.client.post('/api/v1/backtest/sessions/', {'dataset_id': ds.id, 'starting_balance': 'NaN'}, format='json')
        self.assertEqual(s_resp.status_code, status.HTTP_400_BAD_REQUEST)

        sess = self.client.post('/api/v1/backtest/sessions/', {'dataset_id': ds.id, 'starting_balance': 10000}, format='json')
        sid = sess.data['session']['id']

        for bad_ord in [
            {'side': 'BUY', 'order_type': 'MARKET', 'lot_size': 'Infinity'},
            {'side': 'BUY', 'order_type': 'MARKET', 'lot_size': '5000'},
            {'side': 'BUY', 'order_type': 'MARKET', 'risk_pct': '150', 'stop_loss': 1.0990},
        ]:
            r_bad = self.client.post(f'/api/v1/backtest/sessions/{sid}/orders/', bad_ord, format='json')
            self.assertEqual(r_bad.status_code, status.HTTP_400_BAD_REQUEST)

        ord_ok = self.client.post(
            f'/api/v1/backtest/sessions/{sid}/orders/',
            {'side': 'BUY', 'order_type': 'MARKET', 'lot_size': '0.5', 'stop_loss': 1.0990, 'take_profit': 1.1030},
            format='json',
        )
        oid = ord_ok.data['order']['id']
        # breakeven="false" must NOT move SL to entry
        patch_be = self.client.patch(
            f'/api/v1/backtest/sessions/{sid}/orders/{oid}/',
            {'breakeven': 'false'},
            format='json',
        )
        self.assertEqual(patch_be.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(patch_be.data['open_orders'][0]['stop_loss'])), Decimal('1.099000'))

    def test_image_reencode_strips_exif_and_request_id_sanitization_and_secret_length(self):
        uploaded = _make_jpeg_with_exif()
        cleaned = _validate_image_upload(uploaded)
        self.assertEqual(cleaned.content_type, 'image/jpeg')
        with Image.open(cleaned) as img:
            exif_data = img.getexif()
            self.assertEqual(len(exif_data), 0)

        # Valid image with omitted content_type still passes via magic/Pillow detection
        uploaded.seek(0)
        raw_no_ct = SimpleUploadedFile('noct.jpg', uploaded.read(), content_type='')
        cleaned_no_ct = _validate_image_upload(raw_no_ct)
        self.assertEqual(cleaned_no_ct.content_type, 'image/jpeg')

        # Malicious X-Request-ID replaced with safe hex UUID
        r_hdr = self.client.get('/api/health/', HTTP_X_REQUEST_ID='bad header\nvalue!')
        self.assertRegex(r_hdr['X-Request-ID'], r'^[A-Za-z0-9._-]{1,64}$')
        self.assertNotIn('bad header', r_hdr['X-Request-ID'])

        # Short SECRET_KEY (< 32 chars) fails fast when DEBUG=False
        env = dict(os.environ)
        env['DEBUG'] = 'False'
        env['SECRET_KEY'] = 'too-short-key'
        proc = subprocess.run(
            [sys.executable, '-c', 'import edgeforge.settings'],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('32 characters', proc.stderr)

    def test_otp_verify_atomic_attempt_cap(self):
        record = PasswordResetToken.objects.create(
            user=self.user_a,
            token_hash=hashlib.sha256(b'tok').hexdigest(),
            code_hash=hashlib.sha256(b'123456').hexdigest(),
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        for _ in range(MAX_OTP_ATTEMPTS):
            with self.assertRaises(PasswordResetError):
                verify_reset_credentials(email=self.user_a.email, code='999999')
        record.refresh_from_db()
        self.assertEqual(record.attempts, MAX_OTP_ATTEMPTS)
        self.assertTrue(record.used)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        RESEND_API_KEY='re_sandbox_key',
        RESEND_FROM_EMAIL='EdgeForge <onboarding@resend.dev>',
        EMAIL_HOST_USER='edgeforge.support@gmail.com',
        EMAIL_HOST_PASSWORD='app-password-placeholder',
        DEFAULT_FROM_EMAIL='EdgeForge <edgeforge.support@gmail.com>',
    )
    def test_resend_403_falls_back_to_smtp_and_welcome_email_is_decorated(self):
        from .services.email import send_welcome_email

        mock_403 = MagicMock(status_code=403, text='domain not verified')
        with patch('trades.services.email.requests.post', return_value=mock_403) as mock_post:
            with patch('trades.services.email.EmailMultiAlternatives.send', return_value=1) as mock_send:
                sent = send_welcome_email(
                    username='Alex',
                    to_email='recipient@example.com',
                    verify_url='https://edgeforge-nu.vercel.app/verify-email?token=abc',
                )
                self.assertTrue(sent)
                mock_post.assert_called_once()
                mock_send.assert_called_once()
                html_sent = mock_post.call_args.kwargs['json']['html']
                self.assertIn('Verify Your Email', html_sent)
                self.assertIn('#11131d', html_sent)
                self.assertIn('Verify Email', html_sent)

    def test_resend_verification_enforces_60s_per_user_cooldown(self):
        with patch('trades.api.auth.send_welcome_email', return_value=True) as mock_send:
            r1 = self.client.post('/api/v1/auth/resend-verification/')
            self.assertEqual(r1.status_code, status.HTTP_200_OK)
            r2 = self.client.post('/api/v1/auth/resend-verification/')
            self.assertEqual(r2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(mock_send.call_count, 1)


@override_settings(SECURE_SSL_REDIRECT=False)
class DeployReadinessAndAnalyticsFallbackTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='rel_u', email='relu@edgeforge.test', password='StrongPassword!9')
        self.acct = TradingAccount.objects.create(user=self.user, name='Main', account_type='PROP_FIRM')
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_schema_health_detects_missing_0016_tables_and_columns(self):
        from edgeforge import boot_migrations as bm

        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur

        # Omit trades_mistaketag and omit trades_strategy.rules + trades_tradingaccount.max_lot_size
        present_tables = [t for t in bm.REQUIRED_TABLES if t != 'trades_mistaketag']
        mock_conn.introspection.table_names.return_value = present_tables

        def _fake_desc(_cur, tbl):
            cols = list(bm.REQUIRED_COLUMNS.get(tbl, ()))
            if tbl == 'trades_strategy':
                cols = [c for c in cols if c != 'rules']
            elif tbl == 'trades_tradingaccount':
                cols = [c for c in cols if c != 'max_lot_size']
            out = []
            for name in cols:
                m = MagicMock()
                m.name = name
                out.append(m)
            return out

        mock_conn.introspection.get_table_description.side_effect = _fake_desc

        missing = bm.get_missing_schema(mock_conn)
        self.assertIn('trades_mistaketag', missing)
        self.assertIn('trades_strategy.rules', missing)
        self.assertIn('trades_tradingaccount.max_lot_size', missing)
        self.assertNotIn('trades_trade.ohlc_data', missing)

        with patch.object(bm, 'get_missing_schema', return_value=missing):
            with patch.object(bm, 'MigrationExecutor') as mock_exec:
                mock_exec.return_value.migration_plan.return_value = []
                health = bm.get_schema_health()
                self.assertFalse(health['schema_ok'])
                self.assertFalse(health['trades_schema_ready'])
                self.assertTrue(health['auth_tokens_ready'])
                self.assertEqual(health['missing_schema'], missing)

    def test_equity_curve_python_fallback_matches_sql_window_output(self):
        from django.db import OperationalError
        from .selectors.analytics import _compute_per_trade_running_equity_python, get_equity_curve

        Trade.objects.create(
            user=self.user,
            account=self.acct,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.105000'),
            stop_loss=Decimal('1.098000'),
            take_profit=Decimal('1.106000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 1),
        )
        Trade.objects.create(
            user=self.user,
            account=self.acct,
            market_pair='EURUSD',
            buy_sell='SELL',
            entry_price=Decimal('1.105000'),
            exit_price=Decimal('1.107000'),
            stop_loss=Decimal('1.108000'),
            take_profit=Decimal('1.100000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 2),
        )

        # Compute normal SQL window result first
        normal = get_equity_curve(self.user)
        qs = Trade.objects.filter(user=self.user)
        fallback = _compute_per_trade_running_equity_python(qs)
        self.assertEqual(normal['per_trade'], fallback)

        # Verify get_equity_curve transparently falls back on OperationalError
        with patch('trades.selectors.analytics.Window', side_effect=OperationalError('window unsupported')):
            degraded = get_equity_curve(self.user)
            self.assertEqual(degraded['per_trade'], normal['per_trade'])

    def test_clear_refresh_cookie_clears_v1_and_legacy_api_paths(self):
        from django.http import HttpResponse
        from .api.auth import _clear_refresh_cookie

        resp = HttpResponse()
        _clear_refresh_cookie(resp)
        set_cookie_headers = [v for k, v in resp.cookies.items() if k.startswith(settings.JWT_REFRESH_COOKIE_NAME)]
        # Verify both paths are emitted in raw Set-Cookie headers
        raw_headers = resp.headers.getlist('Set-Cookie') if hasattr(resp.headers, 'getlist') else [str(v) for v in resp.cookies.values()]
        # Django SimpleCookie keys by cookie name so verify delete_cookie calls directly
        deleted_paths = []
        orig_delete = resp.delete_cookie

        def _capture_delete(key, path='/', domain=None, samesite=None):
            deleted_paths.append(path)
            return orig_delete(key, path=path, domain=domain, samesite=samesite)

        with patch.object(resp, 'delete_cookie', side_effect=_capture_delete):
            _clear_refresh_cookie(resp)

        self.assertIn('/api/v1/auth/', deleted_paths)
        self.assertIn('/api/', deleted_paths)
        self.assertIsNotNone(set_cookie_headers)
        self.assertIsNotNone(raw_headers)

    def test_dashboard_bootstrap_returns_503_with_request_id_on_db_error(self):
        from django.db import OperationalError

        with patch('trades.api.analytics.get_dashboard_bootstrap', side_effect=OperationalError(1054, 'Unknown column')):
            resp = self.client.get('/api/v1/dashboard/bootstrap/?timeframe=ALL', HTTP_X_REQUEST_ID='req-boot-503')
            self.assertEqual(resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
            self.assertEqual(resp.data['request_id'], 'req-boot-503')
            self.assertEqual(resp['X-Request-ID'], 'req-boot-503')
            self.assertIn('error', resp.data)

    def test_health_endpoint_returns_503_when_schema_unready_and_200_with_live_flag(self):
        unready = {
            'schema_ok': False,
            'auth_tokens_ready': True,
            'trades_schema_ready': False,
            'pending_apps': ['trades'],
            'missing_schema': ['trades_mistaketag'],
            'repair_action': 'none',
            'trades_repair_action': 'none',
            'migration_errors': [],
        }
        with patch('edgeforge.boot_migrations.get_schema_health', return_value=unready):
            r_ready = self.client.get('/api/health/')
            self.assertEqual(r_ready.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
            self.assertEqual(r_ready.json()['status'], 'degraded')
            self.assertEqual(r_ready.json()['missing_schema'], ['trades_mistaketag'])

            r_live = self.client.get('/api/health/?live=1')
            self.assertEqual(r_live.status_code, status.HTTP_200_OK)
            self.assertEqual(r_live.json()['status'], 'alive')


class PartialTrades0016RepairTests(TransactionTestCase):
    def _simulate_partial_0016(self, connection, recorder, bm, post_apps):
        trade_model = post_apps.get_model('trades', 'Trade')
        mistake_model = post_apps.get_model('trades', 'MistakeTag')
        exec_model = post_apps.get_model('trades', 'TradeExecution')
        image_model = post_apps.get_model('trades', 'TradeImage')
        comment_model = post_apps.get_model('trades', 'TradeComment')
        import_batch_field = trade_model._meta.get_field('import_batch')
        mistakes_field = trade_model._meta.get_field('mistakes')

        mig_0017 = '0017_backtestdataset_backtestcandle_backtestsession_and_more'
        mig_0018 = '0018_backtestsession_current_time_and_more'
        recorder.migration_qs.filter(
            app='trades',
            name__in=[bm._MIGRATION_0016, mig_0017, mig_0018],
        ).delete()

        # Reproduce the exact 6 missing items reported by Render /api/health/
        with connection.schema_editor(atomic=False) as editor:
            editor.sql_create_column_inline_fk = None
            editor.remove_field(trade_model, mistakes_field)
            editor.remove_field(trade_model, import_batch_field)
            editor.delete_model(comment_model)
            editor.delete_model(image_model)
            editor.delete_model(exec_model)
            editor.delete_model(mistake_model)
        return mig_0017, mig_0018

    def test_repair_partial_trades_0016_splits_inline_fk_for_tidb_and_creates_missing_items(self):
        from django.db import OperationalError, connection
        from django.db.backends.mysql.schema import DatabaseSchemaEditor as MySQLSchemaEditor
        from django.db.migrations.executor import MigrationExecutor
        from django.db.migrations.recorder import MigrationRecorder
        from edgeforge import boot_migrations as bm

        if connection.vendor != 'mysql':
            self.skipTest('Partial trades.0016 repair is MySQL/TiDB-specific')

        db_name = str(connection.settings_dict.get('NAME', ''))
        self.assertTrue(
            db_name.startswith('test_') or db_name == ':memory:',
            f'Refusing to mutate non-test database: {db_name}',
        )

        executor = MigrationExecutor(connection)
        mig = executor.loader.disk_migrations[('trades', bm._MIGRATION_0016)]
        pre_state = executor.loader.project_state([('trades', bm._MIGRATION_0015)])
        post_state = mig.mutate_state(pre_state, preserve=True)
        post_apps = post_state.apps
        recorder = MigrationRecorder(connection)

        mig_0017, mig_0018 = self._simulate_partial_0016(connection, recorder, bm, post_apps)

        executed_sql = []
        orig_execute = MySQLSchemaEditor.execute

        def _tidb_guard_execute(self_editor, sql, params=()):
            sql_text = str(sql)
            executed_sql.append(sql_text)
            upper = sql_text.upper()
            if 'ADD COLUMN' in upper and 'ADD CONSTRAINT' in upper:
                raise OperationalError(1072, "Key column 'import_batch_id' doesn't exist in table")
            return orig_execute(self_editor, sql, params)

        try:
            missing_before = bm.get_missing_schema(connection)
            self.assertEqual(
                set(missing_before),
                {
                    'trades_mistaketag',
                    'trades_trade_mistakes',
                    'trades_tradeexecution',
                    'trades_tradeimage',
                    'trades_tradecomment',
                    'trades_trade.import_batch_id',
                },
            )

            with patch.object(MySQLSchemaEditor, 'execute', _tidb_guard_execute):
                action = bm.repair_partial_trades_0016(connection)

            self.assertEqual(action, 'reconciled_0016_t4_f2')
            self.assertEqual(bm.get_missing_schema(connection), [])
            self.assertTrue(
                recorder.migration_qs.filter(app='trades', name=bm._MIGRATION_0016).exists()
            )
            # Confirm ADD COLUMN import_batch_id and its FOREIGN KEY ran in separate ALTER statements
            add_col_stmts = [s for s in executed_sql if 'ADD COLUMN' in s.upper() and 'import_batch_id' in s]
            fk_stmts = [s for s in executed_sql if 'FOREIGN KEY' in s.upper() and 'import_batch_id' in s]
            self.assertEqual(len(add_col_stmts), 1)
            self.assertEqual(len(fk_stmts), 1)
            self.assertNotIn('FOREIGN KEY', add_col_stmts[0].upper())

            # Second call is a safe no-op once 0016 is recorded applied
            self.assertEqual(bm.repair_partial_trades_0016(connection), 'already_applied')
            # Verify Trade queryset with import_batch FK + mistakes M2M executes cleanly
            Trade = post_apps.get_model('trades', 'Trade')
            self.assertEqual(list(Trade.objects.select_related('import_batch').prefetch_related('mistakes')), [])
        finally:
            if bm.get_missing_schema(connection):
                bm.repair_partial_trades_0016(connection)
            for name in (bm._MIGRATION_0016, mig_0017, mig_0018):
                if not recorder.migration_qs.filter(app='trades', name=name).exists():
                    recorder.record_applied('trades', name)

    def test_repair_partial_trades_0016_adds_fallback_index_if_deferred_fk_rejected(self):
        from django.db import OperationalError, connection
        from django.db.backends.mysql.schema import DatabaseSchemaEditor as MySQLSchemaEditor
        from django.db.migrations.executor import MigrationExecutor
        from django.db.migrations.recorder import MigrationRecorder
        from edgeforge import boot_migrations as bm

        if connection.vendor != 'mysql':
            self.skipTest('Partial trades.0016 repair is MySQL/TiDB-specific')

        db_name = str(connection.settings_dict.get('NAME', ''))
        self.assertTrue(
            db_name.startswith('test_') or db_name == ':memory:',
            f'Refusing to mutate non-test database: {db_name}',
        )

        executor = MigrationExecutor(connection)
        mig = executor.loader.disk_migrations[('trades', bm._MIGRATION_0016)]
        pre_state = executor.loader.project_state([('trades', bm._MIGRATION_0015)])
        post_state = mig.mutate_state(pre_state, preserve=True)
        post_apps = post_state.apps
        recorder = MigrationRecorder(connection)

        mig_0017, mig_0018 = self._simulate_partial_0016(connection, recorder, bm, post_apps)

        orig_execute = MySQLSchemaEditor.execute

        def _reject_import_batch_fk(self_editor, sql, params=()):
            sql_text = str(sql)
            if 'ADD CONSTRAINT' in sql_text.upper() and 'FOREIGN KEY' in sql_text.upper() and 'import_batch_id' in sql_text:
                raise OperationalError(3780, 'Referencing column and referenced column are incompatible')
            return orig_execute(self_editor, sql, params)

        try:
            with patch.object(MySQLSchemaEditor, 'execute', _reject_import_batch_fk):
                action = bm.repair_partial_trades_0016(connection)

            self.assertEqual(action, 'reconciled_0016_t4_f2')
            self.assertEqual(bm.get_missing_schema(connection), [])
            with connection.cursor() as cursor:
                constraints = connection.introspection.get_constraints(cursor, 'trades_trade')
            has_idx = any(
                c.get('index') and 'import_batch_id' in (c.get('columns') or [])
                for c in constraints.values()
            )
            self.assertTrue(has_idx)
        finally:
            if bm.get_missing_schema(connection):
                bm.repair_partial_trades_0016(connection)
            for name in (bm._MIGRATION_0016, mig_0017, mig_0018):
                if not recorder.migration_qs.filter(app='trades', name=name).exists():
                    recorder.record_applied('trades', name)
