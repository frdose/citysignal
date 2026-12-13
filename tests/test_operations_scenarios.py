"""Intelligence Operations: the nine acceptance scenarios, run against the real published actions.

Scenario 1 low-risk feasible -> automatic approval          Scenario 6 Gmail approval reply
Scenario 2 high-risk -> human approval + Gmail notification  Scenario 7 invalid Gmail replies
Scenario 3 insufficient budget -> alternative                Scenario 8 modified intervention
Scenario 4 missing facilities -> no automatic approval       Scenario 9 existing application unaffected
Scenario 5 missing information -> flagged, nothing invented     (see test_operations_app.py)
"""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from action_agent import feasibility as fz
from action_agent import gmail_channel as gm
from action_agent.action_store import PermissionDenied, ReviewError
from action_agent.operations import assess_all, display_status
from action_agent.operations_data import OperationalData
from tests.operations_support import (HIGH_REFRESH, LOW_WATCH, MANAGER, MANHATTAN_ONLY, MEDIUM_INVESTIGATE,
                                      MEDIUM_WORKLOAD, OPERATIONAL, SYSTEM, FakeGmail, fresh_store, gmail_settings,
                                      ops_test_config, write_config, write_data_root)


class OperationsCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.store = fresh_store(self.dir)
        self.data = OperationalData(write_data_root(self.dir))

    def assess(self, config_data=None, **changes):
        config = fz.load_config(write_config(self.dir, config_data or ops_test_config(**changes)))
        return assess_all(self.store, self.data, config)

    def assessment(self, action_id):
        return self.store.latest_assessment(action_id)

    def gmail(self):
        fake = FakeGmail()
        return fake, gm.GmailClient(fake), gmail_settings(self.dir)


