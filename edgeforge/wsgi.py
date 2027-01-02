"""WSGI config for edgeforge project."""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edgeforge.settings')

application = get_wsgi_application()

logger = logging.getLogger(__name__)


def _repair_partial_token_blacklist(connection):
    """Repair an aborted non-transactional token_blacklist.0001_initial on MySQL/TiDB without touching user/trade data."""
    if connection.vendor != 'mysql':
        return
    with connection.cursor() as cursor:
        tables = set(connection.introspection.table_names(cursor))
        if 'token_blacklist_blacklistedtoken' not in tables:
            return
        blk_cols = {col.name for col in connection.introspection.get_table_description(cursor, 'token_blacklist_blacklistedtoken')}
        if 'token_id' in blk_cols:
            return

        cursor.execute("SELECT COUNT(*) FROM token_blacklist_blacklistedtoken")
        if cursor.fetchone()[0] != 0:
            logger.error("token_blacklist_blacklistedtoken lacks token_id but is non-empty; refusing automatic repair.")
            return

        if 'token_blacklist_outstandingtoken' not in tables:
            logger.warning("Dropping empty partial token_blacklist_blacklistedtoken stub so 0001_initial can run cleanly.")
            cursor.execute("DROP TABLE token_blacklist_blacklistedtoken")
            return

        cursor.execute("SELECT COUNT(*) FROM token_blacklist_outstandingtoken")
        out_count = cursor.fetchone()[0]
        if out_count == 0:
            logger.warning("Dropping empty partial token_blacklist tables so 0001_initial..0013 can run cleanly.")
            cursor.execute("DROP TABLE token_blacklist_blacklistedtoken")
            cursor.execute("DROP TABLE token_blacklist_outstandingtoken")
            return

        cursor.execute(
            "SELECT COLUMN_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_NAME = 'token_blacklist_outstandingtoken' "
            "AND COLUMN_NAME = 'id'"
        )
        row = cursor.fetchone()
        col_type = (row[0] if row else 'bigint').strip()
        if not col_type.replace(' ', '').replace('(', '').replace(')', '').isalnum():
            raise ValueError(f"Unexpected COLUMN_TYPE for outstandingtoken.id: {col_type!r}")

        logger.warning(
            "Recreating empty partial token_blacklist_blacklistedtoken stub with token_id (%s) while keeping %d outstanding token(s).",
            col_type,
            out_count,
        )
        cursor.execute("DROP TABLE token_blacklist_blacklistedtoken")
        cursor.execute(
            f"CREATE TABLE token_blacklist_blacklistedtoken ("
            f"`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, "
            f"`blacklisted_at` datetime(6) NOT NULL, "
            f"`token_id` {col_type} NOT NULL UNIQUE, "
            f"CONSTRAINT `tb_blacklisted_token_id_fk` FOREIGN KEY (`token_id`) "
            f"REFERENCES `token_blacklist_outstandingtoken` (`id`)"
            f")"
        )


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
            if ('token_blacklist', '0001_initial') not in executor.loader.applied_migrations:
                _repair_partial_token_blacklist(connection)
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
