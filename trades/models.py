from datetime import timedelta
from decimal import Decimal
import uuid

from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .services.pnl import (
    calculate_excursion_metrics,
    calculate_rule_adherence,
    calculate_trade_metrics,
)


def _default_verification_expiry():
    return timezone.now() + timedelta(hours=24)


class Strategy(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='strategies')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=50, blank=True)
    market_conditions = models.CharField(max_length=200, blank=True)
    rules = models.JSONField(default=list, blank=True)
    reference_image = models.ImageField(upload_to='playbook_refs/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.user.username})"

    class Meta:
        verbose_name_plural = "Strategies"
        ordering = ['name', 'id']


class MistakeTag(models.Model):
    """Behavioral/execution error tag tracked separately from setup Strategy playbooks."""

    SEVERITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mistake_tags')
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default='MEDIUM')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'name'], name='uniq_user_mistake_name'),
        ]
        ordering = ['name', 'id']

    def __str__(self):
        return f"{self.name} [{self.severity}] ({self.user.username})"


class EmailVerification(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='email_verification')
    token = models.CharField(max_length=64, unique=True, default=uuid.uuid4)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_default_verification_expiry, null=True, blank=True)
    verified = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.email} verified={self.verified}"


class UserProfile(models.Model):
    """Extended trader identity and execution preferences."""

    CURRENCY_CHOICES = [
        ('USD', 'USD'),
        ('EUR', 'EUR'),
        ('GBP', 'GBP'),
        ('JPY', 'JPY'),
    ]

    SESSION_CHOICES = [
        ('ASIA', 'Asian'),
        ('LONDON', 'London'),
        ('NY', 'New York'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    display_name = models.CharField(max_length=80, blank=True)
    timezone = models.CharField(max_length=64, default='America/New_York')
    preferred_currency = models.CharField(max_length=10, choices=CURRENCY_CHOICES, default='USD')
    default_session = models.CharField(max_length=10, choices=SESSION_CHOICES, default='NY')
    default_risk_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('1.00'))
    bio = models.TextField(max_length=500, blank=True)
    alert_webhook_url = models.URLField(max_length=300, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile({self.user.username})"


class PasswordResetToken(models.Model):
    """Stores hashed one-time password reset link token + 6-digit OTP code."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_reset_tokens')
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    code_hash = models.CharField(max_length=64, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'used', 'expires_at']),
        ]

    def __str__(self):
        return f"PasswordReset({self.user.email}, used={self.used})"


class TradingAccount(models.Model):
    """First-class trading environment / prop-firm account with configurable risk rules."""

    ACCOUNT_TYPE_CHOICES = [
        ('PROP_FIRM', 'Prop Firm'),
        ('DEMO', 'Demo Account'),
        ('CHALLENGE', 'Friend Challenge'),
        ('LIVE', 'Live Personal'),
    ]

    DRAWDOWN_MODE_CHOICES = [
        ('TRAILING', 'Trailing Drawdown'),
        ('STATIC', 'Static Drawdown'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='trading_accounts')
    name = models.CharField(max_length=100, default='Primary Account')
    account_type = models.CharField(max_length=20, choices=ACCOUNT_TYPE_CHOICES, default='PROP_FIRM', db_index=True)
    firm_or_broker = models.CharField(max_length=100, blank=True)
    currency = models.CharField(max_length=10, default='USD')
    starting_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('100000.00'))
    daily_loss_limit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('2500.00'))
    max_drawdown_limit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('5000.00'))
    drawdown_mode = models.CharField(max_length=10, choices=DRAWDOWN_MODE_CHOICES, default='TRAILING')
    profit_target = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('5000.00'))
    rollover_hour = models.PositiveSmallIntegerField(default=17, validators=[MaxValueValidator(23)])
    consistency_target_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
    )
    min_trading_days = models.PositiveSmallIntegerField(default=0)
    max_lot_size = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'account_type', 'name'],
                name='uniq_user_account_type_name',
            )
        ]
        ordering = ['account_type', 'name']

    def __str__(self):
        return f"{self.name} [{self.account_type}] ({self.user.username})"


class ImportBatch(models.Model):
    """Audit record for bulk broker CSV/statement imports with rollback support."""

    SOURCE_CHOICES = [
        ('MT4_MT5', 'MetaTrader 4/5'),
        ('CTRADER', 'cTrader'),
        ('TRADINGVIEW', 'TradingView'),
        ('GENERIC', 'Generic CSV'),
    ]

    STATUS_CHOICES = [
        ('COMPLETED', 'Completed'),
        ('ROLLED_BACK', 'Rolled Back'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='import_batches')
    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='import_batches',
    )
    source_format = models.CharField(max_length=30, choices=SOURCE_CHOICES, default='GENERIC')
    filename = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='COMPLETED')
    imported_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"ImportBatch({self.source_format}, imported={self.imported_count}, user={self.user.username})"


class Trade(models.Model):
    BUY_SELL_CHOICES = [
        ('BUY', 'Buy'),
        ('SELL', 'Sell'),
    ]

    SESSION_CHOICES = [
        ('ASIA', 'Asian'),
        ('LONDON', 'London'),
        ('NY', 'New York'),
    ]

    OUTCOME_CHOICES = [
        ('WIN', 'Win'),
        ('LOSS', 'Loss'),
        ('BE', 'Breakeven'),
    ]

    ACCOUNT_TYPE_CHOICES = TradingAccount.ACCOUNT_TYPE_CHOICES

    user = models.ForeignKey(User, on_delete=models.CASCADE, db_index=True)
    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.CASCADE,
        related_name='trades',
    )
    market_pair = models.CharField(max_length=15, db_index=True)
    buy_sell = models.CharField(max_length=4, choices=BUY_SELL_CHOICES)
    entry_price = models.DecimalField(max_digits=16, decimal_places=6)
    exit_price = models.DecimalField(max_digits=16, decimal_places=6)
    stop_loss = models.DecimalField(max_digits=16, decimal_places=6)
    take_profit = models.DecimalField(max_digits=16, decimal_places=6)
    lot_size = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    contract_size = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    quote_to_account_rate = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    manual_pnl_override = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    allow_trailed_sl = models.BooleanField(default=False)
    trading_session = models.CharField(max_length=10, choices=SESSION_CHOICES, blank=True)
    trade_date = models.DateField(db_index=True)
    executed_at = models.DateTimeField(default=timezone.now, db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True, db_index=True)
    mae_price = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    mfe_price = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    reflection = models.TextField(blank=True)
    strategies = models.ManyToManyField(Strategy, related_name='trades', blank=True)
    mistakes = models.ManyToManyField(MistakeTag, related_name='trades', blank=True)
    rule_checks = models.JSONField(default=dict, blank=True)
    ohlc_data = models.JSONField(default=list, blank=True)
    import_batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='trades',
    )
    external_ticket = models.CharField(max_length=100, blank=True, db_index=True)
    is_sample = models.BooleanField(default=False, db_index=True)
    screenshot = models.ImageField(upload_to='trade_screenshots/', blank=True, null=True)

    commission = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    swap_fees = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

    pips = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False)
    profit_loss = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'), editable=False)
    risk_reward = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'), editable=False)
    risk_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'), editable=False)
    realized_r = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, editable=False)
    mae_pips = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    mfe_pips = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    hold_duration_minutes = models.PositiveIntegerField(null=True, blank=True, editable=False)
    adherence_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, editable=False)
    is_winner = models.BooleanField(default=False, editable=False)
    outcome = models.CharField(max_length=10, choices=OUTCOME_CHOICES, editable=False, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'trade_date']),
            models.Index(fields=['user', 'account', 'trade_date']),
        ]

    def __str__(self):
        return f"{self.market_pair} ({self.buy_sell}) - {self.trade_date}"

    def save(self, *args, **kwargs):
        account_currency = self.account.currency if self.account_id else 'USD'
        metrics = calculate_trade_metrics(
            market_pair=self.market_pair,
            buy_sell=self.buy_sell,
            entry_price=self.entry_price,
            exit_price=self.exit_price,
            stop_loss=self.stop_loss,
            take_profit=self.take_profit,
            lot_size=self.lot_size,
            commission=self.commission,
            swap_fees=self.swap_fees,
            account_currency=account_currency,
            contract_size=self.contract_size,
            quote_to_account_rate=self.quote_to_account_rate,
            manual_pnl_override=self.manual_pnl_override,
        )
        self.pips = metrics.pips
        self.profit_loss = metrics.profit_loss
        self.risk_reward = metrics.risk_reward
        self.risk_amount = metrics.risk_amount
        self.is_winner = metrics.is_winner
        self.outcome = metrics.outcome

        excursions = calculate_excursion_metrics(
            market_pair=self.market_pair,
            buy_sell=self.buy_sell,
            entry_price=self.entry_price,
            profit_loss=self.profit_loss,
            risk_amount=self.risk_amount,
            mae_price=self.mae_price,
            mfe_price=self.mfe_price,
            executed_at=self.executed_at,
            closed_at=self.closed_at,
        )
        self.realized_r = excursions.realized_r
        self.mae_pips = excursions.mae_pips
        self.mfe_pips = excursions.mfe_pips
        self.hold_duration_minutes = excursions.hold_duration_minutes
        self.adherence_score = calculate_rule_adherence(self.rule_checks)

        super().save(*args, **kwargs)


class TradeExecution(models.Model):
    """Partial entry or exit leg enabling scale-in/scale-out weighted trade averages."""

    LEG_CHOICES = [
        ('ENTRY', 'Entry'),
        ('EXIT', 'Exit'),
    ]

    trade = models.ForeignKey(Trade, on_delete=models.CASCADE, related_name='executions')
    leg_type = models.CharField(max_length=10, choices=LEG_CHOICES)
    price = models.DecimalField(max_digits=16, decimal_places=6)
    lot_size = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    commission = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    executed_at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['executed_at', 'id']

    def __str__(self):
        return f"{self.leg_type} {self.lot_size} @ {self.price} (Trade #{self.trade_id})"


class TradeImage(models.Model):
    """Categorized multi-screenshot review gallery for a trade."""

    CATEGORY_CHOICES = [
        ('HTF_BIAS', 'HTF Bias'),
        ('ENTRY', 'Entry Trigger'),
        ('EXIT', 'Exit Result'),
        ('REVIEW', 'Post-Trade Review'),
    ]

    trade = models.ForeignKey(Trade, on_delete=models.CASCADE, related_name='images')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='ENTRY')
    image = models.ImageField(upload_to='trade_screenshots/')
    caption = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"TradeImage({self.category}, Trade #{self.trade_id})"


class TradeComment(models.Model):
    """Inline mentor feedback or post-trade review commentary."""

    trade = models.ForeignKey(Trade, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='trade_comments')
    author_label = models.CharField(max_length=80, blank=True)
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"Comment(Trade #{self.trade_id})"


class DailyJournalEntry(models.Model):
    """Structured pre-market prep and post-session review linked to calendar date."""

    MOOD_CHOICES = [
        ('CALM', 'Calm'),
        ('FOCUSED', 'Focused'),
        ('ANXIOUS', 'Anxious'),
        ('TILTED', 'Tilted'),
        ('FATIGUED', 'Fatigued'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='journal_entries')
    entry_date = models.DateField(db_index=True)
    pre_market_bias = models.TextField(blank=True)
    key_levels = models.TextField(blank=True)
    macro_notes = models.TextField(blank=True)
    end_of_day_review = models.TextField(blank=True)
    mood = models.CharField(max_length=20, choices=MOOD_CHOICES, blank=True)
    sleep_hours = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    discipline_score = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'entry_date'], name='uniq_user_journal_date'),
        ]
        ordering = ['-entry_date']

    def __str__(self):
        return f"Journal({self.user.username}, {self.entry_date})"


class ShareLink(models.Model):
    """Revocable read-only track record share link with privacy toggles."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='share_links')
    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='share_links',
    )
    title = models.CharField(max_length=120, default='Verified Track Record')
    token = models.CharField(max_length=64, unique=True, db_index=True)
    hide_dollar_amounts = models.BooleanField(default=True)
    show_r_multiples = models.BooleanField(default=True)
    show_trade_notes = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"ShareLink({self.title}, user={self.user.username})"


class EconomicEvent(models.Model):
    """High-impact macro calendar event for prop-firm news-window risk detection."""

    IMPACT_CHOICES = [
        ('HIGH', 'High'),
        ('MEDIUM', 'Medium'),
        ('LOW', 'Low'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='economic_events')
    title = models.CharField(max_length=160)
    currency = models.CharField(max_length=10, db_index=True)
    impact = models.CharField(max_length=10, choices=IMPACT_CHOICES, default='HIGH')
    event_time = models.DateTimeField(db_index=True)
    forecast = models.CharField(max_length=40, blank=True)
    previous = models.CharField(max_length=40, blank=True)
    actual = models.CharField(max_length=40, blank=True)
    buffer_minutes = models.PositiveSmallIntegerField(default=5)

    class Meta:
        ordering = ['event_time', 'id']

    def __str__(self):
        return f"{self.currency} {self.title} ({self.impact})"


class AlertNotification(models.Model):
    """In-app risk, target, and compliance alert log."""

    SEVERITY_CHOICES = [
        ('INFO', 'Info'),
        ('CAUTION', 'Caution'),
        ('CRITICAL', 'Critical'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default='INFO')
    title = models.CharField(max_length=140)
    message = models.TextField(max_length=500)
    dedupe_key = models.CharField(max_length=120, blank=True, db_index=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Alert({self.severity}, {self.title})"


class BrokerSyncKey(models.Model):
    """Hashed per-account webhook token for MT4/MT5 EA or external bot auto-sync."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sync_keys')
    account = models.ForeignKey(TradingAccount, on_delete=models.CASCADE, related_name='sync_keys')
    label = models.CharField(max_length=80)
    key_prefix = models.CharField(max_length=12, db_index=True)
    key_hash = models.CharField(max_length=64, unique=True, db_index=True)
    is_active = models.BooleanField(default=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"SyncKey({self.label}, {self.key_prefix}...)"


class UserSubscription(models.Model):
    """Env-gated SaaS subscription entitlement record for Stripe readiness."""

    PLAN_CHOICES = [
        ('FREE', 'Free'),
        ('STANDARD', 'Standard'),
        ('DESK', 'Desk'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='subscription')
    plan = models.CharField(max_length=20, choices=PLAN_CHOICES, default='FREE')
    status = models.CharField(max_length=20, default='active')
    stripe_customer_id = models.CharField(max_length=100, blank=True)
    stripe_subscription_id = models.CharField(max_length=100, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Subscription({self.user.username}, {self.plan}/{self.status})"


# ─── FX Replay Backtesting Models (strictly isolated from live Trade / PropRiskGuard) ───


class BacktestDataset(models.Model):
    PROVIDER_CHOICES = [
        ('TWELVE_DATA', 'Twelve Data'),
        ('BINANCE', 'Binance Public'),
        ('CSV', 'Uploaded CSV'),
        ('ARCHIVE', 'Local Parquet Archive'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='backtest_datasets')
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, default='TWELVE_DATA')
    symbol = models.CharField(max_length=32, db_index=True)
    timeframe = models.CharField(max_length=12, default='15min')
    label = models.CharField(max_length=120, blank=True)
    start_time = models.BigIntegerField(null=True, blank=True)
    end_time = models.BigIntegerField(null=True, blank=True)
    candles_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'symbol', 'timeframe'], name='idx_bt_ds_user_sym_tf'),
        ]

    def __str__(self):
        return f"BacktestDataset({self.symbol}, {self.timeframe}, {self.provider})"


class BacktestCandle(models.Model):
    dataset = models.ForeignKey(BacktestDataset, on_delete=models.CASCADE, related_name='candles')
    time = models.BigIntegerField()  # UNIX timestamp seconds UTC
    open = models.DecimalField(max_digits=16, decimal_places=6)
    high = models.DecimalField(max_digits=16, decimal_places=6)
    low = models.DecimalField(max_digits=16, decimal_places=6)
    close = models.DecimalField(max_digits=16, decimal_places=6)
    volume = models.DecimalField(max_digits=20, decimal_places=4, default=Decimal('0.0000'))

    class Meta:
        ordering = ['time']
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'time'], name='uniq_bt_candle_ds_time'),
        ]
        indexes = [
            models.Index(fields=['dataset', 'time'], name='idx_bt_candle_ds_time'),
        ]


class BacktestSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='backtest_sessions')
    dataset = models.ForeignKey(BacktestDataset, on_delete=models.PROTECT, related_name='sessions')
    name = models.CharField(max_length=120)
    symbol = models.CharField(max_length=32)
    base_timeframe = models.CharField(max_length=12, default='15min')
    starting_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('100000.00'))
    current_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('100000.00'))
    commission_per_lot = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    spread_pips = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))
    quote_to_account_rate = models.DecimalField(max_digits=16, decimal_places=6, default=Decimal('1.000000'))
    contract_size_override = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    cursor_index = models.PositiveIntegerField(default=50)
    current_time = models.BigIntegerField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"BacktestSession({self.name}, {self.symbol})"


class BacktestOrder(models.Model):
    SIDE_CHOICES = [('BUY', 'Buy'), ('SELL', 'Sell')]
    TYPE_CHOICES = [('MARKET', 'Market'), ('LIMIT', 'Limit'), ('STOP', 'Stop')]
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('OPEN', 'Open'),
        ('CLOSED', 'Closed'),
        ('CANCELLED', 'Cancelled'),
    ]

    session = models.ForeignKey(BacktestSession, on_delete=models.CASCADE, related_name='orders')
    side = models.CharField(max_length=4, choices=SIDE_CHOICES)
    order_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='MARKET')
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='OPEN', db_index=True)
    lot_size = models.DecimalField(max_digits=12, decimal_places=4)
    initial_lot_size = models.DecimalField(max_digits=12, decimal_places=4)
    entry_price = models.DecimalField(max_digits=16, decimal_places=6)
    stop_loss = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    take_profit = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    exit_price = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    opened_at_time = models.BigIntegerField(null=True, blank=True)
    closed_at_time = models.BigIntegerField(null=True, blank=True)
    commission_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    realized_pnl = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))
    close_reason = models.CharField(max_length=24, blank=True)
    risk_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))
    realized_r = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    notes = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"BacktestOrder({self.side} {self.order_type} {self.lot_size} @ {self.entry_price}, {self.status})"


class BacktestTrade(models.Model):
    OUTCOME_CHOICES = [('WIN', 'Win'), ('LOSS', 'Loss'), ('BE', 'Break Even')]

    session = models.ForeignKey(BacktestSession, on_delete=models.CASCADE, related_name='trades')
    order = models.ForeignKey(BacktestOrder, on_delete=models.SET_NULL, null=True, blank=True, related_name='closures')
    symbol = models.CharField(max_length=32)
    side = models.CharField(max_length=4, choices=BacktestOrder.SIDE_CHOICES)
    lot_size = models.DecimalField(max_digits=12, decimal_places=4)
    entry_price = models.DecimalField(max_digits=16, decimal_places=6)
    exit_price = models.DecimalField(max_digits=16, decimal_places=6)
    stop_loss = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    take_profit = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    opened_at_time = models.BigIntegerField()
    closed_at_time = models.BigIntegerField()
    pips = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    commission = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    profit_loss = models.DecimalField(max_digits=14, decimal_places=2)
    realized_r = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    close_reason = models.CharField(max_length=24, default='MANUAL')
    outcome = models.CharField(max_length=6, choices=OUTCOME_CHOICES, default='BE')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['closed_at_time', 'id']

    def __str__(self):
        return f"BacktestTrade({self.symbol} {self.side} {self.profit_loss})"
