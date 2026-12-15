"""Scenario 9 and the UI: the real system/app.py, executed page by page with a Streamlit stand-in.

Checks that every existing page still runs, that the Decision Case page shows the Intelligence
Operations panel, and that its buttons perform real backend operations (no cosmetic buttons).
Visual rendering in a browser is not covered here; run `streamlit run app.py` to check it.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3
import tempfile
import unittest
from pathlib import Path

from action_agent import feasibility as fz
from action_agent.operations import assess_all
from action_agent.operations_data import OperationalData
from tests.app_stub import AppSession, run_app
from tests.operations_support import (HIGH_REFRESH, LOW_WATCH, MANAGER, MEDIUM_INVESTIGATE, fresh_store, ops_test_config,
                                      write_config, write_data_root)

PAGES = ['Overview', 'ML Monitoring', 'Problem Cases', 'Decision Case', 'Action Tracker', 'Outcome Monitoring']


class AppCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.store = fresh_store(self.dir)
        self.data_root = write_data_root(self.dir)
        self.work = self.dir / 'work'
        self.work.mkdir()

    def run_page(self, session, page='Decision Case', values=None, clicks=()):
        return run_app(session, page, self.work, self.store.path, self.data_root, values=values, clicks=clicks)

    def decision_key(self, action_id):
        return self.store.get_action(action_id)['decision_key']

    def assess_with_test_config(self, data=None):
        config = fz.load_config(write_config(self.dir, data or ops_test_config()))
        return assess_all(self.store, OperationalData(self.data_root), config)


class Scenario9ExistingApplication(AppCase):
    def test_browser_cookie_restores_sign_in_after_refresh(self):
        token = 'persisted-browser-session'
        expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(timespec='seconds')
        self.store.create_auth_session('Aya', token, expires)
        session = AppSession(cookies={'citysignal_auth_session': token})
        result = self.run_page(session, 'Overview')
        self.assertIn(result, ('done', 'stopped'))
        self.assertEqual(session.state['cs_auth_user'], 'Aya')

    def test_sign_in_persists_cookie_and_renders_authenticated_app(self):
        self.store.set_password(MANAGER, 'correct horse')
        session = AppSession()
        run_app(session, None, self.work, self.store.path, self.data_root, seed_auth=False)
        result = run_app(
            session, None, self.work, self.store.path, self.data_root,
            values={'cs_login_email': MANAGER, 'cs_login_password': 'correct horse'},
            clicks={'cs_login_submit'}, seed_auth=False,
        )
        self.assertEqual(result, 'done')
        self.assertEqual(session.state['cs_auth_user'], 'Aya')
        token = session.cookies['citysignal_auth_session']
        self.assertEqual(self.store.reviewer_for_auth_session(token)['name'], 'Aya')
        self.assertIn('Navigate', session.widgets)

    def test_sign_out_revokes_browser_session(self):
        token = 'browser-session-to-revoke'
        expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(timespec='seconds')
        self.store.create_auth_session('Aya', token, expires)
        session = AppSession(cookies={'citysignal_auth_session': token})
        run_app(session, 'Overview', self.work, self.store.path, self.data_root, seed_auth=False)
        result = run_app(session, 'Overview', self.work, self.store.path, self.data_root,
                         clicks={'cs_sign_out'}, seed_auth=False)
        self.assertEqual(result, 'stopped')
        self.assertNotIn('cs_auth_user', session.state)
        self.assertNotIn('citysignal_auth_session', session.cookies)
        self.assertIsNone(self.store.reviewer_for_auth_session(token))

    def test_sign_in_page_shows_password_reset_instruction_only(self):
        session = AppSession()
        result = run_app(session, None, self.work, self.store.path, self.data_root, seed_auth=False)
        self.assertEqual(result, 'stopped')
        self.assertNotIn('Your role (strategic, tactical or operational manager) decides what you can approve.',
                         session.text())
        self.assertIn('python run_citysignal_action_review.py reset-password NAME --actor ADMIN', session.text())

    def test_every_existing_page_still_runs(self):
        self.assess_with_test_config()
        for page in PAGES:
            session = AppSession()
            self.assertIn(self.run_page(session, page), ('done', 'stopped'), page)
            self.assertIn('CitySignal', session.text(), page)

    def test_existing_navigation_and_sections_are_unchanged(self):
        session = AppSession()
        self.run_page(session, 'Overview')
        navigation = next(text for kind, text in session.output if kind == 'selectbox' and text.startswith('Navigate'))
        for page in PAGES:
            self.assertIn(page, navigation)
        session = AppSession()
        self.run_page(session, 'Decision Case')
        text = session.text()
        for heading in ('Select an Agent Decision', 'Verified Evidence &amp; Agent Reasoning',
                        'Historical Demand Context', 'Actions Proposed by the Action Agent',
                        'Human Manager Review &amp; Approval', 'Feasibility, Budget &amp; Approval Route'):
            self.assertIn(heading, text)
        self.assertLess(text.index('Actions Proposed by the Action Agent'), text.index('Feasibility, Budget'))
        self.assertLess(text.index('Feasibility, Budget'), text.index('Human Manager Review'))


class OperationsPanel(AppCase):
    def test_assess_button_runs_the_real_assessment(self):
        session = AppSession()
        self.run_page(session, clicks={'op_assess'})
        self.assertEqual(len(self.store.latest_assessments()), len(self.store.list_actions()))
        self.assertIn('Assessed 29 action(s)', session.text())

    def test_gmail_buttons_are_disabled_until_gmail_is_configured(self):
        session = AppSession()
        self.run_page(session)
        self.assertIn('Send approval emails (disabled)', session.text())
        self.assertIn('Gmail is not set up yet', session.text())

    def test_panel_shows_the_detailed_explanation_with_sources(self):
        self.assess_with_test_config()
        session = AppSession()
        self.run_page(session, values={'dc_decision_key': self.decision_key(HIGH_REFRESH), 'op_action': HIGH_REFRESH})
        text = session.text()
        for expected in ('Original problem', 'Supporting evidence', 'Risk classification', 'Implementation steps',
                         'Estimated budget', 'Available budget', 'Budget sufficiency', 'Required facilities',
                         'Available facilities', 'Required resources', 'Available resources', 'Overall feasibility',
                         'Potential limitations', 'Expected outcome', 'Alternative intervention',
                         'Final approval recommendation', 'Approval policy checks', 'Human approval required',
                         '>Verified<', '>Calculated<', '>Manager input<', 'Decision history'):
            self.assertIn(expected, text)

    def test_email_link_opens_the_case(self):
        self.assess_with_test_config()
        ref = self.store.case_refs()[HIGH_REFRESH]
        session = AppSession(query={'page': 'Decision Case', 'case': ref})
        self.run_page(session, page=None)
        self.assertEqual(session.state['dc_decision_key'], self.decision_key(HIGH_REFRESH))
        self.assertEqual(session.state['op_action'], HIGH_REFRESH)
        self.assertEqual(session.state['dc_review_action'], HIGH_REFRESH)
        # The link applies once: the manager can then pick another action while the URL is unchanged.
        other = next(a['action_id'] for a in self.store.list_actions()
                     if self.decision_key(a['action_id']) == self.decision_key(HIGH_REFRESH)
                     and a['action_id'] != HIGH_REFRESH)
        self.run_page(session, page=None, values={'op_action': other})
        self.run_page(session, page=None)
        self.assertEqual(session.state['op_action'], other)

    def test_automatic_approval_is_visible_to_managers(self):
        self.assess_with_test_config()
        session = AppSession()
        self.run_page(session, values={'dc_decision_key': self.decision_key(LOW_WATCH)})
        text = session.text()
        self.assertIn('Automatically Approved', text)
        self.assertIn('CitySignal approval policy', text)
        session = AppSession()
        self.run_page(session, 'Action Tracker')
        self.assertIn('CitySignal approval policy', session.text())


class ShortcutsAndFilters(AppCase):
    def open(self, session, page, button, values=None):
        """Press a shortcut, then run the page it leads to."""
        self.run_page(session, page, values=values, clicks={button})
        self.run_page(session, page=None)

    def test_from_the_decision_to_the_tracker_to_the_result(self):
        self.store.review_action(HIGH_REFRESH, 'APPROVE', 'Aya', 'ok')
        self.store.review_action(MEDIUM_INVESTIGATE, 'APPROVE', 'Aya', 'ok')
        for action_id in (HIGH_REFRESH, MEDIUM_INVESTIGATE):
            session = AppSession()
            self.open(session, 'Decision Case', f'dc_open_tracker_{action_id}',
                      {'dc_decision_key': self.decision_key(action_id)})
            self.assertEqual(session.query['page'], 'Action Tracker')
            self.assertEqual(session.state['at_selected_action'], action_id)
            self.assertNotIn('View result in Outcome Monitoring', session.text())
        self.store.update_status(MEDIUM_INVESTIGATE, 'IN_PROGRESS', 'Aya')
        self.store.update_status(MEDIUM_INVESTIGATE, 'COMPLETED', 'Aya', 'Checked with the agency')
        self.open(session, 'Action Tracker', f'at_view_result_{MEDIUM_INVESTIGATE}')
        self.assertEqual(session.query['page'], 'Outcome Monitoring')
        self.assertIn('Checked with the agency', session.text())
        self.run_page(session, 'Overview')
        self.assertNotIn('om_action', session.state)

    def test_actions_awaiting_review_have_no_tracker_button(self):
        session = AppSession()
        self.run_page(session, values={'dc_decision_key': self.decision_key(HIGH_REFRESH)})
        self.assertNotIn('Open in Action Tracker', session.text())

    def test_decisions_can_be_filtered(self):
        risks = {d['decision_key']: d['risk_level'] for d in self.store._rows('SELECT * FROM decisions')}
        self.assertGreater(len(set(risks.values())), 1)
        for risk in set(risks.values()):
            session = AppSession()
            self.run_page(session, values={'dc_filter_risk_level': [risk]})
            self.assertEqual(risks[session.state['dc_decision_key']], risk)
            self.assertIn(f'Showing {list(risks.values()).count(risk)} of {len(risks)}', session.text())

    def test_superseded_decisions_are_hidden_until_ticked(self):
        self.store.review_action(HIGH_REFRESH, 'APPROVE', 'Aya', 'ok')
        old = self.decision_key(HIGH_REFRESH)
        with closing(sqlite3.connect(self.store.path)) as con, con:
            con.execute("UPDATE decisions SET superseded_by_phase5_run = 'newer' WHERE decision_key = ?", (old,))
        for page, text in (('Decision Case', ' · superseded'), ('Action Tracker', 'No action to show')):
            session = AppSession()
            self.run_page(session, page)
            self.assertIn('View superseded decisions (', session.text())
            self.assertEqual(text in session.text(), page == 'Action Tracker')
        session = AppSession()
        self.run_page(session, values={'dc_filter_superseded': True})
        self.assertIn(' · superseded', session.text())
        # A link to a superseded decision or action still opens it.
        session = AppSession()
        session.state['dc_decision_key'] = old
        self.open(session, 'Decision Case', f'dc_open_tracker_{HIGH_REFRESH}')
        self.assertEqual(session.state['at_selected_action'], HIGH_REFRESH)

    def test_actions_can_be_filtered(self):
        self.store.review_action(HIGH_REFRESH, 'APPROVE', 'Aya', 'ok')
        self.store.review_action(MEDIUM_INVESTIGATE, 'APPROVE', 'Aya', 'ok')
        for who, action_id in (('Agent', HIGH_REFRESH), ('Person', MEDIUM_INVESTIGATE)):
            session = AppSession()
            self.run_page(session, 'Action Tracker', values={'at_filter_carried_out_by': [who]})
            self.assertEqual(session.state['at_selected_action'], action_id)


class ReviewThroughTheApp(AppCase):
    def test_manager_approval_in_the_app_is_saved_with_its_channel(self):
        self.assess_with_test_config()
        session = AppSession()
        values = {'dc_decision_key': self.decision_key(HIGH_REFRESH), 'dc_reviewer': 'Aya',
                  'dc_review_action': HIGH_REFRESH, f'dc_choice_{HIGH_REFRESH}': 'APPROVE',
                  f'dc_comment_{HIGH_REFRESH}': 'Approved in the app'}
        self.run_page(session, values=values, clicks={f'dc_save_{HIGH_REFRESH}'})
        action = self.store.get_action(HIGH_REFRESH)
        self.assertEqual((action['review_status'], action['last_reviewed_by']), ('APPROVED', 'Aya'))
        event = [e for e in self.store.decision_history(action_id=HIGH_REFRESH) if e['event'] == 'APPROVE'][0]
        self.assertEqual((event['channel'], event['decision_type']), ('app', 'HUMAN'))

    def test_modify_can_adopt_the_alternative(self):
        data = ops_test_config()
        data['allocations']['DPR']['intervention_budget_usd'] = 1000
        data['interventions']['investigate_demand'].update({'effort_person_days': 5, 'variants': [{
            'variant_id': 'desk', 'title': 'Desk review of the records', 'description': 'Records only.',
            'effort_person_days': 1, 'other_costs_usd': 0, 'required_facilities': [],
            'meets_safety_requirements': True}]})
        self.assess_with_test_config(data)
        session = AppSession()
        values = {'dc_decision_key': self.decision_key(MEDIUM_INVESTIGATE), 'dc_reviewer': 'Tala',
                  'dc_review_action': MEDIUM_INVESTIGATE, 'op_action': MEDIUM_INVESTIGATE,
                  f'dc_choice_{MEDIUM_INVESTIGATE}': 'MODIFY', f'dc_use_alt_{MEDIUM_INVESTIGATE}': True,
                  f'dc_comment_{MEDIUM_INVESTIGATE}': 'Use the cheaper desk review'}
        self.run_page(session, values=values, clicks={f'dc_save_{MEDIUM_INVESTIGATE}'})
        action = self.store.get_action(MEDIUM_INVESTIGATE)
        self.assertEqual((action['review_status'], action['final_title']),
                         ('APPROVED_MODIFIED', 'Desk review of the records'))
        self.assertEqual(action['reviews'][-1]['comment'], 'Use the cheaper desk review')

    def test_comparison_table_is_shown_before_deciding(self):
        data = ops_test_config()
        data['allocations']['DPR']['intervention_budget_usd'] = 1000
        data['interventions']['investigate_demand'].update({'effort_person_days': 5, 'variants': [{
            'variant_id': 'desk', 'title': 'Desk review of the records', 'description': 'Records only.',
            'effort_person_days': 1, 'other_costs_usd': 0, 'required_facilities': [],
            'effectiveness_note': 'No site visits', 'meets_safety_requirements': True}]})
        self.assess_with_test_config(data)
        session = AppSession()
        self.run_page(session, values={'dc_decision_key': self.decision_key(MEDIUM_INVESTIGATE),
                                       'op_action': MEDIUM_INVESTIGATE})
        text = session.text()
        for expected in ('Original vs alternative', '$2,000', '$400', 'Budget shortage', '$1,000',
                         'No site visits', 'Not currently feasible'):
            self.assertIn(expected, text)


if __name__ == '__main__':
    unittest.main()
