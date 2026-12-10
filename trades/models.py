import uuid
from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from .services.pnl import calculate_trade_metrics


class Strategy(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='strategies')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.user.username})"

    class Meta:
        verbose_name_plural = "Strategies"


class EmailVerification(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='email_verification')
    token = models.CharField(max_length=64, unique=True, default=uuid.uuid4)
    created_at = models.DateTimeField(auto_now_add=True)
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
    timezone = models.CharField(max_length=64, default='UTC')
    preferred_currency = models.CharField(max_length=10, choices=CURRENCY_CHOICES, default='USD')
    default_session = models.CharField(max_length=10, choices=SESSION_CHOICES, default='NY')
    default_risk_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('1.00'))
    bio = models.TextField(max_length=500, blank=True)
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
        on_delete=models.SET_NULL,
        related_name='trades',
        null=True,
        blank=True,
    )
    account_type = models.CharField(max_length=20, choices=ACCOUNT_TYPE_CHOICES, default='PROP_FIRM', db_index=True)
    account_name = models.CharField(max_length=100, blank=True, default='Primary Account')
    market_pair = models.CharField(max_length=15, db_index=True)
    buy_sell = models.CharField(max_length=4, choices=BUY_SELL_CHOICES)
    entry_price = models.FloatField()
    exit_price = models.FloatField()
    stop_loss = models.FloatField()
    take_profit = models.FloatField()
    lot_size = models.FloatField(validators=[MinValueValidator(0.01)])
    trading_session = models.CharField(max_length=10, choices=SESSION_CHOICES, blank=True)
    trade_date = models.DateField(db_index=True)
    reflection = models.TextField(blank=True)
    strategies = models.ManyToManyField(Strategy, related_name='trades', blank=True)
    screenshot = models.ImageField(upload_to='trade_screenshots/', blank=True, null=True)

    commission = models.FloatField(default=0.0)
    swap_fees = models.FloatField(default=0.0)

    pips = models.FloatField(default=0.0, editable=False)
    profit_loss = models.FloatField(default=0.0, editable=False)
    risk_reward = models.FloatField(default=0.0, editable=False)
    risk_amount = models.FloatField(default=0.0, editable=False)
    is_winner = models.BooleanField(default=False, editable=False)
    outcome = models.CharField(max_length=10, choices=OUTCOME_CHOICES, editable=False, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'trade_date']),
            models.Index(fields=['user', 'account_type', 'account_name']),
        ]

    def __str__(self):
        return f"{self.market_pair} ({self.buy_sell}) - {self.trade_date}"

    def save(self, *args, **kwargs):
        if self.account is not None:
            self.account_type = self.account.account_type
            self.account_name = self.account.name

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
        )
        self.pips = metrics.pips
        self.profit_loss = metrics.profit_loss
        self.risk_reward = metrics.risk_reward
        self.risk_amount = metrics.risk_amount
        self.is_winner = metrics.is_winner
        self.outcome = metrics.outcome

        super().save(*args, **kwargs)