class Scenario1LowRiskAutomaticApproval(OperationsCase):
    def test_low_risk_feasible_action_is_approved_automatically_with_audit(self):
        self.assess()
        action = self.store.get_action(LOW_WATCH)
        self.assertEqual((action['review_status'], action['status'], action['approval_mode']),
                         ('APPROVED', 'PENDING', 'AUTOMATIC'))
        self.assertEqual(display_status(action), 'Automatically Approved')
        a = self.assessment(LOW_WATCH)
        self.assertEqual(a['approval']['route'], fz.AUTO)
        self.assertTrue(all(rule['passed'] is True for rule in a['approval']['rules']))
        self.assertEqual(len(a['approval']['rules']), 7)
        # Exact, data-derived figures: 2 days x (1,000,000,000 / 10,000 / 250) = 800.
        self.assertAlmostEqual(a['budget']['estimated_cost']['value'], 800.0)
        self.assertEqual(a['budget']['staff_day_cost']['provenance'], fz.CALCULATED)
        self.assertEqual(a['facilities']['available'][0]['found'], 469)
        log = [e for e in self.store.decision_history(action_id=LOW_WATCH) if e['event'] == 'AUTO_APPROVE']
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['decision_type'], log[0]['channel'], log[0]['actor_name']),
                         ('AUTOMATIC', 'system', 'CitySignal approval policy'))
        self.assertTrue(log[0]['occurred_at_utc'])
        self.assertIn(LOW_WATCH, {a['action_id'] for a in self.store.list_actions(review_statuses=['APPROVED'])})
        # Continues to implementation tracking and stays visible to managers.
        self.store.update_status(LOW_WATCH, 'IN_PROGRESS', 'Asiya', note='Started')
        self.assertEqual(display_status(self.store.get_action(LOW_WATCH)), 'In Progress')

    def test_no_approval_email_is_sent_for_the_automatic_approval(self):
        self.assess()
        fake, client, settings = self.gmail()
        gm.queue_approval_requests(self.store, settings)
        gm.send_queued(self.store, client, settings)
        self.assertFalse(self.store.notifications(action_id=LOW_WATCH, kind='APPROVAL_REQUEST'))
        self.assertFalse([m for m in fake.sent if LOW_WATCH in m['text']])
        self.assertTrue(fake.sent)  # other actions still notify

    def test_reassessment_does_not_duplicate_records(self):
        self.assess()
        self.assess()
        with closing(sqlite3.connect(self.store.path)) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM decision_log WHERE decision = 'AUTO_APPROVE'")
                             .fetchone()[0], 1)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM action_assessments WHERE action_id = ?',
                                         (LOW_WATCH,)).fetchone()[0], 1)
            for sql in ('DELETE FROM action_assessments', "UPDATE action_assessments SET route = 'AUTO_APPROVE'",
                        'DELETE FROM decision_log'):
                with self.assertRaises(sqlite3.DatabaseError):
                    con.execute(sql)

    def test_low_risk_label_alone_is_not_enough(self):
        # Same LOW-risk action, but its cost exceeds the configured cap: no automatic approval.
        self.assess(approval_policy__low_risk={'eligible_templates': ['monitor_watch'], 'max_cost_usd': 500})
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')
        rule = self.assessment(LOW_WATCH)['approval']['rules'][0]
        self.assertFalse(rule['passed'])
        self.assertIn('exceeds the cap', rule['evidence'])

    def test_medium_risk_is_never_automatic_and_cannot_be_configured_to_be(self):
        self.assess(approval_policy__low_risk={'eligible_templates': ['*'], 'max_cost_usd': None})
        for action_id in (MEDIUM_WORKLOAD, MEDIUM_INVESTIGATE):
            self.assertEqual(self.store.get_action(action_id)['review_status'], 'PENDING_REVIEW')
            a = self.assessment(action_id)
            self.assertIn(a['approval']['route'], (fz.HUMAN, fz.ASSESS))
            self.assertIn('MEDIUM-risk actions always require human approval', ' '.join(a['approval']['reasons']))
            self.assertFalse(a['approval']['rules'][0]['passed'])
        with self.assertRaises(fz.ConfigError):  # the old per-template MEDIUM rules are refused outright
            fz.load_config(write_config(self.dir, ops_test_config(
                approval_policy__medium_risk={'rules': [{'template': 'review_workload', 'max_cost_usd': 1000}]})))

    def test_store_refuses_to_auto_approve_medium_even_if_an_assessment_says_so(self):
        self.assess()
        forged = self.assessment(MEDIUM_WORKLOAD)
        forged['approval'] = dict(forged['approval'], route=fz.AUTO,
                                  rules=[dict(r, passed=True) for r in forged['approval']['rules']])
        forged['missing_information'] = ['forged change so the record is stored again']
        self.store.record_assessment(MEDIUM_WORKLOAD, forged)
        self.assertEqual(self.store.get_action(MEDIUM_WORKLOAD)['review_status'], 'PENDING_REVIEW')

    def _make_low(self, *action_ids):
        with closing(sqlite3.connect(self.store.path)) as con:
            for action_id in action_ids:
                con.execute("UPDATE actions SET risk_level = 'LOW' WHERE action_id = ?", (action_id,))
            con.commit()

    def test_any_low_risk_template_is_approved_automatically_when_every_check_passes(self):
        # TEST FIXTURE: a MEDIUM action re-labelled LOW to exercise a template other than monitor_watch.
        self._make_low(MEDIUM_WORKLOAD)
        self.assess(approval_policy__low_risk={'eligible_templates': ['*'], 'max_cost_usd': None})
        action = self.store.get_action(MEDIUM_WORKLOAD)
        self.assertEqual((action['review_status'], action['approval_mode']), ('APPROVED', 'AUTOMATIC'))
        self.assertEqual(self.store.get_action(MEDIUM_INVESTIGATE)['review_status'], 'PENDING_REVIEW')

    def test_low_risk_with_a_failed_essential_check_goes_to_a_human(self):
        self._make_low(MEDIUM_WORKLOAD)
        config = ops_test_config()
        config['allocations']['DPR']['intervention_budget_usd'] = 100  # below the 800 estimated cost
        self.assess(config)
        action = self.store.get_action(MEDIUM_WORKLOAD)
        self.assertEqual(action['review_status'], 'PENDING_REVIEW')
        a = self.assessment(MEDIUM_WORKLOAD)
        self.assertEqual(a['budget']['status'], 'INSUFFICIENT')
        self.assertIn(a['approval']['route'], (fz.HUMAN, fz.ASSESS))
        self.assertIn('essential check did not pass', ' '.join(a['approval']['reasons']))

    def test_two_actions_cannot_spend_the_same_budget(self):
        # DPR allocation 1,000; each review_workload action costs 800: only one can be approved automatically.
        # TEST FIXTURE: both DPR actions re-labelled LOW so the automatic path applies to them.
        self._make_low(MEDIUM_WORKLOAD, 'a_039377cd77b524e4')
        config = ops_test_config(approval_policy__low_risk={'eligible_templates': ['*'], 'max_cost_usd': None})
        config['allocations']['DPR']['intervention_budget_usd'] = 1000
        self.assess(config)
        statuses = [self.store.get_action(i)['review_status'] for i in (MEDIUM_WORKLOAD, 'a_039377cd77b524e4')]
        self.assertEqual(sorted(statuses), ['APPROVED', 'PENDING_REVIEW'])
        blocked = next(i for i in (MEDIUM_WORKLOAD, 'a_039377cd77b524e4')
                       if self.store.get_action(i)['review_status'] == 'PENDING_REVIEW')
        self.assertEqual(self.assessment(blocked)['budget']['status'], 'INSUFFICIENT')


