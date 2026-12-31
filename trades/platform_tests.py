from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from decimal import Decimal
import hashlib
import hmac
import io
import json
import os
import tempfile
import time

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    AlertNotification,
    BrokerSyncKey,
    DailyJournalEntry,
    EconomicEvent,
    ImportBatch,
    MistakeTag,
    ShareLink,
    Strategy,
    Trade,
    TradingAccount,
)
from .cache import get_user_analytics_cache_version
from .services.notifications import evaluate_and_emit_risk_alerts
from .services.risk_engine import AccountRuleConfig, evaluate_account_risk


def _make_png(name='img.png'):
    buf = io.BytesIO()
    Image.new('RGB', (8, 8), color=(99, 102, 241)).save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


@override_settings(SECURE_SSL_REDIRECT=False)
class TradeZillaPlatformTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user_a = User.objects.create_user(username='tz_alpha', email='tza@edgeforge.test', password='StrongPassword!1')
        self.user_b = User.objects.create_user(username='tz_beta', email='tzb@edgeforge.test', password='StrongPassword!2')
        self.acct_a = TradingAccount.objects.get(user=self.user_a, name='Primary Account')
        self.acct_b = TradingAccount.objects.get(user=self.user_b, name='Primary Account')
        self._auth(self.user_a)

    def _auth(self, user):
        tok = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {tok.access_token}')

    def test_csv_import_dry_run_commit_dedupe_and_rollback(self):
        csv_text = (
            "ticket,symbol,type,open price,close price,s/l,t/p,volume,open time,profit\n"
            "1001,EURUSD,BUY,1.1000,1.1050,1.0980,1.1060,1.00,2026-12-01 09:00:00,500.00\n"
            "1002,GBPUSD,SELL,1.2700,1.2720,1.2720,1.2650,1.00,2026-12-02 14:00:00,-200.00\n"
            "1003,BADROW,,0,0,0,0,0,,\n"
        )
        preview_resp = self.client.post(
            '/api/v1/trades-import/',
            {'source_format': 'MT4_MT5', 'account_id': self.acct_a.id, 'content': csv_text, 'dry_run': True},
            format='json',
        )
        self.assertEqual(preview_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(preview_resp.data['dry_run'])
        self.assertEqual(preview_resp.data['imported_count'], 2)
        self.assertEqual(preview_resp.data['error_count'], 1)
        self.assertEqual(Trade.objects.filter(user=self.user_a).count(), 0)

        commit_resp = self.client.post(
            '/api/v1/trades-import/',
            {'source_format': 'MT4_MT5', 'account_id': self.acct_a.id, 'content': csv_text, 'dry_run': False},
            format='json',
        )
        self.assertEqual(commit_resp.status_code, status.HTTP_201_CREATED)
        batch_id = commit_resp.data['batch_id']
        self.assertEqual(commit_resp.data['imported_count'], 2)
        self.assertEqual(Trade.objects.filter(user=self.user_a).count(), 2)

        # Duplicate tickets skipped on second import
        dup_resp = self.client.post(
            '/api/v1/trades-import/',
            {'source_format': 'MT4_MT5', 'account_id': self.acct_a.id, 'content': csv_text, 'dry_run': False},
            format='json',
        )
        self.assertEqual(dup_resp.data['imported_count'], 0)
        self.assertEqual(dup_resp.data['duplicate_count'], 2)

        # User B cannot roll back User A's batch
        self._auth(self.user_b)
        self.assertEqual(self.client.post(f'/api/v1/imports/{batch_id}/rollback/').status_code, status.HTTP_404_NOT_FOUND)

        self._auth(self.user_a)
        rb_resp = self.client.post(f'/api/v1/imports/{batch_id}/rollback/')
        self.assertEqual(rb_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(rb_resp.data['deleted_count'], 2)
        self.assertEqual(Trade.objects.filter(user=self.user_a).count(), 0)

    def test_partial_executions_recalculate_weighted_parent_trade(self):
        trade = Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.102000'),
            stop_loss=Decimal('1.095000'),
            take_profit=Decimal('1.110000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 1),
        )
        t0 = datetime(2026, 12, 1, 9, 0, tzinfo=dt_timezone.utc)
        t1 = datetime(2026, 12, 1, 10, 0, tzinfo=dt_timezone.utc)
        self.client.post(f'/api/v1/trades/{trade.id}/executions/', {'leg_type': 'ENTRY', 'price': '1.1000', 'lot_size': '1.00', 'commission': '3.50', 'executed_at': t0.isoformat()}, format='json')
        self.client.post(f'/api/v1/trades/{trade.id}/executions/', {'leg_type': 'ENTRY', 'price': '1.1020', 'lot_size': '1.00', 'commission': '3.50', 'executed_at': (t0 + timedelta(minutes=10)).isoformat()}, format='json')
        self.client.post(f'/api/v1/trades/{trade.id}/executions/', {'leg_type': 'EXIT', 'price': '1.1050', 'lot_size': '1.00', 'commission': '3.50', 'executed_at': t1.isoformat()}, format='json')
        r_final = self.client.post(f'/api/v1/trades/{trade.id}/executions/', {'leg_type': 'EXIT', 'price': '1.1070', 'lot_size': '1.00', 'commission': '3.50', 'executed_at': (t1 + timedelta(minutes=30)).isoformat()}, format='json')

        self.assertEqual(r_final.status_code, status.HTTP_201_CREATED)
        trade.refresh_from_db()
        # Weighted avg entry = 1.1010, exit = 1.1060, lots = 2.00, diff = +0.0050 -> +$1000 gross - $14 comm = +$986.00
        self.assertEqual(trade.entry_price, Decimal('1.101000'))
        self.assertEqual(trade.exit_price, Decimal('1.106000'))
        self.assertEqual(trade.lot_size, Decimal('2.00'))
        self.assertEqual(trade.commission, Decimal('14.00'))
        self.assertEqual(trade.profit_loss, Decimal('986.00'))
        self.assertEqual(trade.hold_duration_minutes, 90)

    def test_execution_insights_mistakes_news_guard_and_what_if(self):
        strat = Strategy.objects.create(
            user=self.user_a,
            name='Breakout Playbook',
            rules=['HTF aligned', 'Risk <= 1%'],
        )
        mistake = MistakeTag.objects.create(user=self.user_a, name='Revenge Trade', severity='HIGH')
        ev_time = datetime(2026, 12, 10, 13, 30, tzinfo=dt_timezone.utc)
        EconomicEvent.objects.create(
            user=self.user_a,
            title='US CPI',
            currency='USD',
            impact='HIGH',
            event_time=ev_time,
            buffer_minutes=5,
        )

        t_win = Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.104000'),
            stop_loss=Decimal('1.098000'),
            take_profit=Decimal('1.104000'),
            mae_price=Decimal('1.099500'),
            mfe_price=Decimal('1.104500'),
            lot_size=Decimal('1.00'),
            trading_session='LONDON',
            trade_date=date(2026, 12, 9),
            executed_at=datetime(2026, 12, 9, 9, 0, tzinfo=dt_timezone.utc),
            closed_at=datetime(2026, 12, 9, 10, 30, tzinfo=dt_timezone.utc),
            rule_checks={'HTF aligned': True, 'Risk <= 1%': True},
        )
        t_win.strategies.add(strat)

        t_err = Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='SELL',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.103000'),
            stop_loss=Decimal('1.103000'),
            take_profit=Decimal('1.094000'),
            lot_size=Decimal('1.00'),
            trading_session='NY',
            trade_date=date(2026, 12, 10),
            executed_at=ev_time + timedelta(minutes=2),  # inside +/-5m CPI window
            closed_at=ev_time + timedelta(minutes=22),
            rule_checks={'HTF aligned': False, 'Risk <= 1%': True},
        )
        t_err.mistakes.add(mistake)

        self.assertEqual(t_win.realized_r, Decimal('2.00'))
        self.assertEqual(t_win.mae_pips, Decimal('5.00'))
        self.assertEqual(t_win.mfe_pips, Decimal('45.00'))
        self.assertEqual(t_win.adherence_score, Decimal('100.00'))
        self.assertEqual(t_err.adherence_score, Decimal('50.00'))

        ins = self.client.get('/api/v1/analytics/execution-insights/')
        self.assertEqual(ins.status_code, status.HTTP_200_OK)
        self.assertEqual(ins.data['mistake_cost']['total_cost'], 300.0)
        self.assertEqual(len(ins.data['news_violations']), 1)
        self.assertEqual(ins.data['news_violations'][0]['event_title'], 'US CPI')

        sim = self.client.post(
            '/api/v1/analytics/what-if/',
            {'exclude_mistake_ids': [mistake.id]},
            format='json',
        )
        self.assertEqual(sim.status_code, status.HTTP_200_OK)
        self.assertEqual(sim.data['actual_pnl'], 100.0)
        self.assertEqual(sim.data['simulated_pnl'], 400.0)
        self.assertEqual(sim.data['delta_pnl'], 300.0)
        self.assertEqual(sim.data['trades_filtered'], 1)

        # User B cannot tag User A's MistakeTag
        self._auth(self.user_b)
        bad_mistake = self.client.post(
            '/api/v1/trades/',
            {
                'market_pair': 'EURUSD',
                'buy_sell': 'BUY',
                'entry_price': 1.1000,
                'exit_price': 1.1020,
                'stop_loss': 1.0980,
                'take_profit': 1.1040,
                'lot_size': 1.0,
                'trade_date': '2026-12-10',
                'mistakes': [mistake.id],
            },
            format='json',
        )
        self.assertEqual(bad_mistake.status_code, status.HTTP_400_BAD_REQUEST)

    def test_prop_consistency_min_days_lot_limit_and_alerts(self):
        rules = AccountRuleConfig(
            account_name='Funded Eval',
            account_type='PROP_FIRM',
            consistency_target_pct=Decimal('30.00'),
            min_trading_days=4,
            max_lot_size=Decimal('2.00'),
        )
        trades = [
            {'id': 1, 'trade_date': date(2026, 12, 1), 'profit_loss': Decimal('800.00'), 'lot_size': Decimal('3.00')},
            {'id': 2, 'trade_date': date(2026, 12, 2), 'profit_loss': Decimal('200.00'), 'lot_size': Decimal('1.00')},
        ]
        res = evaluate_account_risk(trades, rules, reference_date=date(2026, 12, 2))
        self.assertEqual(res['best_day_pct_of_profit'], 80.0)
        self.assertTrue(res['is_consistency_breached'])
        self.assertEqual(res['trading_days_count'], 2)
        self.assertFalse(res['min_trading_days_met'])
        self.assertTrue(res['is_lot_limit_breached'])
        self.assertEqual(res['compliance_status'], 'CAUTION')

    def test_share_link_privacy_and_broker_webhook_sync_and_sample_workspace(self):
        Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.104000'),
            stop_loss=Decimal('1.098000'),
            take_profit=Decimal('1.104000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 5),
        )
        share_resp = self.client.post(
            '/api/v1/share-links/',
            {'title': 'R-Only Track Record', 'hide_dollar_amounts': True, 'show_r_multiples': True},
            format='json',
        )
        self.assertEqual(share_resp.status_code, status.HTTP_201_CREATED)
        token = share_resp.data['token']

        # Anonymous public read must redact dollars and expose R-multiples
        self.client.credentials()
        pub_resp = self.client.get(f'/api/v1/public/share/{token}/')
        self.assertEqual(pub_resp.status_code, status.HTTP_200_OK)
        self.assertNotIn('total_pnl', pub_resp.data)
        self.assertEqual(pub_resp.data['total_r'], 2.0)
        self.assertNotIn('profit_loss', pub_resp.data['trades'][0])
        self.assertIn('X-Request-ID', pub_resp)

        # Broker webhook sync key
        self._auth(self.user_a)
        key_resp = self.client.post(
            '/api/v1/sync-keys/',
            {'account': self.acct_a.id, 'label': 'MT5 Test EA'},
            format='json',
        )
        self.assertEqual(key_resp.status_code, status.HTTP_201_CREATED)
        raw_key = key_resp.data['raw_key']
        self.assertNotEqual(raw_key, key_resp.data['key_prefix'])

        self.client.credentials()
        bad_wh = self.client.post('/api/v1/integrations/webhook/', {}, format='json', HTTP_X_EDGEFORGE_SYNC_KEY='ef_bad')
        self.assertEqual(bad_wh.status_code, status.HTTP_401_UNAUTHORIZED)

        ok_wh = self.client.post(
            '/api/v1/integrations/webhook/',
            {
                'external_ticket': 'EA-9901',
                'market_pair': 'EURUSD',
                'buy_sell': 'BUY',
                'entry_price': 1.1000,
                'exit_price': 1.1030,
                'stop_loss': 1.0980,
                'take_profit': 1.1040,
                'lot_size': 1.0,
                'trade_date': '2026-12-06',
            },
            format='json',
            HTTP_X_EDGEFORGE_SYNC_KEY=raw_key,
        )
        self.assertEqual(ok_wh.status_code, status.HTTP_201_CREATED)

        # Idempotent retry updates rather than duplicating
        retry_wh = self.client.post(
            '/api/v1/integrations/webhook/',
            {'external_ticket': 'EA-9901', 'reflection': 'Updated by EA'},
            format='json',
            HTTP_X_EDGEFORGE_SYNC_KEY=raw_key,
        )
        self.assertEqual(retry_wh.status_code, status.HTTP_200_OK)
        self.assertEqual(Trade.objects.filter(user=self.user_a, external_ticket='EA-9901').count(), 1)

        # Sample workspace seed + clean removal preserves real trades
        self._auth(self.user_a)
        seed_resp = self.client.post('/api/v1/onboarding/sample/')
        self.assertEqual(seed_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Trade.objects.filter(user=self.user_a, is_sample=True).count(), 6)
        del_resp = self.client.delete('/api/v1/onboarding/sample/')
        self.assertEqual(del_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(Trade.objects.filter(user=self.user_a, is_sample=True).count(), 0)
        self.assertEqual(Trade.objects.filter(user=self.user_a, is_sample=False).count(), 2)

    def test_journal_upsert_gallery_comments_ohlc_and_stripe_signature(self):
        j1 = self.client.post(
            '/api/v1/journal/upsert/',
            {'entry_date': '2026-12-12', 'pre_market_bias': 'Bullish EUR', 'mood': 'FOCUSED', 'discipline_score': 5},
            format='json',
        )
        self.assertEqual(j1.status_code, status.HTTP_201_CREATED)
        j2 = self.client.post(
            '/api/v1/journal/upsert/',
            {'entry_date': '2026-12-12', 'end_of_day_review': 'Executed cleanly.'},
            format='json',
        )
        self.assertEqual(j2.status_code, status.HTTP_200_OK)
        self.assertEqual(DailyJournalEntry.objects.filter(user=self.user_a).count(), 1)

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(
                STORAGES={
                    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage', 'OPTIONS': {'location': media_dir}},
                    'staticfiles': settings.STORAGES['staticfiles'],
                }
            ):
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
                    trade_date=date(2026, 12, 12),
                )
                img_resp = self.client.post(
                    f'/api/v1/trades/{trade.id}/images/',
                    {'category': 'HTF_BIAS', 'caption': 'Daily OB', 'image': _make_png()},
                    format='multipart',
                )
                self.assertEqual(img_resp.status_code, status.HTTP_201_CREATED)
                img_id = img_resp.data['id']
                self.assertEqual(self.client.delete(f'/api/v1/trades/{trade.id}/images/{img_id}/').status_code, status.HTTP_204_NO_CONTENT)

                c_resp = self.client.post(
                    f'/api/v1/trades/{trade.id}/comments/',
                    {'body': 'Patient pullback entry.', 'author_label': 'Coach'},
                    format='json',
                )
                self.assertEqual(c_resp.status_code, status.HTTP_201_CREATED)

                ohlc_resp = self.client.post(
                    f'/api/v1/trades/{trade.id}/ohlc/',
                    {'candles': [{'time': 1735689600, 'open': 1.099, 'high': 1.103, 'low': 1.098, 'close': 1.102}]},
                    format='json',
                )
                self.assertEqual(ohlc_resp.status_code, status.HTTP_200_OK)
                self.assertEqual(ohlc_resp.data['candles_count'], 1)

        # Stripe webhook verification
        self.client.credentials()
        self.assertEqual(self.client.post('/api/v1/billing/stripe-webhook/', {}, format='json').status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

        with override_settings(STRIPE_WEBHOOK_SECRET='whsec_test_123'):
            body = json.dumps({'type': 'checkout.session.completed'}).encode('utf-8')
            ts = str(int(time.time()))
            bad = self.client.post('/api/v1/billing/stripe-webhook/', data=body, content_type='application/json', HTTP_STRIPE_SIGNATURE=f't={ts},v1=bad')
            self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
            sig = hmac.new(b'whsec_test_123', f'{ts}.'.encode('utf-8') + body, hashlib.sha256).hexdigest()
            ok = self.client.post('/api/v1/billing/stripe-webhook/', data=body, content_type='application/json', HTTP_STRIPE_SIGNATURE=f't={ts},v1={sig}')
            self.assertEqual(ok.status_code, status.HTTP_200_OK)

    def test_habit_audit_overview_hold_time_alerts_and_csv_export(self):
        self._auth(self.user_a)
        ev_time = datetime(2026, 12, 15, 13, 30, tzinfo=dt_timezone.utc)
        EconomicEvent.objects.create(
            user=self.user_a,
            title='US CPI',
            currency='USD',
            impact='HIGH',
            event_time=ev_time,
            buffer_minutes=10,
        )

        # Winning baseline trade with hold duration 20m
        Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.102000'),
            stop_loss=Decimal('1.099000'),
            take_profit=Decimal('1.103000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 15),
            executed_at=datetime(2026, 12, 15, 10, 0, tzinfo=dt_timezone.utc),
            closed_at=datetime(2026, 12, 15, 10, 20, tzinfo=dt_timezone.utc),
        )
        # Losing trade with high MFE reversal, long hold (60m), missing SL, low adherence, inside news window
        t_loss = Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.102000'),
            exit_price=Decimal('1.100000'),
            stop_loss=Decimal('0.000000'),
            take_profit=Decimal('0.000000'),
            lot_size=Decimal('1.00'),
            trade_date=date(2026, 12, 15),
            executed_at=ev_time + timedelta(minutes=2),
            closed_at=ev_time + timedelta(minutes=62),
            mfe_price=Decimal('1.104000'),
            rule_checks={
                'HTF aligned': False,
                'SL respected': False,
                'Session ok': True,
            },
        )
        # Revenge + doubling-down trade 10 minutes after prior loss at 2x lot size
        Trade.objects.create(
            user=self.user_a,
            account=self.acct_a,
            market_pair='EURUSD',
            buy_sell='BUY',
            entry_price=Decimal('1.100000'),
            exit_price=Decimal('1.099000'),
            stop_loss=Decimal('1.098500'),
            take_profit=Decimal('1.103000'),
            lot_size=Decimal('2.00'),
            trade_date=date(2026, 12, 15),
            executed_at=t_loss.closed_at + timedelta(minutes=10),
            closed_at=t_loss.closed_at + timedelta(minutes=20),
        )

        # Cross-user trade must never leak into user_a audit
        Trade.objects.create(
            user=self.user_b,
            account=self.acct_b,
            market_pair='GBPUSD',
            buy_sell='SELL',
            entry_price=Decimal('1.250000'),
            exit_price=Decimal('1.255000'),
            stop_loss=Decimal('1.256000'),
            take_profit=Decimal('1.245000'),
            lot_size=Decimal('5.00'),
            trade_date=date(2026, 12, 15),
        )

        audit_resp = self.client.get('/api/v1/analytics/habit-audit/?max_daily_trades=2')
        self.assertEqual(audit_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(audit_resp.data['total_trades_audited'], 3)
        by_key = {h['key']: h for h in audit_resp.data['habits']}
        self.assertEqual(by_key['revenge_trading']['detected_count'], 1)
        self.assertEqual(by_key['doubling_down']['detected_count'], 1)
        self.assertEqual(by_key['overtrading']['detected_count'], 1)
        self.assertEqual(by_key['holding_losers']['detected_count'], 1)
        self.assertEqual(by_key['winners_turned_losers']['detected_count'], 1)
        self.assertEqual(by_key['news_window']['detected_count'], 1)
        self.assertEqual(by_key['missing_stop_loss']['detected_count'], 1)
        self.assertEqual(by_key['low_adherence']['detected_count'], 1)
        self.assertEqual(audit_resp.data['total_flagged_trades'], 2)
        self.assertIn(audit_resp.data['review_grade'], ('A', 'A-', 'B+', 'B', 'C', 'D', 'F'))

        # Overview returns avg_hold_minutes
        ov_resp = self.client.get('/api/v1/overview/')
        self.assertEqual(ov_resp.status_code, status.HTTP_200_OK)
        self.assertGreater(ov_resp.data['avg_hold_minutes'], 0)

        # Alerts emit max_dd_caution and min_days_met without duplicating
        evaluate_and_emit_risk_alerts(self.user_a, {
            'account_name': 'Eval',
            'reference_date': '2026-12-15',
            'max_drawdown_percent': 75,
            'is_max_drawdown_breached': False,
            'min_trading_days': 3,
            'trading_days_count': 3,
            'min_trading_days_met': True,
        })
        self.assertTrue(AlertNotification.objects.filter(user=self.user_a, dedupe_key='max_dd_caution:Eval:2026-12-15').exists())
        self.assertTrue(AlertNotification.objects.filter(user=self.user_a, dedupe_key='min_days_met:Eval').exists())

        # Webhook push bumps analytics cache version
        key_resp = self.client.post(
            '/api/v1/sync-keys/',
            {'account': self.acct_a.id, 'label': 'Cache Bump EA'},
            format='json',
        )
        raw_key = key_resp.data['raw_key']
        ver_before = get_user_analytics_cache_version(self.user_a.id)
        self.client.credentials()
        wh_resp = self.client.post(
            '/api/v1/integrations/webhook/',
            {
                'external_ticket': 'EA-CACHE-1',
                'market_pair': 'EURUSD',
                'buy_sell': 'BUY',
                'entry_price': 1.1000,
                'exit_price': 1.1010,
                'stop_loss': 1.0990,
                'take_profit': 1.1020,
                'lot_size': 1.0,
                'trade_date': '2026-12-15',
            },
            format='json',
            HTTP_X_EDGEFORGE_SYNC_KEY=raw_key,
        )
        self.assertEqual(wh_resp.status_code, status.HTTP_201_CREATED)
        self.assertGreater(get_user_analytics_cache_version(self.user_a.id), ver_before)

        # Streaming CSV export returns header + user_a rows only
        self._auth(self.user_a)
        csv_resp = self.client.get('/api/v1/user/export/?export_format=csv')
        self.assertEqual(csv_resp.status_code, status.HTTP_200_OK)
        self.assertIn('text/csv', csv_resp['Content-Type'])
        csv_body = b''.join(csv_resp.streaming_content).decode('utf-8')
        self.assertIn('market_pair', csv_body)
        self.assertIn('EA-CACHE-1', csv_body)
        self.assertNotIn('GBPUSD', csv_body)
