from typing import Optional
from django.core.exceptions import PermissionDenied
from django.db import transaction
from ..models import Trade, TradingAccount, UserProfile


def ensure_user_defaults(user) -> tuple[UserProfile, TradingAccount]:
    """Guarantee that a user always has a UserProfile and at least one TradingAccount."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    default_account = TradingAccount.objects.filter(user=user).order_by('id').first()
    if default_account is None:
        default_account, _ = TradingAccount.objects.get_or_create(
            user=user,
            account_type='PROP_FIRM',
            name='Primary Account',
            defaults={'firm_or_broker': 'Primary Account'},
        )
    return profile, default_account


def resolve_or_create_account(
    *,
    user,
    account: Optional[TradingAccount] = None,
    account_type: Optional[str] = None,
    account_name: Optional[str] = None,
) -> TradingAccount:
    """Resolve an existing TradingAccount for the user or auto-provision one."""
    if account is not None and account.user_id == user.id:
        return account

    resolved_type = (account_type or 'PROP_FIRM').strip() or 'PROP_FIRM'
    resolved_name = (account_name or '').strip() or 'Primary Account'

    existing = TradingAccount.objects.filter(
        user=user,
        account_type=resolved_type,
        name__iexact=resolved_name,
    ).first()
    if existing:
        return existing

    account_obj, _ = TradingAccount.objects.get_or_create(
        user=user,
        account_type=resolved_type,
        name=resolved_name,
        defaults={'firm_or_broker': resolved_name if resolved_type == 'PROP_FIRM' else ''},
    )
    return account_obj


@transaction.atomic
def create_trade_for_user(user, serializer) -> Trade:
    """Persist a new trade and ensure it is linked to a non-null TradingAccount."""
    validated = dict(serializer.validated_data)
    account_type = validated.pop('account_type', None)
    account_name = validated.pop('account_name', None)
    serializer.validated_data.pop('account_type', None)
    serializer.validated_data.pop('account_name', None)

    account = resolve_or_create_account(
        user=user,
        account=validated.get('account'),
        account_type=account_type,
        account_name=account_name,
    )
    trade = serializer.save(user=user, account=account)
    _emit_alerts_safe(user, account.id)
    return trade


def _emit_alerts_safe(user, account_id: int) -> None:
    try:
        from ..selectors.analytics import get_prop_risk_status
        from .notifications import evaluate_and_emit_risk_alerts

        risk = get_prop_risk_status(user, account_id=account_id)
        evaluate_and_emit_risk_alerts(user, risk)
    except Exception:
        return


@transaction.atomic
def update_trade_for_user(user, serializer) -> Trade:
    """Update an existing trade and keep its normalized TradingAccount link synchronized."""
    validated = dict(serializer.validated_data)
    instance = serializer.instance

    has_type_or_name = 'account_type' in validated or 'account_name' in validated
    account_type = validated.pop('account_type', instance.account.account_type)
    account_name = validated.pop('account_name', instance.account.name)
    serializer.validated_data.pop('account_type', None)
    serializer.validated_data.pop('account_name', None)

    account = validated.get('account')
    if account is not None and account.user_id != user.id:
        raise PermissionDenied("You do not own this trading account.")
    if account is None and has_type_or_name:
        account = resolve_or_create_account(
            user=user,
            account_type=account_type,
            account_name=account_name,
        )
    elif account is None:
        account = instance.account or resolve_or_create_account(user=user)

    trade = serializer.save(account=account)
    _emit_alerts_safe(user, account.id)
    return trade