class Scenario2HighRisk(OperationsCase):
    def test_high_risk_always_needs_a_human_even_when_everything_passes(self):
        config = ops_test_config(approval_policy__low_risk={'eligible_templates': ['*'], 'max_cost_usd': None})
        self.assess(config)
        action = self.store.get_action(HIGH_REFRESH)
        self.assertEqual(action['review_status'], 'PENDING_REVIEW')
        a = self.assessment(HIGH_REFRESH)
        self.assertEqual(a['approval']['route'], fz.HUMAN)
        self.assertIn('HIGH-risk actions always require human approval', ' '.join(a['approval']['reasons']))
        self.assertEqual(a['approval']['manager_priority'], 1)
        self.assertEqual(display_status(action), 'Pending Approval')

    def test_manager_receives_a_detailed_gmail_notification(self):
        self.assess()
        fake, client, settings = self.gmail()
        gm.queue_approval_requests(self.store, settings)
        gm.send_queued(self.store, client, settings)
        ref = self.store.case_refs()[HIGH_REFRESH]
        emails = [m for m in fake.sent if ref in m['subject']]
        # Only the strategic manager may decide a HIGH-risk action, so only that manager is emailed.
        self.assertEqual([m['to'] for m in emails], [MANAGER])
        text = emails[0]['text']
        for expected in (f'Case ID: {ref}', 'Location: Bronx, NYPD, Illegal Parking', 'Risk classification: HIGH risk',
                         'Original problem', 'Supporting evidence', 'Recommended intervention',
                         'Reason for recommendation', 'Estimated intervention cost: $960',
                         'Available budget: $100,000', 'Required facilities', 'Available resources',
                         'Feasibility assessment: Feasible', 'Why human approval is required: HIGH-risk',
                         f'http://localhost:8501/?page=Decision+Case&case={ref}', f'APPROVE - {ref}'):
            self.assertIn(expected, text)
        # Never twice.
        gm.queue_approval_requests(self.store, settings)
        gm.send_queued(self.store, client, settings)
        self.assertEqual(len([m for m in fake.sent if ref in m['subject']]), 1)

    def test_manager_approves_or_rejects_and_the_decision_is_saved(self):
        self.assess()
        with self.assertRaises(PermissionDenied):
            self.store.review_action(HIGH_REFRESH, 'APPROVE', 'Asiya', 'ok')  # operational manager
        action = self.store.review_action(HIGH_REFRESH, 'APPROVE', 'Aya', 'Refresh approved', channel='app')
        self.assertEqual((action['review_status'], action['approval_mode']), ('APPROVED', 'HUMAN'))
        self.assertEqual(display_status(action), 'Human Approved')
        rejected = self.store.review_action('a_0e76aa60017189cb', 'REJECT', 'Rana', 'Not now')
        self.assertEqual(display_status(rejected), 'Rejected')
        events = [e for e in self.store.decision_history(action_id=HIGH_REFRESH) if e['event'] == 'APPROVE']
        self.assertEqual((events[0]['decision_type'], events[0]['channel'], events[0]['actor_name'],
                          events[0]['previous_review_status'], events[0]['new_review_status']),
                         ('HUMAN', 'app', 'Aya', 'PENDING_REVIEW', 'APPROVED'))


