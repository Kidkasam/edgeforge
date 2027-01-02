"""Non-destructive boot-time migration runner and secret-free schema readiness checks."""

import logging
import re

from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

logger = logging.getLogger(__name__)

_SAFE_COL_TYPE_RE = re.compile(r'^[a-zA-Z0-9_() ]{1,64}$')
_BOOT_STATE: dict = {
    'ran': False,
    'errors': [],
    'repair_action': 'none',
}


def _extract_db_code(exc: Exception):
    args = getattr(exc, 'args', ())
    if args and isinstance(args[0], int):
        return args[0]
    cause = getattr(exc, '__cause__', None)
    cause_args = getattr(cause, 'args', ()) if cause is not None else ()
    if cause_args and isinstance(cause_args[0], int):
        return cause_args[0]
    return None


def _record_error(step: str, exc: Exception) -> None:
    _BOOT_STATE['errors'].append({
        'step': step,
        'error_type': type(exc).__name__,
        'db_code': _extract_db_code(exc),
    })


def repair_partial_token_blacklist(conn=None) -> str:
    """Repair an aborted non-transactional token_blacklist.0001_initial on MySQL/TiDB without touching user/trade data."""
    conn = conn or connection
    if conn.vendor != 'mysql':
        return 'skipped_vendor'

    with conn.cursor() as cursor:
        tables = set(conn.introspection.table_names(cursor))
        if 'token_blacklist_blacklistedtoken' not in tables:
            return 'no_blacklisted_table'

        blk_cols = {
            col.name
            for col in conn.introspection.get_table_description(cursor, 'token_blacklist_blacklistedtoken')
        }
        if 'token_id' in blk_cols:
            return 'ok'

        cursor.execute("SELECT COUNT(*) FROM token_blacklist_blacklistedtoken")
        if cursor.fetchone()[0] != 0:
            logger.error("token_blacklist_blacklistedtoken lacks token_id but is non-empty; refusing automatic repair.")
            return 'refused_non_empty'

        if 'token_blacklist_outstandingtoken' not in tables:
            logger.warning("Dropping empty partial token_blacklist_blacklistedtoken stub so 0001_initial can run cleanly.")
            cursor.execute("DROP TABLE token_blacklist_blacklistedtoken")
            return 'dropped_empty_stub'

        cursor.execute("SELECT COUNT(*) FROM token_blacklist_outstandingtoken")
        out_count = cursor.fetchone()[0]
        if out_count == 0:
            logger.warning("Dropping empty partial token_blacklist tables so 0001_initial..0013 can run cleanly.")
            cursor.execute("DROP TABLE token_blacklist_blacklistedtoken")
            cursor.execute("DROP TABLE token_blacklist_outstandingtoken")
            return 'dropped_empty_pair'

        cursor.execute(
            "SELECT COLUMN_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_NAME = 'token_blacklist_outstandingtoken' "
            "AND COLUMN_NAME = 'id'"
        )
        row = cursor.fetchone()
        col_type = (row[0] if row else 'bigint').strip()
        if not _SAFE_COL_TYPE_RE.fullmatch(col_type):
            raise ValueError(f"Unexpected COLUMN_TYPE for outstandingtoken.id: {col_type!r}")

        logger.warning(
            "Recreating empty partial token_blacklist_blacklistedtoken stub with token_id (%s) while keeping %d outstanding token(s).",
            col_type,
            out_count,
        )
        cursor.execute("DROP TABLE token_blacklist_blacklistedtoken")
        try:
            cursor.execute(
                f"CREATE TABLE token_blacklist_blacklistedtoken ("
                f"`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, "
                f"`blacklisted_at` datetime(6) NOT NULL, "
                f"`token_id` {col_type} NOT NULL UNIQUE, "
                f"CONSTRAINT `tb_blacklisted_token_id_fk` FOREIGN KEY (`token_id`) "
                f"REFERENCES `token_blacklist_outstandingtoken` (`id`)"
                f")"
            )
        except Exception as fk_exc:
            logger.warning("FK constraint creation skipped during stub repair (%s); creating indexed column.", fk_exc)
            cursor.execute(
                f"CREATE TABLE token_blacklist_blacklistedtoken ("
                f"`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, "
                f"`blacklisted_at` datetime(6) NOT NULL, "
                f"`token_id` {col_type} NOT NULL UNIQUE"
                f")"
            )
        return 'recreated_preserving_outstanding'


