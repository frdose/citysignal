"""Phase 5b Human-in-the-Loop: approvals, roles, audit trail, status tracking, escalations, exports."""
import copy
import csv
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from action_agent import action_agent as aa
from action_agent.action_store import ActionStore, PermissionDenied, ReviewError
from tests.action_test_support import (AS_OF, CONFIG, PUBLISHED, ROOT, escalation_phase5_report, published_report,
                                       sha256)


def build(report, path=PUBLISHED, run_id='run_review_test'):
    config = aa.load_config(CONFIG)
    built = aa.build_report(path, report, sha256(path), config, CONFIG, AS_OF, run_id, [])
    built['integrity'] = {'changed_during_run': []}
    built['status'] = 'completed'
    built['acceptance'] = aa.acceptance_checks(built, report)
    return built


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'action_tracking.db'
        self.store = ActionStore(self.db)
        self.report = build(published_report())
        self.import_result = self.store.import_action_report(self.report)
        self.store.register_reviewer('Ops Manager', 'tactical_manager')  # MEDIUM-risk actions need a tactical manager
        self.store.register_reviewer('City Director', 'strategic_manager')
        self.store.register_reviewer('Analyst', 'viewer')
        queue = self.store.pending_queue()
        self.medium = next(a for a in queue if a['risk_level'] == 'MEDIUM' and a['category'] == 'INVESTIGATION')
        self.high = next(a for a in queue if a['risk_level'] == 'HIGH')
        self.low = next(a for a in queue if a['risk_level'] == 'LOW')

    def tearDown(self):
        self.temp.cleanup()

    def sql(self, query, params=()):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(query, params).fetchall()
        finally:
            con.close()

    def approve(self, action, who='Ops Manager', comment='Proceed.', **kwargs):
        return self.store.review_action(action['action_id'], 'APPROVE', who, comment, **kwargs)


class ImportTests(StoreTestCase):
    def test_real_actions_imported_once(self):
        self.assertEqual(self.import_result['actions_added'], 29)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM decisions')[0][0], 11)
        again = self.store.import_action_report(self.report)
        self.assertEqual(again['status'], 'already_imported')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM actions')[0][0], 29)
        self.assertEqual(self.sql("SELECT DISTINCT execution_status, execution_enabled FROM actions"),
                         [('not_configured', 0)])

    def test_replanning_same_phase5_run_keeps_existing_reviews(self):
        self.approve(self.medium, comment='First review.')
        replanned = build(published_report(), run_id='run_review_test_2')
        result = self.store.import_action_report(replanned)
        self.assertEqual(result['actions_added'], 0)
        self.assertEqual(self.store.get_action(self.medium['action_id'])['review_status'], 'APPROVED')

    def test_newer_phase5_run_flags_older_decisions_as_superseded(self):
        newer = copy.deepcopy(published_report())
        newer['run_id'] = '2026-11-27_000000_phase5_newer'
        newer['generated_at_utc'] = '2026-11-27T00:00:00+00:00'
        self.store.import_action_report(build(newer, run_id='run_newer'))
        older = self.store.get_action(self.medium['action_id'])
        self.assertEqual(older['superseded_by_phase5_run'], '2026-11-27_000000_phase5_newer')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM actions')[0][0], 58)

    def test_escalation_decision_creates_escalation_record(self):
        path = escalation_phase5_report(self.temp.name)
        _, report, _, _ = aa.select_phase5(None, path)
        self.store.import_action_report(build(report, path=path, run_id='run_escalate'))
        rows = self.store.list_escalations()
        self.assertEqual([(e['reason_code'], e['to_role']) for e in rows],
                         [('DECISION_ESCALATION', 'strategic_manager')])
        brief = self.store.get_action(rows[0]['action_id'])
        with self.assertRaises(PermissionDenied):
            self.approve(brief)
        approved = self.approve(brief, who='City Director', comment='Escalation accepted for senior review.')
        self.assertEqual(approved['review_status'], 'APPROVED')


