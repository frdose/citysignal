"""Intelligence Operations infrastructure: real-data loading, database upgrade, Gmail plumbing, CLIs."""
import io
import json
import shutil
import sqlite3
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest import mock

from action_agent import feasibility as fz
from action_agent import gmail_channel as gm
from action_agent.action_store import ActionStore
from action_agent.operations_data import OperationalData, data_root
from tests.action_test_support import ROOT
from tests.operations_support import (HIGH_REFRESH, LOW_WATCH, MANAGER, fresh_store, ops_test_config, write_config,
                                      write_data_root)

REAL_DATA = data_root()


def isolated_env(directory):
    """Child-process environment that can never reach the user's real Gmail settings."""
    env = {k: v for k, v in os.environ.items() if not k.startswith('CITYSIGNAL_GMAIL')
           and k != 'CITYSIGNAL_MANAGER_EMAILS'}
    env.update({'CITYSIGNAL_GMAIL_ENV': str(Path(directory) / 'no-gmail.env'), 'CITYSIGNAL_AGENT_BUS': 'off',
                'CITYSIGNAL_GMAIL_TOKEN': str(Path(directory) / 'no-token.json')})
    return env
REAL_BUDGET = REAL_DATA / 'processed/budget/expense_budget_core_2024_2026_processed.csv'


@unittest.skipUnless(REAL_BUDGET.exists(), f'Real CitySignal_Data not found at {REAL_DATA}')
class RealDatasetTests(unittest.TestCase):
    """The loader against the team's actual processed files, recomputed independently with pandas."""

    def test_budget_totals_match_an_independent_calculation(self):
        import pandas as pd
        frame = pd.read_csv(REAL_BUDGET, low_memory=False)
        data = OperationalData(REAL_DATA)
        for agency in sorted(frame['citysignal_agency'].dropna().unique()):
            latest = frame[frame['citysignal_agency'] == agency]['fiscal_year'].max()
            rows = frame[(frame['citysignal_agency'] == agency) & (frame['fiscal_year'] == latest)]
            ps = rows[rows['budget_service_type'] == 'Personal Service']
            context = data.budget_context(agency)
            self.assertEqual(context['fiscal_year'], latest)
            self.assertAlmostEqual(context['current_modified_budget'], rows['current_modified_budget_amount'].sum())
            self.assertAlmostEqual(context['budgeted_positions'], ps['current_modified_budget_position'].sum())
            self.assertAlmostEqual(context['personal_service_cost_per_position'],
                                   ps['current_modified_budget_amount'].sum() / ps['current_modified_budget_position'].sum())

    def test_facility_counts_match_the_published_context_table(self):
        import pandas as pd
        path = REAL_DATA / 'processed/facilities/facilities_core_agency_borough_context.csv'
        if not path.exists():
            self.skipTest('facility context file not present')
        frame = pd.read_csv(path)
        data = OperationalData(REAL_DATA)
        for row in frame.itertuples():
            self.assertEqual(data.facilities_in(row.citysignal_agency, row.borough_analysis)['facility_count'],
                             row.facility_count)
        self.assertFalse(data.facilities_in('HPD', 'BRONX')['available'])  # HPD is not in the facility mapping

    def test_real_actions_with_the_shipped_configuration_approve_only_verified_low_risk_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            store = fresh_store(directory)
            from action_agent.operations import assess_all
            summary = assess_all(store, OperationalData(REAL_DATA), fz.load_config())
            self.assertEqual(summary['auto_approved'], 1)
            approved = [a for a in store.list_actions() if a['approval_mode'] == 'AUTOMATIC']
            self.assertEqual([a['action_id'] for a in approved], [LOW_WATCH])
            self.assertTrue(all(a['risk_level'] == 'LOW' for a in approved))
            self.assertFalse([a for a in store.list_actions(review_statuses=['PENDING_REVIEW'], risk_levels=['LOW'])])
            context = store.latest_assessment(LOW_WATCH)['budget']['agency_context']
            self.assertEqual(context['agency'], 'DSNY')
            self.assertTrue(context['available'])


class DatabaseUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'action_tracking.db'
        shutil.copy(ROOT / 'action_agent/action_tracking.db', self.path)
        with closing(sqlite3.connect(self.path)) as con:
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'"
                                                " AND name NOT LIKE 'sqlite_%'")]
            self.before = {t: con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables}
            self.actions = con.execute('SELECT * FROM actions ORDER BY action_id').fetchall()

    def test_real_tracking_database_is_backed_up_and_upgraded_without_changes_to_records(self):
        store = ActionStore(self.path)
        self.assertIsNotNone(store.backup_path)
        self.assertIn('backup-before-operations-v1', Path(store.backup_path).name)
        with closing(sqlite3.connect(store.backup_path)) as backup:
            self.assertEqual(backup.execute('SELECT COUNT(*) FROM actions').fetchone()[0], self.before['actions'])
        with closing(sqlite3.connect(self.path)) as con:
            for table, count in self.before.items():
                if table != 'schema_info':
                    self.assertEqual(con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], count, table)
            after = con.execute('SELECT * FROM actions ORDER BY action_id').fetchall()
            self.assertEqual([row[:len(self.actions[0])] for row in after], self.actions)  # only a column appended
            info = dict(con.execute('SELECT key, value FROM schema_info').fetchall())
            self.assertEqual((info['schema_version'], info['operations_version']), ('2', '1'))
            # Row triggers only fire on existing rows; append-only behaviour on filled tables is tested in
            # the scenario tests, so here the triggers are checked to exist.
            triggers = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
            for table in ('decision_log', 'action_assessments', 'inbound_emails', 'reviewer_contact_events'):
                self.assertTrue({f'{table}_no_update', f'{table}_no_delete'} <= triggers, table)
        self.assertIsNone(ActionStore(self.path).backup_path)  # opened again: no second backup

    def test_power_bi_export_includes_the_decision_log_and_assessments(self):
        store = ActionStore(self.path)
        written = store.export_powerbi(Path(self.temp.name) / 'exports')
        self.assertIn('fact_decision_log.csv', written)
        self.assertIn('fact_action_assessments.csv', written)
        self.assertEqual(written['fact_actions.csv'], self.before['actions'])


class EmailParsingTests(unittest.TestCase):
    def test_command_formats(self):
        cases = {
            'APPROVE – CASE-001': ('APPROVE', 'CASE-001', ''),
            'approve - case-012': ('APPROVE', 'CASE-012', ''),
            'REJECT - CASE-001 - Budget is insufficient.': ('REJECT', 'CASE-001', 'Budget is insufficient.'),
            'MODIFY — CASE-001 — Use a less expensive intervention.': ('MODIFY', 'CASE-001',
                                                                       'Use a less expensive intervention.'),
            'DEFER: CASE-001: Wait until next month': ('DEFER', 'CASE-001', 'Wait until next month'),
        }
        for text, expected in cases.items():
            self.assertEqual(gm.parse_command(text), expected, text)

    def test_quoted_text_and_signatures_are_ignored(self):
        self.assertEqual(gm.parse_command('\n> APPROVE - CASE-001\nREJECT - CASE-002 - no')[0], 'REJECT')
        self.assertIsNone(gm.parse_command('Thanks!\nAPPROVE - CASE-001')[0])
        self.assertIsNone(gm.parse_command('On Fri, 20 Nov 2026 CitySignal wrote:\nAPPROVE - CASE-001')[0])
        self.assertIsNone(gm.parse_command('APPROVED it')[0])

    def test_case_from_subject_only_when_unambiguous(self):
        self.assertEqual(gm.parse_command('APPROVE', 'Re: [CitySignal] CASE-004')[1], 'CASE-004')
        self.assertIsNone(gm.parse_command('APPROVE', 'Re: CASE-004 and CASE-005')[0])

    def test_sender_authentication(self):
        ok = {'authentication-results': 'mx.google.com; dkim=pass header.i=@example.org; '
                                        'dmarc=pass (p=NONE) header.from=example.org'}
        self.assertTrue(gm.sender_authenticated(ok, 'a@example.org', 'me@x.org', ['INBOX']))
        self.assertFalse(gm.sender_authenticated(ok, 'a@other.org', 'me@x.org', ['INBOX']))
        self.assertFalse(gm.sender_authenticated({}, 'a@example.org', 'me@x.org', ['INBOX']))
        fail = {'authentication-results': 'mx.google.com; dkim=fail; dmarc=fail header.from=example.org'}
        self.assertFalse(gm.sender_authenticated(fail, 'a@example.org', 'me@x.org', ['INBOX']))
        self.assertTrue(gm.sender_authenticated({}, 'me@x.org', 'me@x.org', ['SENT']))


class GmailSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.secret = self.dir / 'client.json'
        self.secret.write_text(json.dumps({'installed': {'client_id': 'cid', 'client_secret': 'csecret',
                                                         'token_uri': 'https://oauth2.example/token'}}))

    def test_settings_come_from_an_env_file_and_report_what_is_missing(self):
        env_file = self.dir / 'gmail.env'
        env_file.write_text(f'# comment\nCITYSIGNAL_MANAGER_EMAILS = "{MANAGER}; Other@Example.org"\n'
                            f'CITYSIGNAL_GMAIL_CLIENT_SECRET={self.secret}\n'
                            f'CITYSIGNAL_GMAIL_TOKEN={self.dir / "token.json"}\n')
        settings = gm.GmailSettings.load(env={}, env_file=env_file)
        self.assertEqual(settings.manager_emails, (MANAGER, 'other@example.org'))
        self.assertFalse(settings.ready)
        self.assertIn('Not authorised yet', settings.problems[0])
        self.assertFalse(gm.GmailSettings.load(env={}, env_file=self.dir / 'missing.env').ready)

    def test_oauth_consent_uses_pkce_and_stores_only_a_refresh_token_outside_the_project(self):
        token_file = self.dir / 'private' / 'token.json'
        settings = gm.GmailSettings(manager_emails=(MANAGER,), client_secret_file=self.secret, token_file=token_file)
        exchanged = {}

        def fake_post(url, fields, opener=None):
            exchanged.update(fields, url=url)
            return {'access_token': 'short-lived', 'refresh_token': 'long-lived', 'scope': ' '.join(gm.SCOPES)}

        printed = io.StringIO()

        def browser():
            for _ in range(100):
                text = printed.getvalue()
                if 'http' in text:
                    break
                time.sleep(0.05)
            url = text.strip().splitlines()[-1]
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(query['code_challenge_method'], ['S256'])
            self.assertEqual(query['scope'][0].split(), list(gm.SCOPES))
            callback = query['redirect_uri'][0] + '?' + urllib.parse.urlencode(
                {'code': 'auth-code', 'state': query['state'][0]})
            urllib.request.urlopen(callback, timeout=5).read()

        with mock.patch.object(gm, '_post_form', fake_post), redirect_stdout(printed):
            thread = threading.Thread(target=browser)
            thread.start()
            path = gm.authorize(settings, open_browser=False)
            thread.join()
        self.assertEqual(json.loads(path.read_text()), {'refresh_token': 'long-lived', 'scope': ' '.join(gm.SCOPES)})
        self.assertEqual((exchanged['code'], exchanged['grant_type']), ('auth-code', 'authorization_code'))
        self.assertGreater(len(exchanged['code_verifier']), 43)

    def test_expired_access_token_is_refreshed_once(self):
        token = self.dir / 'token.json'
        token.write_text(json.dumps({'refresh_token': 'long-lived'}))
        settings = gm.GmailSettings(manager_emails=(MANAGER,), client_secret_file=self.secret, token_file=token)
        calls = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(request, timeout=None):
            calls.append(request.full_url)
            if request.full_url.endswith('/token'):
                return Response(json.dumps({'access_token': f'token{len(calls)}'}).encode())
            if request.headers.get('Authorization') == 'Bearer token1':
                raise urllib.error.HTTPError(request.full_url, 401, 'expired', {}, io.BytesIO(b''))
            return Response(json.dumps({'emailAddress': 'me@example.org'}).encode())

        transport = gm.GoogleTransport(settings, opener=opener)
        self.assertEqual(transport.request('GET', '/profile'), {'emailAddress': 'me@example.org'})
        self.assertEqual([c.rsplit('/', 1)[-1] for c in calls], ['token', 'profile', 'token', 'profile'])


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.store = fresh_store(self.dir)
        self.root = write_data_root(self.dir)
        self.config = write_config(self.dir, ops_test_config())

    def cli(self, *args):
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'run_citysignal_operations.py'), '--db',
                                 str(self.store.path), '--config', str(self.config), '--data-root', str(self.root), *args],
                                cwd=ROOT, capture_output=True, text=True, timeout=120, env=isolated_env(self.dir))
        return result.returncode, result.stdout + result.stderr

    def test_check_assess_and_history(self):
        code, out = self.cli('check')
        self.assertEqual(code, 0, out)
        self.assertIn('budget', out)
        self.assertIn('Gmail: not ready', out)
        code, out = self.cli('assess')
        self.assertEqual(code, 0, out)
        self.assertIn('1 approved automatically', out)
        self.assertIn('Approval emails not sent - Gmail is not ready', out)
        ref = self.store.case_refs()[LOW_WATCH]
        code, out = self.cli('history', ref)
        self.assertEqual(code, 0, out)
        self.assertIn('AUTO_APPROVE', out)
        self.assertIn('Automatically Approved', out)

    def test_review_cli_links_an_email_and_records_the_cli_channel(self):
        script = str(ROOT / 'run_citysignal_action_review.py')
        result = subprocess.run([sys.executable, '-B', script, '--db', str(self.store.path), 'set-email', 'Rana',
                                 '--email', 'rana@example.org', '--actor', 'Aya'], cwd=ROOT, capture_output=True,
                                text=True, timeout=60, env=isolated_env(self.dir))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.store.get_reviewer('Rana')['email'], 'rana@example.org')
        result = subprocess.run([sys.executable, '-B', script, '--db', str(self.store.path), 'review', HIGH_REFRESH,
                                 '--decision', 'REJECT', '--reviewer', 'Rana', '--comment', 'Not now'],
                                cwd=ROOT, capture_output=True, text=True, timeout=60, env=isolated_env(self.dir))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        event = [e for e in self.store.decision_history(action_id=HIGH_REFRESH) if e['event'] == 'REJECT'][0]
        self.assertEqual(event['channel'], 'cli')

    def test_email_addresses_are_unique_and_need_permission(self):
        from action_agent.action_store import PermissionDenied, ReviewError
        with self.assertRaises(ReviewError):
            self.store.set_reviewer_email('Rana', MANAGER, actor='Aya')  # already Aya's
        with self.assertRaises(PermissionDenied):
            self.store.set_reviewer_email('Rana', 'x@example.org', actor='Asiya')  # not an administrator
        self.store.set_reviewer_email('Asiya', 'asiya2@example.org', actor='Asiya')  # own address


