import io
import os
from decimal import Decimal
from zoneinfo import available_timezones

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

from ..models import (
    AlertNotification,
    BrokerSyncKey,
    DailyJournalEntry,
    EconomicEvent,
    ImportBatch,
    MistakeTag,
    ShareLink,
    Strategy,
    Trade,
    TradeComment,
    TradeExecution,
    TradeImage,
    TradingAccount,
    UserProfile,
    UserSubscription,
)
from ..services.notifications import _is_safe_webhook_url
from ..services.pnl import requires_quote_conversion

MAX_SCREENSHOT_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}
ALLOWED_IMAGE_CONTENT_TYPES = {'image/jpeg', 'image/png', 'image/webp'}
_FORMAT_TO_META = {
    'JPEG': ('.jpg', 'image/jpeg'),
    'PNG': ('.png', 'image/png'),
    'WEBP': ('.webp', 'image/webp'),
}
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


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
    alert_webhook_url = serializers.URLField(max_length=300, required=False, allow_blank=True)

    def validate_alert_webhook_url(self, value):
        cleaned = (value or '').strip()
        if cleaned and not _is_safe_webhook_url(cleaned):
            raise serializers.ValidationError(
                "Webhook URL must use HTTPS on port 443 and resolve strictly to public IP addresses."
            )
        return cleaned

    def validate_email(self, value):
        cleaned = value.strip().lower()
        user = self.context.get('user')
        qs = User.objects.filter(email__iexact=cleaned)
        if user is not None:
            qs = qs.exclude(pk=user.pk)
        if qs.exists():
            raise serializers.ValidationError("This email address is already in use.")
        return cleaned

    def validate_timezone(self, value):
        cleaned = (value or '').strip()
        if cleaned not in available_timezones():
            raise serializers.ValidationError("Unsupported IANA timezone identifier.")
        return cleaned


class TradingAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradingAccount
        fields = [
            'id', 'name', 'account_type', 'firm_or_broker', 'currency',
            'starting_balance', 'daily_loss_limit', 'max_drawdown_limit',
            'drawdown_mode', 'profit_target', 'rollover_hour',
            'consistency_target_pct', 'min_trading_days', 'max_lot_size',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class MistakeTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = MistakeTag
        fields = ['id', 'name', 'category', 'description', 'severity', 'created_at']
        read_only_fields = ['id', 'created_at']


class TradeExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradeExecution
        fields = ['id', 'trade', 'leg_type', 'price', 'lot_size', 'commission', 'executed_at', 'note']
        read_only_fields = ['id', 'trade']

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Execution price must be greater than zero.")
        return value


class TradeImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradeImage
        fields = ['id', 'trade', 'category', 'image', 'caption', 'created_at']
        read_only_fields = ['id', 'trade', 'created_at']

    def validate_image(self, file):
        return _validate_image_upload(file)


class TradeCommentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradeComment
        fields = ['id', 'trade', 'author', 'author_label', 'body', 'created_at']
        read_only_fields = ['id', 'trade', 'author', 'created_at']


class DailyJournalEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyJournalEntry
        fields = [
            'id', 'entry_date', 'pre_market_bias', 'key_levels', 'macro_notes',
            'end_of_day_review', 'mood', 'sleep_hours', 'discipline_score',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class ImportBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportBatch
        fields = [
            'id', 'account', 'source_format', 'filename', 'status',
            'imported_count', 'duplicate_count', 'error_count', 'errors', 'created_at',
        ]
        read_only_fields = fields


class ShareLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShareLink
        fields = [
            'id', 'account', 'title', 'token', 'hide_dollar_amounts',
            'show_r_multiples', 'show_trade_notes', 'expires_at', 'is_active', 'created_at',
        ]
        read_only_fields = ['id', 'token', 'created_at']

    def validate_account(self, account):
        request = self.context.get('request')
        if account is not None and request and account.user_id != request.user.id:
            raise serializers.ValidationError("You do not own this trading account.")
        return account


class EconomicEventSerializer(serializers.ModelSerializer):
    is_global = serializers.SerializerMethodField()

    class Meta:
        model = EconomicEvent
        fields = [
            'id', 'title', 'currency', 'impact', 'event_time',
            'forecast', 'previous', 'actual', 'buffer_minutes', 'is_global',
        ]
        read_only_fields = ['id', 'is_global']

    def get_is_global(self, obj) -> bool:
        return obj.user_id is None


class AlertNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlertNotification
        fields = ['id', 'severity', 'title', 'message', 'is_read', 'created_at']
        read_only_fields = ['id', 'severity', 'title', 'message', 'created_at']


class BrokerSyncKeySerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source='account.name', read_only=True)

    class Meta:
        model = BrokerSyncKey
        fields = ['id', 'account', 'account_name', 'label', 'key_prefix', 'is_active', 'last_used_at', 'created_at']
        read_only_fields = ['id', 'account_name', 'key_prefix', 'last_used_at', 'created_at']

    def validate_account(self, account):
        request = self.context.get('request')
        if account is not None and request and account.user_id != request.user.id:
            raise serializers.ValidationError("You do not own this trading account.")
        return account


class UserSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSubscription
        fields = ['plan', 'status', 'updated_at']
        read_only_fields = fields


def _validate_image_upload(file):
    if file is None:
        return file
    if getattr(file, 'size', 0) > MAX_SCREENSHOT_BYTES:
        raise serializers.ValidationError("Screenshot file size must not exceed 5 MB.")

    content_type = getattr(file, 'content_type', None)
    if content_type and content_type.lower() not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise serializers.ValidationError("Only PNG, JPEG, or WebP images are permitted.")

    try:
        pos = file.tell()
        with Image.open(file) as img:
            img.verify()
            detected_format = img.format
        if detected_format not in ALLOWED_IMAGE_FORMATS:
            raise serializers.ValidationError("Unsupported image format. Allowed: JPEG, PNG, WEBP.")

        file.seek(pos)
        with Image.open(file) as img:
            if (img.width * img.height) > MAX_IMAGE_PIXELS:
                raise serializers.ValidationError("Image dimensions exceed maximum allowed pixel limit.")
            img.load()
            out_buf = io.BytesIO()
            if detected_format == 'JPEG':
                clean_img = img.convert('RGB') if img.mode not in ('RGB', 'L') else img
                clean_img.save(out_buf, format='JPEG', quality=90)
            elif detected_format == 'PNG':
                clean_img = img.copy()
                clean_img.save(out_buf, format='PNG')
            else:
                clean_img = img.copy()
                clean_img.save(out_buf, format='WEBP', quality=90)

        sanitized_bytes = out_buf.getvalue()
        if len(sanitized_bytes) > MAX_SCREENSHOT_BYTES:
            raise serializers.ValidationError("Screenshot file size must not exceed 5 MB.")

        ext, mime = _FORMAT_TO_META[detected_format]
        orig_stem = os.path.splitext(os.path.basename(getattr(file, 'name', '') or 'upload'))[0] or 'upload'
        safe_stem = ''.join(ch for ch in orig_stem if ch.isalnum() or ch in ('-', '_'))[:60] or 'upload'
        return SimpleUploadedFile(f'{safe_stem}{ext}', sanitized_bytes, content_type=mime)
    except serializers.ValidationError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise serializers.ValidationError("Uploaded file is not a valid image.") from exc


class TradeSerializer(serializers.ModelSerializer):
    account_id = serializers.PrimaryKeyRelatedField(
        source='account',
        queryset=TradingAccount.objects.all(),
        required=False,
        allow_null=True,
    )
    account_type = serializers.ChoiceField(
        choices=TradingAccount.ACCOUNT_TYPE_CHOICES,
        required=False,
        default='PROP_FIRM',
    )
    account_name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=100,
        default='',
    )
    executions = TradeExecutionSerializer(many=True, read_only=True)
    images = TradeImageSerializer(many=True, read_only=True)
    comments = TradeCommentSerializer(many=True, read_only=True)

    class Meta:
        model = Trade
        fields = [
            'id', 'user', 'account_id', 'account_type', 'account_name',
            'market_pair', 'buy_sell', 'entry_price', 'exit_price',
            'stop_loss', 'take_profit', 'lot_size',
            'contract_size', 'quote_to_account_rate', 'manual_pnl_override', 'allow_trailed_sl',
            'trading_session', 'trade_date', 'executed_at', 'closed_at',
            'mae_price', 'mfe_price', 'mae_pips', 'mfe_pips', 'realized_r',
            'hold_duration_minutes', 'reflection',
            'strategies', 'mistakes', 'rule_checks', 'adherence_score',
            'ohlc_data', 'import_batch', 'external_ticket', 'is_sample',
            'commission', 'swap_fees',
            'pips', 'profit_loss', 'risk_reward', 'risk_amount', 'is_winner', 'outcome',
            'screenshot', 'executions', 'images', 'comments',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'pips', 'profit_loss', 'risk_reward', 'risk_amount',
            'mae_pips', 'mfe_pips', 'realized_r', 'hold_duration_minutes', 'adherence_score',
            'import_batch', 'is_sample', 'is_winner', 'outcome', 'user',
            'executions', 'images', 'comments', 'created_at', 'updated_at',
        ]

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if getattr(instance, 'account_id', None) and instance.account is not None:
            ret['account_type'] = instance.account.account_type
            ret['account_name'] = instance.account.name
        return ret

    def validate_account_id(self, account):
        request = self.context.get('request')
        if account is not None and request and account.user_id != request.user.id:
            raise serializers.ValidationError("You do not own this trading account.")
        return account

    def validate_strategies(self, strategies):
        request = self.context.get('request')
        if strategies and request and any(s.user_id != request.user.id for s in strategies):
            raise serializers.ValidationError("One or more strategies do not belong to your account.")
        return strategies

    def validate_mistakes(self, mistakes):
        request = self.context.get('request')
        if mistakes and request and any(m.user_id != request.user.id for m in mistakes):
            raise serializers.ValidationError("One or more mistake tags do not belong to your account.")
        return mistakes

    def validate_screenshot(self, file):
        return _validate_image_upload(file)

    def validate(self, attrs):
        instance = self.instance

        for price_field in ('entry_price', 'exit_price', 'stop_loss', 'take_profit', 'lot_size'):
            if price_field in attrs and attrs[price_field] is not None and attrs[price_field] <= 0:
                raise serializers.ValidationError({
                    price_field: f"{price_field.replace('_', ' ').title()} must be greater than zero."
                })

        for positive_opt in ('contract_size', 'quote_to_account_rate'):
            if positive_opt in attrs and attrs[positive_opt] is not None and attrs[positive_opt] <= 0:
                raise serializers.ValidationError({
                    positive_opt: f"{positive_opt.replace('_', ' ').title()} must be greater than zero."
                })

        buy_sell = attrs.get('buy_sell', instance.buy_sell if instance else None)
        entry = attrs.get('entry_price', instance.entry_price if instance else None)
        sl = attrs.get('stop_loss', instance.stop_loss if instance else None)
        tp = attrs.get('take_profit', instance.take_profit if instance else None)
        allow_trailed = attrs.get('allow_trailed_sl', instance.allow_trailed_sl if instance else False)

        if buy_sell and entry is not None and sl is not None and tp is not None:
            if buy_sell == 'BUY':
                if not allow_trailed and sl >= entry:
                    raise serializers.ValidationError({
                        'stop_loss': 'Stop loss must be below entry price for a BUY trade (or enable Trailed SL).'
                    })
                if tp <= entry:
                    raise serializers.ValidationError({
                        'take_profit': 'Take profit must be above entry price for a BUY trade.'
                    })
            elif buy_sell == 'SELL':
                if not allow_trailed and sl <= entry:
                    raise serializers.ValidationError({
                        'stop_loss': 'Stop loss must be above entry price for a SELL trade (or enable Trailed SL).'
                    })
                if tp >= entry:
                    raise serializers.ValidationError({
                        'take_profit': 'Take profit must be below entry price for a SELL trade.'
                    })

        market_pair = attrs.get('market_pair', instance.market_pair if instance else '')
        account = attrs.get('account', instance.account if instance else None)
        account_currency = account.currency if account is not None else 'USD'
        quote_rate = attrs.get('quote_to_account_rate', instance.quote_to_account_rate if instance else None)
        manual_override = attrs.get('manual_pnl_override', instance.manual_pnl_override if instance else None)

        pricing_touched = instance is None or any(
            k in attrs for k in ('market_pair', 'entry_price', 'exit_price', 'lot_size', 'quote_to_account_rate', 'manual_pnl_override')
        )
        if pricing_touched and market_pair and requires_quote_conversion(market_pair, account_currency):
            if quote_rate is None and manual_override is None:
                raise serializers.ValidationError({
                    'quote_to_account_rate': (
                        f"Cross pair {market_pair} requires quote_to_account_rate or manual_pnl_override "
                        f"for accurate {account_currency} conversion."
                    )
                })

        return attrs


class StrategySerializer(serializers.ModelSerializer):
    class Meta:
        model = Strategy
        fields = [
            'id', 'user', 'name', 'description', 'category',
            'market_conditions', 'rules', 'reference_image', 'created_at',
        ]
        read_only_fields = ['id', 'user', 'created_at']

    def validate_rules(self, value):
        if value is None:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("Rules must be a list of checklist strings.")
        return [str(item).strip() for item in value if str(item).strip()][:30]

    def validate_reference_image(self, file):
        return _validate_image_upload(file)