class ApprovalTests(StoreTestCase):
    def test_approval_records_reviewer_role_timestamp_and_comment(self):
        action = self.approve(self.medium, comment='Evidence supports a demand review.', owner='DPR Bronx ops',
                              due_date=date(2026, 11, 10), now='2026-10-31T13:00:00+00:00')
        self.assertEqual((action['review_status'], action['status']), ('APPROVED', 'PENDING'))
        self.assertEqual((action['owner'], action['due_date']), ('DPR Bronx ops', '2026-11-10'))
        review = action['reviews'][0]
        self.assertEqual((review['reviewer_name'], review['reviewer_role'], review['review_decision'],
                          review['comment'], review['reviewed_at_utc'], review['previous_review_status']),
                         ('Ops Manager', 'tactical_manager', 'APPROVE', 'Evidence supports a demand review.',
                          '2026-10-31T13:00:00+00:00', 'PENDING_REVIEW'))
        self.assertEqual(action['status_events'][0]['to_status'], 'PENDING')
        self.assertEqual(action['execution_status'], 'not_configured')
        self.assertEqual(action['execution_enabled'], 0)

    def test_approval_uses_suggested_due_date_by_default(self):
        action = self.approve(self.medium)
        self.assertEqual(action['due_date'], self.medium['suggested_due_date'])

    def test_high_risk_requires_strategic_manager(self):
        with self.assertRaises(PermissionDenied) as raised:
            self.approve(self.high)
        self.assertIn('strategic_manager', str(raised.exception))
        self.assertEqual(self.sql('SELECT COUNT(*) FROM action_reviews')[0][0], 0)
        self.assertEqual(self.store.get_action(self.high['action_id'])['review_status'], 'PENDING_REVIEW')
        action = self.approve(self.high, who='City Director', comment='Refresh justified.')
        self.assertEqual(action['reviews'][0]['reviewer_role'], 'strategic_manager')

    def test_strategic_manager_can_decide_lower_risk(self):
        self.assertEqual(self.approve(self.low, who='City Director')['review_status'], 'APPROVED')

    def test_viewers_unregistered_and_inactive_reviewers_cannot_decide(self):
        with self.assertRaises(PermissionDenied):
            self.approve(self.medium, who='Analyst')
        with self.assertRaises(PermissionDenied):
            self.approve(self.medium, who='Someone Else')
        self.store.set_reviewer_active('Ops Manager', False)
        with self.assertRaises(PermissionDenied):
            self.approve(self.medium)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM action_reviews')[0][0], 0)

    def test_comment_is_mandatory_for_every_decision(self):
        for decision in ('APPROVE', 'MODIFY', 'REJECT', 'DEFER'):
            for comment in ('', '   ', None):
                with self.assertRaises(ReviewError):
                    self.store.review_action(self.medium['action_id'], decision, 'Ops Manager', comment,
                                             modified_title='x' if decision == 'MODIFY' else None)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM action_reviews')[0][0], 0)

    def test_modify_keeps_original_text_in_audit(self):
        action = self.store.review_action(self.medium['action_id'], 'MODIFY', 'Ops Manager', 'Focus first.',
                                          modified_title='Verify the Bronx demand increase (priority districts)')
        self.assertEqual(action['review_status'], 'APPROVED_MODIFIED')
        self.assertEqual(action['final_title'], 'Verify the Bronx demand increase (priority districts)')
        self.assertEqual(action['title'], self.medium['proposed_title'])
        review = action['reviews'][0]
        self.assertEqual(review['original_title'], self.medium['proposed_title'])
        self.assertEqual(review['modified_title'], action['final_title'])
        with self.assertRaises(ReviewError):
            self.store.review_action(self.low['action_id'], 'MODIFY', 'Ops Manager', 'No change.')

    def test_reject_is_final(self):
        action = self.store.review_action(self.medium['action_id'], 'REJECT', 'Ops Manager', 'Already handled.')
        self.assertEqual((action['review_status'], action['status']), ('REJECTED', None))
        with self.assertRaises(ReviewError):
            self.approve(self.medium, who='City Director')
        with self.assertRaises(ReviewError):
            self.store.update_status(self.medium['action_id'], 'IN_PROGRESS', 'Ops Manager', 'try')

    def test_defer_returns_to_queue_then_can_be_decided(self):
        action = self.store.review_action(self.medium['action_id'], 'DEFER', 'Ops Manager', 'Wait for October data.',
                                          deferred_until=date.today() + timedelta(days=7))
        self.assertEqual(action['review_status'], 'DEFERRED')
        self.assertIn(self.medium['action_id'], [a['action_id'] for a in self.store.pending_queue()])
        action = self.approve(self.medium, comment='October data confirms the increase.')
        self.assertEqual([r['review_decision'] for r in action['reviews']], ['DEFER', 'APPROVE'])
        with self.assertRaises(ReviewError):
            self.store.review_action(self.low['action_id'], 'DEFER', 'Ops Manager', 'past', deferred_until='2020-01-01')

    def test_double_approval_is_impossible(self):
        self.approve(self.medium)
        with self.assertRaises(ReviewError):
            self.approve(self.medium)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM action_reviews')[0][0], 1)

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ReviewError):
            self.store.review_action(self.medium['action_id'], 'EXECUTE', 'Ops Manager', 'x')
        with self.assertRaises(ReviewError):
            self.store.review_action('a_missing', 'APPROVE', 'Ops Manager', 'x')
        with self.assertRaises(ReviewError):
            self.store.review_action(self.medium['action_id'], 'REJECT', 'Ops Manager', 'x', owner='someone')
        with self.assertRaises(ReviewError):
            self.approve(self.medium, due_date='31/12/2026')
        with self.assertRaises(ReviewError):
            self.store.register_reviewer('Ops Manager', 'strategic_manager')
        with self.assertRaises(ReviewError):
            self.store.register_reviewer('New', 'administrator')


