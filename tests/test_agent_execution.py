"""Actions carried out by the agent: approval gate, planning, results, audit and freshness limits.

Every test uses a temporary database and message board and a stand-in for the pipeline scripts."""
import io
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from unittest.mock import patch

from action_agent import agent_launcher, execution_report, execution_ui
from action_agent import executor as ex
from action_agent.action_store import AGENT_TEMPLATES, ROLES, PermissionDenied, ReviewError
from action_agent.operations import assess_all
from agent_bus.message_board import MessageBoard
from decision_agent import decision_agent as da
from tests.app_stub import AppSession, Recorder, RerunRequested
from tests.operations_support import HIGH_REFRESH, LOW_WATCH, MEDIUM_INVESTIGATE, fresh_store
from verification_agent.verification_agent import Verifier, audit_executions

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
# A published run with out-of-date survey evidence (the fixture run has none).
SURVEY_RUN = ex.ROOT / 'action_agent/action_outputs/2026-12-15_112513_phase5b_baca6c33/actions.json'


class FakePipeline:
    """Answers evidence requests and returns reports in the agents' real shape; starts no process."""

    def __init__(self, board, directory):
        self.board, self.directory = board, Path(directory)
        self.calls, self.problems, self.failed_cases, self.bad_decisions = [], {}, set(), set()
        self.model, self.data_error, self.saved_month = True, None, None

    def model_ready(self):
        return self.model

    def newest_service_month(self, current_month):
        return self.saved_month

    def update_service_requests(self):
        self.calls.append('data')
        if self.data_error:
            raise ex.ExecutionError(self.data_error)

    def answer_requests(self, case_keys):
        self.calls.append('requests')
        for recipient in ('monitoring_agent', 'forecasting_agent'):
            for request in self.board.open_requests(recipient):
                if request['case_key'] in case_keys:
                    failed = request['case_key'] in self.failed_cases
                    self.board.reply(request['message_id'], recipient, {
                        'summary': 'x', 'run_directory': 'ml', 'forecast': [{'month': '2026-12', 'prediction': 1}]},
                        status='failed' if failed else 'answered')

    def detect(self, with_model, group_ids=()):
        self.explained = list(group_ids)
        self.calls.append('detect_full' if with_model else 'detect_quick')
        path = self.directory / 'problems.json'
        problems = [{'group_id': g, 'problem_id': 'p_' + str(i), 'signals': s}
                    for i, (g, s) in enumerate(self.problems.items())]
        path.write_text('{}')
        return path, {'coverage': {}, 'problems': problems}

    def decide(self, phase4_path, problem_id):
        self.calls.append('decide')
        bad = problem_id in self.bad_decisions
        return phase4_path, {'errors': [], 'integrity': {'changed_during_run': []}, 'decisions': [
            {'problem_id': problem_id, 'agent_status': 'failed' if bad else 'completed', 'decision': 'INVESTIGATE',
             'assessment': {'risk_level': 'MEDIUM'}}]}

    def propose(self, phase5_path, problem_id):
        self.calls.append('propose')
        return phase5_path, {'errors': [], 'acceptance': {'status': 'pass'}, 'actions': [{}, {}]}


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.store = fresh_store(self.dir)
        self.board = MessageBoard(self.dir / 'board.sqlite3')
        self.store.message_board = self.board
        self.config = ex.load_config()
        self.pipeline = FakePipeline(self.board, self.dir)
        self.assessed = 0
        self.now = NOW

    def approve(self, action_id, by='Aya'):
        return self.store.review_action(action_id, 'APPROVE', by, 'Go ahead.', now='2026-11-01T09:00:00+00:00')

    def auto_approve(self, action_id=LOW_WATCH, passed=True):
        assessment = {'approval': {'route': 'AUTO_APPROVE', 'label': 'x', 'reasons': ['every check passed'],
                                   'rules': [{'rule': 'risk', 'passed': passed}]},
                      'feasibility': {'status': 'FEASIBLE'}, 'budget': {'status': 'OK', 'estimated_cost': {'value': 0}},
                      'missing_information': [], 'config_sha256': 'x'}
        return self.store.record_assessment(action_id, assessment, now='2026-11-01T09:00:00+00:00')

    def execute(self, **options):
        def assess(store):
            self.assessed += 1
        return ex.execute(self.store, self.config, self.board, pipeline=self.pipeline, outputs=self.dir / 'runs',
                          now=lambda: self.now, assess=assess, echo=lambda text: None, **options)

    def status(self, action_id):
        return self.store.get_action(action_id)['status']

    def action(self, template, **match):
        return next(a for a in (self.store.get_action(r['action_id']) for r in self.store.list_actions())
                    if a['template_id'] == template and all(a[k] == v for k, v in match.items()))

    def siblings(self, action, template):
        return [a for a in (self.store.get_action(r['action_id']) for r in self.store.list_actions())
                if a['decision_key'] == action['decision_key'] and a['template_id'] == template]


