from django.conf import settings
from django.db import migrations


def ensure_defaults_and_link_orphans(apps, schema_editor):
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)
    UserProfile = apps.get_model('trades', 'UserProfile')
    TradingAccount = apps.get_model('trades', 'TradingAccount')
    Trade = apps.get_model('trades', 'Trade')

    for user in User.objects.all().iterator(chunk_size=200):
        UserProfile.objects.get_or_create(user_id=user.pk)
        default_acct = TradingAccount.objects.filter(user_id=user.pk).order_by('id').first()
        if default_acct is None:
            default_acct = TradingAccount.objects.create(
                user_id=user.pk,
                account_type='PROP_FIRM',
                name='Primary Account',
                firm_or_broker='Primary Account',
            )
        Trade.objects.filter(user_id=user.pk, account__isnull=True).update(account=default_acct)


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ('trades', '0014_normalize_trade_decimals_timezone_fk'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(ensure_defaults_and_link_orphans, migrations.RunPython.noop),
    ]
