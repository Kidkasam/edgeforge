from rest_framework import serializers

from .serializers import TradeSerializer


class MessageResponseSerializer(serializers.Serializer):
    message = serializers.CharField()


class LoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)


class AuthSessionResponseSerializer(serializers.Serializer):
    message = serializers.CharField(required=False)
    access = serializers.CharField()
    username = serializers.CharField()


class RefreshResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    username = serializers.CharField()


class VerifyResetCodeResponseSerializer(serializers.Serializer):
    valid = serializers.BooleanField()
    username = serializers.CharField()
    email = serializers.EmailField()


class UserProfileStatsSerializer(serializers.Serializer):
    total_trades = serializers.IntegerField()
    total_accounts = serializers.IntegerField()
    total_strategies = serializers.IntegerField()
    lifetime_pnl = serializers.FloatField()
    win_rate = serializers.FloatField()


class UserProfileResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()
    date_joined = serializers.DateTimeField()
    last_login = serializers.DateTimeField(allow_null=True)
    email_verified = serializers.BooleanField()
    display_name = serializers.CharField(allow_blank=True)
    timezone = serializers.CharField()
    preferred_currency = serializers.CharField()
    default_session = serializers.CharField()
    default_risk_pct = serializers.FloatField()
    bio = serializers.CharField(allow_blank=True)
    updated_at = serializers.DateTimeField()
    stats = UserProfileStatsSerializer()


class StreakSerializer(serializers.Serializer):
    type = serializers.CharField()
    count = serializers.IntegerField()


class OverviewResponseSerializer(serializers.Serializer):
    total_pnl = serializers.FloatField()
    total_pips = serializers.FloatField()
    win_rate = serializers.FloatField()
    win_loss_record = serializers.CharField()
    wins = serializers.IntegerField()
    losses = serializers.IntegerField()
    be = serializers.IntegerField()
    avg_win = serializers.FloatField()
    avg_loss = serializers.FloatField()
    avg_rr = serializers.FloatField()
    profit_factor = serializers.FloatField()
    total_trades = serializers.IntegerField()
    best_trade = serializers.FloatField()
    worst_trade = serializers.FloatField()
    avg_hold_minutes = serializers.FloatField(required=False, default=0.0)
    streak = StreakSerializer()


class SessionBreakdownItemSerializer(serializers.Serializer):
    session = serializers.CharField()
    trades = serializers.IntegerField()
    total_pnl = serializers.FloatField()
    win_rate = serializers.FloatField()


class MonthlyPnlItemSerializer(serializers.Serializer):
    month = serializers.CharField()
    total_pnl = serializers.FloatField()


class PairLeaderboardItemSerializer(serializers.Serializer):
    pair = serializers.CharField()
    pnl = serializers.FloatField()
    trades = serializers.IntegerField()
    wins = serializers.IntegerField()
    losses = serializers.IntegerField()


class StatisticsResponseSerializer(serializers.Serializer):
    session_breakdown = SessionBreakdownItemSerializer(many=True)
    monthly_pnl = MonthlyPnlItemSerializer(many=True)
    pair_leaderboard = PairLeaderboardItemSerializer(many=True)


class EquityMonthlyPointSerializer(serializers.Serializer):
    month = serializers.CharField()
    label = serializers.CharField()
    pnl = serializers.FloatField()
    equity = serializers.FloatField()


class EquityPerTradePointSerializer(serializers.Serializer):
    index = serializers.IntegerField()
    label = serializers.CharField()
    date = serializers.CharField()
    pair = serializers.CharField()
    buy_sell = serializers.CharField()
    session = serializers.CharField(allow_blank=True)
    outcome = serializers.CharField()
    pnl = serializers.FloatField()
    equity = serializers.FloatField()


class EquityCurveResponseSerializer(serializers.Serializer):
    timeframe = serializers.CharField()
    monthly = EquityMonthlyPointSerializer(many=True)
    per_trade = EquityPerTradePointSerializer(many=True)


