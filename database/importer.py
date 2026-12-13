"""Import CitySignal's existing files into one SQLite database, without rerunning any pipeline.

What goes where
---------------
* Data (CitySignal_Data/processed and state): one table per dataset, e.g. ``service_requests``,
  ``service_requests_monthly``, ``budget_lines``, ``facilities``.
* Pipeline outputs: ``pipeline_runs`` (one row per run folder) plus a table per output kind:
  forecasts, actuals, back-tests, model comparisons, trend and anomaly scans, detected problems and
  their evidence, agent decisions, model versions and the forecast registries.
* Every other JSON, text or Markdown file (quality reports, settings, summaries, reports) is stored in
  ``documents``; JSON stays queryable with ``json_extract``.
* Files that are not data (raw downloads, charts, trained models, logs, generated code, backups) stay on
  disk and are listed in ``files`` with their size and SHA-256.

Guarantees
----------
* Source files are only read; nothing on disk is moved, changed or deleted.
* Each file is imported in one transaction and checked before it is committed: row counts, and for CSVs
  the total of every numeric column and the number of filled cells in every text column. A file that
  does not match is rolled back and reported; the database never holds half a file.
* Re-running is safe: unchanged files (same SHA-256) are skipped; a changed file replaces exactly the
  rows that came from it (every row carries ``source_file_id``).
* Codes keep their leading zeros (agency 056, ZIP codes, census tracts): a column only becomes numeric
  when every value is a plain number.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_NAME = 'citysignal.db'
CHUNK = 20_000
csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))

# ---------------------------------------------------------------------------------------------- locations

def data_root():
    configured = os.environ.get('CITYSIGNAL_DATA_ROOT') or os.environ.get('CIVICPULSE_DATA_DIR')
    return Path(configured) if configured else PROJECT_ROOT.parent / 'CitySignal_Data'


def default_db_path():
    configured = os.environ.get('CITYSIGNAL_DB')
    return Path(configured) if configured else data_root() / DEFAULT_DB_NAME


# Data CSVs, relative to the data root: (pattern, table, primary key, extra columns from the file name).
DATA_CSVS = (
    ('state/service_requests/canonical_current_state.csv', 'service_requests', ('unique_key',), None),
    ('processed/service_requests_incremental/*_processed.csv', 'service_request_batch_records',
     ('batch_id', 'unique_key'), 'batch'),
    ('processed/service_requests/service_requests_monthly_aggregate.csv', 'service_requests_monthly',
     ('year_month', 'agency', 'complaint_type', 'borough_analysis'), None),
    ('processed/service_requests/service_requests_backlog_monthly.csv', 'service_requests_backlog_monthly',
     ('year_month', 'agency', 'complaint_type', 'borough_analysis'), None),
    ('processed/service_requests/service_requests_backlog_monthly_incomplete_*.csv',
     'service_requests_backlog_monthly_provisional',
     ('as_of', 'year_month', 'agency', 'complaint_type', 'borough_analysis'), 'as_of'),
    ('processed/cross_dataset/service_requests_resolution_monthly_cross_dataset.csv', 'service_resolution_monthly',
     ('year_month', 'agency', 'complaint_type', 'borough'), None),
    ('processed/resolution_satisfaction/resolution_satisfaction_2024_2026_processed.csv',
     'resolution_satisfaction_responses', ('unique_key',), None),
    ('processed/resolution_satisfaction/resolution_satisfaction_monthly_aggregate.csv',
     'resolution_satisfaction_monthly', ('year_month', 'agency', 'complaint_type', 'borough_analysis'), None),
    ('processed/customer_satisfaction/customer_satisfaction_2020_2025_processed.csv',
     'customer_satisfaction_responses', (), None),
    ('processed/customer_satisfaction/customer_satisfaction_monthly_aggregate.csv', 'customer_satisfaction_monthly',
     ('year_month',), None),
    ('processed/budget/expense_budget_core_2024_2026_processed.csv', 'budget_lines', (), None),
    ('processed/budget/budget_agency_fiscal_year_context.csv', 'budget_agency_year',
     ('fiscal_year', 'citysignal_agency'), None),
    ('processed/facilities/facilities_processed.csv', 'facilities', ('uid',), None),
    ('processed/facilities/facilities_core_agency_borough_context.csv', 'facilities_agency_borough',
     ('citysignal_agency', 'borough_analysis'), None),
    ('processed/facilities/facilities_capacity_by_type.csv', 'facilities_capacity_by_type', (), None),
)

# CSVs inside pipeline run folders: file name -> table.
RUN_CSVS = {
    'forecasts.csv': 'forecast_predictions',
    'multilevel_forecasts.csv': 'forecast_predictions',
    'historical_actuals.csv': 'forecast_actuals',
    'model_comparison.csv': 'forecast_model_comparison',
    'model_selection.csv': 'multilevel_model_selection',
    'reconciliation_check.csv': 'forecast_reconciliation_checks',
    'trend_scan.csv': 'trend_anomaly_results',
    'anomaly_scan.csv': 'trend_anomaly_results',
}

# Pipeline output folders, relative to the project: (folder, run type).
RUN_FOLDERS = (
    ('ml/ml_outputs/artifacts/runs', 'forecast'),
    ('ml/ml_outputs/trends_anomalies', 'trend_anomaly'),
    ('problem_detection/problem_detection_outputs', 'problem_detection'),
    ('decision_agent/decision_outputs', 'decision'),
)
OTHER_PROJECT_FOLDERS = ('ml/ml_outputs/artifacts/models', 'ml/ml_outputs/artifacts/registries',
                         'ml/ml_outputs/artifacts', 'ml/ml_outputs/experiments', 'ml/ml_outputs/generated',
                         'ml/ml_outputs/studies', 'ml/ml_outputs/group_specific_checks', 'ml/ml_outputs/monitoring')
REGISTRY_SKIP = {'sqlite_sequence', 'apscheduler_jobs', 'forecast_run_locks'}  # internal or binary scheduler state
TEXT_SUFFIXES = {'.txt', '.md'}
MAX_DOCUMENT_BYTES = 5_000_000

CORE_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    file_id INTEGER PRIMARY KEY,
    root TEXT NOT NULL CHECK (root IN ('data', 'project')),
    path TEXT NOT NULL,
    kind TEXT NOT NULL,
    run_id TEXT,
    bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    modified_utc TEXT,
    status TEXT NOT NULL CHECK (status IN ('imported', 'referenced', 'failed')),
    target_table TEXT,
    rows INTEGER,
    note TEXT,
    imported_at_utc TEXT NOT NULL,
    UNIQUE (root, path)
);
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    run_type TEXT NOT NULL,
    folder TEXT NOT NULL,
    created_at_utc TEXT,
    status TEXT NOT NULL,
    scope TEXT,
    summary TEXT,
    details_json TEXT,
    source_file_id INTEGER REFERENCES files(file_id)
);
CREATE INDEX IF NOT EXISTS ix_pipeline_runs_type ON pipeline_runs(run_type, created_at_utc);
CREATE TABLE IF NOT EXISTS documents (
    file_id INTEGER PRIMARY KEY REFERENCES files(file_id),
    run_id TEXT,
    format TEXT NOT NULL CHECK (format IN ('json', 'text')),
    content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS import_log (
    import_id INTEGER PRIMARY KEY,
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    summary_json TEXT
);
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class ImportMismatch(Exception):
    """The database does not hold exactly what the source file holds."""


# ---------------------------------------------------------------------------------------------- typing

INT_RE = re.compile(r'-?(?:0|[1-9]\d{0,17})')
REAL_RE = re.compile(r'-?(?:(?:0|[1-9]\d*)(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?')
# Identifiers and codes stay text even when they look numeric (joins and leading zeros).
TEXT_NAME_RE = re.compile(r'(^|_)(zip|zipcode|code|number|key|uid|id|bin|bbl|ct2010|ct2020)$')


def column_name(raw, seen):
    name = re.sub(r'[^0-9a-zA-Z]+', '_', str(raw).strip()).strip('_').lower() or 'column'
    if name[0].isdigit():
        name = 'c_' + name
    if name == 'group':
        name = 'group_name'
    base, n = name, 2
    while name in seen:
        name, n = f'{base}_{n}', n + 1
    seen.add(name)
    return name


class ColumnProfile:
    """Decides a CSV column's type from every value and keeps totals for the import check."""

    def __init__(self, name):
        self.name = name
        self.int_ok = self.real_ok = self.bool_ok = True
        self.filled = 0
        self.total = []

    def add(self, value):
        if value == '':
            return
        self.filled += 1
        if self.bool_ok and value not in ('True', 'False'):
            self.bool_ok = False
        if self.int_ok and not INT_RE.fullmatch(value):
            self.int_ok = False
        if self.real_ok:
            if REAL_RE.fullmatch(value) and not re.match(r'-?0\d', value):
                self.total.append(float(value))
            else:
                self.real_ok = False
                self.total = []

    @property
    def sql_type(self):
        if self.filled == 0 or TEXT_NAME_RE.search(self.name):
            return 'TEXT'
        if self.bool_ok:
            return 'INTEGER'  # True/False stored as 1/0
        if self.int_ok:
            return 'INTEGER'
        if self.real_ok:
            return 'REAL'
        return 'TEXT'

    @property
    def expected_sum(self):
        if self.sql_type == 'INTEGER' and self.bool_ok:
            return None
        return math.fsum(self.total) if self.sql_type in ('INTEGER', 'REAL') else None


