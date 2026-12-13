"""Two changes, tested on the real published actions:

1. Missing information: zero-cost interventions and unneeded facilities are configured legitimately, genuinely
   unknown inputs are flagged for a manager (never invented), and case-level actions show their evidence.
2. Risk-based approvals: LOW approves itself only when every essential check passes (no email, audit trail);
   MEDIUM needs a human in the app and by Gmail; HIGH always needs a human and is shown first.
"""
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from action_agent import feasibility as fz
from action_agent import gmail_channel as gm
from action_agent.operations import assess_all, display_status
from action_agent.operations_data import OperationalData
from tests.app_stub import AppSession, run_app
from tests.operations_support import (HIGH_REFRESH, LOW_WATCH, MEDIUM_INVESTIGATE, MEDIUM_WORKLOAD, FakeGmail,
                                      fresh_store, gmail_settings, ops_test_config, write_config, write_data_root)

ROOT = Path(__file__).resolve().parents[1]
ASSIGN_OWNER_NYPD_CITYWIDE = 'a_03129e3c6de89d62'  # CASE-013 in the shipped tracking database


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.store = fresh_store(self.dir)
        self.data = OperationalData(write_data_root(self.dir))

    def assess(self, config_data=None):
        config = fz.load_config(write_config(self.dir, config_data or ops_test_config()))
        return assess_all(self.store, self.data, config)

    def assess_shipped(self):
        return assess_all(self.store, self.data, fz.load_config())