class RiskStatusResponseSerializer(serializers.Serializer):
    account_name = serializers.CharField()
    account_type = serializers.CharField()
    currency = serializers.CharField()
    drawdown_mode = serializers.CharField()
    timezone = serializers.CharField()
    rollover_hour = serializers.IntegerField()
    reference_date = serializers.CharField()
    starting_balance = serializers.FloatField()
    daily_loss_limit = serializers.FloatField()
    max_drawdown_limit = serializers.FloatField()
    profit_target = serializers.FloatField()
    today_pnl = serializers.FloatField()
    today_trades_count = serializers.IntegerField()
    daily_loss_used = serializers.FloatField()
    daily_loss_remaining = serializers.FloatField()
    daily_loss_percent = serializers.IntegerField()
    max_drawdown = serializers.FloatField()
    max_drawdown_remaining = serializers.FloatField()
    max_drawdown_percent = serializers.IntegerField()
    peak_equity = serializers.FloatField()
    current_equity = serializers.FloatField()
    profit_target_progress = serializers.IntegerField()
    profit_target_remaining = serializers.FloatField()
    is_daily_limit_breached = serializers.BooleanField()
    is_max_drawdown_breached = serializers.BooleanField()
    is_warning = serializers.BooleanField()
    compliance_status = serializers.CharField()


class SubAccountSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    account_type = serializers.CharField()
    daily_loss_limit = serializers.FloatField()
    max_drawdown_limit = serializers.FloatField()
    profit_target = serializers.FloatField()
    starting_balance = serializers.FloatField()
    drawdown_mode = serializers.CharField()
    trades_count = serializers.IntegerField()
    wins = serializers.IntegerField()
    losses = serializers.IntegerField()
    be = serializers.IntegerField()
    total_pnl = serializers.FloatField()
    total_pips = serializers.FloatField()
    win_rate = serializers.FloatField()
    profit_factor = serializers.FloatField()
    avg_win = serializers.FloatField()
    avg_loss = serializers.FloatField()
    avg_rr = serializers.FloatField()
    best_trade = serializers.FloatField()
    worst_trade = serializers.FloatField()


class AccountBucketSerializer(serializers.Serializer):
    account_type = serializers.CharField()
    label = serializers.CharField()
    trades_count = serializers.IntegerField()
    wins = serializers.IntegerField()
    losses = serializers.IntegerField()
    be = serializers.IntegerField()
    total_pnl = serializers.FloatField()
    total_pips = serializers.FloatField()
    win_rate = serializers.FloatField()
    profit_factor = serializers.FloatField()
    avg_win = serializers.FloatField()
    avg_loss = serializers.FloatField()
    avg_rr = serializers.FloatField()
    best_trade = serializers.FloatField()
    worst_trade = serializers.FloatField()
    account_names = serializers.ListField(child=serializers.CharField(), required=False)
    sub_accounts = SubAccountSummarySerializer(many=True, required=False)


class AccountsSummaryResponseSerializer(serializers.Serializer):
    individual = AccountBucketSerializer(many=True)
    combined = AccountBucketSerializer()
    summary = AccountBucketSerializer(many=True)


class CalendarDaySummarySerializer(serializers.Serializer):
    pnl = serializers.FloatField()
    pips = serializers.FloatField()
    wins = serializers.IntegerField()
    losses = serializers.IntegerField()
    be = serializers.IntegerField()
    trades_count = serializers.IntegerField()


class CalendarSummaryResponseSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    grid_start = serializers.CharField()
    grid_end = serializers.CharField()
    days = serializers.DictField(child=CalendarDaySummarySerializer())
    trades = TradeSerializer(many=True)


class DashboardBootstrapResponseSerializer(serializers.Serializer):
    overview = OverviewResponseSerializer()
    statistics = StatisticsResponseSerializer()
    equity_curve = EquityCurveResponseSerializer()
    accounts_summary = AccountsSummaryResponseSerializer()
    risk_status = RiskStatusResponseSerializer()
    recent_trades = TradeSerializer(many=True)


class BulkDeleteRequestSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class BulkDeleteResponseSerializer(serializers.Serializer):
    deleted_count = serializers.IntegerField()
    message = serializers.CharField()
