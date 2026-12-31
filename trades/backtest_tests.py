from datetime import datetime, timedelta, timezone as dt_tz
from decimal import Decimal
import io
import lzma
import struct
import tempfile
from unittest.mock import MagicMock, patch
import zipfile

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import BacktestDataset, BacktestOrder, BacktestSession, BacktestTrade, Trade
from .services.market_archive import (
    ARCHIVE_TIMEFRAMES,
    _aggregate_exness_tick_zip_to_1m,
    _decode_dukascopy_bi5,
    _parse_binance_zip_bytes,
    is_likely_archive_symbol,
    query_archive_candles,
    sync_dukascopy_1m,
    write_candles_to_archive,
)
from .services.market_data import (
    MarketDataError,
    aggregate_candles,
    fetch_binance_candles,
    filter_fx_market_hours,
    is_fx_market_open,
    is_fx_or_metal_symbol,
    normalize_symbol_for_provider,
    parse_ohlc_csv,
    session_bucket_start,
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

    @override_settings(TWELVE_DATA_API_KEY='test-key-td')
    @patch('trades.services.market_data.requests.get')
    def test_mtf_switch_fetches_caches_and_prevents_future_leakage(self, mock_get):
        base_values = [
            {'datetime': f'2026-12-10 {9 + i // 4:02d}:{(i % 4) * 15:02d}:00', 'open': '1.06800', 'high': '1.06900', 'low': '1.06750', 'close': '1.06850', 'volume': '0'}
            for i in range(8)
        ]
        # 180 hourly bars ending at 2026-12-10 09:00:00 + 1 sneaky future bar at 15:00:00
        from datetime import datetime, timedelta, timezone as dt_tz
        end_dt = datetime(2026, 12, 10, 9, 0, tzinfo=dt_tz.utc)
        h1_values = [
            {
                'datetime': (end_dt - timedelta(hours=179 - i)).strftime('%Y-%m-%d %H:%M:%S'),
                'open': '1.06800',
                'high': '1.06950',
                'low': '1.06700',
                'close': '1.06860',
                'volume': '0',
            }
            for i in range(180)
        ] + [
            {'datetime': '2026-12-10 15:00:00', 'open': '1.09000', 'high': '1.09500', 'low': '1.08900', 'close': '1.09400', 'volume': '0'}
        ]
        m5_values = [
            {
                'datetime': (end_dt - timedelta(minutes=5 * (149 - i))).strftime('%Y-%m-%d %H:%M:%S'),
                'open': '1.06800',
                'high': '1.06850',
                'low': '1.06780',
                'close': '1.06820',
                'volume': '0',
            }
            for i in range(150)
        ]
        r_base = MagicMock(status_code=200)
        r_base.json.return_value = {'status': 'ok', 'values': base_values}
        r_h1 = MagicMock(status_code=200)
        r_h1.json.return_value = {'status': 'ok', 'values': h1_values}
        r_m5 = MagicMock(status_code=200)
        r_m5.json.return_value = {'status': 'ok', 'values': m5_values}
        mock_get.side_effect = [r_base, r_h1, r_m5]

        ds = self.client.post(
            '/api/v1/backtest/datasets/fetch/',
            {'symbol': 'EUR/USD', 'timeframe': '15min', 'outputsize': 50},
            format='json',
        )
        sess = self.client.post(
            '/api/v1/backtest/sessions/',
            {'dataset_id': ds.data['dataset']['id'], 'cursor_index': 2},  # 2026-12-10 09:30 UTC
            format='json',
        )
        sid = sess.data['session']['id']
        cutoff_ts = sess.data['current_candle']['time']

        # First 1H switch fetches 180 raw hourly bars, strips 48 closed weekend hours (Fri 22:00 -> Sun 22:00 UTC),
        # and strictly excludes the 15:00 future bar
        st_h1 = self.client.get(f'/api/v1/backtest/sessions/{sid}/state/?display_tf=1h&fetch_mtf=1')
        self.assertEqual(st_h1.status_code, status.HTTP_200_OK)
        self.assertEqual(st_h1.data['chart_source'], 'mtf_fetched')
        self.assertEqual(len(st_h1.data['candles']), 132)
        self.assertTrue(all(is_fx_market_open(c['time']) for c in st_h1.data['candles']))
        self.assertLessEqual(max(c['time'] for c in st_h1.data['candles']), cutoff_ts)

        # Second identical 1H call hits DB cache (zero extra API call!)
        st_h1_cached = self.client.get(f'/api/v1/backtest/sessions/{sid}/state/?display_tf=1h&fetch_mtf=1')
        self.assertEqual(st_h1_cached.data['chart_source'], 'mtf_cache')
        self.assertEqual(mock_get.call_count, 2)

        # Switching DOWN to 5m on a 15m session ALSO returns full 5m bars!
        st_m5 = self.client.get(f'/api/v1/backtest/sessions/{sid}/state/?display_tf=5min&fetch_mtf=1')
        self.assertEqual(st_m5.status_code, status.HTTP_200_OK)
        self.assertEqual(st_m5.data['chart_source'], 'mtf_fetched')
        self.assertEqual(len(st_m5.data['candles']), 150)
        self.assertLessEqual(max(c['time'] for c in st_m5.data['candles']), cutoff_ts)

        # Backward pagination on MTF (1h) extends the 1h cache WITHOUT shifting the 15m base cursor!
        older_h1 = [
            {
                'datetime': (end_dt - timedelta(hours=180 + (19 - i))).strftime('%Y-%m-%d %H:%M:%S'),
                'open': '1.06600',
                'high': '1.06750',
                'low': '1.06550',
                'close': '1.06700',
                'volume': '0',
            }
            for i in range(20)
        ]
        r_h1_more = MagicMock(status_code=200)
        r_h1_more.json.return_value = {'status': 'ok', 'values': older_h1}
        mock_get.side_effect = [r_h1_more]

        more_h1 = self.client.post(
            f'/api/v1/backtest/sessions/{sid}/load-more/',
            {'count': 100, 'display_tf': '1h', 'target_tf': '1h'},
            format='json',
        )
        self.assertEqual(more_h1.status_code, status.HTTP_200_OK)
        self.assertEqual(more_h1.data['added_candles'], 20)
        self.assertTrue(more_h1.data['has_more_left'])
        self.assertEqual(more_h1.data['cursor_index'], 2)
        self.assertEqual(len(more_h1.data['candles']), 152)

    def test_archive_decoders_bi5_and_binance_zip_ms_us(self):
        # Dukascopy LZMA `.bi5` synthetic 20-byte big-endian ticks (`>IIIff`)
        hour_ts = int(datetime(2026, 12, 22, 10, 0, tzinfo=dt_tz.utc).timestamp())
        raw_ticks = b''.join([
            struct.pack('>IIIff', 10_000, 110020, 110000, 1.5, 2.0),   # 10:00:10 mid=1.10010 vol=3.5
            struct.pack('>IIIff', 25_000, 110060, 110040, 1.0, 1.0),   # 10:00:25 mid=1.10050 vol=2.0
            struct.pack('>IIIff', 75_000, 110040, 110020, 0.5, 0.5),   # 10:01:15 mid=1.10030 vol=1.0
        ])
        bars = _decode_dukascopy_bi5(lzma.compress(raw_ticks), hour_ts, 100000.0)
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0]['time'], hour_ts)
        self.assertAlmostEqual(bars[0]['open'], 1.10010, places=5)
        self.assertAlmostEqual(bars[0]['high'], 1.10050, places=5)
        self.assertAlmostEqual(bars[0]['low'], 1.10010, places=5)
        self.assertAlmostEqual(bars[0]['close'], 1.10050, places=5)
        self.assertAlmostEqual(bars[0]['volume'], 5.5, places=3)
        self.assertEqual(bars[1]['time'], hour_ts + 60)
        self.assertAlmostEqual(bars[1]['close'], 1.10030, places=5)

        # Binance Vision ZIP CSV with both millisecond and microsecond timestamps
        ts_a = int(datetime(2026, 12, 22, 10, 0, tzinfo=dt_tz.utc).timestamp())
        ts_b = ts_a + 60
        csv_body = (
            f'{ts_a * 1000},90000,90100,89900,90050,12.5\n'
            f'{ts_b * 1_000_000},90050,90200,90000,90150,8.0\n'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('BTCUSDT-1m-2026-12.csv', csv_body)
        parsed = _parse_binance_zip_bytes(buf.getvalue(), ts_a - 60, ts_b + 60)
        self.assertEqual([r['time'] for r in parsed], [ts_a, ts_b])
        self.assertEqual(parsed[1]['close'], 90150.0)

        # Dukascopy HTTP 429 raises explicit rate-limit MarketDataError (never silent empty data)
        resp_429 = MagicMock(status_code=429, content=b'{"error": "Too Many Requests"}')
        with patch('trades.services.market_archive.requests.get', return_value=resp_429):
            with self.assertRaisesMessage(MarketDataError, '429'):
                sync_dukascopy_1m('EUR/USD', '2025-11-18', '2025-11-18')

        # Exness monthly tick ZIP aggregates millisecond Bid ticks straight to 1m OHLCV
        ex_csv = (
            '"Exness","Symbol","Timestamp","Bid","Ask"\n'
            '"exness","EURUSD","2026-12-01 00:00:00.078Z",1.08826,1.08832\n'
            '"exness","EURUSD","2026-12-01 00:00:25.500Z",1.08850,1.08856\n'
            '"exness","EURUSD","2026-12-01 00:00:55.100Z",1.08820,1.08826\n'
            '"exness","EURUSD","2026-12-01 00:01:02.000Z",1.08840,1.08846\n'
        )
        ex_buf = io.BytesIO()
        with zipfile.ZipFile(ex_buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('Exness_EURUSD_2026_12.csv', ex_csv)
        ex_ts = int(datetime(2026, 12, 1, 0, 0, tzinfo=dt_tz.utc).timestamp())
        ex_bars = _aggregate_exness_tick_zip_to_1m(ex_buf.getvalue(), ex_ts - 60, ex_ts + 120)
        self.assertEqual(len(ex_bars), 2)
        self.assertEqual(ex_bars[0]['time'], ex_ts)
        self.assertAlmostEqual(ex_bars[0]['open'], 1.08826, places=5)
        self.assertAlmostEqual(ex_bars[0]['high'], 1.08850, places=5)
        self.assertAlmostEqual(ex_bars[0]['low'], 1.08820, places=5)
        self.assertAlmostEqual(ex_bars[0]['close'], 1.08820, places=5)
        self.assertEqual(ex_bars[0]['volume'], 3.0)

    def test_archive_duckdb_rollups_forming_candle_1m_fill_jump_and_load_more(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MARKET_ARCHIVE_DIR=tmpdir):
                # Build 8 hours of 1m bars starting at exact FX NY-close week open (Sun 2026-12-20 17:00 EST = 22:00 UTC)
                start_dt = datetime(2026, 12, 20, 22, 0, tzinfo=dt_tz.utc)
                rows = []
                for m in range(480):
                    t = int((start_dt + timedelta(minutes=m)).timestamp())
                    base = 1.10000
                    lo = 1.09980
                    hi = 1.10050
                    c = 1.10020
                    # Inside the second 4h bar (04:00..07:59), minute 04:30 spikes DOWN through SL (1.09850)
                    # even though the 4h candle closes bullish at 1.10200!
                    if m == 270:
                        lo = 1.09750
                        c = 1.09800
                    elif m == 479:
                        hi = 1.10250
                        c = 1.10200
                    rows.append({'time': t, 'open': base, 'high': hi, 'low': lo, 'close': c, 'volume': 10.0})

                meta = write_candles_to_archive('EUR/USD', rows, source='DUKASCOPY', base_tf='1min')
                self.assertEqual(meta['available_timeframes'], list(ARCHIVE_TIMEFRAMES))
                self.assertEqual(meta['counts']['1min'], 480)
                self.assertEqual(meta['counts']['4h'], 2)
                self.assertEqual(meta['counts']['1day'], 1)
                self.assertEqual(meta['counts']['1week'], 1)

                # Verify FX NY-close alignment (Sun 17:00 EST = 22:00 UTC) on 1week bucket
                wk, wk_more = query_archive_candles('EUR/USD', '1week', limit=10)
                self.assertEqual(len(wk), 1)
                self.assertFalse(wk_more)
                self.assertEqual(wk[0]['time'], int(start_dt.timestamp()))

                # Forming 4h candle stitch at 05:00 UTC must NOT include 07:59 spike!
                t_0500 = int((start_dt + timedelta(hours=5)).timestamp())
                stitched, has_more = query_archive_candles(
                    'EUR/USD', '4h', end_time=t_0500, limit=10, include_forming_from_base=True,
                )
                self.assertEqual(len(stitched), 2)
                self.assertFalse(has_more)
                self.assertAlmostEqual(stitched[-1]['high'], 1.10050, places=5)
                self.assertAlmostEqual(stitched[-1]['low'], 1.09750, places=5)

                # List archive API
                arc_list = self.client.get('/api/v1/backtest/archive/')
                self.assertEqual(arc_list.status_code, status.HTTP_200_OK)
                self.assertEqual(len(arc_list.data['archives']), 1)

                # Create ARCHIVE session starting at 03:59 UTC (end of first 4h bar)
                create_resp = self.client.post(
                    '/api/v1/backtest/sessions/',
                    {
                        'archive_symbol': 'EUR/USD',
                        'timeframe': '4h',
                        'starting_balance': 10000,
                        'spread_pips': 0,
                        'commission_per_lot': 0,
                    },
                    format='json',
                )
                self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
                sid = create_resp.data['session']['id']
                self.assertEqual(create_resp.data['session']['dataset_provider'], 'ARCHIVE')
                self.assertEqual(create_resp.data['chart_source'], 'archive')

                # Jump to 03:59 UTC right before the 04:00 4h bar
                t_0359 = int((start_dt + timedelta(minutes=239)).timestamp())
                j_init = self.client.post(
                    f'/api/v1/backtest/sessions/{sid}/jump/',
                    {'target_time': t_0359, 'display_tf': '4h'},
                    format='json',
                )
                self.assertEqual(j_init.status_code, status.HTTP_200_OK)
                self.assertEqual(j_init.data['current_time'], t_0359)

                # Place BUY MARKET with SL=1.09850, TP=1.10220
                ord_resp = self.client.post(
                    f'/api/v1/backtest/sessions/{sid}/orders/',
                    {'side': 'BUY', 'order_type': 'MARKET', 'risk_pct': 1.0, 'stop_loss': 1.09850, 'take_profit': 1.10220, 'display_tf': '4h'},
                    format='json',
                )
                self.assertEqual(ord_resp.status_code, status.HTTP_201_CREATED)
                self.assertEqual(len(ord_resp.data['open_orders']), 1)

                # Advance 1 step on 4h -> simulates all 1m bars -> minute 270 hits SL BEFORE minute 479 hits TP!
                adv = self.client.post(
                    f'/api/v1/backtest/sessions/{sid}/advance/',
                    {'steps': 1, 'display_tf': '4h'},
                    format='json',
                )
                self.assertEqual(adv.status_code, status.HTTP_200_OK)
                self.assertEqual(len(adv.data['open_orders']), 0)
                self.assertEqual(len(adv.data['trades']), 1)
                self.assertEqual(adv.data['trades'][0]['close_reason'], 'SL')
                self.assertLess(adv.data['analytics']['current_balance'], 10000.0)

                # Jump backward to 03:59 restores balance and open order cleanly
                rew = self.client.post(
                    f'/api/v1/backtest/sessions/{sid}/jump/',
                    {'target_time': t_0359, 'display_tf': '4h'},
                    format='json',
                )
                self.assertEqual(rew.status_code, status.HTTP_200_OK)
                self.assertEqual(len(rew.data['trades']), 0)
                self.assertEqual(len(rew.data['open_orders']), 1)
                self.assertAlmostEqual(rew.data['analytics']['current_balance'], 10000.0, places=2)

                # Load-more on ARCHIVE returns lightweight `prepended_candles`
                more = self.client.post(
                    f'/api/v1/backtest/sessions/{sid}/load-more/',
                    {'target_tf': '1min', 'before_time': t_0359, 'count': 100},
                    format='json',
                )
                self.assertEqual(more.status_code, status.HTTP_200_OK)
                self.assertNotIn('session', more.data)
                self.assertEqual(more.data['loaded_timeframe'], '1min')
                self.assertEqual(len(more.data['prepended_candles']), 100)
                self.assertTrue(more.data['has_more_left'])
                self.assertLess(more.data['prepended_candles'][-1]['time'], t_0359)

                # CSV upload with save_to_archive=true writes Parquet rollups directly
                csv_up = self.client.post(
                    '/api/v1/backtest/datasets/upload-csv/',
                    {
                        'symbol': 'GBP/USD',
                        'timeframe': '15min',
                        'content': self._sample_csv(),
                        'save_to_archive': 'true',
                    },
                    format='json',
                )
                self.assertEqual(csv_up.status_code, status.HTTP_201_CREATED)
                self.assertEqual(csv_up.data['provider'], 'ARCHIVE')

                # Dukascopy web sync > 180 days is rejected cleanly
                cap = self.client.post(
                    '/api/v1/backtest/archive/sync/',
                    {'symbol': 'EUR/USD', 'source': 'DUKASCOPY', 'start_date': '2025-01-01', 'end_date': '2026-01-01'},
                    format='json',
                )
                self.assertEqual(cap.status_code, status.HTTP_400_BAD_REQUEST)

                # Cross-user isolation on ARCHIVE session
                self._auth(self.user_b)
                self.assertEqual(self.client.get(f'/api/v1/backtest/sessions/{sid}/state/').status_code, status.HTTP_404_NOT_FOUND)
                self.assertEqual(
                    self.client.post(f'/api/v1/backtest/sessions/{sid}/jump/', {'target_time': t_0359}, format='json').status_code,
                    status.HTTP_404_NOT_FOUND,
                )

    def test_fx_market_hours_filtering_and_ny_close_session_alignment(self):
        self.assertTrue(is_fx_or_metal_symbol('EUR/USD', 'TWELVE_DATA'))
        self.assertTrue(is_fx_or_metal_symbol('XAUUSD', 'DUKASCOPY'))
        self.assertFalse(is_fx_or_metal_symbol('BTCUSDT', 'BINANCE_VISION'))
        self.assertFalse(is_fx_or_metal_symbol('BTC/USD', 'TWELVE_DATA'))

        # Winter EST: Christmas Dec 25 closed, Sat Dec 26 closed, Sun Dec 27 21:45 UTC closed, Sun 22:00 UTC open
        sat = int(datetime(2026, 12, 26, 12, 0, tzinfo=dt_tz.utc).timestamp())
        xmas = int(datetime(2026, 12, 25, 10, 0, tzinfo=dt_tz.utc).timestamp())
        sun_closed = int(datetime(2026, 12, 27, 21, 45, tzinfo=dt_tz.utc).timestamp())
        sun_open = int(datetime(2026, 12, 27, 22, 0, tzinfo=dt_tz.utc).timestamp())
        mon_mid = int(datetime(2026, 12, 28, 12, 0, tzinfo=dt_tz.utc).timestamp())

        self.assertFalse(is_fx_market_open(sat))
        self.assertFalse(is_fx_market_open(xmas))
        self.assertFalse(is_fx_market_open(sun_closed))
        self.assertTrue(is_fx_market_open(sun_open))
        self.assertTrue(is_fx_market_open(mon_mid))

        raw = [
            {'time': xmas, 'open': 1.07, 'high': 1.075, 'low': 1.068, 'close': 1.072, 'volume': 0},
            {'time': sat, 'open': 1.073, 'high': 1.076, 'low': 1.064, 'close': 1.072, 'volume': 0},
            {'time': sun_closed, 'open': 1.070, 'high': 1.071, 'low': 1.069, 'close': 1.070, 'volume': 0},
            {'time': sun_open, 'open': 1.070, 'high': 1.071, 'low': 1.069, 'close': 1.070, 'volume': 0},
            {'time': mon_mid, 'open': 1.070, 'high': 1.072, 'low': 1.067, 'close': 1.069, 'volume': 0},
        ]
        self.assertEqual([c['time'] for c in filter_fx_market_hours(raw, 'EUR/USD', 'TWELVE_DATA')], [sun_open, mon_mid])
        self.assertEqual(len(filter_fx_market_hours(raw, 'BTCUSDT', 'BINANCE')), 5)

        # NY-close daily/weekly alignment (OANDA standard) in winter EST and summer EDT
        self.assertEqual(session_bucket_start(mon_mid, '1day', 'EUR/USD'), sun_open)
        self.assertEqual(session_bucket_start(mon_mid, '1week', 'EUR/USD'), sun_open)
        summer_open = int(datetime(2026, 7, 5, 21, 0, tzinfo=dt_tz.utc).timestamp())  # Sun 17:00 EDT
        summer_mon = int(datetime(2026, 7, 6, 12, 0, tzinfo=dt_tz.utc).timestamp())
        self.assertEqual(session_bucket_start(summer_mon, '1day', 'EUR/USD'), summer_open)
        self.assertEqual(session_bucket_start(summer_mon, '1week', 'EUR/USD'), summer_open)

        # Crypto weekly bucket aligns to Monday 00:00 UTC (never Thursday epoch!)
        mon_utc = int(datetime(2026, 12, 28, 0, 0, tzinfo=dt_tz.utc).timestamp())
        self.assertEqual(session_bucket_start(mon_mid, '1week', 'BTCUSDT', 'BINANCE'), mon_utc)

        # aggregate_candles places Sun 22:00 UTC and Mon 12:00 UTC in the same FX daily candle
        daily_fx = aggregate_candles([raw[3], raw[4]], '1day', symbol='EUR/USD')
        self.assertEqual(len(daily_fx), 1)
        self.assertEqual(daily_fx[0]['time'], sun_open)

    def test_parse_histdata_ascii_mt4_and_dukascopy_csv_plus_zip_upload(self):
        # HistData Generic ASCII (headerless, semicolon, America/New_York DST -> UTC)
        hist_ascii = (
            '20251201 000000;1.057200;1.057350;1.057100;1.057250;0\n'  # winter EST -> 05:00 UTC
            '20250701 000000;1.177200;1.177350;1.177100;1.177250;0\n'  # summer EDT -> 04:00 UTC
        )
        parsed_h = parse_ohlc_csv(hist_ascii)
        self.assertEqual(len(parsed_h), 2)
        self.assertEqual(parsed_h[0]['time'], int(datetime(2025, 7, 1, 4, 0, tzinfo=dt_tz.utc).timestamp()))
        self.assertEqual(parsed_h[1]['time'], int(datetime(2025, 12, 1, 5, 0, tzinfo=dt_tz.utc).timestamp()))

        # HistData MT4/MT5 (headerless, comma, EST UTC-5 -> +5h UTC)
        hist_mt4 = '2025.12.01,00:00,1.057200,1.057350,1.057100,1.057250,0\n'
        parsed_mt4 = parse_ohlc_csv(hist_mt4)
        self.assertEqual(parsed_mt4[0]['time'], int(datetime(2025, 12, 1, 5, 0, tzinfo=dt_tz.utc).timestamp()))

        # Dukascopy web export (`Gmt time` header + DD.MM.YYYY HH:MM:SS.mmm)
        dk_csv = (
            'Gmt time,Open,High,Low,Close,Volume\n'
            '01.12.2025 05:00:00.000,1.05720,1.05735,1.05710,1.05725,12.5\n'
        )
        parsed_dk = parse_ohlc_csv(dk_csv)
        self.assertEqual(parsed_dk[0]['time'], int(datetime(2025, 12, 1, 5, 0, tzinfo=dt_tz.utc).timestamp()))
        self.assertEqual(parsed_dk[0]['volume'], Decimal('12.5'))

        # Direct ZIP upload via API
        from django.core.files.uploadedfile import SimpleUploadedFile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('DAT_ASCII_EURUSD_M1_202512.csv', hist_ascii)
            zf.writestr('DAT_ASCII_EURUSD_M1_202512.txt', 'readme info')
        up_file = SimpleUploadedFile('HISTDATA_COM_ASCII_EURUSD_M1202512.zip', buf.getvalue(), content_type='application/zip')
        resp = self.client.post(
            '/api/v1/backtest/datasets/upload-csv/',
            {'symbol': 'EUR/USD', 'timeframe': '1min', 'file': up_file},
            format='multipart',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['candles_count'], 2)

    def test_any_pair_auto_syncs_to_archive_and_stocks_route_to_twelve_data(self):
        self.assertTrue(is_likely_archive_symbol('GBP/USD'))
        self.assertTrue(is_likely_archive_symbol('XAU/USD'))
        self.assertTrue(is_likely_archive_symbol('NAS100'))
        self.assertTrue(is_likely_archive_symbol('US30'))
        self.assertTrue(is_likely_archive_symbol('ETHUSDT'))
        self.assertFalse(is_likely_archive_symbol('SPY'))
        self.assertFalse(is_likely_archive_symbol('AAPL'))

        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MARKET_ARCHIVE_DIR=tmpdir):
                start_dt = datetime(2026, 12, 20, 22, 0, tzinfo=dt_tz.utc)
                sample_1m = [
                    {
                        'time': int((start_dt + timedelta(minutes=i)).timestamp()),
                        'open': 1.27000,
                        'high': 1.27050,
                        'low': 1.26980,
                        'close': 1.27020,
                        'volume': 15.0,
                    }
                    for i in range(120)
                ]

                def _fake_sync(symbol, start_date, end_date=None, source='AUTO'):
                    return write_candles_to_archive(symbol, sample_1m, source='EXNESS', base_tf='1min')

                with patch('trades.api.backtest.sync_archive_history', side_effect=_fake_sync) as mock_sync:
                    r1 = self.client.post(
                        '/api/v1/backtest/sessions/',
                        {'symbol': 'GBP/USD', 'timeframe': '1h'},
                        format='json',
                    )
                    self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
                    self.assertEqual(r1.data['session']['dataset_provider'], 'ARCHIVE')
                    self.assertEqual(r1.data['session']['symbol'], 'GBP/USD')
                    self.assertEqual(r1.data['display_timeframe'], '1h')
                    self.assertEqual(mock_sync.call_count, 1)

                    # Second session on same pair launches straight from local Parquet archive (0 network calls!)
                    r2 = self.client.post(
                        '/api/v1/backtest/sessions/',
                        {'symbol': 'GBPUSD', 'timeframe': '15min'},
                        format='json',
                    )
                    self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
                    self.assertEqual(r2.data['session']['dataset_provider'], 'ARCHIVE')
                    self.assertEqual(mock_sync.call_count, 1)

                # US equity ticker SPY bypasses Exness/Binance Vision archive and calls Twelve Data directly
                with patch('trades.api.backtest.fetch_or_get_dataset') as mock_td:
                    spy_ds = BacktestDataset.objects.create(
                        user=self.user_a,
                        provider='TWELVE_DATA',
                        symbol='SPY',
                        timeframe='15min',
                        start_time=int(start_dt.timestamp()),
                        end_time=int(start_dt.timestamp()),
                        candles_count=1,
                    )
                    mock_td.return_value = (spy_ds, False)
                    with patch('trades.api.backtest.sync_archive_history') as mock_arc:
                        r_spy = self.client.post(
                            '/api/v1/backtest/sessions/',
                            {'symbol': 'SPY', 'timeframe': '15min'},
                            format='json',
                        )
                        self.assertEqual(r_spy.status_code, status.HTTP_201_CREATED)
                        self.assertEqual(mock_arc.call_count, 0)
                        self.assertEqual(mock_td.call_count, 1)

    def test_symbol_catalog_covers_all_asset_classes_and_live_binance(self):
        from django.core.cache import cache
        cache.delete('edgeforge:binance_spot_usdt_pairs:v1')
        fake_binance = MagicMock(status_code=200)
        fake_binance.json.return_value = {
            'symbols': [
                {'symbol': 'PEPEUSDT', 'status': 'TRADING', 'quoteAsset': 'USDT'},
                {'symbol': 'AAVEUSDT', 'status': 'TRADING', 'quoteAsset': 'USDT'},
                {'symbol': 'DEADUSDT', 'status': 'BREAK', 'quoteAsset': 'USDT'},
            ]
        }
        with patch('trades.services.market_data.requests.get', return_value=fake_binance):
            resp = self.client.get('/api/v1/backtest/symbols/?q=&live=1')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        syms = {r['symbol'] for r in resp.data['results']}
        # Verified Exness FX majors/crosses/exotics, metals, indices, energy, crypto + live Binance USDT + stocks
        for expected in ('EUR/USD', 'GBP/NZD', 'AUD/CAD', 'USD/MXN', 'EUR/TRY', 'XAU/USD', 'XPT/USD', 'NAS100', 'JP225', 'USOIL', 'XNGUSD', 'BTC/USD', 'PEPEUSDT', 'AAVEUSDT', 'SPY'):
            self.assertIn(expected, syms)
        self.assertNotIn('DEADUSDT', syms)
        # Category filtering works
        metals_resp = self.client.get('/api/v1/backtest/symbols/?category=metals&live=0')
        self.assertEqual(len(metals_resp.data['results']), 8)
        cache.delete('edgeforge:binance_spot_usdt_pairs:v1')
