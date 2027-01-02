"""WSGI config for edgeforge project."""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edgeforge.settings')

application = get_wsgi_application()

logger = logging.getLogger(__name__)


def _run_boot_migrations():
    from django.core.management import call_command
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    if not executor.migration_plan(targets):
        return

    acquired_lock = False
    is_mysql = connection.vendor == 'mysql'
    try:
        if is_mysql:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT GET_LOCK('edgeforge_boot_migrate', 20)")
                    row = cursor.fetchone()
                    acquired_lock = bool(row and row[0] == 1)
            except Exception:
                # Some MySQL-compatible engines (e.g., TiDB Serverless) do not support GET_LOCK.
                acquired_lock = False

        # Re-check after acquiring lock in case another worker just finished migrating
        executor = MigrationExecutor(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if plan:
            logger.info("Applying %d pending migration(s).", len(plan))
            # Apply trades migrations first so an unrelated app table conflict cannot block app schema updates.
            call_command('migrate', 'trades', interactive=False, fake_initial=True)
            call_command('migrate', interactive=False, fake_initial=True)
    finally:
        if is_mysql and acquired_lock:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT RELEASE_LOCK('edgeforge_boot_migrate')")
            except Exception:
                pass


try:
    _run_boot_migrations()
except Exception as exc:
    logger.exception("Auto-migration failed during WSGI startup: %s", exc)