# ====================================================================== 1. missing information
class ZeroCostConfiguration(Base):
    def test_zero_cost_intervention_needs_no_allocation_working_days_or_agency(self):
        config = fz.load_config()
        self.assertIsNone(config['working_days_per_year'])
        self.assertTrue(all(v['intervention_budget_usd'] is None for v in config['allocations'].values()))
        self.assess_shipped()
        # assign_owner for a borough-only scope (no single agency) is feasible at zero cost.
        a = self.store.latest_assessment('a_b9d9fef9e463c433')
        self.assertEqual(a['feasibility']['status'], fz.FEASIBLE)
        self.assertEqual(a['missing_information'], [])
        self.assertTrue(a['budget']['zero_cost'])
        self.assertEqual(a['resources']['status'], 'AVAILABLE')

    def test_zero_cost_rationale_is_recorded_and_labelled_configured_not_estimated(self):
        for template in ('monitor_watch', 'assign_owner', 'recheck_kpis', 'refresh_metric', 'refresh_rerun',
                         'escalation_brief', 'decision_required'):
            option = fz.load_config()['interventions'][template]
            self.assertEqual((option['effort_person_days'], option['other_costs_usd']), (0.0, 0.0), template)
            self.assertEqual(option['required_facilities'], [], template)
            self.assertTrue(option['basis'], template + ' needs a recorded reason')

    def test_investigations_stay_unknown_and_are_flagged_not_invented(self):
        config = fz.load_config()
        for template in ('investigate_demand', 'review_workload', 'plan_capacity', 'investigate_delay',
                         'review_dissatisfaction', 'review_call_center'):
            option = config['interventions'][template]
            self.assertIsNone(option['effort_person_days'], template)
            self.assertIsNone(option['other_costs_usd'], template)
        self.assess_shipped()
        a = self.store.latest_assessment(MEDIUM_INVESTIGATE)
        self.assertEqual(a['feasibility']['status'], fz.INSUFFICIENT)
        text = ' '.join(a['missing_information'])
        for expected in ('Effort for investigate_demand', 'Other costs for investigate_demand',
                         'Intervention budget for DPR', 'Staff days available for DPR', 'working_days_per_year'):
            self.assertIn(expected, text)
        self.assertNotIn('Required facilities', text)  # desk analysis names no facility
        self.assertEqual(len(a['missing_information']), len(set(a['missing_information'])))
        self.assertEqual(a['approval']['route'], fz.ASSESS)  # flagged for a manager, not silently dropped
        self.assertEqual(self.store.get_action(MEDIUM_INVESTIGATE)['review_status'], 'PENDING_REVIEW')

    def test_nonzero_cost_still_needs_every_input(self):
        data = ops_test_config()
        data['cost_basis']['working_days_per_year'] = None
        self.assess(data)
        a = self.store.latest_assessment(MEDIUM_WORKLOAD)
        self.assertIsNone(a['budget']['estimated_cost']['value'])
        self.assertIn('working_days_per_year', ' '.join(a['missing_information']))
        # ...while a zero-cost action in the same configuration is unaffected.
        zero = ops_test_config()
        zero['cost_basis']['working_days_per_year'] = None
        zero['interventions']['review_workload'].update({'effort_person_days': 0, 'other_costs_usd': 0})
        self.assess(zero)
        self.assertEqual(self.store.latest_assessment(MEDIUM_WORKLOAD)['feasibility']['status'], fz.FEASIBLE)

    def test_zero_cost_does_not_hide_a_missing_facility(self):
        data = ops_test_config()
        data['interventions']['monitor_watch'].update({'effort_person_days': 0, 'other_costs_usd': 0,
                                                       'required_facilities': [{'type': 'facility_type',
                                                                                'value': 'NO SUCH TYPE', 'min_count': 1}]})
        self.assess(data)
        a = self.store.latest_assessment(LOW_WATCH)
        self.assertNotEqual(a['feasibility']['status'], fz.FEASIBLE)  # facility check still applies
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')

    def test_negative_or_malformed_zero_cost_values_are_rejected(self):
        bad = ops_test_config()
        bad['interventions']['monitor_watch']['effort_person_days'] = -0.5
        with self.assertRaises(fz.ConfigError):
            fz.load_config(write_config(self.dir, bad))

    def test_configuration_gaps_list_only_what_something_depends_on(self):
        gaps = ' | '.join(fz.configuration_gaps(fz.load_config()))
        self.assertIn('interventions.investigate_demand: effort_person_days, other_costs_usd', gaps)
        self.assertIn('allocations.DPR.intervention_budget_usd', gaps)
        self.assertNotIn('interventions.assign_owner', gaps)
        self.assertNotIn('required_facilities', gaps)
        everything_free = ops_test_config()
        for name, entry in everything_free['interventions'].items():
            if not name.startswith('_'):
                entry.update({'effort_person_days': 0, 'other_costs_usd': 0, 'required_facilities': []})
        everything_free['cost_basis']['working_days_per_year'] = None
        for entry in everything_free['allocations'].values():
            if isinstance(entry, dict):
                entry.update({'intervention_budget_usd': None, 'staff_days_available': None})
        self.assertEqual(fz.configuration_gaps(fz.load_config(write_config(self.dir, everything_free))), [])