class ApprovalGateTests(Case):
    def test_nothing_runs_without_approval(self):
        self.assertEqual(self.execute()['results'], [])
        self.assertEqual(self.pipeline.calls, [])
        self.assertEqual(self.store.agent_executions(), [])
        for row in self.store.list_actions():
            with self.assertRaises(PermissionDenied):
                self.store.start_agent_execution(row['action_id'], 'r', 'x')

    def test_human_jobs_are_refused_even_when_approved(self):
        self.approve(MEDIUM_INVESTIGATE)
        with self.assertRaisesRegex(PermissionDenied, 'People carry out'):
            self.store.start_agent_execution(MEDIUM_INVESTIGATE, 'r', 'x')

    def test_high_risk_runs_only_after_a_senior_manager_approves(self):
        with self.assertRaises(PermissionDenied):
            self.approve(HIGH_REFRESH, by='Tala')   # tactical manager: not senior enough
        self.assertIsNotNone(self.store.agent_readiness(HIGH_REFRESH))
        self.approve(HIGH_REFRESH)
        self.assertEqual(self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x'), 1)
        log = self.store.agent_executions(HIGH_REFRESH)[0]
        self.assertEqual((log['approval_mode'], log['approved_by'], log['risk_level']), ('HUMAN', 'Aya', 'HIGH'))
        self.assertEqual(self.status(HIGH_REFRESH), 'IN_PROGRESS')

    def test_approval_flag_without_a_review_record_is_refused(self):
        with closing(sqlite3.connect(self.store.path)) as con:
            con.execute("UPDATE actions SET review_status='APPROVED', status='PENDING', approval_mode='HUMAN'"
                        ' WHERE action_id=?', (HIGH_REFRESH,))
            con.commit()
        self.assertIn('no recorded manager approval', self.store.agent_readiness(HIGH_REFRESH))

    def test_higher_risk_marked_automatic_is_refused(self):
        with closing(sqlite3.connect(self.store.path)) as con:
            con.execute("UPDATE actions SET review_status='APPROVED', status='PENDING', approval_mode='AUTOMATIC'"
                        ' WHERE action_id=?', (HIGH_REFRESH,))
            con.commit()
        self.assertIn('Only LOW-risk', self.store.agent_readiness(HIGH_REFRESH))

    def test_low_risk_automatic_approval_is_enough_only_when_every_check_passed(self):
        self.auto_approve(passed=False)
        self.assertIsNotNone(self.store.agent_readiness(LOW_WATCH))
        self.auto_approve()
        self.assertIsNone(self.store.agent_readiness(LOW_WATCH))

    def test_modified_rejected_deferred_and_superseded_actions_are_refused(self):
        self.store.review_action(HIGH_REFRESH, 'MODIFY', 'Aya', 'Change', modified_title='Phone the agency instead')
        self.assertIn('changed the wording', self.store.agent_readiness(HIGH_REFRESH))
        other = self.action('refresh_rerun', review_status='PENDING_REVIEW')['action_id']
        self.store.review_action(other, 'DEFER', 'Aya', 'Later')
        self.assertIn('Waiting for manager', self.store.agent_readiness(other))
        self.approve(other)
        with closing(sqlite3.connect(self.store.path)) as con:
            con.execute("UPDATE decisions SET superseded_by_phase5_run='new' WHERE decision_key=?",
                        (self.store.get_action(other)['decision_key'],))
            con.commit()
        self.assertIn('newer decision', self.store.agent_readiness(other))

    def test_action_taken_over_by_a_manager_is_left_alone(self):
        self.approve(HIGH_REFRESH)
        self.store.update_status(HIGH_REFRESH, 'IN_PROGRESS', 'Aya')
        self.assertIn('A manager is handling', self.store.agent_readiness(HIGH_REFRESH))

    def test_one_start_at_a_time_and_a_hard_attempt_limit(self):
        self.approve(HIGH_REFRESH)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x', max_attempts=2, now=now.isoformat())
        self.assertIn('already working', self.store.agent_readiness(HIGH_REFRESH, now=now.isoformat()))
        later = (now + timedelta(hours=13)).isoformat()   # the first run crashed and never reported back
        self.assertEqual(self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x', max_attempts=2, now=later), 2)
        self.store.finish_agent_execution(HIGH_REFRESH, 2, 'RETRY', 'x', now=later)
        self.assertIn('used all 2', self.store.agent_readiness(HIGH_REFRESH, max_attempts=2))

    def test_execution_log_cannot_be_changed(self):
        self.approve(HIGH_REFRESH)
        self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x')
        with closing(sqlite3.connect(self.store.path)) as con:
            for sql in ("UPDATE agent_executions SET note='y'", 'DELETE FROM agent_executions'):
                with self.assertRaises(sqlite3.IntegrityError):
                    con.execute(sql)

    def test_manager_status_wins_over_a_late_result(self):
        self.approve(HIGH_REFRESH)
        attempt = self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x')
        self.store.update_status(HIGH_REFRESH, 'CANCELLED', 'Aya', 'Not needed')
        self.store.finish_agent_execution(HIGH_REFRESH, attempt, 'COMPLETED', 'Done')
        self.assertEqual(self.status(HIGH_REFRESH), 'CANCELLED')
        with self.assertRaises(ReviewError):
            self.store.finish_agent_execution(HIGH_REFRESH, attempt, 'COMPLETED', 'Again')

    def test_configuration_cannot_extend_the_allowed_actions(self):
        path = self.dir / 'c.json'
        path.write_text(json.dumps({**self.config, 'enabled_templates': ['plan_capacity']}))
        with self.assertRaises(ValueError):
            ex.load_config(path)
        self.assertNotIn('assign_owner', AGENT_TEMPLATES)
        self.assertNotIn('plan_capacity', AGENT_TEMPLATES)


class RefreshTests(Case):
    def refresh(self, metric):
        for row in self.store.list_actions():
            action = self.store.get_action(row['action_id'])
            signal = ex.stale_metric(action) if action['template_id'] == 'refresh_metric' else None
            if signal and signal['metric'] == metric:
                self.approve(action['action_id'])
                return action
        self.skipTest('no such action in the published run')

    def signal(self, metric, days):
        return {'metric': metric, 'period': (NOW.date() - timedelta(days=days)).isoformat(), 'classification': 'x'}

    def test_recent_evidence_completes_and_tells_the_other_agents(self):
        action = self.refresh('resolution_time')
        self.pipeline.problems[action['group_id']] = [self.signal('resolution_time', 105)]
        result = self.execute()['results']
        self.assertEqual([r['result'] for r in result], ['COMPLETED'])
        self.assertEqual(self.status(action['action_id']), 'COMPLETED')
        sent = [m for m in self.board.all_messages() if m['topic'] == 'action_status']
        self.assertEqual([(m['sender'], m['payload']['to_status']) for m in sent],
                         [('action_agent', 'IN_PROGRESS'), ('action_agent', 'COMPLETED')])
        self.assertNotIn('detect_full', self.pipeline.calls)   # the decision is not re-run without its own approval

    def test_old_service_data_is_updated_first_and_recent_data_is_not(self):
        action = self.refresh('resolution_time')
        self.pipeline.problems[action['group_id']] = [self.signal('resolution_time', 10)]
        age = (NOW.date() - datetime.fromisoformat(ex.stale_metric(action)['period']).date()).days
        self.execute()
        self.assertEqual('data' in self.pipeline.calls, age > 125)

    def test_failed_data_update_is_retried_later_then_blocked(self):
        action = self.refresh('resolution_time')
        self.now = NOW + timedelta(days=120)
        self.pipeline.data_error = 'No internet'
        results = []
        for _ in range(3):
            results += [r['result'] for r in self.execute()['results']]
            self.assertEqual(self.execute()['results'], [])   # not again before the waiting time is over
            self.now += timedelta(hours=25)
        self.assertEqual(results, ['RETRY', 'RETRY', 'BLOCKED'])
        self.assertEqual(self.status(action['action_id']), 'BLOCKED')
        self.assertNotIn('requests', self.pipeline.calls)

    def test_survey_data_is_never_updated_and_old_survey_evidence_is_blocked(self):
        if not SURVEY_RUN.exists():
            self.skipTest('published run not in this copy of the project')
        self.store.import_action_report(json.loads(SURVEY_RUN.read_text(encoding='utf-8')))
        action = self.refresh('resolution_satisfaction')
        self.pipeline.problems[action['group_id']] = [self.signal('resolution_satisfaction', 136)]
        result = self.execute()['results'][0]
        self.assertEqual(result['result'], 'BLOCKED')
        self.assertIn('does not download survey data', result['note'])
        self.assertNotIn('data', self.pipeline.calls)
        self.assertEqual(self.store.get_action(action['action_id'])['escalations'][-1]['reason_code'], 'ACTION_BLOCKED')
        rerun = self.siblings(action, 'refresh_rerun')[0]
        self.approve(rerun['action_id'])
        self.assertEqual(self.execute()['results'], [])
        self.assertEqual(self.status(rerun['action_id']), 'PENDING')

    def test_failed_request_is_retried(self):
        action = self.refresh('resolution_time')
        self.pipeline.failed_cases.add(action['group_id'])
        self.assertEqual(self.execute()['results'][0]['result'], 'RETRY')
        self.assertEqual(self.status(action['action_id']), 'IN_PROGRESS')

    def test_crash_still_records_a_result(self):
        self.refresh('resolution_time')
        self.pipeline.detect = lambda with_model: 1 / 0
        self.assertIn('ZeroDivisionError', self.execute()['results'][0]['note'])
        self.assertFalse((self.dir / 'runs/.running').exists())


class RerunTests(Case):
    def approved_case(self):
        rerun = self.action('refresh_rerun')
        for action in self.siblings(rerun, 'refresh_metric'):
            self.approve(action['action_id'])
        self.pipeline.problems[rerun['group_id']] = [
            {'metric': m, 'period': '2026-10-01', 'classification': 'x'}
            for m in ('resolution_time', 'resolution_satisfaction', 'request_volume')]
        return rerun

    def test_rerun_needs_its_own_approval(self):
        rerun = self.approved_case()
        self.execute()
        self.assertNotIn('decide', self.pipeline.calls)
        self.assertIsNone(self.status(rerun['action_id']))

    def test_rerun_follows_the_refresh_in_the_same_run(self):
        rerun = self.approved_case()
        self.approve(rerun['action_id'])
        planned = {i['action']['action_id']: i for i in ex.plan(self.store, self.config, NOW)}
        self.assertIn('after the evidence refresh', planned[rerun['action_id']]['reason'])
        self.execute()
        self.assertLess(self.pipeline.calls.index('detect_quick'), self.pipeline.calls.index('decide'))
        self.assertEqual(self.status(rerun['action_id']), 'COMPLETED')
        self.assertEqual(self.pipeline.calls.count('decide'), 1)   # only the approved case
        self.assertEqual(self.assessed, 1)

    def test_rerun_waits_for_an_unapproved_refresh(self):
        rerun = self.action('refresh_rerun')
        self.approve(rerun['action_id'])
        self.assertEqual(self.execute()['results'], [])

    def test_no_local_model_means_no_attempt_is_used(self):
        rerun = self.approved_case()
        self.approve(rerun['action_id'])
        self.pipeline.model = False
        self.execute()
        self.assertEqual(self.store.agent_executions(rerun['action_id']), [])

    def test_cleared_case_completes_and_failed_decision_is_retried(self):
        rerun = self.approved_case()
        self.approve(rerun['action_id'])
        self.pipeline.bad_decisions.add('p_0')
        self.execute()
        self.assertNotIn('propose', self.pipeline.calls)
        self.assertEqual(self.store.agent_executions(rerun['action_id'])[-1]['event'], 'RETRY')
        self.pipeline.problems.clear()
        self.now += timedelta(hours=25)
        self.assertIn('no longer flagged', self.execute()['results'][0]['note'])
        self.assertEqual(self.status(rerun['action_id']), 'COMPLETED')

    def test_low_risk_watch_runs_on_its_date_without_a_manager(self):
        self.auto_approve()
        due = datetime.fromisoformat(self.store.get_action(LOW_WATCH)['recheck_date'] + 'T12:00:00+00:00')
        self.now = due - timedelta(days=1)
        self.assertEqual(self.execute()['results'], [])
        self.now = due
        self.assertEqual([r['result'] for r in self.execute()['results']], ['COMPLETED'])
        log = self.store.agent_executions(LOW_WATCH)
        self.assertEqual({e['approval_mode'] for e in log}, {'AUTOMATIC'})
        self.assertEqual(self.pipeline.explained, [self.store.get_action(LOW_WATCH)['group_id']])
        self.assertNotIn('data', self.pipeline.calls)


class AuditTests(Case):
    def audit(self, executions):
        with closing(sqlite3.connect(self.store.path)) as con:
            con.row_factory = sqlite3.Row
            tables = [[dict(r) for r in con.execute('SELECT * FROM ' + t)]
                      for t in ('actions', 'action_reviews', 'decision_log')]
        return audit_executions(executions, *tables, ROLES, AGENT_TEMPLATES, 5)

    def start(self, action_id, when='2026-11-01T10:00:00+00:00', attempt=1):
        return {'action_id': action_id, 'template_id': self.store.get_action(action_id)['template_id'],
                'attempt': attempt, 'event': 'STARTED', 'occurred_at_utc': when}

    def test_approved_starts_pass_and_others_are_reported(self):
        self.assertEqual(len(self.audit([self.start(HIGH_REFRESH)])), 1)
        self.approve(HIGH_REFRESH)
        self.auto_approve()
        self.assertEqual(self.audit([self.start(HIGH_REFRESH), self.start(LOW_WATCH)]), [])
        self.assertEqual(len(self.audit([self.start(HIGH_REFRESH, '2026-11-01T08:00:00+00:00')])), 1)
        self.assertEqual(len(self.audit([self.start(HIGH_REFRESH, attempt=6)])), 1)
        self.approve(MEDIUM_INVESTIGATE)
        self.assertEqual(len(self.audit([self.start(MEDIUM_INVESTIGATE)])), 1)

    def verify(self, outputs):
        self.approve(HIGH_REFRESH)
        attempt = self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x')
        self.store.finish_agent_execution(HIGH_REFRESH, attempt, 'COMPLETED', 'Done', outputs)
        verifier = Verifier()
        with patch('database.importer.default_db_path', return_value=self.store.path), \
                patch('database.consolidation.migrate_legacy_action_database'):
            verifier._verify_tracking_db({'actions': []})
        return {c.check_id: c.status for c in verifier.checks if c.check_id.startswith('action.agent')}

    def test_verification_agent_reports_agent_work(self):
        self.assertEqual(self.verify({'report': str(self.dir)}), {
            'action.agent_approved': 'pass', 'action.agent_finished': 'pass', 'action.agent_outputs': 'pass'})

    def test_verification_agent_finds_a_missing_report(self):
        self.assertEqual(self.verify({'report': str(self.dir / 'gone.json')})['action.agent_outputs'], 'fail')

    def panel(self, reviewer, pressed=None):
        session, started = AppSession(), []
        session.clicks = {pressed}
        try:
            execution_ui.render_agent_work(Recorder(session), self.store, reviewer, outputs=self.dir,
                                           start=lambda db, retry_blocked=False: started.append(str(db)))
        except RerunRequested:
            pass   # the page is redrawn to show the progress
        return started

    def test_tracker_panel_starts_approved_work_for_managers_only(self):
        manager, viewer = {'name': 'Aya', 'role': 'strategic_manager'}, {'name': 'V', 'role': 'viewer'}
        self.assertEqual(self.panel(manager, 'at_agent_run'), [])   # nothing is approved yet
        self.approve(HIGH_REFRESH)
        self.assertEqual(self.panel(viewer, 'at_agent_run'), [])
        self.assertEqual(self.panel(None, 'at_agent_run'), [])
        self.assertEqual(self.panel(manager), [])
        self.assertEqual(self.panel(manager, 'at_agent_run'), [str(self.store.path)])

    def test_automatic_approval_is_announced_by_the_action_agent(self):
        self.auto_approve()
        self.assertEqual([m['sender'] for m in self.board.all_messages() if m['topic'] == 'action_review'],
                         ['action_agent'])


class StartOnApprovalTests(Case):
    def launch(self, action_id, **options):
        started = []
        note = agent_launcher.start_after_approval(self.store, self.store.get_action(action_id),
                                                   start=lambda db: started.append(db), outputs=self.dir / 'runs',
                                                   **{'own_database_only': False, **options})
        return started, note

    def test_approval_starts_the_agent_and_nothing_else_does(self):
        self.assertEqual(self.launch(HIGH_REFRESH), ([], None))        # not approved
        self.approve(HIGH_REFRESH)
        self.assertEqual(self.launch(HIGH_REFRESH)[0], [self.store.path])
        self.approve(MEDIUM_INVESTIGATE)
        self.assertEqual(self.launch(MEDIUM_INVESTIGATE), ([], None))  # a person's job

    def test_copies_of_the_database_never_start_the_agent(self):
        self.approve(HIGH_REFRESH)
        self.assertEqual(self.launch(HIGH_REFRESH, own_database_only=True), ([], None))

    def test_not_due_busy_and_failed_starts_are_explained(self):
        self.approve(HIGH_REFRESH)
        recheck = self.action('recheck_kpis')
        self.approve(recheck['action_id'])
        with patch.object(ex, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = NOW
            started, note = self.launch(recheck['action_id'])
        self.assertEqual(started, [])
        self.assertIn('re-check date', note)
        with ex._single_run(self.dir / 'runs'):
            started, note = self.launch(HIGH_REFRESH)
        self.assertEqual(started, [])
        self.assertIn('busy', note)

        def broken(db):
            raise OSError('no memory')
        note = agent_launcher.start_after_approval(self.store, self.store.get_action(HIGH_REFRESH), start=broken,
                                                   outputs=self.dir / 'runs', own_database_only=False)
        self.assertIn('could not be started', note)

    def until_idle(self):
        return ex.execute_until_idle(self.store, self.config, self.board, pipeline=self.pipeline,
                                     outputs=self.dir / 'runs', now=lambda: self.now, assess=lambda store: None,
                                     echo=lambda text: None)

    def test_an_action_approved_during_a_run_is_done_right_after_it(self):
        first, second = [r['action_id'] for r in self.store.list_actions()
                         if self.store.get_action(r['action_id'])['template_id'] == 'refresh_metric'][:2]
        self.approve(first)
        answer = self.pipeline.answer_requests

        def approve_meanwhile(cases):
            if self.store.get_action(second)['review_status'] != 'APPROVED':
                self.approve(second)
                self.assertIn('busy', self.launch(second)[1])
            answer(cases)
        self.pipeline.answer_requests = approve_meanwhile
        summaries = self.until_idle()
        self.assertEqual([len(s['results']) for s in summaries], [1, 1])
        self.assertTrue(self.store.agent_executions(second))

    def test_a_missing_model_does_not_loop_and_is_reported(self):
        self.auto_approve()
        self.now = datetime.fromisoformat(self.store.get_action(LOW_WATCH)['recheck_date'] + 'T12:00:00+00:00')
        self.pipeline.model = False
        self.assertEqual(len(self.until_idle()), 1)
        self.assertIn('not available', ex.read_progress(self.dir / 'runs')['waiting'])
        self.assertEqual(self.store.agent_executions(), [])

    def test_an_interrupted_run_is_recorded_and_done_again(self):
        self.approve(HIGH_REFRESH)
        self.store.start_agent_execution(HIGH_REFRESH, 'r', 'x', now='2026-11-01T11:00:00+00:00')
        self.until_idle()
        events = [(e['attempt'], e['event']) for e in self.store.agent_executions(HIGH_REFRESH)]
        self.assertEqual(events[:3], [(1, 'STARTED'), (1, 'RETRY'), (2, 'STARTED')])
        self.assertIn('interrupted', self.store.agent_executions(HIGH_REFRESH)[1]['note'])

    def test_a_lock_left_by_a_crash_is_replaced(self):
        folder = self.dir / 'runs'
        folder.mkdir()
        (folder / '.running').touch()
        self.assertTrue(ex.is_running(folder))
        with self.assertRaises(ex.ExecutionError), ex._single_run(folder):
            pass
        old = datetime.now().timestamp() - ex.LOCK_STALE_SECONDS - 5
        os.utime(folder / '.running', (old, old))
        self.assertFalse(ex.is_active(folder))
        with ex._single_run(folder):
            self.assertTrue(ex.is_running(folder))
        self.assertFalse((folder / '.running').exists())


class ProgressAndResultsTests(Case):
    def screen(self, render):
        session = AppSession()
        render(Recorder(session), self.store, outputs=self.dir / 'runs')
        return session.text()

    def test_progress_is_shown_while_working_and_the_result_afterwards(self):
        self.assertIn('No agent results yet', self.screen(execution_ui.render_agent_results))
        self.approve(HIGH_REFRESH)
        seen, answer = [], self.pipeline.answer_requests

        def look(cases):
            seen.append(self.screen(execution_ui.render_agent_results))
            answer(cases)
        self.pipeline.answer_requests = look
        result = self.execute()['results'][0]
        self.assertIn('The agent is working', seen[0])
        self.assertIn('● Scan the indicators again', seen[0])
        after = self.screen(execution_ui.render_agent_results)
        self.assertNotIn('The agent is working', after)
        self.assertIn('approved by Aya', after)
        self.assertIn(escape(result['note']), after)
        self.assertEqual(self.screen(execution_ui.render_progress), '')

    def test_data_is_downloaded_only_when_the_saved_data_is_too_old(self):
        for saved, downloads in (('2026-08', True), ('2026-10', False)):   # newest month scanned: two months earlier
            self.setUp()
            self.approve(HIGH_REFRESH)
            self.pipeline.saved_month = saved
            signal = {'metric': 'resolution_time', 'period': '2026-05-01'}
            with patch.object(ex, 'stale_metric', return_value=signal):
                self.execute()
            self.assertEqual('data' in self.pipeline.calls, downloads, saved)
            self.assertIn('requests', self.pipeline.calls)
        self.assertRegex(ex.Pipeline(self.dir, self.store.path, self.config, None).newest_service_month('2026-12'),
                         r'^20\d\d-\d\d$')

    def test_slow_computers_get_enough_time_for_the_model(self):
        calls = []
        pipeline = ex.Pipeline(self.dir, self.store.path, self.config, self.dir / 'b', echo=lambda text: None)
        with patch.object(pipeline, '_run', lambda step, arguments, accepted=(0,): calls.append(arguments)), \
                patch.object(pipeline, '_only', side_effect=ex.ExecutionError('no report')):
            for step in (lambda: pipeline.detect(True, ['citywide']), lambda: pipeline.decide('x.json', 'p_1')):
                with self.assertRaises(ex.ExecutionError):
                    step()
        self.assertEqual([c[c.index('--timeout') + 1] for c in calls], [1200, 1200])
        self.assertEqual(calls[0][calls[0].index('--group-id') + 1], 'citywide')   # only the approved case

    def test_steps_of_the_case_being_decided_and_the_one_waiting(self):
        action = {**self.store.get_action(LOW_WATCH)}
        progress = {'step': 'propose', 'group': action['group_id'], 'action_ids': [LOW_WATCH]}
        self.assertEqual([s for _, s in execution_ui.progress_steps(action, progress)],
                         ['done', 'done', 'done', 'current'])
        self.assertEqual([s for _, s in execution_ui.progress_steps(action, {**progress, 'group': 'other'})],
                         ['done', 'done', 'todo', 'todo'])

    def test_signals_found_by_the_new_scan_are_shown(self):
        action, path = self.store.get_action(HIGH_REFRESH), self.dir / 'p.json'
        path.write_text(json.dumps({'problems': [{'group_id': action['group_id'], 'signals': [
            {'metric': 'resolution_time', 'classification': 'worsening_delay', 'period': '2026-09-01'}]}]}))
        event = {'outputs': {'problems.json': str(path)}}
        self.assertEqual(execution_ui.current_signals(event, action), ['resolution time: worsening delay (2026-09)'])
        self.assertEqual(execution_ui.current_signals(event, {'group_id': 'none'}), [])
        self.assertIsNone(execution_ui.current_signals({'outputs': None}, action))

    def report_of(self, problems, **files):
        """The report of a finished refresh whose run wrote these files."""
        event = execution_ui.finished_work(self.store)[0]
        folder = self.dir / 'run'
        folder.mkdir(exist_ok=True)
        event['outputs'] = {'run_directory': str(folder)}
        for name, content in {'problems': problems, **files}.items():
            (folder / f'{name}.json').write_text(json.dumps(content))
            event['outputs'][f'{name}.json'] = str(folder / f'{name}.json')
        return event, execution_report.html_report(self.store.get_action(HIGH_REFRESH), event)

    def test_the_report_explains_the_case_with_figures(self):
        self.approve(HIGH_REFRESH)
        note = self.execute()['results'][0]['note']
        group = self.store.get_action(HIGH_REFRESH)['group_id']
        scan = self.dir / 'trend_scan.csv'
        scan.write_text('metric,group_id,classification,latest_month,recent_values,recent_counts,recent_deviation_pct\n'
                        f'resolution_time,{group},normal,2026-09-01,"[47.9, 69.8, 39.6]","[59, 42, 67]","[13.4, 4.4, -20.0]"\n')
        coverage = {'trend:resolution_time': {'path': str(scan)}}
        event, page = self.report_of({'coverage': coverage, 'problems': [{
            'group_id': group, 'signals': [], 'limitations': ['Old data'],
            'ai_interpretation': {'interpretation': 'Slower <now>', 'uncertainties': ['Few cases']}}]},
            decisions={'decisions': [{'decision': 'INVESTIGATE', 'risk_level': 'HIGH', 'agent_reasoning': {'text': 'Find the cause'}}]},
            actions={'actions': [{'title': 'Check the backlog', 'risk_level': 'HIGH', 'description': 'Ask the agency'}]})
        for text in (escape(note), 'Aya', 'Slower &lt;now&gt;', 'Few cases', 'Old data', 'Within the normal range', '39.6',
                     'September 2026', 'Investigate', 'Find the cause', 'Check the backlog', 'Ask the agency', 'not prove'):
            self.assertIn(text, page)
        self.assertNotIn(str(self.dir), page)
        with zipfile.ZipFile(io.BytesIO(execution_report.zip_run(execution_report.run_folder(event)))) as archive:
            self.assertEqual(len(archive.namelist()), 3)
        self.assertIsNone(execution_report.run_folder({'outputs': None}))

    def test_the_report_of_a_cleared_case_shows_the_earlier_explanation(self):
        self.approve(HIGH_REFRESH)
        self.execute()
        published = self.dir / 'published' / 'run'
        published.mkdir(parents=True)
        case = {'group_id': self.store.get_action(HIGH_REFRESH)['group_id'],
                'ai_interpretation': {'interpretation': 'It was getting slower'}}
        for made, shown in (('2026-01-01T00:00:00+00:00', True), ('2999-01-01T00:00:00+00:00', False)):
            (published / 'problems.json').write_text(json.dumps({'generated_at_utc': made, 'problems': [case]}))
            with patch.object(execution_report, 'PUBLISHED_PROBLEMS', self.dir / 'published'):
                page = self.report_of({'problems': []})[1]
            self.assertIn('shows no problem to explain', page)
            self.assertEqual('It was getting slower' in page, shown)

    def test_paths_from_another_computer_are_found_in_this_copy(self):
        other = r'D:\My files (old)\CitySignalAA\action_agent\executor.py'
        self.assertEqual(execution_report.local_path(other), Path(ex.__file__).resolve())
        self.assertIsNone(execution_report.local_path(r'D:\CitySignalAA\action_agent\missing.json'))

    def test_the_action_opened_from_the_tracker_is_shown_first(self):
        self.approve(HIGH_REFRESH)
        show = lambda st, store, outputs: execution_ui.render_agent_results(st, store, outputs, selected=HIGH_REFRESH)
        self.assertIn('This action has no result yet', self.screen(show))
        self.assertFalse(execution_ui.has_result(self.store, self.store.get_action(HIGH_REFRESH)))
        self.execute()
        self.assertTrue(execution_ui.has_result(self.store, self.store.get_action(HIGH_REFRESH)))
        text = self.screen(show)
        self.assertIn('Result of This Action', text)
        self.assertEqual(text.count('approved by Aya'), 1)
        self.assertNotIn('execution_outputs', text)

    def test_work_done_by_a_person_shows_the_completion_note(self):
        self.approve(MEDIUM_INVESTIGATE)
        self.store.update_status(MEDIUM_INVESTIGATE, 'IN_PROGRESS', 'Aya')
        self.store.update_status(MEDIUM_INVESTIGATE, 'COMPLETED', 'Aya', 'Backlog checked with the agency')
        text = self.screen(lambda st, store, outputs: execution_ui.render_agent_results(
            st, store, outputs, selected=MEDIUM_INVESTIGATE))
        self.assertIn('Backlog checked with the agency', text)
        self.assertIn('Carried out by a person', text)


class FreshnessLimitTests(unittest.TestCase):
    def test_limits_per_metric_with_the_general_limit_as_default(self):
        policy = da.load_policy(ex.DEFAULT_POLICY)
        self.assertEqual([da.max_observation_age(policy, m) for m in
                          ('resolution_time', 'resolution_satisfaction', 'request_volume')], [125, 100, 90])
        self.assertEqual(da.max_observation_age(da.load_policy(), 'resolution_time'), 90)   # policies without it

    def test_bad_limits_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'p.json'
            for bad in ({'unknown': 1}, {'resolution_time': 0}, {'resolution_time': True}, []):
                path.write_text(json.dumps({**da.DEFAULT_POLICY, 'max_observation_age_days_by_metric': bad}))
                with self.assertRaises(da.ContractError):
                    da.load_policy(path)


if __name__ == '__main__':
    unittest.main()