class ChainTests(unittest.TestCase):
    def test_with_operations_adds_the_assessment_after_phase_5b_only_when_asked(self):
        from run_citysignal_agents import run_agents
        with tempfile.TemporaryDirectory() as directory:
            root, calls = Path(directory), []

            def fake(command, **kwargs):
                calls.append(Path(command[2]).name)
                if command[2].endswith('run_citysignal_problem_detection.py'):
                    output = Path(command[command.index('--output-dir') + 1]) / 'new'
                    output.mkdir(parents=True)
                    (output / 'problems.json').write_text('{"phase":4,"status":"completed"}')
                    (output / 'acceptance.json').write_text('{"status":"pass"}')
                if command[2].endswith('run_citysignal_decision_agent.py'):
                    output = root / 'decision_agent/decision_outputs/new'
                    output.mkdir(parents=True)
                    (output / 'decisions.json').write_text('{}')
                return subprocess.CompletedProcess(command, 0)

            self.assertEqual(run_agents(root, runner=fake, with_operations=True), 0)
            self.assertEqual(calls, ['run_citysignal_problem_detection.py', 'run_citysignal_decision_agent.py',
                                     'run_citysignal_action_agent.py', 'run_citysignal_operations.py'])


if __name__ == '__main__':
    unittest.main()