class StatusTrackingTests(StoreTestCase):
    def test_status_lifecycle_with_audit(self):
        aid = self.medium['action_id']
        with self.assertRaises(ReviewError):
            self.store.update_status(aid, 'IN_PROGRESS', 'Ops Manager', 'not approved yet')
        self.approve(self.medium)
        self.store.update_status(aid, 'IN_PROGRESS', 'Ops Manager', 'Started', owner='DPR Bronx ops')
        with self.assertRaises(ReviewError):
            self.store.update_status(aid, 'BLOCKED', 'Ops Manager', '')
        blocked = self.store.update_status(aid, 'BLOCKED', 'Ops Manager', 'Waiting for work-order extract')
        self.assertEqual(blocked['status'], 'BLOCKED')
        self.assertEqual([(e['reason_code'], e['to_role']) for e in blocked['escalations']],
                         [('ACTION_BLOCKED', 'operational_manager')])
        with self.assertRaises(ReviewError):
            self.store.update_status(aid, 'COMPLETED', 'Ops Manager', 'skip')
        self.store.update_status(aid, 'IN_PROGRESS', 'City Director', 'Extract received')
        with self.assertRaises(ReviewError):
            self.store.update_status(aid, 'COMPLETED', 'Ops Manager', None)
        done = self.store.update_status(aid, 'COMPLETED', 'Ops Manager', 'Increase traced to storm reports')
        self.assertEqual([(e['from_status'], e['to_status']) for e in done['status_events']],
                         [(None, 'PENDING'), ('PENDING', 'IN_PROGRESS'), ('IN_PROGRESS', 'BLOCKED'),
                          ('BLOCKED', 'IN_PROGRESS'), ('IN_PROGRESS', 'COMPLETED')])
        self.assertEqual(done['owner'], 'DPR Bronx ops')
        with self.assertRaises(ReviewError):
            self.store.update_status(aid, 'IN_PROGRESS', 'Ops Manager', 'reopen')

    def test_cancel_and_viewer_restriction(self):
        self.approve(self.low)
        with self.assertRaises(PermissionDenied):
            self.store.update_status(self.low['action_id'], 'IN_PROGRESS', 'Analyst', 'x')
        cancelled = self.store.update_status(self.low['action_id'], 'CANCELLED', 'Ops Manager', 'Superseded')
        self.assertEqual(cancelled['status'], 'CANCELLED')

    def test_blocked_high_risk_escalates_to_strategic_manager(self):
        self.approve(self.high, who='City Director', comment='Go.')
        action = self.store.update_status(self.high['action_id'], 'BLOCKED', 'Ops Manager', 'No data access')
        self.assertEqual(action['escalations'][0]['to_role'], 'strategic_manager')

    def test_overdue_high_risk_reviews_are_escalated_once(self):
        created = self.store.refresh_escalations(today=date(2027, 1, 1))
        high_ids = {a['action_id'] for a in self.store.pending_queue(risk_levels=['HIGH'])}
        self.assertEqual(set(created), high_ids)
        self.assertEqual(self.store.refresh_escalations(today=date(2027, 1, 1)), [])
        self.assertEqual({e['to_role'] for e in self.store.list_escalations()}, {'strategic_manager'})
        self.assertEqual(self.store.refresh_escalations(today=date(2026, 10, 31)), [])


