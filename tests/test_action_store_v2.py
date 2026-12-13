"""Tracking database v2: migration from v1, reviewer identity colours, administrators, roles,
appearance preferences, KPI figures and audit integrity."""
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from action_agent import action_agent as aa
from action_agent import ui_components as ui
from action_agent.action_store import (PALETTE, PRESET_COLORS, ActionStore, PermissionDenied, ReviewError)
from tests.action_test_support import AS_OF, CONFIG, PUBLISHED, ROOT, published_report, sha256

V1_FIXTURE = ROOT / 'tests/fixtures/action_tracking_v1.db'


def built_report():
    report = published_report()
    built = aa.build_report(PUBLISHED, report, sha256(PUBLISHED), aa.load_config(CONFIG), CONFIG, AS_OF, 'v2_run', [])
    built['integrity'] = {'changed_during_run': []}
    built['status'] = 'completed'
    built['acceptance'] = aa.acceptance_checks(built, report)
    return built


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        # Registered first so it runs last: connections a test closes with addCleanup are closed before the
        # folder is deleted (Windows cannot delete an open SQLite file).
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'action_tracking.db'
        shutil.copy(V1_FIXTURE, self.path)
        con = sqlite3.connect(self.path)
        self.before = {t: con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
                       for t in ('actions', 'action_reviews', 'action_status_events', 'reviewers')}
        self.reviewed = con.execute('SELECT action_id, final_title, review_status FROM actions'
                                    " WHERE review_status <> 'PENDING_REVIEW' ORDER BY action_id").fetchall()
        con.close()

    def test_v1_database_is_backed_up_and_upgraded_without_losing_records(self):
        fixture_hash = sha256(V1_FIXTURE)
        store = ActionStore(self.path)
        self.assertIsNotNone(store.backup_path)
        self.assertTrue(Path(store.backup_path).exists())
        backup = sqlite3.connect(store.backup_path)
        self.assertEqual(backup.execute('SELECT COUNT(*) FROM actions').fetchone()[0], self.before['actions'])
        backup.close()
        self.assertEqual(sha256(V1_FIXTURE), fixture_hash)  # the fixture itself is never touched
        con = sqlite3.connect(self.path)
        for table, count in self.before.items():
            self.assertEqual(con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], count, table)
        self.assertEqual(con.execute("SELECT value FROM schema_info WHERE key = 'schema_version'").fetchone()[0], '2')
        con.close()
        colors = store.reviewer_colors()
        self.assertEqual(len(set(colors.values())), len(colors))
        self.assertTrue(all(c for c in colors.values()))
        # Opening again does not create another backup.
        self.assertIsNone(ActionStore(self.path).backup_path)

    def test_reimport_adds_detail_but_keeps_reviewed_wording(self):
        store = ActionStore(self.path)
        result = store.import_action_report(built_report())
        self.assertEqual(result.get('actions_refreshed'), self.before['actions'] - len(self.reviewed))
        for action_id, title, status in self.reviewed:
            action = store.get_action(action_id)
            self.assertEqual((action['final_title'], action['review_status']), (title, status))
            self.assertTrue(action['detail'])
        self.assertEqual(len(store.list_actions()), self.before['actions'])

    def test_old_role_constraints_are_widened_for_tactical_managers(self):
        store = ActionStore(self.path)
        con = sqlite3.connect(self.path)
        self.addCleanup(con.close)
        for table in ('reviewers', 'action_reviews'):
            sql = con.execute("SELECT sql FROM sqlite_master WHERE name = ?", (table,)).fetchone()[0]
            self.assertIn('tactical_manager', sql, table)
        old_reviews = con.execute('SELECT * FROM action_reviews ORDER BY review_id').fetchall()
        store.register_reviewer('Tactical One', 'tactical_manager', is_admin=True)
        pending = [a for a in store.pending_queue() if a['risk_level'] == 'MEDIUM']
        if pending:
            store.review_action(pending[0]['action_id'], 'APPROVE', 'Tactical One', 'Tactical approval.')
        self.assertEqual(con.execute('SELECT * FROM action_reviews ORDER BY review_id').fetchall()[:len(old_reviews)],
                         old_reviews)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'trigger'"
                                     " AND tbl_name = 'action_reviews'").fetchone()[0], 2)

    def test_audit_tables_stay_append_only_after_migration(self):
        store = ActionStore(self.path)
        store.register_reviewer('Setup Admin', 'strategic_manager', is_admin=True)  # creates reviewer_events rows
        store.set_reviewer_email('Setup Admin', 'setup@example.com', actor='Setup Admin')
        store.set_password('setup@example.com', 'setup password')                  # creates a sign_in_events row
        con = sqlite3.connect(self.path)
        self.addCleanup(con.close)
        for table in ('action_reviews', 'action_status_events', 'reviewer_events', 'sign_in_events'):
            with self.assertRaises(sqlite3.DatabaseError):
                con.execute(f'DELETE FROM {table}')
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("UPDATE action_reviews SET comment = 'changed'")


class ReviewerAdministrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ActionStore(Path(self.temp.name) / 'action_tracking.db')
        self.store.import_action_report(built_report())
        self.store.seed_team()

    def tearDown(self):
        self.temp.cleanup()

    def test_team_has_agreed_roles_and_identity_colours(self):
        expected = {'Aya': ('strategic_manager', '#F8C8DC'), 'Rana': ('strategic_manager', '#BFE0F7'),
                    'Asiya': ('operational_manager', '#D9C7F2'), 'Frdose': ('strategic_manager', '#C6EBC9')}
        for name, (role, color) in expected.items():
            reviewer = self.store.get_reviewer(name)
            self.assertEqual((reviewer['role'], reviewer['color']), (role, color), name)
        self.assertEqual({r['name'] for r in self.store.list_reviewers() if r['is_admin']}, {'Aya', 'Rana', 'Frdose'})
        self.assertEqual(self.store.seed_team(actor='Aya')['added'], [])

    def test_new_reviewers_get_distinct_pastel_colours_that_persist(self):
        names = [f'Reviewer {i}' for i in range(len(PALETTE) + 3)]
        for name in names:
            self.store.register_reviewer(name, 'viewer', actor='Aya')
        colors = self.store.reviewer_colors()
        self.assertEqual(len(set(colors.values())), len(colors))
        self.assertFalse(set(PRESET_COLORS.values()) & {colors[n] for n in names[:len(PALETTE) - 4]})
        reopened = ActionStore(self.store.path).reviewer_colors()
        self.assertEqual(reopened, colors)

    def test_colour_changes_are_unique_and_permissioned(self):
        self.store.set_reviewer_color('Asiya', '#E0D4F7', actor='Asiya')
        self.assertEqual(self.store.get_reviewer('Asiya')['color'], '#E0D4F7')
        with self.assertRaises(ReviewError):
            self.store.set_reviewer_color('Asiya', '#F8C8DC', actor='Asiya')  # Aya's colour
        with self.assertRaises(PermissionDenied):
            self.store.set_reviewer_color('Frdose', '#AACCAA', actor='Asiya')
        self.store.set_reviewer_color('Frdose', '#AACCAA', actor='Rana')
        with self.assertRaises(ReviewError):
            self.store.set_reviewer_color('Frdose', 'green', actor='Rana')
        events = [e['event'] for e in self.store.reviewer_history('Asiya')]
        self.assertIn('COLOR_CHANGED', events)

    def test_only_administrators_manage_reviewers(self):
        with self.assertRaises(PermissionDenied):
            self.store.register_reviewer('Intruder', 'strategic_manager', actor='Asiya')
        with self.assertRaises(PermissionDenied):
            self.store.register_reviewer('Intruder', 'strategic_manager')  # no actor once admins exist
        with self.assertRaises(PermissionDenied):
            self.store.set_reviewer_role('Asiya', 'strategic_manager', actor='Asiya')
        self.store.register_reviewer('Lina', 'viewer', actor='Aya')
        self.store.set_reviewer_role('Lina', 'operational_manager', actor='Rana')
        self.assertEqual(self.store.get_reviewer('Lina')['role'], 'operational_manager')
        history = self.store.reviewer_history('Lina')
        self.assertEqual({(e['event'], e['actor_name']) for e in history},
                         {('REGISTERED', 'Aya'), ('ROLE_CHANGED', 'Rana')})

    def test_last_administrator_cannot_be_removed(self):
        self.store.set_reviewer_admin('Rana', False, actor='Aya')
        self.store.set_reviewer_admin('Frdose', False, actor='Aya')
        with self.assertRaises(ReviewError):
            self.store.set_reviewer_admin('Aya', False, actor='Aya')
        with self.assertRaises(ReviewError):
            self.store.set_reviewer_active('Aya', False, actor='Aya')

    def test_role_rules_are_enforced_by_the_database_layer(self):
        self.store.register_reviewer('Viewer One', 'viewer', actor='Aya')
        queue = self.store.pending_queue()
        high = next(a for a in queue if a['risk_level'] == 'HIGH')
        medium = next(a for a in queue if a['risk_level'] == 'MEDIUM')
        with self.assertRaises(PermissionDenied):
            self.store.review_action(high['action_id'], 'APPROVE', 'Asiya', 'Operational cannot approve HIGH.')
        with self.assertRaises(PermissionDenied):
            self.store.review_action(medium['action_id'], 'APPROVE', 'Viewer One', 'Viewers are read only.')
        self.store.review_action(high['action_id'], 'APPROVE', 'Aya', 'Strategic approval.')
        self.store.review_action(medium['action_id'], 'APPROVE', 'Frdose', 'Operational approval.')
        with self.assertRaises(PermissionDenied):
            self.store.update_status(medium['action_id'], 'IN_PROGRESS', 'Viewer One', 'no')
        self.store.update_status(medium['action_id'], 'IN_PROGRESS', 'Frdose', 'Started.')
        self.assertEqual(self.store.get_action(medium['action_id'])['status'], 'IN_PROGRESS')
        self.assertEqual(self.store.get_action(high['action_id'])['execution_enabled'], 0)

    def test_appearance_preferences_persist_per_reviewer(self):
        self.assertEqual(self.store.get_preferences('Aya')['theme'], 'light')
        self.store.set_preferences('Aya', theme='dark')
        self.store.set_preferences('Aya', text_size='large')
        reopened = ActionStore(self.store.path)
        self.assertEqual((reopened.get_preferences('Aya')['theme'], reopened.get_preferences('Aya')['text_size']),
                         ('dark', 'large'))
        self.assertEqual(reopened.get_preferences('Rana')['theme'], 'light')
        with self.assertRaises(ReviewError):
            self.store.set_preferences('Aya', theme='purple')
        with self.assertRaises(ReviewError):
            self.store.set_preferences('Nobody', theme='dark')


class KpiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ActionStore(Path(self.temp.name) / 'action_tracking.db')
        self.store.import_action_report(built_report())
        self.store.seed_team()

    def tearDown(self):
        self.temp.cleanup()

    def kpis(self, today=None):
        return {k['key']: k['value'] for k in ui.kpi_values(self.store.summary(today=today))}

    def count(self, sql):
        con = sqlite3.connect(self.store.path)
        try:
            return con.execute(sql).fetchone()[0]
        finally:
            con.close()

    def check_against_database(self, today=None):
        k = self.kpis(today)
        self.assertEqual(k['total'], self.count('SELECT COUNT(*) FROM actions'))
        self.assertEqual(k['awaiting'], self.count(
            "SELECT COUNT(*) FROM actions WHERE review_status IN ('PENDING_REVIEW', 'DEFERRED')"))
        self.assertEqual(k['approved'], self.count(
            "SELECT COUNT(*) FROM actions WHERE review_status IN ('APPROVED', 'APPROVED_MODIFIED')"))
        for key, status in (('in_progress', 'IN_PROGRESS'), ('completed', 'COMPLETED'), ('blocked', 'BLOCKED')):
            self.assertEqual(k[key], self.count(f"SELECT COUNT(*) FROM actions WHERE status = '{status}'"))
        return k

    def test_kpis_follow_real_review_and_progress_records(self):
        k = self.check_against_database()
        self.assertEqual((k['total'], k['awaiting'], k['approved']), (29, 29, 0))
        queue = self.store.pending_queue()
        high = next(a for a in queue if a['risk_level'] == 'HIGH')
        mediums = [a for a in queue if a['risk_level'] == 'MEDIUM'][:4]
        self.store.review_action(high['action_id'], 'APPROVE', 'Aya', 'Go.')
        self.store.review_action(mediums[0]['action_id'], 'MODIFY', 'Rana', 'Narrower.', modified_title='Narrow')
        self.store.review_action(mediums[1]['action_id'], 'REJECT', 'Frdose', 'Duplicate.')
        self.store.review_action(mediums[2]['action_id'], 'DEFER', 'Frdose', 'Later.')
        self.store.update_status(high['action_id'], 'IN_PROGRESS', 'Aya', 'Started.')
        self.store.update_status(mediums[0]['action_id'], 'BLOCKED', 'Asiya', 'Waiting for data.')
        k = self.check_against_database()
        self.assertEqual((k['awaiting'], k['approved'], k['in_progress'], k['blocked']), (26, 2, 1, 1))
        self.store.update_status(high['action_id'], 'COMPLETED', 'Aya', 'Findings note filed.')
        self.assertEqual(self.check_against_database()['completed'], 1)

    def test_overdue_reviews_count_past_deadline(self):
        due = sorted({a['review_due_date'] for a in self.store.pending_queue()})
        from datetime import date, timedelta
        late = date.fromisoformat(due[-1]) + timedelta(days=1)
        k = self.kpis(today=late)
        self.assertEqual(k['overdue'], self.count('SELECT COUNT(*) FROM actions'
                                                  " WHERE review_status IN ('PENDING_REVIEW', 'DEFERRED')"))
        self.assertEqual(self.kpis(today=date.fromisoformat(due[0]))['overdue'], 0)

    def test_risk_badges_keep_risk_colours_separate_from_priority_and_identity(self):
        for risk in ('HIGH', 'MEDIUM', 'LOW'):
            self.assertIn(f'r-{risk}', ui.risk_badge(risk))
        self.assertNotIn('r-', ui.priority_chip('P1'))
        self.assertNotIn('#F8C8DC', ui.risk_badge('HIGH'))


