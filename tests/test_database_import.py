"""The database importer copies existing files exactly, safely and only once."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from action_agent.action_store import ActionStore
from database.importer import Importer, import_all, sync_outputs, verify_all


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


class DatabaseImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.data, self.project, self.db = root / 'data', root / 'project', root / 'citysignal.db'
        write(self.data / 'state/service_requests/canonical_current_state.csv',
              'unique_key,created_date,agency,incident_zip,latitude,status\n'
              '101,2026-08-04T00:00:14.000,DPR,07001,40.5,Closed\n'
              '102,2026-08-05T10:00:00.000,DOT,,,"Open, ""pending"""\n')
        write(self.data / 'processed/budget/expense_budget_core_2024_2026_processed.csv',
              'fiscal_year,agency_number,adopted_budget_amount,flag\n2024,056,121000,True\n2025,056,-5.25,False\n')
        write(self.data / 'raw/service_requests_incremental/download.csv', 'a,b\n1,2\n')
        write(self.data / 'processed/service_requests/extra_derived_output.csv', 'scope,count\ncitywide,4\n')
        write(self.data / 'quality_reports/x/report.json', '{"rows": 2}')
        run = self.project / 'ml/ml_outputs/artifacts/runs/2026-12-04_121443_agent_service_requests_DPR_d87859'
        write(run / 'forecasts.csv', 'timestamp,prediction,lower_95,upper_95\n2026-12-01,2333.9,1388.3,3279.5\n')
        write(run / 'results.json', json.dumps({
            'run_id': 'x', 'created_at_utc': '2026-12-04T12:14:43+00:00', 'monitoring_status': 'healthy',
            'configuration': {'target_column': 'service_requests', 'filters': {'agency': 'DPR'}},
            'test_forecasts': [{'timestamp': '2026-11-01', 'actual': 100.0, 'prediction': 90.5}],
            'manager_summary': 'All good'}))
        write(run / 'forecast_chart.png', 'not really a png')
        problems = self.project / 'problem_detection/problem_detection_outputs/2026-12-04_154635_phase4_416748bd'
        write(problems / 'problems.json', json.dumps({
            'status': 'completed', 'problems': [{'problem_id': 'p1', 'scope': {'agency': 'DPR'}, 'signals': [1, 2]}],
            'evidence': [{'evidence_id': 'e1', 'value': 3}], 'sources': []}))
        verification = self.project / 'verification_agent/verification_outputs/2026-12-04_verification/checks.csv'
        write(verification, 'check,status\nforecast,pass\n')
        write(self.project / 'ml/ml_outputs/studies/summary.csv', 'family,score\nbaseline,0.5\n')

    def run_import(self):
        return import_all(self.db, self.data, self.project, log=None)

    def query(self, sql, *args):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def test_values_types_and_codes_are_kept_exactly(self):
        summary = self.run_import()
        self.assertEqual(summary['failed'], [])
        rows = self.query('SELECT unique_key, typeof(unique_key), incident_zip, latitude, status'
                          ' FROM service_requests ORDER BY unique_key')
        self.assertEqual(rows, [('101', 'text', '07001', 40.5, 'Closed'), ('102', 'text', None, None, 'Open, "pending"')])
        self.assertEqual(self.query('SELECT agency_number, adopted_budget_amount, flag FROM budget_lines'),
                         [('056', 121000.0, 1), ('056', -5.25, 0)])
        with self.assertRaises(sqlite3.IntegrityError):  # the request key is a real primary key
            con = sqlite3.connect(self.db)
            try:
                con.execute("INSERT INTO service_requests (unique_key, source_file_id) VALUES ('101', 1)")
            finally:
                con.close()

    def test_pipeline_outputs_become_runs_and_tables(self):
        self.run_import()
        runs = dict(self.query('SELECT run_type, status FROM pipeline_runs'))
        self.assertEqual(runs, {'forecast': 'healthy', 'problem_detection': 'completed'})
        self.assertEqual(self.query('SELECT run_id, level, prediction FROM forecast_predictions'),
                         [('2026-12-04_121443_agent_service_requests_DPR_d87859', 'single', 2333.9)])
        self.assertEqual(self.query('SELECT actual, prediction FROM forecast_backtests'), [(100.0, 90.5)])
        scope = self.query('SELECT scope FROM detected_problems')[0][0]
        self.assertEqual(json.loads(scope), {'agency': 'DPR'})
        self.assertEqual(self.query("SELECT json_extract(content, '$.rows') FROM documents d JOIN files f"
                                    " ON f.file_id = d.file_id WHERE f.kind = 'quality_report'"), [(2,)])
        kinds = dict(self.query("SELECT kind, status FROM files WHERE kind IN ('chart', 'raw_download')"))
        self.assertEqual(kinds, {'chart': 'referenced', 'raw_download': 'referenced'})

    def test_unmapped_processed_and_other_output_csvs_are_imported(self):
        summary = self.run_import()
        self.assertEqual(summary['failed'], [])
        self.assertEqual(self.query('SELECT scope, count FROM processed_service_requests_extra_derived_output'),
                         [('citywide', 4)])
        self.assertEqual(self.query('SELECT "check", status FROM output_verification_agent_verification_outputs_2026_12_04_verification_checks'),
                         [('forecast', 'pass')])
        self.assertEqual(self.query('SELECT family, score FROM output_ml_ml_outputs_studies_summary'),
                         [('baseline', 0.5)])

    def test_rerunning_skips_unchanged_files_and_replaces_changed_ones(self):
        first = self.run_import()
        second = self.run_import()
        self.assertEqual(second['imported'], [])
        self.assertEqual(second['skipped'], len(first['imported']) + first['referenced'])
        write(self.data / 'state/service_requests/canonical_current_state.csv',
              'unique_key,created_date,agency,incident_zip,latitude,status\n103,2026-09-01,HPD,10001,40.7,Open\n')
        third = self.run_import()
        self.assertEqual([i['table'] for i in third['imported']], ['service_requests'])
        self.assertEqual(self.query('SELECT unique_key FROM service_requests'), [('103',)])
        self.assertEqual(verify_all(self.db, self.data, self.project), [])

    def test_a_file_that_cannot_be_imported_is_rolled_back_and_reported(self):
        self.run_import()
        write(self.data / 'state/service_requests/canonical_current_state.csv',
              'unique_key,created_date,agency,incident_zip,latitude,status\n104,2026-09-01,HPD\n')  # short line
        summary = self.run_import()
        self.assertEqual(len(summary['failed']), 1)
        self.assertEqual(self.query('SELECT unique_key FROM service_requests ORDER BY 1'), [('101',), ('102',)])
        self.assertIn('import failed', verify_all(self.db, self.data, self.project)[0])
        with self.assertRaisesRegex(RuntimeError, 'database sync failed'):
            sync_outputs(self.db, self.data, self.project, log=None)

    def test_source_files_are_never_changed(self):
        before = {p: p.read_bytes() for p in list(self.data.rglob('*')) + list(self.project.rglob('*')) if p.is_file()}
        self.run_import()
        after = {p: p.read_bytes() for p in before}
        self.assertEqual(before, after)

    def test_importer_closes_cleanly(self):
        importer = Importer(self.db, self.data, self.project, log=None)
        importer.close()
        self.assertTrue(self.db.is_file())

    def test_pipeline_and_action_schemas_coexist_in_the_same_database(self):
        self.run_import()
        ActionStore(self.db)
        tables = {row[0] for row in self.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertTrue({'files', 'pipeline_runs', 'service_requests', 'actions', 'action_reviews'} <= tables)


if __name__ == '__main__':
    unittest.main()