class EvidenceFacts(Base):
    def test_case_013_has_its_satisfaction_figures_instead_of_no_evidence(self):
        # Shipped database: the stored action has empty facts, its decision has the satisfaction figures.
        shipped = Path(self.dir) / 'shipped.db'
        shutil.copy(ROOT / 'action_agent/action_tracking.db', shipped)
        from action_agent.action_store import ActionStore
        store = ActionStore(shipped)
        action = store.get_action(store.action_id_for_case('CASE-013'))
        self.assertEqual(action['template_id'], 'assign_owner')
        self.assertTrue(action['evidence_facts'])
        self.assertEqual(action['evidence_facts_source'], 'decision')
        self.assertTrue(any('survey respondents were satisfied' in fact for fact in action['evidence_facts']))
        assess_all(store, OperationalData(), fz.load_config())
        item = next(i for i in store.latest_assessment(action['action_id'])['explanation'] if i['n'] == 2)
        self.assertIn('satisfied', item['text'])
        self.assertNotIn('No evidence facts recorded', item['text'])

    def test_stored_rows_are_not_rewritten_by_the_fallback(self):
        shipped = Path(self.dir) / 'shipped.db'
        shutil.copy(ROOT / 'action_agent/action_tracking.db', shipped)
        from action_agent.action_store import ActionStore
        store = ActionStore(shipped)
        store.get_action(store.action_id_for_case('CASE-013'))
        with closing(sqlite3.connect(shipped)) as con:
            stored = con.execute('SELECT evidence_facts_json FROM actions WHERE action_id = ?',
                                 (ASSIGN_OWNER_NYPD_CITYWIDE,)).fetchone()[0]
        self.assertEqual(json.loads(stored), [])

    def test_new_action_runs_record_the_decisions_facts_on_case_level_actions(self):
        for action_id in self.store_action_ids('assign_owner', 'recheck_kpis'):
            self.assertTrue(self.store.get_action(action_id)['evidence_facts'], action_id)

    def test_actions_with_no_facts_anywhere_still_say_so_honestly(self):
        self.assess_shipped()
        explanation = self.store.latest_assessment(LOW_WATCH)['explanation']
        self.assertNotIn('No evidence facts recorded', next(i for i in explanation if i['n'] == 2)['text'])
        with closing(sqlite3.connect(self.store.path)) as con:
            con.execute("UPDATE actions SET evidence_facts_json = '[]' WHERE action_id = ?", (LOW_WATCH,))
            con.execute("UPDATE decisions SET evidence_facts_json = '[]' WHERE decision_key = "
                        "(SELECT decision_key FROM actions WHERE action_id = ?)", (LOW_WATCH,))
            con.commit()
        action = self.store.get_action(LOW_WATCH)
        self.assertEqual(action['evidence_facts'], [])  # nothing is fabricated
        explanation = fz.build_explanation(action, self.store.latest_assessment(LOW_WATCH))
        self.assertEqual(next(i for i in explanation if i['n'] == 2)['text'], 'No evidence facts recorded')

    def store_action_ids(self, *templates):
        return [a['action_id'] for a in self.store.list_actions() if
                self.store.get_action(a['action_id'])['template_id'] in templates]


# ====================================================================== 2. risk-based approvals
class LowRisk(Base):
    def test_low_risk_is_approved_with_a_full_audit_trail_and_no_manager_step(self):
        self.assess_shipped()
        action = self.store.get_action(LOW_WATCH)
        self.assertEqual((action['review_status'], action['approval_mode'], action['status']),
                         ('APPROVED', 'AUTOMATIC', 'PENDING'))
        self.assertEqual(display_status(action), 'Automatically Approved')
        a = self.store.latest_assessment(LOW_WATCH)
        self.assertEqual([r['passed'] for r in a['approval']['rules']], [True] * 7)
        log = [e for e in self.store.decision_history(action_id=LOW_WATCH) if e['event'] == 'AUTO_APPROVE']
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['decision_type'], log[0]['channel'], log[0]['actor_name']),
                         ('AUTOMATIC', 'system', 'CitySignal approval policy'))
        self.assertTrue(log[0]['reason'])
        self.assertEqual(action['reviews'], [])  # no manager step was involved

    def test_low_risk_is_in_the_tracker_but_not_in_the_pending_queue(self):
        self.assess_shipped()
        pending_ids = {a['action_id'] for a in self.store.pending_queue()}
        self.assertNotIn(LOW_WATCH, pending_ids)
        tracker = {a['action_id'] for a in self.store.list_actions(review_statuses=['APPROVED'])}
        self.assertIn(LOW_WATCH, tracker)
        summary = self.store.summary()
        self.assertEqual(summary['auto_approved'], 1)
        self.assertEqual(summary['pending_low'], 0)
        self.assertEqual(summary['pending_review'], 28)

    def test_low_risk_never_sends_a_gmail_request(self):
        self.assess_shipped()
        fake, settings = FakeGmail(), gmail_settings(self.dir)
        gm.queue_approval_requests(self.store, settings)
        gm.send_queued(self.store, gm.GmailClient(fake), settings)
        self.assertFalse(self.store.notifications(action_id=LOW_WATCH, kind='APPROVAL_REQUEST'))
        self.assertFalse([m for m in fake.sent if self.store.case_ref(LOW_WATCH) in m['subject']
                          and 'Approval required' in m['subject']])

    def test_low_risk_that_fails_an_essential_check_is_not_auto_approved_and_gets_a_request(self):
        data = ops_test_config()
        data['allocations']['DSNY']['intervention_budget_usd'] = 10  # monitor_watch test cost is 800
        self.assess(data)
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')
        fake, settings = FakeGmail(), gmail_settings(self.dir)
        gm.queue_approval_requests(self.store, settings)
        self.assertTrue(self.store.notifications(action_id=LOW_WATCH))

    def test_low_risk_with_a_safety_condition_is_not_auto_approved(self):
        with closing(sqlite3.connect(self.store.path)) as con:
            con.execute("UPDATE actions SET escalation_required = 1 WHERE action_id = ?", (LOW_WATCH,))
            con.commit()
        self.assess_shipped()
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')

    def test_low_risk_with_a_never_automatic_category_stays_with_a_human(self):
        with closing(sqlite3.connect(self.store.path)) as con:  # TEST FIXTURE: a LOW DATA_INTEGRITY-style action
            con.execute("UPDATE actions SET category = 'DATA_INTEGRITY' WHERE action_id = ?", (LOW_WATCH,))
            con.commit()
        self.assess_shipped()
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')

    def test_rerunning_the_assessment_logs_the_automatic_approval_once(self):
        self.assess_shipped()
        self.assertEqual(self.store.get_action(LOW_WATCH)['approval_mode'], 'AUTOMATIC')
        self.assess_shipped()
        with closing(sqlite3.connect(self.store.path)) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM decision_log WHERE decision = 'AUTO_APPROVE'")
                             .fetchone()[0], 1)


