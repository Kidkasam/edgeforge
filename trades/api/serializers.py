from decimal import Decimal
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from ..models import Strategy, Trade, TradingAccount, UserProfile


class UserRegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def validate_username(self, value):
        cleaned = value.strip()
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("Username already exists.")
        return cleaned

    def validate_email(self, value):
        cleaned = value.strip().lower()
        if User.objects.filter(email__iexact=cleaned).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return cleaned

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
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


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)


class VerifyResetCodeSerializer(serializers.Serializer):
    token = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    code = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        has_token = bool((attrs.get('token') or '').strip())
        has_otp = bool((attrs.get('email') or '').strip() and (attrs.get('code') or '').strip())
        if not has_token and not has_otp:
            raise serializers.ValidationError("Provide either a reset token or both email and 6-digit code.")
        return attrs


class ResetPasswordSerializer(VerifyResetCodeSerializer):
    new_password = serializers.CharField(write_only=True, min_length=8)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, required=True)
    new_password = serializers.CharField(write_only=True, min_length=8, required=True)


class UserProfileUpdateSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    timezone = serializers.CharField(max_length=64, required=False)
    preferred_currency = serializers.ChoiceField(choices=UserProfile.CURRENCY_CHOICES, required=False)
    default_session = serializers.ChoiceField(choices=UserProfile.SESSION_CHOICES, required=False)
    default_risk_pct = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal('0.01'),
        max_value=Decimal('100.00'),
        required=False,
    )
    bio = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate_email(self, value):
        cleaned = value.strip().lower()
        user = self.context.get('user')
        qs = User.objects.filter(email__iexact=cleaned)
        if user is not None:
            qs = qs.exclude(pk=user.pk)
        if qs.exists():
            raise serializers.ValidationError("This email address is already in use.")
        return cleaned


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, required=True)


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

    def validate(self, attrs):
        for price_field in ('entry_price', 'exit_price', 'stop_loss', 'take_profit', 'lot_size'):
            if price_field in attrs and attrs[price_field] is not None and attrs[price_field] <= 0:
                raise serializers.ValidationError({price_field: f"{price_field.replace('_', ' ').title()} must be greater than zero."})
        return attrs


class StrategySerializer(serializers.ModelSerializer):
    class Meta:
        model = Strategy
        fields = '__all__'
        read_only_fields = ['user']
