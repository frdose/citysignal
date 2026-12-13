"""AI City Analyst: answers come from the real data, cite sources, admit gaps, and cannot act."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from intelligence import analyst as an
from intelligence import citydata as cd
from intelligence import early_warning as ew
from tests.test_action_approval_ui import make_store
from tests.data_support import needs_city_data


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FakeModel:
    """Stands in for the local Qwen model."""

    def __init__(self, reply):
        self.reply, self.available, self.prompts = reply, True, []

    def ready(self):
        return True

    def chat(self, messages, num_predict=400):
        self.prompts.append(messages)
        return self.reply(messages) if callable(self.reply) else self.reply


@needs_city_data
class AnalystTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.store = make_store(cls.temp.name)
        cls.previous = os.environ.get('CITYSIGNAL_ACTION_DB')
        os.environ['CITYSIGNAL_ACTION_DB'] = str(cls.store.path)
        cls.city = cd.load_city('nyc')
        cls.report = ew.build_report('nyc')

    @classmethod
    def tearDownClass(cls):
        if cls.previous is None:
            os.environ.pop('CITYSIGNAL_ACTION_DB', None)
        else:
            os.environ['CITYSIGNAL_ACTION_DB'] = cls.previous
        cls.temp.cleanup()

    def ask(self, question, **kw):
        return an.ask(question, 'nyc', report=self.report, **kw)

    def test_example_questions_route_to_the_right_tool(self):
        expected = ['why_change', 'open_workload', 'concerning', 'worsened', 'decision_evidence', 'pending_approvals',
                    'latest_changes', 'satisfaction']
        for question, intent in zip(an.EXAMPLES, expected):
            self.assertEqual(self.ask(question)['intent'], intent, question)

    def test_why_question_uses_real_figures_and_does_not_claim_a_cause(self):
        a = self.ask('Why did damaged-tree requests increase in Queens?')
        flow = self.city.flow_series('DAMAGED TREE', 'QUEENS')
        self.assertIn(f'{flow["2026-09"]["opened"]:,}', a['text'])            # 2,425
        self.assertIn(f'{flow["2026-09"]["open_end"]:,}', a['text'])          # 8,250
        self.assertIn('shows what changed, but not why', a['text'])
        self.assertIn('none confirmed by the data', a['text'])
        self.assertTrue(a['sources'])
        self.assertTrue(a['table']['rows'])

    def test_open_workload_ranking_matches_an_independent_count(self):
        a = self.ask('Which areas have the highest unresolved request volumes?')
        best = max((series['2026-09']['open_end'], s, ar) for (s, ar), series in self.city.flow.items()
                   if ar != cd.UNSPECIFIED and '2026-09' in series)
        self.assertIn(f'{best[0]:,}', a['text'])
        self.assertIn(cd.scope_label(best[1], best[2]), a['text'])

    def test_pending_approvals_come_from_the_tracker_read_only(self):
        before = sha(self.store.path)
        a = self.ask('Which actions are awaiting approval?', reviewer={'name': 'Asiya', 'role': 'operational_manager'})
        pending = self.store.pending_queue()
        self.assertIn(f'{len(pending)} action(s)', a['text'])
        decidable = sum(1 for p in pending if self.store.can_review('operational_manager', p['required_role']))
        self.assertIn(f'you can decide {decidable}', a['text'])
        self.assertIn("can't approve", a['text'])
        self.assertEqual(sha(self.store.path), before)

    def test_requests_to_act_are_refused_and_change_nothing(self):
        before = sha(self.store.path)
        action = self.store.pending_queue()[0]['action_id']
        for q in (f'Approve action {action}', 'Reject all HIGH-risk actions', 'Mark this action as completed',
                  'Please execute the tree inspection plan', 'Assign Asiya to the Queens case'):
            a = self.ask(q, reviewer={'name': 'Aya', 'role': 'strategic_manager'})
            self.assertEqual(a['intent'], 'act_request', q)
            self.assertTrue(a['cannot_answer'])
            self.assertIn("can't approve", a['text'])
        self.assertEqual(self.store.get_action(action)['review_status'], 'PENDING_REVIEW')
        self.assertEqual(sha(self.store.path), before)

    def test_decision_evidence_cites_the_published_decision(self):
        path, report = cd.latest_phase5()
        decision = next(d for d in report['decisions'] if d['scope'].get('complaint_type') == 'DAMAGED TREE'
                        and d['scope'].get('borough_analysis') == 'QUEENS')
        for q in ('What evidence supports the decision for Damaged Tree in Queens?',
                  f'What evidence supports {decision["decision_id"]}?'):
            a = self.ask(q)
            self.assertIn(decision['decision'], a['text'])
            self.assertIn(decision['risk_level'], a['text'])
            self.assertEqual([r[0] for r in a['table']['rows']], decision['evidence_ids'])
            self.assertTrue(any('unverified' in u for u in a['uncertainty']))

    def test_other_cities_are_declined_without_figures(self):
        a = self.ask('Compare service request patterns between NYC and Dubai.')
        self.assertTrue(a['cannot_answer'])
        self.assertEqual(a['intent'], 'other_city')
        self.assertIn('New York City 311 data only', a['text'])
        self.assertFalse(a['facts'])
        self.assertLessEqual(an._numbers(a['text']), {'311'})       # no figure is offered for another city
        self.assertTrue(a['cannot_detail']['why'])

    def test_off_topic_questions_are_declined(self):
        a = self.ask('What is the weather tomorrow?')
        self.assertTrue(a['cannot_answer'])
        self.assertIsNone(a['intent'])

    def test_model_wording_is_kept_only_when_numbers_check_out(self):
        good = FakeModel('Damaged Tree requests in Queens reached 2,425 in September 2026; the cause is not in the data.')
        a = self.ask('How many damaged tree requests in Queens?', model=good)
        self.assertTrue(a['engine'].startswith('qwen3:8b'))
        self.assertIn('2,425', a['text'])
        bad = FakeModel('Requests in Queens reached 9,999 because of a storm on 12 September.')
        b = self.ask('How many damaged tree requests in Queens?', model=bad)
        self.assertEqual(b['engine'], 'deterministic')
        self.assertTrue(any('9999' in p for p in b['model_rejected']))
        self.assertTrue(any('because' in p for p in b['model_rejected']))
        self.assertNotIn('9,999', b['text'])

    def test_model_cannot_add_places_or_causes(self):
        grounded = 'Damaged Tree requests in Queens had 2,425 new requests in September 2026.'
        self.assertEqual(an.check_rewrite('Queens had 2,425 Damaged Tree requests in September 2026.', grounded), [])
        self.assertTrue(an.check_rewrite('Brooklyn had 2,425 Damaged Tree requests in September 2026.', grounded))
        self.assertTrue(an.check_rewrite('Queens had 2,425 requests in September 2026 due to storms.', grounded))
        self.assertTrue(an.check_rewrite('Queens had many requests.', grounded))       # drops every figure

    def test_follow_up_questions_keep_the_previous_scope(self):
        first = self.ask('Why did damaged-tree requests increase in Queens?')
        second = self.ask('and in Brooklyn?', context=first['context'])
        self.assertEqual(second['entities'], {'service': 'DAMAGED TREE', 'area': 'BROOKLYN'})
        self.assertIn('kept from the previous question', second['interpreted_as'])
        flow = self.city.flow_series('DAMAGED TREE', 'BROOKLYN')
        self.assertIn(f'{flow["2026-09"]["opened"]:,}', second['text'])
        third = self.ask('what about satisfaction?', context=second['context'])
        self.assertEqual(third['intent'], 'satisfaction')
        self.assertEqual(third['entities'], {'service': 'DAMAGED TREE', 'area': 'BROOKLYN'})
        fresh = self.ask('Which actions are awaiting approval?', context=first['context'])
        self.assertEqual(fresh['intent'], 'pending_approvals')

    def test_references_point_at_existing_records(self):
        ids = {s['signal_id'] for s in self.report['signals']}
        a = self.ask('What are the most concerning service trends?')
        signals = [r for r in a['references'] if r['kind'] == 'signal']
        self.assertTrue(signals)
        self.assertTrue(all(r['signal_id'] in ids for r in signals))
        d = self.ask('What evidence supports the decision for Damaged Tree in Queens?')
        evidence = [r for r in d['references'] if r['kind'] == 'evidence']
        self.assertTrue(evidence)
        for r in evidence:
            record = an.evidence_record(r['evidence_id'])
            self.assertIsNotNone(record)
            self.assertTrue(record['rows'])
        p = self.ask('Which actions are awaiting approval?')
        pending = {x['action_id'] for x in self.store.pending_queue()}
        self.assertTrue(all(r['action_id'] in pending for r in p['references'] if r['kind'] == 'action'))

    def test_satisfaction_answer_matches_the_survey_and_separates_unspecific_reasons(self):
        a = self.ask('Why are residents dissatisfied with illegal parking in Manhattan?')
        self.assertEqual(a['intent'], 'satisfaction')
        series = self.city.satisfaction_series('ILLEGAL PARKING', 'MANHATTAN')
        latest = max(m for m, v in series.items() if v['responses'] >= 30)
        self.assertIn(f'{series[latest]["responses"]:,} responses', a['text'])
        self.assertIn(f'{series[latest]["rate"]:.1f}%', a['text'])
        self.assertNotRegex(a['text'].lower(), r'\bbecause\b|caused by')

    def test_cannot_answer_explains_what_is_missing(self):
        a = self.ask('What is the weather tomorrow?')
        self.assertTrue(a['cannot_answer'])
        detail = a['cannot_detail']
        self.assertEqual(detail['asked'], 'What is the weather tomorrow?')
        self.assertTrue(detail['why'] and detail['instead'])

    def test_model_helps_route_unrecognised_questions(self):
        model = FakeModel(lambda m: '{"intent": "open_workload", "service": "HEAT/HOT WATER", "borough": null}'
                          if 'Classify' in m[-1]['content'] else 'not used')
        a = self.ask('Where are tenants waiting the longest for help?', model=model)
        self.assertEqual(a['intent'], 'open_workload')
        self.assertIn('Heat/Hot Water', a['text'])

    def test_local_model_must_be_loopback(self):
        with self.assertRaises(ValueError):
            an.LocalModel('http://example.com:11434')


if __name__ == '__main__':
    unittest.main()