class MediumRisk(Base):
    def test_medium_risk_waits_for_a_human_even_when_every_check_passes(self):
        zero = ops_test_config()
        for name, entry in zero['interventions'].items():
            if not name.startswith('_'):
                entry.update({'effort_person_days': 0, 'other_costs_usd': 0, 'required_facilities': []})
        self.assess(zero)
        for action_id in (MEDIUM_WORKLOAD, MEDIUM_INVESTIGATE):
            self.assertEqual(self.store.latest_assessment(action_id)['feasibility']['status'], fz.FEASIBLE)
            self.assertEqual(self.store.get_action(action_id)['review_status'], 'PENDING_REVIEW')
            self.assertEqual(self.store.latest_assessment(action_id)['approval']['route'], fz.HUMAN)
        self.assertEqual(self.store.summary()['auto_approved'], 1)  # only the LOW action

    def test_medium_risk_gets_a_gmail_request_and_can_be_decided_by_email(self):
        self.assess_shipped()
        fake, settings = FakeGmail(), gmail_settings(self.dir)
        gm.queue_approval_requests(self.store, settings)
        gm.send_queued(self.store, gm.GmailClient(fake), settings)
        ref = self.store.case_ref(MEDIUM_INVESTIGATE)
        self.assertTrue([m for m in fake.sent if ref in m['subject']])
        from tests.operations_support import OPERATIONAL
        fake.add_reply(OPERATIONAL, f'Re: [CitySignal] Approval required: {ref}', f'APPROVE - {ref}')
        gm.process_replies(self.store, gm.GmailClient(fake), settings)
        action = self.store.get_action(MEDIUM_INVESTIGATE)
        self.assertEqual((action['review_status'], action['approval_mode']), ('APPROVED', 'HUMAN'))

    def test_missing_information_is_flagged_in_the_email_not_a_reason_to_stay_silent(self):
        self.assess_shipped()
        fake, settings = FakeGmail(), gmail_settings(self.dir)
        gm.queue_approval_requests(self.store, settings)
        gm.send_queued(self.store, gm.GmailClient(fake), settings)
        ref = self.store.case_ref(MEDIUM_INVESTIGATE)
        text = next(m for m in fake.sent if ref in m['subject'])['text']
        self.assertIn('Missing information:', text)
        self.assertIn('Effort for investigate_demand', text)