class SignInAndManagementLevelTests(unittest.TestCase):
    """Email and password sign-in, and the strategic / tactical / operational approval levels."""
    EMAIL = 'frdose@example.com'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ActionStore(Path(self.temp.name) / 'action_tracking.db')
        self.store.import_action_report(built_report())
        self.store.seed_team()
        self.store.register_reviewer('Tala', 'tactical_manager', actor='Aya')

    def tearDown(self):
        self.temp.cleanup()

    def test_frdose_is_a_strategic_manager_who_signs_in_by_email(self):
        frdose = self.store.get_reviewer('Frdose')
        self.assertEqual((frdose['role'], frdose['email'], frdose['has_password']),
                         ('strategic_manager', self.EMAIL, False))
        self.assertNotIn('password_hash', frdose)
        self.assertEqual(self.store.account_status(self.EMAIL.upper()), 'needs_password')
        with self.assertRaises(ReviewError):
            self.store.set_password(self.EMAIL, 'short')
        with self.assertRaises(ReviewError):
            self.store.set_password(self.EMAIL, 'correct horse', confirm='different horse')
        self.store.set_password(self.EMAIL, 'correct horse', confirm='correct horse')
        self.assertEqual(self.store.account_status(self.EMAIL), 'ready')
        self.assertEqual(self.store.authenticate(' ' + self.EMAIL.upper() + ' ', 'correct horse')['name'], 'Frdose')
        for email, password in ((self.EMAIL, 'wrong horse'), ('nobody@example.com', 'correct horse'), ('', '')):
            with self.assertRaises(ReviewError):
                self.store.authenticate(email, password)
        events = [e['event'] for e in reversed(self.store.sign_in_history())]
        self.assertEqual(events, ['PASSWORD_SET', 'SIGNED_IN', 'FAILED', 'FAILED'])
        con = sqlite3.connect(self.store.path)
        stored = con.execute("SELECT password_hash FROM reviewers WHERE name = 'Frdose'").fetchone()[0]
        con.close()
        self.assertTrue(stored.startswith('pbkdf2_sha256$'))
        self.assertNotIn('correct horse', stored)

    def test_changing_and_resetting_a_password(self):
        self.store.set_password(self.EMAIL, 'first password')
        expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(timespec='seconds')
        self.store.create_auth_session('Frdose', 'before-password-change', expires)
        with self.assertRaises(ReviewError):
            self.store.set_password(self.EMAIL, 'second password')             # current password needed
        self.store.set_password(self.EMAIL, 'second password', 'first password')
        self.assertIsNone(self.store.reviewer_for_auth_session('before-password-change'))
        self.assertEqual(self.store.authenticate(self.EMAIL, 'second password')['name'], 'Frdose')
        self.store.create_auth_session('Frdose', 'before-password-reset', expires)
        with self.assertRaises(PermissionDenied):
            self.store.reset_password('Frdose', actor='Asiya')
        self.store.reset_password('Frdose', actor='Aya')
        self.assertIsNone(self.store.reviewer_for_auth_session('before-password-reset'))
        self.assertEqual(self.store.account_status(self.EMAIL), 'needs_password')
        with self.assertRaises(ReviewError):
            self.store.authenticate(self.EMAIL, 'second password')
        self.store.set_reviewer_active('Frdose', False, actor='Aya')
        self.assertEqual(self.store.account_status(self.EMAIL), 'inactive')

    def test_browser_auth_sessions_are_hashed_expire_and_revoke(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        expires = (now + timedelta(days=1)).isoformat(timespec='seconds')
        token = 'random-browser-session-token'
        self.store.create_auth_session('Frdose', token, expires, now=now.isoformat())
        con = sqlite3.connect(self.store.path)
        try:
            stored = con.execute('SELECT token_hash FROM auth_sessions').fetchone()[0]
        finally:
            con.close()
        self.assertNotEqual(stored, token)
        self.assertEqual(self.store.reviewer_for_auth_session(token, now=now.isoformat())['name'], 'Frdose')
        self.assertIsNone(self.store.reviewer_for_auth_session(token, now=expires))
        self.store.revoke_auth_session(token)
        self.assertIsNone(self.store.reviewer_for_auth_session(token, now=now.isoformat()))

    def test_each_management_level_decides_its_own_risk_tier(self):
        queue = self.store.pending_queue()
        high = next(a for a in queue if a['risk_level'] == 'HIGH')
        mediums = [a for a in queue if a['risk_level'] == 'MEDIUM']
        self.assertEqual((high['required_role'], mediums[0]['required_role']), ('strategic_manager', 'tactical_manager'))
        self.assertEqual(self.store.get_action(mediums[0]['action_id'])['required_role'], 'tactical_manager')
        with self.assertRaises(PermissionDenied):
            self.store.review_action(mediums[0]['action_id'], 'APPROVE', 'Asiya', 'Operational cannot approve MEDIUM.')
        with self.assertRaises(PermissionDenied):
            self.store.review_action(high['action_id'], 'APPROVE', 'Tala', 'Tactical cannot approve HIGH.')
        approved = self.store.review_action(mediums[0]['action_id'], 'APPROVE', 'Tala', 'Tactical approval.')
        self.assertEqual(approved['reviews'][0]['reviewer_role'], 'tactical_manager')
        self.assertEqual(approved['reviews'][0]['required_role'], 'tactical_manager')
        self.store.review_action(mediums[1]['action_id'], 'APPROVE', 'Frdose', 'Strategic can approve MEDIUM.')
        self.store.review_action(high['action_id'], 'APPROVE', 'Frdose', 'Strategic approval.')
        self.store.update_status(high['action_id'], 'IN_PROGRESS', 'Asiya', 'Operational team started.')
        self.assertTrue(ActionStore.can_review('operational_manager', 'operational_manager'))
        self.assertFalse(ActionStore.can_review('viewer', 'operational_manager'))


class EarlyWarningResponseTests(unittest.TestCase):
    SIGNAL = {'signal_id': 'w_test123', 'type_label': 'Demand rise', 'scope_label': 'Noise requests, Bronx',
              'attention': 'investigate', 'period': {'label': 'Sep 2026'}}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)   # registered first, so it runs after the connections are closed
        self.store = ActionStore(Path(self.temp.name) / 'action_tracking.db')
        self.store.seed_team()
        self.store.register_reviewer('Viewer One', 'viewer', actor='Aya')
        self.store.register_reviewer('Tala', 'tactical_manager', actor='Aya')

    def test_managers_respond_and_rules_apply(self):
        from datetime import date, timedelta
        later = (date.today() + timedelta(days=10)).isoformat()
        with self.assertRaises(PermissionDenied):
            self.store.record_signal_response(self.SIGNAL, 'MONITOR', 'Viewer One', 'x', recheck_date=later)
        with self.assertRaises(ReviewError):
            self.store.record_signal_response(self.SIGNAL, 'INVESTIGATE', 'Asiya', 'Look into it.')   # no owner
        with self.assertRaises(ReviewError):
            self.store.record_signal_response(self.SIGNAL, 'MONITOR', 'Asiya', '')                     # no comment
        with self.assertRaises(PermissionDenied):
            self.store.record_signal_response(self.SIGNAL, 'DISMISS', 'Asiya', 'Data artefact.')
        self.store.record_signal_response(self.SIGNAL, 'INVESTIGATE', 'Asiya', 'Check work orders.',
                                          owner='DEP Bronx', due_date=later, problem_case_id=7)
        latest = self.store.record_signal_response(self.SIGNAL, 'DISMISS', 'Tala', 'Duplicate reports.')
        self.assertEqual((latest['response'], latest['reviewer_role']), ('DISMISS', 'tactical_manager'))
        self.assertEqual([r['response'] for r in self.store.signal_responses('w_test123')], ['DISMISS', 'INVESTIGATE'])
        self.assertEqual(self.store.latest_signal_responses()['w_test123']['response'], 'DISMISS')
        self.assertEqual(self.store.signal_responses('w_test123')[1]['problem_case_id'], 7)
        con = sqlite3.connect(self.store.path)
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute('DELETE FROM signal_responses')


