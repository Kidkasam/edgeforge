from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Trade, TradingAccount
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