class Scenario3InsufficientBudget(OperationsCase):
    VARIANT = {'variant_id': 'desk_review', 'title': 'Desk review of the request records',
               'description': 'Review the request extract and work-order data without field visits.',
               'effort_person_days': 1, 'other_costs_usd': 0, 'required_facilities': [],
               'expected_outcome': 'Explanation of the spike from records only',
               'effectiveness_note': 'Cannot confirm on-site conditions', 'limitations': ['No field inspection'],
               'meets_safety_requirements': True}

    def config(self, variants, allocation=1000, effort=5):
        data = ops_test_config()
        data['allocations']['DPR']['intervention_budget_usd'] = allocation
        data['interventions']['investigate_demand'].update({'effort_person_days': effort, 'variants': variants})
        return data

    def test_shortage_is_detected_and_an_alternative_is_compared(self):
        self.assess(self.config([self.VARIANT]))
        a = self.assessment(MEDIUM_INVESTIGATE)
        budget = a['budget']
        self.assertEqual(budget['status'], 'INSUFFICIENT')
        self.assertAlmostEqual(budget['estimated_cost']['value'], 2000.0)   # 5 days x 400
        self.assertAlmostEqual(budget['shortfall'], 1000.0)
        self.assertTrue(budget['additional_funding_required'])
        alternative = a['alternative']
        self.assertEqual(alternative['status'], 'FOUND')
        self.assertAlmostEqual(alternative['estimated_cost']['value'], 400.0)  # 1 day x 400
        self.assertAlmostEqual(alternative['saving'], 1600.0)
        self.assertEqual(alternative['evaluation']['feasibility']['status'], fz.FEASIBLE)
        self.assertEqual(alternative['evaluation']['budget']['status'], 'SUFFICIENT')
        self.assertEqual(a['feasibility']['status'], fz.NOT_FEASIBLE)
        # Never approved automatically just because a cheaper option exists.
        self.assertEqual(a['approval']['route'], fz.HUMAN)
        self.assertEqual(self.store.get_action(MEDIUM_INVESTIGATE)['review_status'], 'PENDING_REVIEW')
        self.assertIn('Desk review', a['approval']['recommendation'])
        explanation = {i['n']: i for i in a['explanation']}
        self.assertIn('$400', explanation[17]['text'])
        self.assertEqual(explanation[17]['provenance'], fz.CONFIGURED)

    def test_no_unsupported_costs_and_no_unsuitable_alternatives(self):
        unknown = dict(self.VARIANT, variant_id='unknown', title='Unknown cost option', effort_person_days=None)
        dearer = dict(self.VARIANT, variant_id='dearer', title='Bigger study', effort_person_days=9)
        self.assess(self.config([unknown, dearer]))
        alternative = self.assessment(MEDIUM_INVESTIGATE)['alternative']
        self.assertEqual(alternative['status'], 'NONE')
        reasons = ' '.join(alternative['reasons'])
        self.assertIn('Unknown cost option: cost cannot be estimated', reasons)
        self.assertIn('Bigger study: not cheaper', reasons)

    def test_safety_is_never_traded_for_cost(self):
        data = self.config([dict(self.VARIANT, meets_safety_requirements=False)])
        data['interventions']['investigate_demand']['safety_critical'] = True
        self.assess(data)
        alternative = self.assessment(MEDIUM_INVESTIGATE)['alternative']
        self.assertEqual(alternative['status'], 'NONE')
        self.assertIn('does not meet the safety requirements', ' '.join(alternative['reasons']))

    def test_substitutes_must_address_the_same_problem(self):
        data = self.config([])
        data['interventions']['investigate_demand']['substitute_templates'] = ['monitor_watch', 'review_workload']
        data['interventions']['review_workload']['effort_person_days'] = 1
        self.assess(data)
        alternative = self.assessment(MEDIUM_INVESTIGATE)['alternative']
        self.assertEqual(alternative['status'], 'FOUND')
        self.assertEqual(alternative['template_id'], 'review_workload')  # also addresses request volume
        self.assertIn('monitor_watch: does not address the same signal', ' '.join(alternative['other_rejected']))

    def test_no_alternative_is_flagged_for_human_review(self):
        self.assess(self.config([]))
        a = self.assessment(MEDIUM_INVESTIGATE)
        self.assertEqual(a['alternative']['status'], 'NONE')
        self.assertIn('No cheaper variant or substitute is configured', a['alternative']['reasons'][0])
        self.assertEqual(a['approval']['route'], fz.HUMAN)
        self.assertIn('No suitable alternative was found', a['approval']['recommendation'])


