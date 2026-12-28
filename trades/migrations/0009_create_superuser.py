from django.db import migrations


class Migration(migrations.Migration):
    """Historical no-op placeholder; superuser provisioning moved to `bootstrap_admin` command."""

    dependencies = [
        ('trades', '0008_alter_emailverification_token'),
    ]

    operations = [
        migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop),
    ]