from typing import Optional
from django.db import transaction
from ..models import Trade, TradingAccount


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
    """Persist a new trade and ensure it is linked to a first-class TradingAccount."""
    validated = serializer.validated_data
    account = resolve_or_create_account(
        user=user,
        account=validated.get('account'),
        account_type=validated.get('account_type'),
        account_name=validated.get('account_name'),
    )
    return serializer.save(
        user=user,
        account=account,
        account_type=account.account_type,
        account_name=account.name,
    )


@transaction.atomic
def update_trade_for_user(user, serializer) -> Trade:
    """Update an existing trade and keep its TradingAccount link synchronized."""
    validated = serializer.validated_data
    instance = serializer.instance

    account = validated.get('account')
    if account is None and ('account_type' in validated or 'account_name' in validated):
        account = resolve_or_create_account(
            user=user,
            account_type=validated.get('account_type', instance.account_type),
            account_name=validated.get('account_name', instance.account_name),
        )
    elif account is None:
        account = instance.account or resolve_or_create_account(
            user=user,
            account_type=instance.account_type,
            account_name=instance.account_name,
        )

    return serializer.save(
        account=account,
        account_type=account.account_type,
        account_name=account.name,
    )
