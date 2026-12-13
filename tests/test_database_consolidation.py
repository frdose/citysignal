from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

from action_agent.action_store import ActionStore
from database.consolidation import merge_sqlite_tables, migrate_legacy_action_database


class DatabaseConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_action_records_are_copied_once_and_original_database_is_preserved(self):
        source = self.root / "action_tracking.db"
        target = self.root / "citysignal.db"
        ActionStore(source)
        ActionStore(target)
        with closing(sqlite3.connect(source)) as con:
            con.execute(
                "INSERT INTO reviewers (name, role, created_by, created_at_utc) "
                "VALUES ('Aya', 'strategic_manager', 'test', '2026-12-01T00:00:00+00:00')"
            )
            con.commit()
        self.assertEqual(migrate_legacy_action_database(target, source), 1)
        self.assertEqual(migrate_legacy_action_database(target, source), 0)
        with closing(sqlite3.connect(target)) as con:
            self.assertEqual(
                con.execute("SELECT name, role FROM reviewers").fetchall(),
                [("Aya", "strategic_manager")],
            )
            self.assertEqual(
                con.execute(
                    "SELECT rows_imported FROM citysignal_migrations "
                    "WHERE migration_key = 'legacy_action_tracking_v1'"
                ).fetchone(),
                (1,),
            )
        with closing(sqlite3.connect(source)) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM reviewers").fetchone(), (1,))

    def test_prototype_actions_are_renamed_to_avoid_tracker_table_collision(self):
        source = self.root / "prototype.db"
        target = self.root / "citysignal.db"
        with closing(sqlite3.connect(source)) as con:
            con.executescript(
                "CREATE TABLE cases (id INTEGER PRIMARY KEY, title TEXT NOT NULL);"
                "CREATE TABLE actions (id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL, action_text TEXT NOT NULL);"
                "CREATE TABLE outcomes (id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL, note TEXT);"
                "INSERT INTO cases VALUES (1, 'Prototype case');"
                "INSERT INTO actions VALUES (1, 1, 'Prototype action');"
                "INSERT INTO outcomes VALUES (1, 1, 'Prototype outcome');"
            )
        with closing(sqlite3.connect(target)) as con:
            con.executescript(
                "CREATE TABLE cases (id INTEGER PRIMARY KEY, title TEXT NOT NULL);"
                "CREATE TABLE demo_actions (id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL, action_text TEXT NOT NULL);"
                "CREATE TABLE outcomes (id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL, note TEXT);"
                "CREATE TABLE actions (action_id TEXT PRIMARY KEY, title TEXT NOT NULL);"
                "INSERT INTO actions VALUES ('a1', 'Tracked action');"
            )

        self.assertEqual(
            merge_sqlite_tables(
                source,
                target,
                {"cases": "cases", "actions": "demo_actions", "outcomes": "outcomes"},
                "legacy_prototype_data_v1",
            ),
            3,
        )
        with closing(sqlite3.connect(target)) as con:
            self.assertEqual(con.execute("SELECT title FROM actions").fetchall(), [("Tracked action",)])
            self.assertEqual(con.execute("SELECT action_text FROM demo_actions").fetchall(),
                             [("Prototype action",)])
            self.assertEqual(con.execute("SELECT note FROM outcomes").fetchall(), [("Prototype outcome",)])

    def test_conflicting_primary_keys_abort_without_partial_import(self):
        source = self.root / "legacy.db"
        target = self.root / "shared.db"
        for path, value in ((source, "old"), (target, "new")):
            with closing(sqlite3.connect(path)) as con:
                con.execute("CREATE TABLE records (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
                con.execute("INSERT INTO records VALUES (1, ?)", (value,))
                con.commit()
        with self.assertRaisesRegex(RuntimeError, "conflicting primary key"):
            merge_sqlite_tables(source, target, {"records": "records"}, "conflict-test")
        with closing(sqlite3.connect(target)) as con:
            self.assertEqual(con.execute("SELECT * FROM records").fetchall(), [(1, "new")])
            self.assertEqual(
                con.execute("SELECT COUNT(*) FROM citysignal_migrations").fetchone(),
                (0,),
            )


if __name__ == "__main__":
    unittest.main()