if __name__ == '__main__':
    unittest.main()


class UpdateEmailAndHighRiskAlertTests(unittest.TestCase):
    """Update emails go to the action's owner and the strategic managers; HIGH-risk problems alert the latter."""
    FRDOSE = 'frdose@example.com'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ActionStore(Path(self.temp.name) / 'action_tracking.db')
        self.store.seed_team()
        self.store.set_reviewer_email('Aya', 'aya@example.com', actor='Frdose')
        self.store.register_reviewer('Tala', 'tactical_manager', actor='Aya')
        self.store.set_reviewer_email('Tala', 'tala@example.com', actor='Aya')
        self.store.register_reviewer('Omar', 'operational_manager', actor='Aya')
        self.store.set_reviewer_email('Omar', 'omar@example.com', actor='Aya')  # placeholder: never emailed
        self.store.import_action_report(built_report())

    def tearDown(self):
        self.temp.cleanup()

    def notes(self, kind):
        return [n for n in self.store.notifications() if n['kind'] == kind]

    def test_new_high_risk_decisions_alert_each_strategic_manager_once(self):
        alerts = self.notes('HIGH_RISK_ALERT')
        refs = {n['case_ref'] for n in alerts}
        self.assertEqual(len(refs), 2)
        self.assertEqual({n['recipient'] for n in alerts}, {'aya@example.com', self.FRDOSE})
        self.assertEqual(len(alerts), 4)
        self.assertIn('HIGH risk', alerts[0]['body'])
        report = built_report()
        report['run_id'] = 'v2_run_again'
        self.store.import_action_report(report)  # same decisions: no new alerts
        self.assertEqual(len(self.notes('HIGH_RISK_ALERT')), 4)

    def test_high_risk_problem_alert_is_queued_once(self):
        self.assertEqual(self.store.queue_high_risk_problem_alert(7, 'Flooding', 'DEP', 'Sewer', 'Queens', 'x'), 2)
        self.assertEqual(self.store.queue_high_risk_problem_alert(7, 'Flooding', 'DEP', 'Sewer', 'Queens', 'x'), 0)
        self.assertEqual(len([n for n in self.notes('HIGH_RISK_ALERT') if n['case_ref'] == 'PROBLEM:7']), 2)

    def test_recipients_are_the_owner_and_strategic_managers_without_placeholders(self):
        self.assertEqual([e for e, _ in self.store.update_recipients('Tala')],
                         ['tala@example.com', 'aya@example.com', self.FRDOSE])
        self.assertEqual([e for e, _ in self.store.update_recipients('Omar')], ['aya@example.com', self.FRDOSE])
        self.assertEqual([e for e, _ in self.store.update_recipients('someone@nyc.gov')][0], 'someone@nyc.gov')
        self.assertEqual(len(self.store.update_recipients(None)), 2)

    def test_decisions_and_progress_updates_queue_update_emails(self):
        action = next(a for a in self.store.pending_queue() if a['risk_level'] == 'MEDIUM')
        self.store.review_action(action['action_id'], 'APPROVE', 'Tala', 'Go ahead', owner='Tala')
        updates = self.notes('ACTION_UPDATE')
        self.assertEqual(sorted(n['recipient'] for n in updates),
                         sorted(['tala@example.com', 'aya@example.com', self.FRDOSE]))
        self.assertTrue(all(n['action_id'] == action['action_id'] and n['status'] == 'QUEUED' for n in updates))
        self.store.update_status(action['action_id'], 'IN_PROGRESS', 'Tala', 'Crew booked')
        self.assertEqual(len(self.notes('ACTION_UPDATE')), 6)
        self.assertTrue(any('Crew booked' in n['body'] for n in self.notes('ACTION_UPDATE')))

    def test_older_notifications_table_is_widened(self):
        self.store.queue_notification('CONFIRMATION', 'aya@example.com', 'kept')
        path = self.store.path
        old_check = ("kind IN ('APPROVAL_REQUEST', 'CONFIRMATION', 'CLARIFICATION', 'SECURITY_ALERT',"
                     " 'ACTION_UPDATE')")
        con = sqlite3.connect(path)
        sql = con.execute("SELECT sql FROM sqlite_master WHERE name = 'notifications'").fetchone()[0]
        start = sql.index('kind IN (')
        older = sql[:start] + old_check + sql[sql.index(')', start) + 1:]
        con.execute('PRAGMA writable_schema = ON')  # recreate the schema of a database from before the alerts
        con.execute("UPDATE sqlite_master SET sql = ? WHERE name = 'notifications'", (older,))
        con.commit()
        con.close()
        store = ActionStore(path)
        con = sqlite3.connect(path)
        sql = con.execute("SELECT sql FROM sqlite_master WHERE name = 'notifications'").fetchone()[0]
        con.close()
        self.assertIn('HIGH_RISK_ALERT', sql)
        self.assertIn('kept', [n['subject'] for n in store.notifications()])
        self.assertEqual(store.queue_high_risk_problem_alert(9, 'Gas leak', 'DEP', 'Gas', 'Bronx'), 2)