class Scenario4MissingFacilities(OperationsCase):
    def test_missing_facilities_block_automatic_approval(self):
        data = ops_test_config()
        data['interventions']['monitor_watch']['required_facilities'] = [
            {'type': 'agency_facility_in_scope', 'min_count': 1000}]
        self.assess(data)
        a = self.assessment(LOW_WATCH)
        self.assertEqual(a['facilities']['status'], 'MISSING')
        self.assertEqual(a['facilities']['missing'][0]['found'], 469)
        self.assertEqual(a['feasibility']['status'], fz.NOT_FEASIBLE)
        self.assertIn('Missing facilities', a['feasibility']['blockers'][0])
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')
        explanation = {i['n']: i for i in a['explanation']}
        self.assertIn('469 found (missing)', explanation[11]['text'])

    def test_facility_types_are_checked_when_the_full_facility_file_exists(self):
        self.data = OperationalData(write_data_root(self.dir / 'typed', facility_types=[
            ('DSNY', 'BROOKLYN', 'CORE INFRASTRUCTURE', 'SOLID WASTE', 'DSNY GARAGE')]))
        data = ops_test_config()
        data['interventions']['monitor_watch']['required_facilities'] = [
            {'type': 'facility_type', 'value': 'DSNY GARAGE', 'min_count': 1},
            {'type': 'facility_type', 'value': 'SALT LOT', 'min_count': 1}]
        self.assess(data)
        a = self.assessment(LOW_WATCH)
        self.assertEqual([f['found'] for f in a['facilities']['available']], [1])
        self.assertEqual([f['found'] for f in a['facilities']['missing']], [0])
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')

    def test_facility_types_without_the_file_are_missing_information(self):
        data = ops_test_config()
        data['interventions']['monitor_watch']['required_facilities'] = [
            {'type': 'facility_type', 'value': 'DSNY GARAGE', 'min_count': 1}]
        self.assess(data)
        a = self.assessment(LOW_WATCH)
        self.assertEqual(a['facilities']['status'], 'UNKNOWN')
        self.assertEqual(a['feasibility']['status'], fz.INSUFFICIENT)


