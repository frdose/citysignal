"""Copy CitySignal's existing CSV and JSON outputs into one SQLite database (nothing is rerun).

    python run_citysignal_database_import.py            import, or bring the database up to date
    python run_citysignal_database_import.py --verify   check every imported file still matches the database
    python run_citysignal_database_import.py --db PATH  use another database file

The database defaults to CitySignal_Data/citysignal.db (set CITYSIGNAL_DB to change it). Source files are only
read. Running the import again adds new or changed files and skips the rest.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from pathlib import Path

from database.importer import PROJECT_ROOT, data_root, default_db_path, import_all, verify_all


def table_counts(db_path):
    con = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'"
                                           " AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return [(n, con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]) for n in names]
    finally:
        con.close()


def write_schema(db_path, target):
    con = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        statements = [r[0] for r in con.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL"
                                                " AND name NOT LIKE 'sqlite_%' ORDER BY type DESC, name")]
    finally:
        con.close()
    target.write_text('-- CitySignal database schema, written by run_citysignal_database_import.py\n\n'
                      + ';\n\n'.join(statements) + ';\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--db', type=Path, default=None, help='database file (default: CitySignal_Data/citysignal.db)')
    parser.add_argument('--data', type=Path, default=None, help='data folder (default: ../CitySignal_Data)')
    parser.add_argument('--verify', action='store_true', help='only check the database against the files')
    args = parser.parse_args(argv)
    db_path = args.db or default_db_path()

    if args.verify:
        if not db_path.is_file():
            print(f'No database at {db_path}; run the import first.')
            return 1
        problems = verify_all(db_path, args.data)
        print('\n'.join(problems) if problems else 'Every imported file matches the database.')
        return 1 if problems else 0

    started = time.time()
    print(f'Database: {db_path}')
    summary = import_all(db_path, args.data or data_root(), PROJECT_ROOT)
    write_schema(db_path, PROJECT_ROOT / 'database' / 'schema.sql')
    print()
    print(f"Imported {len(summary['imported'])} file(s), skipped {summary['skipped']} unchanged, "
          f"listed {summary['referenced']} non-data file(s), {len(summary['failed'])} failed "
          f"({time.time() - started:.0f}s).")
    for missing in summary['missing']:
        print(f'Not found: {missing}')
    for failure in summary['failed']:
        print(f"FAILED {failure['file']}: {failure['error']}")
    print('\nTables:')
    for name, count in table_counts(db_path):
        print(f'  {name:<46} {count:>10,}')
    print('\nSchema written to database/schema.sql')
    return 1 if summary['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