class HighRisk(Base):
    def test_high_risk_is_human_only_and_marked_as_priority(self):
        self.assess_shipped()
        a = self.store.latest_assessment(HIGH_REFRESH)
        self.assertEqual(a['approval']['route'], fz.HUMAN)
        self.assertEqual(a['approval']['manager_priority'], 1)
        self.assertEqual(a['feasibility']['status'], fz.FEASIBLE)  # feasible, still not automatic
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['review_status'], 'PENDING_REVIEW')

    def test_pending_queue_lists_high_then_medium(self):
        self.assess_shipped()
        order = [a['risk_level'] for a in self.store.pending_queue()]
        self.assertEqual(order, sorted(order, key={'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}.get))
        self.assertEqual(order[:4], ['HIGH'] * 4)
        self.assertNotIn('LOW', order)

    def test_high_risk_email_is_sent_first_and_flagged_as_priority(self):
        self.assess_shipped()
        fake, settings = FakeGmail(), gmail_settings(self.dir)
        gm.queue_approval_requests(self.store, settings)
        queued = sorted(self.store.notifications(kind='APPROVAL_REQUEST', status='QUEUED'), key=lambda n: n['notification_id'])
        risks = [self.store.get_action(n['action_id'])['risk_level'] for n in queued]
        self.assertTrue(queued)
        self.assertEqual(risks, sorted(risks, key={'HIGH': 0, 'MEDIUM': 1}.get))
        self.assertEqual(risks[0], 'HIGH')
        gm.send_queued(self.store, gm.GmailClient(fake), settings)
        ref = self.store.case_ref(HIGH_REFRESH)
        message = next(m for m in fake.sent if ref in m['subject'])
        self.assertIn('HIGH RISK', message['subject'])
        self.assertIn('PRIORITY - HIGH RISK', message['text'])

    def test_high_risk_cannot_be_auto_approved_by_any_configuration_or_forged_assessment(self):
        self.assess(ops_test_config(approval_policy__low_risk={'eligible_templates': ['*'], 'max_cost_usd': None}))
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['review_status'], 'PENDING_REVIEW')
        forged = self.store.latest_assessment(HIGH_REFRESH)
        forged['approval'] = dict(forged['approval'], route=fz.AUTO,
                                  rules=[dict(r, passed=True) for r in forged['approval']['rules']])
        forged['missing_information'] = ['forged']
        self.store.record_assessment(HIGH_REFRESH, forged)
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['review_status'], 'PENDING_REVIEW')


# ====================================================================== dashboard in the main app
class Dashboard(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.store = fresh_store(self.dir)
        self.data_root = write_data_root(self.dir)
        self.work = self.dir / 'work'
        self.work.mkdir()
        assess_all(self.store, OperationalData(self.data_root), fz.load_config())

    def test_overview_counts_only_pending_medium_and_high_and_explains_the_auto_approvals(self):
        session = AppSession()
        run_app(session, 'Overview', self.work, self.store.path, self.data_root)
        text = session.text()
        self.assertTrue('4 HIGH · 24 MEDIUM need a manager' in text)
        self.assertTrue('1 LOW-risk action(s) were approved automatically' in text)
        self.assertTrue('not in the approval queue' in text)

    def test_decision_case_lists_high_risk_decisions_first_and_shows_auto_approved_count(self):
        session = AppSession()
        run_app(session, 'Decision Case', self.work, self.store.path, self.data_root)
        text = session.text()
        self.assertTrue('HIGH / MEDIUM awaiting' in text)
        self.assertTrue('Approved automatically (LOW)' in text)
        option_text = next(t for kind, t in session.output if kind == 'selectbox' and t.startswith('Decision'))
        self.assertTrue('HIGH risk: priority' in option_text)

    def test_action_tracker_still_lists_the_automatically_approved_action(self):
        session = AppSession()
        run_app(session, 'Action Tracker', self.work, self.store.path, self.data_root)
        text = session.text()
        self.assertTrue('Approved by:</strong> CitySignal approval policy' in text)
        self.assertTrue(LOW_WATCH in text)


if __name__ == '__main__':
    unittest.main()
