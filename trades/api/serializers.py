from django.contrib.auth.models import User
from rest_framework import serializers

from ..models import Strategy, Trade, TradingAccount


class UserRegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Username already exists")
        return value

    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email already exists")
        return value

    def create(self, validated_data):
        user = User(
            username=validated_data['username'],
            email=validated_data['email'],
            is_active=True,
        )
        user.set_password(validated_data['password'])
        user.save()
        return user


class TradingAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradingAccount
        fields = [
            'id', 'name', 'account_type', 'firm_or_broker', 'currency',
            'starting_balance', 'daily_loss_limit', 'max_drawdown_limit',
            'drawdown_mode', 'profit_target', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class TradeSerializer(serializers.ModelSerializer):
    account_id = serializers.PrimaryKeyRelatedField(
        source='account',
        queryset=TradingAccount.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Trade
        fields = [
            'id', 'user', 'account_id', 'account_type', 'account_name',
            'market_pair', 'buy_sell', 'entry_price', 'exit_price',
            'stop_loss', 'take_profit', 'lot_size', 'trading_session',
            'trade_date', 'reflection', 'strategies', 'commission', 'swap_fees',
            'pips', 'profit_loss', 'risk_reward', 'risk_amount', 'is_winner', 'outcome',
            'screenshot', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'pips', 'profit_loss', 'risk_reward', 'risk_amount',
            'is_winner', 'outcome', 'user', 'created_at', 'updated_at',
        ]

    def validate_account_id(self, account):
        request = self.context.get('request')
        if account is not None and request and account.user_id != request.user.id:
            raise serializers.ValidationError("You do not own this trading account.")
        return account


class StrategySerializer(serializers.ModelSerializer):
    class Meta:
        model = Strategy
        fields = '__all__'
        read_only_fields = ['user']