class Scenario5MissingInformation(OperationsCase):
    def test_shipped_configuration_flags_only_what_is_genuinely_missing_and_invents_nothing(self):
        summary = assess_all(self.store, self.data, fz.load_config())
        self.assertEqual(summary['auto_approved'], 1)  # only the verified zero-cost LOW-risk watch-list action
        zero_cost = {'escalation_brief', 'monitor_watch', 'assign_owner', 'recheck_kpis', 'refresh_metric',
                     'refresh_rerun', 'decision_required'}
        for action in self.store.list_actions():
            full = self.store.get_action(action['action_id'])
            a = self.assessment(action['action_id'])
            if full['template_id'] in zero_cost:
                # Configured as costing nothing, with the reason recorded; no allocation is needed.
                self.assertEqual(a['feasibility']['status'], fz.FEASIBLE, full['template_id'])
                self.assertEqual(a['budget']['estimated_cost']['value'], 0.0)
                self.assertEqual(a['budget']['estimated_cost']['provenance'], fz.CONFIGURED)
                self.assertIn('configured as zero cost:', a['budget']['estimated_cost']['basis'])
                self.assertEqual(a['missing_information'], [])
            else:
                # Costs, effort, budget and staff are NOT in the project: nothing is invented, a manager is asked.
                self.assertEqual(a['feasibility']['status'], fz.INSUFFICIENT, full['template_id'])
                self.assertIsNone(a['budget']['estimated_cost']['value'])
                self.assertEqual(a['budget']['estimated_cost']['provenance'], fz.MISSING)
                self.assertIsNone(a['budget']['available_budget']['value'])
                self.assertTrue(a['missing_information'])
                self.assertEqual(a['facilities']['status'], 'NOT_REQUIRED')  # desk work: no facility needed
            if full['risk_level'] != 'LOW':
                self.assertEqual(full['review_status'], 'PENDING_REVIEW')
                self.assertIn(a['approval']['route'], (fz.HUMAN, fz.ASSESS))
            if full['risk_level'] == 'HIGH':
                self.assertEqual(a['approval']['route'], fz.HUMAN)
        flagged = [e for e in self.store.decision_history() if e['event'] == 'FLAG_FOR_ASSESSMENT']
        self.assertTrue(flagged)  # investigations flagged for a manager with the missing inputs

    def test_unknown_other_costs_are_never_treated_as_zero(self):
        data = ops_test_config()
        data['interventions']['monitor_watch']['other_costs_usd'] = None
        self.assess(data)
        a = self.assessment(LOW_WATCH)
        self.assertIsNone(a['budget']['estimated_cost']['value'])
        self.assertIn('enter 0 if there are none', ' '.join(a['missing_information']))
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')

    def test_scope_without_a_single_agency_cannot_be_costed(self):
        self.assess()
        a = self.assessment(MANHATTAN_ONLY)
        self.assertIsNone(a['budget']['estimated_cost']['value'])
        self.assertIn('no single responsible agency', ' '.join(a['missing_information']))

    def test_missing_dataset_is_reported_not_guessed(self):
        empty = OperationalData(self.dir / 'no_data')
        assess_all(self.store, empty, fz.load_config(write_config(self.dir, ops_test_config())))
        a = self.assessment(LOW_WATCH)
        self.assertIn('not found', ' '.join(a['missing_information']))
        self.assertEqual(a['feasibility']['status'], fz.INSUFFICIENT)
        self.assertEqual(self.store.get_action(LOW_WATCH)['review_status'], 'PENDING_REVIEW')

    def test_invalid_configuration_stops_the_assessment(self):
        bad = ops_test_config()
        bad['interventions']['monitor_watch']['effort_person_days'] = -1
        with self.assertRaises(fz.ConfigError):
            fz.load_config(write_config(self.dir, bad))
        bad = ops_test_config(approval_policy__low_risk={'eligible_templates': ['no_such_template']})
        with self.assertRaises(fz.ConfigError):
            fz.load_config(write_config(self.dir, bad))


class GmailCase(OperationsCase):
    def setUp(self):
        super().setUp()
        self.assess()
        self.fake, self.client, self.settings = self.gmail()
        gm.queue_approval_requests(self.store, self.settings)
        gm.send_queued(self.store, self.client, self.settings)
        self.ref = self.store.case_refs()[HIGH_REFRESH]
        self.subject = 'Re: ' + gm.approval_subject(self.ref, self.store.get_action(HIGH_REFRESH))

    def poll(self):
        return gm.process_replies(self.store, self.client, self.settings)

    def replies_to(self, address):
        return [m for m in self.fake.sent if m['to'] == address and m['subject'].startswith('Re:')]


