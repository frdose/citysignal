"""Move records from legacy SQLite databases into the shared CitySignal database."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ACTION_TABLES = (
    "action_runs",
    "decisions",
    "actions",
    "reviewers",
    "auth_sessions",
    "action_reviews",
    "action_status_events",
    "ui_preferences",
    "reviewer_events",
    "escalations",
    "case_refs",
    "action_assessments",
    "decision_log",
    "notifications",
    "inbound_emails",
    "reviewer_contact_events",
    "sign_in_events",
    "signal_responses",
    "agent_executions",
)


def merge_sqlite_tables(source_path, target_path, table_map, migration_key, ignored_source_tables=()):
    """Copy mapped tables once, preserving primary keys and rejecting conflicting records."""
    source_path = Path(source_path)
    target_path = Path(target_path)
    if not source_path.is_file() or source_path.resolve() == target_path.resolve():
        return 0

    source_uri = source_path.resolve().as_uri() + "?mode=ro"
    ignored = set(ignored_source_tables)
    mapped = dict(table_map)
    quoted = lambda name: '"' + name.replace('"', '""') + '"'
    with closing(sqlite3.connect(target_path, timeout=30, uri=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS citysignal_migrations ("
            "migration_key TEXT PRIMARY KEY, source_path TEXT NOT NULL, completed_at_utc TEXT NOT NULL, "
            "rows_imported INTEGER NOT NULL)"
        )
        if connection.execute(
            "SELECT 1 FROM citysignal_migrations WHERE migration_key = ?", (migration_key,)
        ).fetchone():
            return 0

        connection.execute("ATTACH DATABASE ? AS legacy", (source_uri,))
        try:
            source_tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM legacy.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            unexpected = source_tables - set(mapped) - ignored
            if unexpected:
                raise RuntimeError(
                    f"Cannot consolidate {source_path}: unhandled tables {sorted(unexpected)}"
                )

            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM citysignal_migrations WHERE migration_key = ?", (migration_key,)
            ).fetchone():
                connection.execute("COMMIT")
                return 0
            rows_imported = 0
            for source_table, target_table in mapped.items():
                if source_table not in source_tables:
                    continue
                source_columns = {
                    row[1] for row in connection.execute(
                        f"PRAGMA legacy.table_info({quoted(source_table)})"
                    )
                }
                target_info = connection.execute(
                    f"PRAGMA table_info({quoted(target_table)})"
                ).fetchall()
                if not target_info:
                    raise RuntimeError(f"Destination table {target_table!r} is not initialized")
                target_columns = [row[1] for row in target_info]
                if source_columns != set(target_columns):
                    raise RuntimeError(
                        f"Cannot consolidate {source_table!r}: source and destination columns differ"
                    )
                primary_key = [row[1] for row in sorted(target_info, key=lambda row: row[5]) if row[5]]
                if not primary_key:
                    raise RuntimeError(f"Cannot safely consolidate {source_table!r} without a primary key")

                columns_sql = ", ".join(quoted(column) for column in target_columns)
                placeholders = ", ".join("?" for _ in target_columns)
                select_sql = (
                    f"SELECT {columns_sql} FROM legacy.{quoted(source_table)}"
                )
                insert_sql = (
                    f"INSERT OR IGNORE INTO {quoted(target_table)} ({columns_sql}) "
                    f"VALUES ({placeholders})"
                )
                match_sql = " AND ".join(f"{quoted(column)} = ?" for column in primary_key)
                existing_sql = f"SELECT {columns_sql} FROM {quoted(target_table)} WHERE {match_sql}"
                for row in connection.execute(select_sql).fetchall():
                    primary_values = tuple(row[target_columns.index(column)] for column in primary_key)
                    existing = connection.execute(existing_sql, primary_values).fetchone()
                    if existing is not None:
                        if tuple(existing) != tuple(row):
                            raise RuntimeError(
                                f"Cannot consolidate {source_table!r}: conflicting primary key "
                                f"{primary_values!r}"
                            )
                        continue
                    inserted = connection.execute(insert_sql, tuple(row))
                    if inserted.rowcount != 1:
                        raise RuntimeError(
                            f"Cannot consolidate {source_table!r}: a unique constraint conflicts "
                            f"with primary key {primary_values!r}"
                        )
                    rows_imported += 1

            connection.execute(
                "INSERT INTO citysignal_migrations "
                "(migration_key, source_path, completed_at_utc, rows_imported) VALUES (?, ?, ?, ?)",
                (
                    migration_key,
                    str(source_path.resolve()),
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    rows_imported,
                ),
            )
            connection.execute("COMMIT")
            return rows_imported
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.execute("DETACH DATABASE legacy")


def migrate_legacy_action_database(target_path, source_path):
    return merge_sqlite_tables(
        source_path,
        target_path,
        {table: table for table in ACTION_TABLES},
        "legacy_action_tracking_v1",
        ignored_source_tables=("schema_info",),
    )