def convert(value, sql_type, boolean):
    if value == '':
        return None
    if boolean:
        return 1 if value == 'True' else 0
    if sql_type == 'INTEGER':
        return int(value)
    if sql_type == 'REAL':
        return float(value)
    return value


def value_type(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return 'INTEGER'
    if isinstance(value, int):
        return 'INTEGER' if abs(value) < 2 ** 63 else 'TEXT'
    if isinstance(value, float):
        return 'REAL'
    return 'TEXT'


def record_value(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def q(name):
    return '"' + name.replace('"', '""') + '"'


# ---------------------------------------------------------------------------------------------- the importer

class Importer:
    def __init__(self, db_path=None, data_dir=None, project_dir=None, log=print):
        self.db_path = Path(db_path or default_db_path())
        self.data_dir = Path(data_dir or data_root())
        self.project_dir = Path(project_dir or PROJECT_ROOT)
        self.log = log or (lambda *_: None)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.db_path, isolation_level=None)
        self.con.execute('PRAGMA journal_mode = WAL')
        self.con.execute('PRAGMA foreign_keys = ON')
        self.con.executescript(CORE_SCHEMA)
        self.summary = {'imported': [], 'skipped': 0, 'referenced': 0, 'failed': [], 'missing': []}

    def close(self):
        self.con.close()

    # ---- file bookkeeping
    def _root_dir(self, root):
        return self.data_dir if root == 'data' else self.project_dir

    @staticmethod
    def _sha256(path):
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for block in iter(lambda: handle.read(1 << 20), b''):
                digest.update(block)
        return digest.hexdigest()

    def _existing(self, root, rel):
        return self.con.execute('SELECT file_id, sha256, status FROM files WHERE root = ? AND path = ?',
                                (root, rel)).fetchone()

    def _tables_with_source(self):
        tables = []
        for (name,) in self.con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            if any(c[1] == 'source_file_id' for c in self.con.execute(f'PRAGMA table_info({q(name)})')):
                tables.append(name)
        return tables

    def _forget_rows(self, file_id):
        for table in self._tables_with_source():
            self.con.execute(f'DELETE FROM {q(table)} WHERE source_file_id = ?', (file_id,))
        self.con.execute('DELETE FROM documents WHERE file_id = ?', (file_id,))

    def handle(self, root, rel, kind, importer=None, run_id=None, target=None):
        """Register one file and import it (importer(file_id, path) -> rows) if it is data."""
        path = self._root_dir(root) / rel
        stat = path.stat()
        sha = self._sha256(path)
        existing = self._existing(root, rel)
        if existing and existing[1] == sha and existing[2] != 'failed':
            self.summary['skipped'] += 1
            return
        now = utc_now()
        modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec='seconds')
        self.con.execute('BEGIN IMMEDIATE')
        try:
            if existing:
                file_id = existing[0]
                self._forget_rows(file_id)
                self.con.execute('UPDATE files SET kind = ?, run_id = ?, bytes = ?, sha256 = ?, modified_utc = ?,'
                                 ' status = ?, target_table = ?, rows = NULL, note = NULL, imported_at_utc = ?'
                                 ' WHERE file_id = ?',
                                 (kind, run_id, stat.st_size, sha, modified,
                                  'imported' if importer else 'referenced', target, now, file_id))
            else:
                file_id = self.con.execute(
                    'INSERT INTO files (root, path, kind, run_id, bytes, sha256, modified_utc, status, target_table,'
                    ' imported_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?)',
                    (root, rel, kind, run_id, stat.st_size, sha, modified,
                     'imported' if importer else 'referenced', target, now)).lastrowid
            rows = importer(file_id, path) if importer else None
            self.con.execute('UPDATE files SET rows = ? WHERE file_id = ?', (rows, file_id))
            self.con.execute('COMMIT')
        except Exception as error:  # noqa: BLE001 - every failure is rolled back and reported
            self.con.execute('ROLLBACK')
            self._record_failure(root, rel, kind, run_id, stat, sha, modified, target, error)
            return
        if importer:
            self.summary['imported'].append({'file': f'{root}:{rel}', 'table': target, 'rows': rows})
            self.log(f'  imported {rel} -> {target} ({rows:,} rows)' if rows is not None else f'  imported {rel}')
        else:
            self.summary['referenced'] += 1

    def _record_failure(self, root, rel, kind, run_id, stat, sha, modified, target, error):
        note = f'{type(error).__name__}: {error}'[:1000]
        self.con.execute('INSERT INTO files (root, path, kind, run_id, bytes, sha256, modified_utc, status,'
                         ' target_table, note, imported_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?)'
                         ' ON CONFLICT(root, path) DO UPDATE SET status = excluded.status, note = excluded.note,'
                         ' imported_at_utc = excluded.imported_at_utc',
                         (root, rel, kind, run_id, stat.st_size, sha, modified, 'failed', target, note, utc_now()))
        self.summary['failed'].append({'file': f'{root}:{rel}', 'error': note})
        self.log(f'  FAILED {rel}: {note}')

    # ---- tables
    def _ensure_table(self, table, columns, key=(), indexes=()):
        """Create the table, or add columns a newer file brings. Refuses to put text into a numeric column."""
        existing = {c[1]: c[2] for c in self.con.execute(f'PRAGMA table_info({q(table)})')}
        if not existing:
            columns = {n: t or 'TEXT' for n, t in columns.items()}
            cols = [f'{q(n)} {t}' for n, t in columns.items()]
            cols.append('source_file_id INTEGER NOT NULL REFERENCES files(file_id)')
            if key:
                cols.append('PRIMARY KEY (' + ', '.join(q(k) for k in key) + ')')
            self.con.execute(f'CREATE TABLE {q(table)} (' + ', '.join(cols) + ')')
            self.con.execute(f'CREATE INDEX {q("ix_" + table + "_source")} ON {q(table)}(source_file_id)')
            for index in indexes:
                present = list(index)
                if all(c in columns for c in index) and tuple(index) != tuple(key):
                    self.con.execute(f'CREATE INDEX IF NOT EXISTS {q("ix_" + table + "_" + "_".join(present))}'
                                     f' ON {q(table)}(' + ', '.join(q(c) for c in present) + ')')
            return columns
        for name, sql_type in columns.items():
            if name not in existing:
                sql_type = sql_type or 'TEXT'
                self.con.execute(f'ALTER TABLE {q(table)} ADD COLUMN {q(name)} {sql_type}')
                existing[name] = sql_type
            elif existing[name] in ('INTEGER', 'REAL') and sql_type == 'TEXT':
                raise ImportMismatch(f'column {name} of {table} is numeric but this file has text in it')
        return {n: existing[n] for n in columns}

    def _insert(self, table, names, rows):
        sql = (f'INSERT INTO {q(table)} (' + ', '.join(q(n) for n in names) + ') VALUES ('
               + ','.join('?' * len(names)) + ')')
        self.con.executemany(sql, rows)

    # ---- CSV
    def import_csv(self, file_id, path, table, key=(), extra=None, indexes=()):
        extra = dict(extra or {})
        with open(path, newline='', encoding='utf-8-sig') as handle:
            header = next(csv.reader(handle), None)
        if not header:
            raise ImportMismatch('file has no header')
        seen = set(extra)
        names = [column_name(h, seen) for h in header]
        profiles = [ColumnProfile(n) for n in names]
        count = 0
        with open(path, newline='', encoding='utf-8-sig') as handle:
            reader = csv.reader(handle)
            next(reader)
            for row in reader:
                if len(row) != len(names):
                    raise ImportMismatch(f'line {reader.line_num} has {len(row)} fields, header has {len(names)}')
                count += 1
                for profile, value in zip(profiles, row):
                    profile.add(value)
        columns = {n: value_type(v) or 'TEXT' for n, v in extra.items()}
        columns.update({p.name: p.sql_type for p in profiles})
        declared = self._ensure_table(table, columns, key, indexes)
        kinds = [(declared[p.name], p.bool_ok and p.filled > 0 and p.sql_type == 'INTEGER') for p in profiles]
        all_names = list(extra) + names + ['source_file_id']
        prefix = list(extra.values())
        with open(path, newline='', encoding='utf-8-sig') as handle:
            reader = csv.reader(handle)
            next(reader)
            batch = []
            for row in reader:
                batch.append(prefix + [convert(v, t, b) for v, (t, b) in zip(row, kinds)] + [file_id])
                if len(batch) >= CHUNK:
                    self._insert(table, all_names, batch)
                    batch = []
            if batch:
                self._insert(table, all_names, batch)
        self._check_csv(table, file_id, count, profiles, declared)
        return count

    def _check_csv(self, table, file_id, count, profiles, declared):
        stored = self.con.execute(f'SELECT COUNT(*) FROM {q(table)} WHERE source_file_id = ?', (file_id,)).fetchone()[0]
        if stored != count:
            raise ImportMismatch(f'{count} rows in the file but {stored} in {table}')
        for p in profiles:
            filled = self.con.execute(f'SELECT COUNT({q(p.name)}) FROM {q(table)} WHERE source_file_id = ?',
                                      (file_id,)).fetchone()[0]
            if filled != p.filled:
                raise ImportMismatch(f'{p.name}: {p.filled} filled cells in the file but {filled} in {table}')
            expected = p.expected_sum
            if expected is not None and declared[p.name] in ('INTEGER', 'REAL'):
                total = self.con.execute(f'SELECT TOTAL({q(p.name)}) FROM {q(table)} WHERE source_file_id = ?',
                                         (file_id,)).fetchone()[0]
                if abs(total - expected) > 1e-6 * max(1.0, abs(expected)):
                    raise ImportMismatch(f'{p.name}: total {expected} in the file but {total} in {table}')

    # ---- JSON records
    def import_records(self, file_id, table, records, extra=None, key=(), indexes=()):
        extra = dict(extra or {})
        seen = set(extra)
        mapping = {}
        columns = {n: value_type(v) or 'TEXT' for n, v in extra.items()}
        for record in records:
            for raw, value in record.items():
                if raw not in mapping:
                    mapping[raw] = column_name(raw, seen)
                name = mapping[raw]
                found = value_type(record_value(value))
                current = columns.get(name)
                if found is None:
                    columns.setdefault(name, None)
                elif current is None:
                    columns[name] = found
                elif current != found:
                    columns[name] = 'REAL' if {current, found} == {'INTEGER', 'REAL'} else 'TEXT'
        # A column that is empty in this file takes whatever type the table already has (TEXT if new).
        if not records:
            return 0
        self._ensure_table(table, columns, key, indexes)
        names = list(extra) + list(mapping.values()) + ['source_file_id']
        rows = [list(extra.values()) + [record_value(r.get(raw)) for raw in mapping] + [file_id] for r in records]
        self._insert(table, names, rows)
        stored = self.con.execute(f'SELECT COUNT(*) FROM {q(table)} WHERE source_file_id = ?', (file_id,)).fetchone()[0]
        if stored != len(records):
            raise ImportMismatch(f'{len(records)} records in the file but {stored} in {table}')
        return len(records)

    def store_document(self, file_id, path, run_id=None):
        text = Path(path).read_text(encoding='utf-8-sig', errors='replace')
        fmt = 'text'
        if Path(path).suffix.lower() == '.json':
            json.loads(text)  # must parse
            fmt = 'json'
        self.con.execute('INSERT INTO documents (file_id, run_id, format, content) VALUES (?,?,?,?)',
                         (file_id, run_id, fmt, text))
        return 1

    def upsert_run(self, file_id, run_id, run_type, folder, created, status, scope=None, summary=None, details=None):
        self.con.execute(
            'INSERT INTO pipeline_runs (run_id, run_type, folder, created_at_utc, status, scope, summary, details_json,'
            ' source_file_id) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET'
            ' run_type = excluded.run_type, folder = excluded.folder, created_at_utc = excluded.created_at_utc,'
            ' status = excluded.status, scope = excluded.scope, summary = excluded.summary,'
            ' details_json = excluded.details_json, source_file_id = excluded.source_file_id',
            (run_id, run_type, folder, created, status, scope, summary,
             json.dumps(details, ensure_ascii=False) if details is not None else None, file_id))
        return 1

    # ------------------------------------------------------------------------------------------ data folder
    def import_data_folder(self):
        self.log(f'Data folder: {self.data_dir}')
        claimed = set()
        for pattern, table, key, extra_kind in DATA_CSVS:
            for path in sorted(self.data_dir.glob(pattern)):
                rel = path.relative_to(self.data_dir).as_posix()
                claimed.add(rel)
                extra = {}
                if extra_kind == 'batch':
                    extra = {'batch_id': path.name.removesuffix('_processed.csv')}
                elif extra_kind == 'as_of':
                    extra = {'as_of': re.search(r'(\d{4}-\d{2}-\d{2})', path.name).group(1)}
                indexes = (('created_date',), ('agency', 'complaint_type', 'borough'), ('year_month',),
                           ('agency', 'borough_analysis'), ('unique_key',))
                self.handle('data', rel, 'data_csv', target=table,
                            importer=lambda fid, p, t=table, k=key, e=extra: self.import_csv(fid, p, t, k, e, indexes))
        processed = self.data_dir / 'processed'
        if processed.is_dir():
            for path in sorted(processed.rglob('*.csv')):
                rel = path.relative_to(self.data_dir).as_posix()
                if rel in claimed:
                    continue
                claimed.add(rel)
                table = 'processed_' + re.sub(r'[^0-9a-zA-Z]+', '_', path.relative_to(processed).with_suffix('').as_posix()).strip('_').lower()
                self.handle('data', rel, 'data_csv', target=table,
                            importer=lambda fid, p, t=table: self.import_csv(fid, p, t))
        for path in sorted(p for p in self.data_dir.rglob('*') if p.is_file()):
            rel = path.relative_to(self.data_dir).as_posix()
            if rel in claimed or path.name.startswith(self.db_path.name):
                continue
            if rel.startswith('raw/'):
                self.handle('data', rel, 'raw_download')
            elif path.suffix.lower() == '.json':
                self.handle('data', rel, 'quality_report' if 'quality_reports/' in rel else 'metadata',
                            target='documents', importer=self.store_document)
            elif '.bak' in path.name:
                self.handle('data', rel, 'backup')
            else:
                self.handle('data', rel, 'other')

    # ------------------------------------------------------------------------------------------ run folders
    @staticmethod
    def _folder_time(name):
        match = re.match(r'(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})(\d{2})', name)
        return f'{match.group(1)}T{match.group(2)}:{match.group(3)}:{match.group(4)}+00:00' if match else None

    def _kind(self, path):
        suffix = path.suffix.lower()
        return {'.png': 'chart', '.joblib': 'model', '.log': 'log', '.jsonl': 'log', '.py': 'generated_code',
                '.sqlite3': 'registry', '.md': 'report', '.txt': 'summary'}.get(suffix, 'other')

    def _run_file(self, run_id, run_type, folder_rel, path):
        rel = path.relative_to(self.project_dir).as_posix()
        name = path.name
        if '.bak' in name:
            return self.handle('project', rel, 'backup', run_id=run_id)
        if name in RUN_CSVS:
            table = RUN_CSVS[name]
            extra = {'run_id': run_id}
            if name in ('forecasts.csv', 'historical_actuals.csv'):
                extra['level'] = 'single'
            return self.handle('project', rel, 'run_csv', run_id=run_id, target=table,
                               importer=lambda fid, p: self.import_csv(fid, p, table, (), extra,
                                                                       (('run_id',), ('run_id', 'timestamp'))))
        if name == 'results.json':
            return self.handle('project', rel, 'run_results', run_id=run_id, target='pipeline_runs',
                               importer=lambda fid, p: self._forecast_results(fid, p, run_id, folder_rel))
        if name == 'findings.json':
            return self.handle('project', rel, 'run_results', run_id=run_id, target='pipeline_runs',
                               importer=lambda fid, p: self._trend_findings(fid, p, run_id, folder_rel))
        if name == 'problems.json':
            return self.handle('project', rel, 'run_results', run_id=run_id, target='detected_problems',
                               importer=lambda fid, p: self._problems(fid, p, run_id, folder_rel))
        if name == 'decisions.json':
            return self.handle('project', rel, 'run_results', run_id=run_id, target='agent_decisions',
                               importer=lambda fid, p: self._decisions(fid, p, run_id, folder_rel))
        if path.suffix.lower() in {'.json'} | TEXT_SUFFIXES and path.stat().st_size <= MAX_DOCUMENT_BYTES:
            return self.handle('project', rel, 'report' if path.suffix != '.json' else 'run_metadata',
                               run_id=run_id, target='documents',
                               importer=lambda fid, p: self.store_document(fid, p, run_id))
        return self.handle('project', rel, self._kind(path), run_id=run_id)

    def import_run_folders(self):
        self.log(f'Pipeline outputs: {self.project_dir}')
        for folder, run_type in RUN_FOLDERS:
            base = self.project_dir / folder
            if not base.is_dir():
                continue
            for run_dir in sorted(p for p in base.iterdir() if p.is_dir()):
                run_id = run_dir.name
                folder_rel = run_dir.relative_to(self.project_dir).as_posix()
                self.con.execute('INSERT OR IGNORE INTO pipeline_runs (run_id, run_type, folder, created_at_utc, status)'
                                 ' VALUES (?, ?, ?, ?, ?)',
                                 (run_id, run_type, folder_rel, self._folder_time(run_id), 'no_results_file'))
                for path in sorted(p for p in run_dir.rglob('*') if p.is_file()):
                    self._run_file(run_id, run_type, folder_rel, path)

    def _forecast_results(self, file_id, path, run_id, folder):
        data = json.loads(path.read_text(encoding='utf-8'))
        multilevel = 'model_selection' in data
        config = data.get('configuration') or {}
        scope = data.get('target_column') or config.get('target_column')
        filters = config.get('filters')
        if filters:
            scope = f'{scope} {json.dumps(filters, sort_keys=True)}'
        status = data.get('monitoring_status') or data.get('deployment_decision') or 'completed'
        self.upsert_run(file_id, run_id, 'multilevel_forecast' if multilevel else 'forecast', folder,
                        data.get('created_at_utc') or self._folder_time(run_id), status, scope,
                        data.get('manager_summary') or data.get('summary'), data)
        rows = 1
        backtests = data.get('test_forecasts') or []
        rows += self.import_records(file_id, 'forecast_backtests', backtests, {'run_id': run_id},
                                    indexes=(('run_id',),))
        return rows

    def _trend_findings(self, file_id, path, run_id, folder):
        data = json.loads(path.read_text(encoding='utf-8'))
        return self.upsert_run(file_id, run_id, 'trend_anomaly', folder, self._folder_time(run_id), 'completed',
                               ', '.join(str(m) for m in data.get('metrics') or []), data.get('summary'), data)

    def _problems(self, file_id, path, run_id, folder):
        data = json.loads(path.read_text(encoding='utf-8'))
        details = {k: v for k, v in data.items() if k not in ('problems', 'evidence', 'sources')}
        self.upsert_run(file_id, run_id, 'problem_detection', folder,
                        data.get('generated_at_utc') or self._folder_time(run_id), data.get('status') or 'completed',
                        None, f'{len(data.get("problems") or [])} problems', details)
        extra = {'run_id': run_id}
        rows = 1 + self.import_records(file_id, 'detected_problems', data.get('problems') or [], extra,
                                       ('run_id', 'problem_id'))
        rows += self.import_records(file_id, 'problem_evidence', data.get('evidence') or [], extra,
                                    ('run_id', 'evidence_id'))
        rows += self.import_records(file_id, 'problem_sources', data.get('sources') or [], extra,
                                    ('run_id', 'source_id'))
        return rows

    def _decisions(self, file_id, path, run_id, folder):
        data = json.loads(path.read_text(encoding='utf-8'))
        details = {k: v for k, v in data.items() if k != 'decisions'}
        self.upsert_run(file_id, run_id, 'decision', folder, data.get('generated_at_utc') or self._folder_time(run_id),
                        data.get('status') or 'completed', None, f'{len(data.get("decisions") or [])} decisions',
                        details)
        return 1 + self.import_records(file_id, 'agent_decisions', data.get('decisions') or [], {'run_id': run_id},
                                       ('run_id', 'decision_id'), (('problem_id',), ('risk_level',)))

    # ------------------------------------------------------------------------------------------ models, registries
    def import_models_and_registries(self):
        artifacts = self.project_dir / 'ml/ml_outputs/artifacts'
        for meta in sorted((artifacts / 'models').glob('*/metadata.json')) if artifacts.is_dir() else ():
            rel = meta.relative_to(self.project_dir).as_posix()
            self._handled.add(rel)
            self.handle('project', rel, 'model_metadata', target='model_versions',
                        importer=lambda fid, p: self._model_metadata(fid, p))
        for registry in sorted(artifacts.rglob('forecast_registry.sqlite3')) if artifacts.is_dir() else ():
            rel = registry.relative_to(self.project_dir).as_posix()
            self._handled.add(rel)
            self.handle('project', rel, 'registry', target='registry_*',
                        importer=lambda fid, p, r=rel: self._registry(fid, p, r))
        for folder in OTHER_PROJECT_FOLDERS:
            base = self.project_dir / folder
            if not base.is_dir():
                continue
            for path in sorted(p for p in base.rglob('*') if p.is_file()):
                rel = path.relative_to(self.project_dir).as_posix()
                if rel in self._handled or rel.startswith('ml/ml_outputs/artifacts/runs/'):
                    continue
                self._handled.add(rel)
                if path.suffix.lower() == '.json' and path.stat().st_size <= MAX_DOCUMENT_BYTES:
                    self.handle('project', rel, 'ml_metadata', target='documents', importer=self.store_document)
                elif path.suffix.lower() in TEXT_SUFFIXES and path.stat().st_size <= MAX_DOCUMENT_BYTES:
                    self.handle('project', rel, 'report', target='documents', importer=self.store_document)
                elif path.suffix.lower() == '.csv':
                    table = self._project_output_table(path)
                    self.handle('project', rel, 'output_csv', target=table,
                                importer=lambda fid, p, t=table: self.import_csv(fid, p, t))
                else:
                    self.handle('project', rel, self._kind(path) if '.bak' not in path.name else 'backup')

    def _project_output_table(self, path):
        relative = path.relative_to(self.project_dir).with_suffix('').as_posix()
        return 'output_' + re.sub(r'[^0-9a-zA-Z]+', '_', relative).strip('_').lower()

    def import_other_output_folders(self):
        run_roots = {self.project_dir / folder for folder, _ in RUN_FOLDERS}
        covered_roots = run_roots | {self.project_dir / folder for folder in OTHER_PROJECT_FOLDERS}
        output_roots = []
        for path in self.project_dir.rglob('*'):
            if not path.is_dir() or not (path.name == 'outputs' or path.name.endswith('_outputs')):
                continue
            if any(path == root or root in path.parents for root in run_roots):
                continue
            output_roots.append(path)
        for base in sorted(output_roots):
            for path in sorted(p for p in base.rglob('*') if p.is_file()):
                rel = path.relative_to(self.project_dir).as_posix()
                if rel in self._handled or any(path == root or root in path.parents for root in covered_roots):
                    continue
                self._handled.add(rel)
                if path.suffix.lower() == '.csv':
                    table = self._project_output_table(path)
                    run_id = path.parent.name if path.parent != base else None
                    self.handle('project', rel, 'output_csv', run_id=run_id, target=table,
                                importer=lambda fid, p, t=table: self.import_csv(fid, p, t))
                elif path.suffix.lower() in {'.json'} | TEXT_SUFFIXES and path.stat().st_size <= MAX_DOCUMENT_BYTES:
                    self.handle('project', rel, 'report' if path.suffix.lower() != '.json' else 'run_metadata',
                                run_id=path.parent.name, target='documents',
                                importer=lambda fid, p, r=path.parent.name: self.store_document(fid, p, r))
                else:
                    self.handle('project', rel, self._kind(path))

    def _model_metadata(self, file_id, path):
        data = json.loads(path.read_text(encoding='utf-8'))
        test = data.get('final_test_metrics') or {}
        model_file = path.parent / 'model.joblib'
        record = {
            'version_id': data.get('version_id') or path.parent.name, 'model_name': data.get('model_name'),
            'created_at_utc': data.get('created_at_utc'), 'forecast_origin': data.get('forecast_origin'),
            'training_observations': data.get('training_observations'),
            'training_start': data.get('training_start'), 'training_end': data.get('training_end'),
            'forecast_horizon': data.get('forecast_horizon'), 'test_mae': test.get('mae'),
            'test_rmse': test.get('rmse'), 'test_smape': test.get('smape'),
            'target_column': (data.get('configuration') or {}).get('target_column'),
            'selection_rationale': data.get('selection_rationale'), 'promotion_reason': data.get('promotion_reason'),
            'deployment_event': data.get('deployment_event'),
            'model_file': model_file.relative_to(self.project_dir).as_posix() if model_file.is_file() else None,
            'metadata': data,
        }
        return self.import_records(file_id, 'model_versions', [record], key=('version_id',))

    def _registry(self, file_id, path, rel):
        source = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
        source.row_factory = sqlite3.Row
        rows = 0
        try:
            names = [r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
            for name in names:
                if name in REGISTRY_SKIP:
                    continue
                records = [dict(r) for r in source.execute(f'SELECT * FROM {q(name)}')]
                for record in records:
                    for k, v in record.items():
                        if isinstance(v, bytes):
                            record[k] = v.hex()
                rows += self.import_records(file_id, 'registry_' + name, records,
                                            {'registry': str(Path(rel).parent.as_posix())})
        finally:
            source.close()
        return rows

    # ------------------------------------------------------------------------------------------ entry points
    def run(self):
        started = utc_now()
        import_id = self.con.execute('INSERT INTO import_log (started_at_utc) VALUES (?)', (started,)).lastrowid
        self._handled = set()
        if self.data_dir.is_dir():
            self.import_data_folder()
        else:
            self.summary['missing'].append(str(self.data_dir))
        self.import_run_folders()
        self.import_models_and_registries()
        self.import_other_output_folders()
        self.con.execute('UPDATE import_log SET finished_at_utc = ?, summary_json = ? WHERE import_id = ?',
                         (utc_now(), json.dumps(self.summary), import_id))
        self.con.execute('PRAGMA optimize')
        return self.summary


def import_all(db_path=None, data_dir=None, project_dir=None, log=print):
    importer = Importer(db_path, data_dir, project_dir, log)
    try:
        return importer.run()
    finally:
        importer.close()


def sync_outputs(db_path=None, data_dir=None, project_dir=None, log=print):
    """Import current data and generated outputs, failing if any supported file could not be stored."""
    try:
        summary = import_all(db_path, data_dir, project_dir, log)
    except sqlite3.Error as error:
        raise RuntimeError(f'Could not open or update the CitySignal database: {error}') from error
    if summary['failed']:
        details = '; '.join(f"{item['file']}: {item['error']}" for item in summary['failed'])
        raise RuntimeError(f'CitySignal database sync failed: {details}')
    return summary


def verify_all(db_path=None, data_dir=None, project_dir=None):
    """Compare every registered file on disk with what the database recorded. Returns a list of problems."""
    db_path = Path(db_path or default_db_path())
    roots = {'data': Path(data_dir or data_root()), 'project': Path(project_dir or PROJECT_ROOT)}
    con = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    problems = []
    try:
        for root, rel, sha, status, table, rows, file_id in con.execute(
                'SELECT root, path, sha256, status, target_table, rows, file_id FROM files ORDER BY file_id'):
            path = roots[root] / rel
            if status == 'failed':
                problems.append(f'{rel}: import failed')
            elif not path.is_file():
                problems.append(f'{rel}: no longer on disk (its rows are kept)')
            elif Importer._sha256(path) != sha:
                problems.append(f'{rel}: changed since it was imported; run the import again')
            elif status == 'imported' and table and table not in ('documents', 'pipeline_runs', 'registry_*') \
                    and path.suffix.lower() == '.csv':
                stored = con.execute(f'SELECT COUNT(*) FROM {q(table)} WHERE source_file_id = ?', (file_id,)).fetchone()[0]
                if stored != rows:
                    problems.append(f'{rel}: {rows} rows recorded but {stored} in {table}')
    finally:
        con.close()
    return problems