class Scenario6GmailApproval(GmailCase):
    def test_authorised_manager_approves_by_email(self):
        message = self.fake.add_reply(f'Aya <{MANAGER}>', self.subject,
                                      f'APPROVE – {self.ref}\n\nOn Fri, CitySignal wrote:\n> APPROVE - CASE-999')
        results = self.poll()
        self.assertEqual(results, [(message, 'APPLIED', 'APPROVED')])
        action = self.store.get_action(HIGH_REFRESH)
        self.assertEqual((action['review_status'], action['approval_mode'], action['last_reviewed_by']),
                         ('APPROVED', 'HUMAN', 'Aya'))
        event = [e for e in self.store.decision_history(action_id=HIGH_REFRESH) if e['event'] == 'APPROVE'][0]
        self.assertEqual((event['channel'], event['decision_type'], event['source_message_id']),
                         ('gmail', 'HUMAN', message))
        confirmation = self.replies_to(MANAGER)
        self.assertEqual(len(confirmation), 1)
        self.assertIn(f'Recorded: APPROVE for {self.ref} by Aya', confirmation[0]['text'])
        self.assertEqual(confirmation[0]['in_reply_to'], f'<{message}@mail.test>')

    def test_the_same_email_is_never_processed_twice(self):
        first = self.fake.add_reply(MANAGER, self.subject, f'REJECT - {self.ref} - Budget is insufficient')
        self.assertEqual(len(self.poll()), 1)
        self.assertEqual(self.poll(), [])
        # A re-delivered copy with the same RFC Message-ID is also ignored.
        self.fake.add_reply(MANAGER, self.subject, f'REJECT - {self.ref} - Budget is insufficient',
                            rfc_id=f'<{first}@mail.test>')
        self.assertEqual(self.poll(), [])
        self.assertEqual(len(self.replies_to(MANAGER)), 1)
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['review_status'], 'REJECTED')

    def test_case_reference_can_come_from_the_subject_and_defer_is_supported(self):
        self.fake.add_reply(MANAGER, self.subject, 'DEFER - Wait until next month')
        self.assertEqual(self.poll()[0][1], 'APPLIED')
        self.assertEqual(display_status(self.store.get_action(HIGH_REFRESH)), 'Deferred')

    def test_reply_from_the_connected_account_itself_is_accepted(self):
        # When the manager uses the same Gmail account that CitySignal sends from.
        self.store.set_reviewer_email('Rana', SYSTEM, actor='Aya')
        settings = gmail_settings(self.dir, managers=(MANAGER, SYSTEM))
        self.fake.add_reply(SYSTEM, self.subject, f'APPROVE - {self.ref}', own=True)
        results = gm.process_replies(self.store, self.client, settings)
        self.assertEqual([r[1] for r in results], ['APPLIED'])
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['last_reviewed_by'], 'Rana')


class Scenario7InvalidGmailReplies(GmailCase):
    def assertUnchanged(self):
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['review_status'], 'PENDING_REVIEW')

    def test_unauthorised_sender_changes_nothing_and_managers_are_alerted(self):
        self.fake.add_reply('attacker@evil.example', self.subject, f'APPROVE - {self.ref}')
        self.assertEqual(self.poll()[0][1], 'UNAUTHORIZED')
        self.assertUnchanged()
        self.assertFalse([m for m in self.fake.sent if m['to'] == 'attacker@evil.example'])
        alerts = [m for m in self.fake.sent if 'Security alert' in m['subject']]
        self.assertEqual(sorted(m['to'] for m in alerts), sorted([MANAGER, OPERATIONAL]))

    def test_spoofed_manager_address_without_authentication_is_refused(self):
        self.fake.add_reply(MANAGER, self.subject, f'APPROVE - {self.ref}', authenticated=False)
        result = self.poll()[0]
        self.assertEqual(result[1], 'UNAUTHORIZED')
        self.assertIn('could not authenticate', result[2])
        self.assertUnchanged()

    def test_unclear_reply_gets_a_clarification_request(self):
        self.fake.add_reply(MANAGER, self.subject, 'Sounds good to me!')
        self.assertEqual(self.poll()[0][1], 'INVALID')
        self.assertUnchanged()
        self.assertIn('could not process your reply', self.replies_to(MANAGER)[0]['text'])

    def test_reject_without_a_reason_is_refused(self):
        self.fake.add_reply(MANAGER, self.subject, f'REJECT - {self.ref}')
        self.assertEqual(self.poll()[0][1], 'INVALID')
        self.assertUnchanged()

    def test_unknown_case_is_refused(self):
        self.fake.add_reply(MANAGER, 'Re: [CitySignal] Approval required: CASE-999', 'APPROVE - CASE-999')
        self.assertEqual(self.poll()[0][1], 'UNKNOWN_CASE')
        self.assertUnchanged()

    def test_role_rules_apply_to_email_decisions(self):
        # Asiya (operational manager) is authorised to email, but HIGH risk needs a strategic manager.
        self.fake.add_reply(OPERATIONAL, self.subject, f'APPROVE - {self.ref}')
        result = self.poll()[0]
        self.assertEqual(result[1], 'REJECTED_BY_RULES')
        self.assertIn('strategic_manager', result[2])
        self.assertUnchanged()
        self.assertIn('was not recorded', self.replies_to(OPERATIONAL)[0]['text'])

    def test_decided_case_cannot_be_changed_by_email(self):
        self.store.review_action(HIGH_REFRESH, 'REJECT', 'Aya', 'No')
        self.fake.add_reply(MANAGER, self.subject, f'APPROVE - {self.ref}')
        self.assertEqual(self.poll()[0][1], 'NOT_REVIEWABLE')
        self.assertEqual(self.store.get_action(HIGH_REFRESH)['review_status'], 'REJECTED')

    def test_every_refused_email_is_recorded(self):
        self.fake.add_reply('attacker@evil.example', self.subject, f'APPROVE - {self.ref}')
        self.fake.add_reply(MANAGER, self.subject, 'hello')
        self.poll()
        outcomes = sorted(e['outcome'] for e in self.store.inbound_emails())
        self.assertEqual(outcomes, ['INVALID', 'UNAUTHORIZED'])
        with closing(sqlite3.connect(self.store.path)) as con, self.assertRaises(sqlite3.DatabaseError):
            con.execute('DELETE FROM inbound_emails')