def _reconcile_modern_token_blacklist_history(conn=None) -> str:
    """If token_blacklist tables already carry the post-0007 schema without migration rows, fake through 0007 safely."""
    conn = conn or connection
    executor = MigrationExecutor(conn)
    if ('token_blacklist', '0001_initial') in executor.loader.applied_migrations:
        return 'already_recorded'

    with conn.cursor() as cursor:
        tables = set(conn.introspection.table_names(cursor))
        if 'token_blacklist_blacklistedtoken' not in tables or 'token_blacklist_outstandingtoken' not in tables:
            return 'tables_incomplete'
        blk_cols = {
            col.name
            for col in conn.introspection.get_table_description(cursor, 'token_blacklist_blacklistedtoken')
        }
        out_desc = conn.introspection.get_table_description(cursor, 'token_blacklist_outstandingtoken')
        out_cols = {col.name: col for col in out_desc}

    jti_col = out_cols.get('jti')
    if (
        'token_id' in blk_cols
        and jti_col is not None
        and 'jti_hex' not in out_cols
        and (jti_col.internal_size or 0) >= 200
    ):
        logger.warning("token_blacklist tables already match post-0007 schema; marking 0001..0007 fake-applied.")
        call_command('migrate', 'token_blacklist', '0007_auto_20171017_2214', fake=True, interactive=False)
        return 'faked_to_0007'
    return 'needs_normal_migrate'


def run_boot_migrations() -> dict:
    """Run each migration repair/app step independently so one failure cannot block unrelated apps."""
    _BOOT_STATE['ran'] = True
    _BOOT_STATE['errors'] = []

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

        # Step 1: Always inspect/repair partial token_blacklist stub regardless of other apps.
        try:
            _BOOT_STATE['repair_action'] = repair_partial_token_blacklist(connection)
        except Exception as exc:
            logger.exception("token_blacklist stub repair failed: %s", exc)
            _record_error('token_blacklist_repair', exc)

        # Step 2: Apply trades migrations independently.
        try:
            call_command('migrate', 'trades', interactive=False, fake_initial=True)
        except Exception as exc:
            logger.exception("trades migration failed during WSGI startup: %s", exc)
            _record_error('trades', exc)

        # Step 3: Reconcile and apply token_blacklist migrations independently.
        try:
            _reconcile_modern_token_blacklist_history(connection)
            call_command('migrate', 'token_blacklist', interactive=False, fake_initial=True)
        except Exception as exc:
            logger.exception("token_blacklist migration failed during WSGI startup: %s", exc)
            _record_error('token_blacklist', exc)

        # Step 4: Apply any remaining apps (auth, admin, sessions, etc.).
        try:
            executor = MigrationExecutor(connection)
            if executor.migration_plan(executor.loader.graph.leaf_nodes()):
                call_command('migrate', interactive=False, fake_initial=True)
        except Exception as exc:
            logger.exception("Remaining migrations failed during WSGI startup: %s", exc)
            _record_error('all', exc)
    finally:
        if is_mysql and acquired_lock:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT RELEASE_LOCK('edgeforge_boot_migrate')")
            except Exception:
                pass

    return dict(_BOOT_STATE)


def get_schema_health() -> dict:
    """Return secret-free schema readiness flags without exposing SQL, credentials, or user data."""
    pending_apps: list[str] = []
    auth_tokens_ready = False
    trades_schema_ready = False

    try:
        executor = MigrationExecutor(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        pending_apps = sorted({mig.app_label for mig, _ in plan})
    except Exception:
        pending_apps = ['unknown']

    try:
        with connection.cursor() as cursor:
            tables = set(connection.introspection.table_names(cursor))
            if 'token_blacklist_blacklistedtoken' in tables and 'token_blacklist_outstandingtoken' in tables:
                blk_cols = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, 'token_blacklist_blacklistedtoken')
                }
                out_cols = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, 'token_blacklist_outstandingtoken')
                }
                auth_tokens_ready = 'token_id' in blk_cols and 'jti' in out_cols

            if 'trades_trade' in tables and 'trades_alertnotification' in tables:
                trade_cols = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, 'trades_trade')
                }
                trades_schema_ready = {'executed_at', 'ohlc_data', 'account_id'}.issubset(trade_cols)
    except Exception:
        pass

    return {
        'schema_ok': (not pending_apps) and auth_tokens_ready and trades_schema_ready,
        'auth_tokens_ready': auth_tokens_ready,
        'trades_schema_ready': trades_schema_ready,
        'pending_apps': pending_apps,
        'repair_action': _BOOT_STATE['repair_action'],
        'migration_errors': list(_BOOT_STATE['errors']),
    }
