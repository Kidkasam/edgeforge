from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import BacktestDataset, BacktestOrder, BacktestSession, BacktestTrade, Trade
from .services.market_data import (
    aggregate_candles,
    fetch_binance_candles,
    normalize_symbol_for_provider,
    parse_ohlc_csv,
)


class BacktestReplayTests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username='bt_user_a', email='bta@example.com', password='StrongPassword123!')
        self.user_b = User.objects.create_user(username='bt_user_b', email='btb@example.com', password='StrongPassword123!')
        self._auth(self.user_a)

    def _auth(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def _sample_csv(self):
        return (
            'time,open,high,low,close,volume\n'
            '2026-12-01 09:00:00,1.1000,1.1010,1.0995,1.1005,100\n'
            '2026-12-01 09:15:00,1.1005,1.1015,1.1000,1.1010,120\n'
            '2026-12-01 09:30:00,1.1010,1.1012,1.0990,1.0995,150\n'
            '2026-12-01 09:45:00,1.0995,1.1030,1.0980,1.1025,200\n'  # hits BOTH SL (1.0990) and TP (1.1025)
            '2026-12-01 10:00:00,1.1025,1.1045,1.1020,1.1040,180\n'
        )

    def test_csv_upload_future_hidden_conservative_sl_first_and_isolation(self):
        up = self.client.post(
            '/api/v1/backtest/datasets/upload-csv/',
            {'symbol': 'EUR/USD', 'timeframe': '15min', 'content': self._sample_csv()},
            format='json',
        )
        self.assertEqual(up.status_code, status.HTTP_201_CREATED)
        ds_id = up.data['id']

        sess_resp = self.client.post(
            '/api/v1/backtest/sessions/',
            {
                'dataset_id': ds_id,
                'name': 'EURUSD Conservative Test',
                'starting_balance': 10000,
                'commission_per_lot': 5,
                'spread_pips': 1,
                'cursor_index': 1,
            },
            format='json',
        )
        self.assertEqual(sess_resp.status_code, status.HTTP_201_CREATED)
        session_id = sess_resp.data['session']['id']

        # Future candles strictly hidden!
        self.assertEqual(len(sess_resp.data['candles']), 2)
        self.assertEqual(sess_resp.data['total_candles'], 5)

        # Place BUY market order with SL=1.0985 (below bar 2 low 1.0990) and TP=1.1025
        order_resp = self.client.post(
            f'/api/v1/backtest/sessions/{session_id}/orders/',
            {'side': 'BUY', 'order_type': 'MARKET', 'risk_pct': 1.0, 'stop_loss': 1.0985, 'take_profit': 1.1025},
            format='json',
        )
        self.assertEqual(order_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(order_resp.data['open_orders']), 1)

        # Advance to bar index 3 (where BOTH SL & TP lie inside [1.0980, 1.1030]) -> SL MUST win!
        adv = self.client.post(f'/api/v1/backtest/sessions/{session_id}/advance/', {'target_index': 3}, format='json')
        self.assertEqual(adv.status_code, status.HTTP_200_OK)
        self.assertEqual(len(adv.data['open_orders']), 0)
        self.assertEqual(len(adv.data['trades']), 1)
        self.assertEqual(adv.data['trades'][0]['close_reason'], 'SL')
        self.assertEqual(adv.data['trades'][0]['outcome'], 'LOSS')
        # Zero leakage into live Trade table
        self.assertEqual(Trade.objects.count(), 0)

        # Rewind back to bar 2 restores balance cleanly
        rew = self.client.post(f'/api/v1/backtest/sessions/{session_id}/rewind/', {'target_index': 2}, format='json')
        self.assertEqual(rew.status_code, status.HTTP_200_OK)
        self.assertEqual(len(rew.data['trades']), 0)
        self.assertEqual(len(rew.data['open_orders']), 1)
        self.assertEqual(rew.data['analytics']['current_balance'], 10000.0)

        # Cross-user isolation
        self._auth(self.user_b)
        self.assertEqual(self.client.get(f'/api/v1/backtest/sessions/{session_id}/state/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(len(self.client.get('/api/v1/backtest/datasets/').data), 0)

    def test_limit_order_partial_close_breakeven_and_aggregation(self):
        up = self.client.post(
            '/api/v1/backtest/datasets/upload-csv/',
            {'symbol': 'EURUSD', 'timeframe': '15min', 'content': self._sample_csv()},
            format='json',
        )
        ds_id = up.data['id']
        sess_resp = self.client.post(
            '/api/v1/backtest/sessions/',
            {'dataset_id': ds_id, 'starting_balance': 50000, 'cursor_index': 0},
            format='json',
        )
        sid = sess_resp.data['session']['id']

        # Pending BUY LIMIT @ 1.0992 fills on bar 2 (low=1.0990)
        pend = self.client.post(
            f'/api/v1/backtest/sessions/{sid}/orders/',
            {'side': 'BUY', 'order_type': 'LIMIT', 'lot_size': 1.0, 'entry_price': 1.0992, 'stop_loss': 1.0970, 'take_profit': 1.1060},
            format='json',
        )
        self.assertEqual(pend.status_code, status.HTTP_201_CREATED)
        oid = pend.data['order']['id']
        self.assertEqual(len(pend.data['pending_orders']), 1)

        adv = self.client.post(f'/api/v1/backtest/sessions/{sid}/advance/', {'target_index': 2}, format='json')
        self.assertEqual(len(adv.data['open_orders']), 1)
        self.assertEqual(len(adv.data['pending_orders']), 0)

        # Partial-close 0.40 lots while open on bar 2
        part = self.client.post(
            f'/api/v1/backtest/sessions/{sid}/orders/{oid}/close/',
            {'close_lots': 0.4},
            format='json',
        )
        self.assertEqual(part.status_code, status.HTTP_200_OK)
        self.assertEqual(len(part.data['trades']), 1)
        self.assertEqual(part.data['trades'][0]['close_reason'], 'PARTIAL')
        self.assertEqual(Decimal(str(part.data['open_orders'][0]['lot_size'])), Decimal('0.6000'))

        # Breakeven moves SL to entry_price (1.0992), then bar 3 (low=1.0980) closes remaining 0.60 at SL/BE
        be = self.client.patch(f'/api/v1/backtest/sessions/{sid}/orders/{oid}/', {'breakeven': True}, format='json')
        self.assertEqual(Decimal(str(be.data['open_orders'][0]['stop_loss'])), Decimal('1.099200'))
        be_hit = self.client.post(f'/api/v1/backtest/sessions/{sid}/advance/', {'target_index': 4}, format='json')
        self.assertEqual(len(be_hit.data['open_orders']), 0)
        self.assertEqual(len(be_hit.data['trades']), 2)

        # Timeframe aggregation (15m -> 1h)
        st_1h = self.client.get(f'/api/v1/backtest/sessions/{sid}/state/?display_tf=1h')
        self.assertEqual(st_1h.status_code, status.HTTP_200_OK)
        self.assertLess(len(st_1h.data['candles']), 5)

        agg = aggregate_candles(parse_ohlc_csv(self._sample_csv()), '1h')
        self.assertEqual(len(agg), 2)

    @override_settings(TWELVE_DATA_API_KEY='test-key-td')
    @patch('trades.services.market_data.requests.get')
    def test_twelve_data_fetch_and_db_cache_hit(self, mock_get):
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            'status': 'ok',
            'values': [
                {'datetime': '2026-12-01 09:00:00', 'open': '1.10', 'high': '1.11', 'low': '1.09', 'close': '1.105', 'volume': '0'},
            ] * 55,
        }
        # Give unique timestamps for 55 candles
        fake_resp.json.return_value['values'] = [
            {'datetime': f'2026-12-01 {9 + i // 4:02d}:{(i % 4) * 15:02d}:00', 'open': '1.10', 'high': '1.11', 'low': '1.09', 'close': '1.105', 'volume': '10'}
            for i in range(55)
        ]
        mock_get.return_value = fake_resp

        r1 = self.client.post(
            '/api/v1/backtest/datasets/fetch/',
            {'symbol': 'eurusd', 'timeframe': '15min', 'outputsize': 55},
            format='json',
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertFalse(r1.data['from_cache'])
        self.assertEqual(r1.data['dataset']['symbol'], 'EUR/USD')
        self.assertEqual(mock_get.call_count, 1)

        # Second identical call hits DB cache (zero external API calls!)
        r2 = self.client.post(
            '/api/v1/backtest/datasets/fetch/',
            {'symbol': 'EUR/USD', 'timeframe': '15min', 'outputsize': 55},
            format='json',
        )
        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertTrue(r2.data['from_cache'])
        self.assertEqual(mock_get.call_count, 1)

        self.assertEqual(normalize_symbol_for_provider('BTC/USD', 'BINANCE'), 'BTCUSDT')

    @override_settings(TWELVE_DATA_API_KEY='test-key-td')
    @patch('trades.services.market_data.requests.get')
    def test_load_more_prepends_older_bars_and_shifts_cursor(self, mock_get):
        init_values = [
            {'datetime': f'2026-12-01 {9 + i // 4:02d}:{(i % 4) * 15:02d}:00', 'open': '1.10', 'high': '1.11', 'low': '1.09', 'close': '1.105', 'volume': '10'}
            for i in range(6)
        ]
        older_values = [
            {'datetime': '2026-12-01 08:15:00', 'open': '1.09', 'high': '1.10', 'low': '1.08', 'close': '1.095', 'volume': '10'},
            {'datetime': '2026-12-01 08:30:00', 'open': '1.095', 'high': '1.102', 'low': '1.09', 'close': '1.098', 'volume': '10'},
            {'datetime': '2026-12-01 08:45:00', 'open': '1.098', 'high': '1.105', 'low': '1.095', 'close': '1.10', 'volume': '10'},
            # Duplicate boundary bar at 09:00:00 should be ignored
            {'datetime': '2026-12-01 09:00:00', 'open': '1.10', 'high': '1.11', 'low': '1.09', 'close': '1.105', 'volume': '10'},
        ]
        r_init = MagicMock(status_code=200)
        r_init.json.return_value = {'status': 'ok', 'values': init_values}
        r_more = MagicMock(status_code=200)
        r_more.json.return_value = {'status': 'ok', 'values': older_values}
        mock_get.side_effect = [r_init, r_more]

        ds = self.client.post(
            '/api/v1/backtest/datasets/fetch/',
            {'symbol': 'EUR/USD', 'timeframe': '15min', 'outputsize': 50},
            format='json',
        )
        self.assertEqual(ds.status_code, status.HTTP_201_CREATED)
        sess = self.client.post(
            '/api/v1/backtest/sessions/',
            {'dataset_id': ds.data['dataset']['id'], 'cursor_index': 2},
            format='json',
        )
        sid = sess.data['session']['id']
        anchor_time = sess.data['current_candle']['time']

        more = self.client.post(
            f'/api/v1/backtest/sessions/{sid}/load-more/',
            {'count': 100, 'htf_tf': '1h'},
            format='json',
        )
        self.assertEqual(more.status_code, status.HTTP_200_OK)
        self.assertEqual(more.data['added_candles'], 3)
        self.assertEqual(more.data['total_candles'], 9)
        self.assertEqual(more.data['cursor_index'], 5)
        # Replay stays pinned on the exact same candle timestamp after prepending earlier bars
        self.assertEqual(more.data['current_candle']['time'], anchor_time)
        self.assertEqual(more.data['htf_timeframe'], '1h')
        self.assertGreater(len(more.data['htf_candles']), 0)

    def test_htf_candles_zero_future_leakage_and_csv_load_more_guard(self):
        up = self.client.post(
            '/api/v1/backtest/datasets/upload-csv/',
            {'symbol': 'EUR/USD', 'timeframe': '15min', 'content': self._sample_csv()},
            format='json',
        )
        sess = self.client.post(
            '/api/v1/backtest/sessions/',
            {'dataset_id': up.data['id'], 'cursor_index': 1},
            format='json',
        )
        sid = sess.data['session']['id']

        st = self.client.get(f'/api/v1/backtest/sessions/{sid}/state/?htf_tf=1h')
        self.assertEqual(st.status_code, status.HTTP_200_OK)
        self.assertEqual(st.data['htf_timeframe'], '1h')
        # Bars 0 and 1 are both 09:00 / 09:15 -> strictly 1 HTF bar (10:00 future bar hidden!)
        self.assertEqual(len(st.data['htf_candles']), 1)

        adv = self.client.post(
            f'/api/v1/backtest/sessions/{sid}/advance/',
            {'target_index': 4, 'htf_tf': '1h'},
            format='json',
        )
        self.assertEqual(adv.status_code, status.HTTP_200_OK)
        self.assertEqual(len(adv.data['htf_candles']), 2)

        csv_more = self.client.post(f'/api/v1/backtest/sessions/{sid}/load-more/', {'count': 100}, format='json')
        self.assertEqual(csv_more.status_code, status.HTTP_400_BAD_REQUEST)

    @patch('trades.services.market_data.requests.get')
    def test_binance_paginated_fetch_over_1000_bars(self, mock_get):
        base_ms = 1733000000 * 1000
        step_ms = 900 * 1000
        # Page 1 returns newest 1000 bars (indices 500..1499), Page 2 returns oldest 500 bars (indices 0..499)
        page_1 = [
            [base_ms + i * step_ms, '90000', '90100', '89900', '90050', '10']
            for i in range(500, 1500)
        ]
        page_2 = [
            [base_ms + i * step_ms, '89000', '89100', '88900', '89050', '12']
            for i in range(0, 500)
        ]
        r1 = MagicMock(status_code=200)
        r1.json.return_value = page_1
        r2 = MagicMock(status_code=200)
        r2.json.return_value = page_2
        mock_get.side_effect = [r1, r2]

        sym, candles = fetch_binance_candles('BTCUSDT', '15min', limit=1500)
        self.assertEqual(sym, 'BTCUSDT')
        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(len(candles), 1500)
        self.assertLess(candles[0]['time'], candles[-1]['time'])
