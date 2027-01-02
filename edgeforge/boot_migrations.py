"""Non-destructive boot-time migration runner and secret-free schema readiness checks."""

import logging
import re

from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

logger = logging.getLogger(__name__)

_SAFE_COL_TYPE_RE = re.compile(r'^[a-zA-Z0-9_() ]{1,64}$')
_MIGRATION_0016 = '0016_alter_strategy_options_strategy_market_conditions_and_more'
_MIGRATION_0015 = '0015_ensure_user_defaults_and_link_orphans'

REQUIRED_TABLES: tuple[str, ...] = (
    'trades_trade',
    'trades_tradingaccount',
    'trades_strategy',
    'trades_mistaketag',
    'trades_trade_mistakes',
    'trades_tradeexecution',
    'trades_tradeimage',
    'trades_tradecomment',
    'trades_importbatch',
    'trades_alertnotification',
    'trades_brokersynckey',
    'trades_dailyjournalentry',
    'trades_economicevent',
    'trades_sharelink',
    'trades_usersubscription',
    'trades_userprofile',
    'token_blacklist_outstandingtoken',
    'token_blacklist_blacklistedtoken',
)

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    'trades_trade': (
        'account_id',
        'executed_at',
        'closed_at',
        'mae_price',
        'mfe_price',
        'mae_pips',
        'mfe_pips',
        'realized_r',
        'hold_duration_minutes',
        'adherence_score',
        'rule_checks',
        'ohlc_data',
        'import_batch_id',
        'external_ticket',
        'is_sample',
        'contract_size',
        'quote_to_account_rate',
        'manual_pnl_override',
        'allow_trailed_sl',
    ),
    'trades_strategy': (
        'market_conditions',
        'reference_image',
        'rules',
    ),
    'trades_tradingaccount': (
        'consistency_target_pct',
        'max_lot_size',
        'min_trading_days',
    ),
    'trades_userprofile': (
        'alert_webhook_url',
    ),
    'token_blacklist_blacklistedtoken': (
        'token_id',
    ),
    'token_blacklist_outstandingtoken': (
        'jti',
    ),
}