class Scenario8ModifiedIntervention(OperationsCase):
    def test_modification_is_recorded_with_previous_decisions_preserved(self):
        self.assess()
        before = self.store.get_action(MEDIUM_INVESTIGATE)
        modified = self.store.review_action(MEDIUM_INVESTIGATE, 'MODIFY', 'Tala', 'Smaller scope',
                                            modified_title='Investigate the spike using records only')
        self.assertEqual((modified['review_status'], display_status(modified)), ('APPROVED_MODIFIED', 'Modified'))
        history = self.store.decision_history(action_id=MEDIUM_INVESTIGATE)
        self.assertEqual([e['event'] for e in history if e['event_type'] == 'DECISION'], ['ROUTE_TO_HUMAN', 'MODIFY'])
        change = next(e for e in history if e['event'] == 'MODIFY')['changes']
        self.assertEqual(change['title'], [before['final_title'], 'Investigate the spike using records only'])
        review = modified['reviews'][-1]
        self.assertEqual(review['original_title'], before['final_title'])
        with closing(sqlite3.connect(self.store.path)) as con, self.assertRaises(sqlite3.DatabaseError):
            con.execute("UPDATE decision_log SET reason = 'changed'")

    def test_manager_adopts_the_alternative_by_email(self):
        data = Scenario3InsufficientBudget.config(None, [Scenario3InsufficientBudget.VARIANT])
        self.assess(data)
        fake, client, settings = self.gmail()
        ref = self.store.case_refs()[MEDIUM_INVESTIGATE]
        fake.add_reply(OPERATIONAL, 'Re: ' + gm.approval_subject(ref, self.store.get_action(MEDIUM_INVESTIGATE)),
                       f'MODIFY - {ref} - Use the alternative')
        self.assertEqual(gm.process_replies(self.store, client, settings)[0][1], 'APPLIED')
        action = self.store.get_action(MEDIUM_INVESTIGATE)
        self.assertEqual(action['final_title'], 'Desk review of the request records')
        self.assertEqual(action['review_status'], 'APPROVED_MODIFIED')
        self.assertEqual(action['reviews'][-1]['original_title'], action['title'])

    def test_free_text_modification_by_email_keeps_the_original(self):
        self.assess()
        fake, client, settings = self.gmail()
        ref = self.store.case_refs()[MEDIUM_INVESTIGATE]
        fake.add_reply(OPERATIONAL, 'Re: [CitySignal] ' + ref, f'MODIFY - {ref} - Limit it to two community districts')
        gm.process_replies(self.store, client, settings)
        action = self.store.get_action(MEDIUM_INVESTIGATE)
        self.assertIn('Limit it to two community districts', action['final_description'])
        self.assertTrue(action['final_description'].startswith(action['description']))


if __name__ == '__main__':
    unittest.main()