class SafeguardTests(StoreTestCase):
    def test_audit_tables_are_append_only(self):
        self.approve(self.medium)
        self.store.update_status(self.medium['action_id'], 'BLOCKED', 'Ops Manager', 'x')
        for statement in ("UPDATE action_reviews SET comment = 'edited'", 'DELETE FROM action_reviews',
                          "UPDATE action_status_events SET note = 'edited'", 'DELETE FROM action_status_events',
                          "UPDATE escalations SET reason = 'edited'", 'DELETE FROM escalations'):
            with self.assertRaises(sqlite3.DatabaseError, msg=statement):
                self.sql(statement)

    def test_database_refuses_enabled_execution_and_unapproved_status(self):
        for statement in ('UPDATE actions SET execution_enabled = 1',
                          "UPDATE actions SET execution_status = 'queued'",
                          "UPDATE actions SET status = 'IN_PROGRESS' WHERE review_status = 'PENDING_REVIEW'",
                          "INSERT INTO escalations (action_id, reason_code, reason, to_role, created_at_utc, "
                          f"notification_sent) VALUES ('{self.medium['action_id']}', 'REVIEW_OVERDUE', 'x', "
                          "'strategic_manager', '2026-10-31', 1)"):
            with self.assertRaises(sqlite3.DatabaseError, msg=statement):
                self.sql(statement)

    def test_approval_and_tracking_make_no_network_calls(self):
        def no_network(*args, **kwargs):
            raise AssertionError('network access attempted')
        with mock.patch.object(socket, 'socket', no_network), mock.patch.object(socket, 'create_connection', no_network):
            self.approve(self.medium)
            self.store.update_status(self.medium['action_id'], 'IN_PROGRESS', 'Ops Manager', 'started')
            self.store.refresh_escalations(today=date(2027, 1, 1))
        self.assertEqual(self.store.get_action(self.medium['action_id'])['status'], 'IN_PROGRESS')

    def test_import_refuses_actions_with_execution(self):
        report = copy.deepcopy(self.report)
        report['run_id'] = 'tampered'
        report['actions'][0]['execution'] = {'status': 'configured', 'enabled': True, 'action': 'dispatch'}
        with self.assertRaises(ReviewError):
            ActionStore(Path(self.temp.name) / 'other.db').import_action_report(report)


class ReportingTests(StoreTestCase):
    def test_audit_trail_and_summary(self):
        self.approve(self.medium, comment='Approved.')
        self.store.review_action(self.low['action_id'], 'REJECT', 'Ops Manager', 'Not needed.')
        trail = self.store.audit_trail()
        reviews = [e for e in trail if e['event_type'] == 'REVIEW']
        self.assertEqual({(e['event'], e['actor_name'], e['actor_role']) for e in reviews},
                         {('APPROVE', 'Ops Manager', 'tactical_manager'),
                          ('REJECT', 'Ops Manager', 'tactical_manager')})
        self.assertTrue(all(e['occurred_at_utc'] and e['comment'] for e in reviews))
        summary = self.store.summary(today=date(2026, 10, 31))
        self.assertEqual((summary['pending_review'], summary['approved'], summary['rejected']), (27, 1, 1))
        self.assertEqual(summary['pending_high_risk'], 4)

    def test_power_bi_exports(self):
        self.approve(self.medium)
        out = Path(self.temp.name) / 'pbi'
        written = self.store.export_powerbi(out)
        self.assertEqual(written['fact_actions.csv'], 29)
        self.assertEqual(written['dim_decisions.csv'], 11)
        self.assertEqual(written['fact_action_reviews.csv'], 1)
        with (out / 'fact_actions.csv').open(encoding='utf-8-sig') as stream:
            rows = list(csv.DictReader(stream))
        for column in ('action_id', 'priority_band', 'risk_level', 'review_status', 'implementation_status',
                       'required_role', 'scope_label', 'agency', 'borough', 'decision', 'execution_status'):
            self.assertIn(column, rows[0])
        self.assertEqual({r['execution_status'] for r in rows}, {'not_configured'})


class ReviewCommandLineTests(StoreTestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, '-B', str(ROOT / 'run_citysignal_action_review.py'), '--db',
                               str(self.db), *map(str, args)], cwd=ROOT, capture_output=True, text=True, timeout=60)

    def test_cli_review_flow(self):
        self.assertEqual(self.cli('queue').returncode, 0)
        denied = self.cli('review', self.high['action_id'], '--decision', 'APPROVE', '--reviewer', 'Ops Manager',
                          '--comment', 'ok')
        self.assertEqual(denied.returncode, 2)
        self.assertIn('requires strategic_manager', denied.stdout)
        ok = self.cli('review', self.medium['action_id'], '--decision', 'APPROVE', '--reviewer', 'Ops Manager',
                      '--comment', 'Approved from CLI', '--owner', 'DPR ops')
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn('execution not configured', ok.stdout)
        self.assertEqual(self.cli('status', self.medium['action_id'], '--to', 'IN_PROGRESS', '--actor',
                                  'Ops Manager', '--note', 'Started').returncode, 0)
        audit = self.cli('audit', '--action-id', self.medium['action_id'])
        self.assertIn('Approved from CLI', audit.stdout)
        export = self.cli('export-powerbi', '--out', Path(self.temp.name) / 'exports')
        self.assertEqual(export.returncode, 0)
        self.assertTrue((Path(self.temp.name) / 'exports/fact_audit_trail.csv').exists())


if __name__ == '__main__':
    unittest.main()