_BOOT_STATE: dict = {
    'ran': False,
    'errors': [],
    'repair_action': 'none',
    'trades_repair_action': 'none',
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


def get_missing_schema(conn=None) -> list[str]:
    """Return missing required table names and `table.column` strings without exposing data or SQL."""
    conn = conn or connection
    missing: list[str] = []
    with conn.cursor() as cursor:
        tables = set(conn.introspection.table_names(cursor))
        for table in REQUIRED_TABLES:
            if table not in tables:
                missing.append(table)

        for table, cols in REQUIRED_COLUMNS.items():
            if table not in tables:
                continue
            existing_cols = {col.name for col in conn.introspection.get_table_description(cursor, table)}
            for col in cols:
                if col not in existing_cols:
                    missing.append(f'{table}.{col}')
    return missing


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


def _flush_deferred_sql(schema_editor, conn, *, fallback_index_table: str = '', fallback_index_col: str = '') -> list[int]:
    """Execute each deferred FK/index DDL separately so TiDB quirks on one constraint never block others."""
    statements = list(schema_editor.deferred_sql)
    schema_editor.deferred_sql.clear()
    failed_codes: list[int] = []
    for sql in statements:
        try:
            schema_editor.execute(sql)
        except Exception as exc:
            code = _extract_db_code(exc)
            failed_codes.append(code if code is not None else -1)
            logger.warning(
                "Deferred DDL skipped during trades.0016 repair (error_type=%s db_code=%s): %s",
                type(exc).__name__,
                code,
                exc,
            )

    if failed_codes and fallback_index_table and fallback_index_col:
        try:
            with conn.cursor() as cursor:
                constraints = conn.introspection.get_constraints(cursor, fallback_index_table)
            has_idx = any(
                c.get('index') and fallback_index_col in (c.get('columns') or [])
                for c in constraints.values()
            )
            if not has_idx:
                idx_name = f"idx_{fallback_index_table}_{fallback_index_col}"[:60]
                qn = conn.ops.quote_name
                schema_editor.execute(
                    f"CREATE INDEX {qn(idx_name)} ON {qn(fallback_index_table)} ({qn(fallback_index_col)})"
                )
        except Exception as idx_exc:
            logger.warning(
                "Fallback index creation skipped for %s.%s (error_type=%s db_code=%s)",
                fallback_index_table,
                fallback_index_col,
                type(idx_exc).__name__,
                _extract_db_code(idx_exc),
            )
    return failed_codes


def repair_partial_trades_0016(conn=None) -> str:
    """Idempotently finish a partially applied trades.0016 on MySQL/TiDB without dropping or altering existing data."""
    conn = conn or connection
    if conn.vendor != 'mysql':
        return 'skipped_vendor'

    executor = MigrationExecutor(conn)
    applied = executor.loader.applied_migrations
    if ('trades', _MIGRATION_0016) in applied:
        return 'already_applied'
    if ('trades', _MIGRATION_0015) not in applied:
        return 'waiting_for_0015'

    mig_key = ('trades', _MIGRATION_0016)
    migration = executor.loader.disk_migrations.get(mig_key)
    if migration is None:
        return 'migration_not_found'

    pre_state = executor.loader.project_state([('trades', _MIGRATION_0015)])
    post_state = migration.mutate_state(pre_state, preserve=True)
    post_apps = post_state.apps

    from django.db import migrations as dj_migrations

    created_tables = 0
    added_fields = 0
    with conn.cursor() as cursor:
        existing_tables = set(conn.introspection.table_names(cursor))

    with conn.schema_editor(atomic=False) as schema_editor:
        # TiDB rejects `ALTER TABLE ... ADD COLUMN col, ADD CONSTRAINT FOREIGN KEY (col)` (ERROR 1072).
        # Setting sql_create_column_inline_fk = None splits ADD COLUMN and ADD CONSTRAINT into separate statements.
        schema_editor.sql_create_column_inline_fk = None

        # Pass 1: Create any missing models (safe — never touches existing tables)
        for op in migration.operations:
            if not isinstance(op, dj_migrations.CreateModel):
                continue
            model = post_apps.get_model('trades', op.name)
            db_table = model._meta.db_table
            if db_table not in existing_tables:
                logger.warning("Creating missing trades.0016 table: %s", db_table)
                schema_editor.create_model(model)
                _flush_deferred_sql(schema_editor, conn)
                existing_tables.add(db_table)
                created_tables += 1

        # Pass 2: Add any missing columns or M2M join tables (safe — never alters/drops existing columns)
        for op in migration.operations:
            if not isinstance(op, dj_migrations.AddField):
                continue
            model = post_apps.get_model('trades', op.model_name)
            field = model._meta.get_field(op.name)
            if field.many_to_many:
                m2m_table = field.m2m_db_table()
                if m2m_table not in existing_tables:
                    logger.warning("Creating missing trades.0016 M2M table: %s", m2m_table)
                    schema_editor.add_field(model, field)
                    _flush_deferred_sql(schema_editor, conn)
                    existing_tables.add(m2m_table)
                    added_fields += 1
                continue

            db_table = model._meta.db_table
            with conn.cursor() as cursor:
                existing_cols = {col.name for col in conn.introspection.get_table_description(cursor, db_table)}
            if field.column not in existing_cols:
                logger.warning("Adding missing trades.0016 column: %s.%s", db_table, field.column)
                schema_editor.add_field(model, field)
                _flush_deferred_sql(
                    schema_editor,
                    conn,
                    fallback_index_table=db_table if field.remote_field else '',
                    fallback_index_col=field.column if field.remote_field else '',
                )
                added_fields += 1

        # Pass 3: Add missing unique constraints declared in 0016 if absent
        for op in migration.operations:
            if not isinstance(op, dj_migrations.AddConstraint):
                continue
            model = post_apps.get_model('trades', op.model_name)
            db_table = model._meta.db_table
            with conn.cursor() as cursor:
                constraints = conn.introspection.get_constraints(cursor, db_table)
            if op.constraint.name not in constraints:
                try:
                    schema_editor.add_constraint(model, op.constraint)
                    _flush_deferred_sql(schema_editor, conn)
                except Exception as c_exc:
                    schema_editor.deferred_sql.clear()
                    logger.warning("Constraint %s skipped during 0016 repair: %s", op.constraint.name, c_exc)

    # Verify every 0016 table and column physically exists before recording migration fake-applied
    missing_after = get_missing_schema(conn)
    trades_0016_missing = [m for m in missing_after if m.startswith('trades_')]
    if not trades_0016_missing:
        logger.warning(
            "trades.0016 schema verified complete (created_tables=%d, added_fields=%d); marking fake-applied.",
            created_tables,
            added_fields,
        )
        call_command('migrate', 'trades', _MIGRATION_0016, fake=True, interactive=False)
        return f'reconciled_0016_t{created_tables}_f{added_fields}'

    logger.error("trades.0016 still missing items after repair: %s", trades_0016_missing)
    return 'incomplete_after_repair'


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

        # Step 2a: Repair partial trades.0016 safely and always record outcome.
        try:
            _BOOT_STATE['trades_repair_action'] = repair_partial_trades_0016(connection)
        except Exception as exc:
            logger.exception("trades.0016 repair failed during WSGI startup: %s", exc)
            _record_error('trades_repair', exc)

        # Step 2b: Apply remaining trades migrations (e.g., 0017, 0018).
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
    missing_schema: list[str] = []

    try:
        executor = MigrationExecutor(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        pending_apps = sorted({mig.app_label for mig, _ in plan})
    except Exception:
        pending_apps = ['unknown']

    try:
        missing_schema = get_missing_schema(connection)
    except Exception:
        missing_schema = ['introspection_error']

    auth_tokens_ready = not any(m.startswith('token_blacklist_') for m in missing_schema)
    trades_schema_ready = not any(m.startswith('trades_') for m in missing_schema)
    schema_ok = (not pending_apps) and (not missing_schema)

    return {
        'schema_ok': schema_ok,
        'auth_tokens_ready': auth_tokens_ready,
        'trades_schema_ready': trades_schema_ready,
        'pending_apps': pending_apps,
        'missing_schema': missing_schema,
        'repair_action': _BOOT_STATE['repair_action'],
        'trades_repair_action': _BOOT_STATE['trades_repair_action'],
        'migration_errors': list(_BOOT_STATE['errors']),
    }
