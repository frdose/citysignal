"""Management-ready action detail (sections A-K) built from the real published Phase 5 run.

Checks that every figure shown to managers is traceable to the published evidence snapshot,
that derived values are labelled and consistent, and that nothing is invented.
"""
import json
import re
import unittest

from action_agent import action_agent as aa
from action_agent import action_detail as ad
from tests.action_test_support import AS_OF, CONFIG, PUBLISHED, published_report, sha256

REQUIRED = ('executive_summary', 'problem', 'evidence', 'interpretation', 'why_recommended', 'steps',
            'expected_outcome', 'success_criteria', 'limitations', 'follow_up')
QUEENS = 'p_6fdad64ae98e1ce9'
DOT = 'p_a5d0eaed5a3cac42'


def ints(text):
    return int(str(text).replace(',', '').replace('+', ''))


class ActionDetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = published_report()
        cls.built = aa.build_report(PUBLISHED, cls.report, sha256(PUBLISHED), aa.load_config(CONFIG), CONFIG, AS_OF,
                                    'detail_run', [])
        cls.actions = cls.built['actions']
        snapshot = cls.report['input_snapshot']
        cls.evidence = {e['evidence_id']: e for e in snapshot['evidence']}
        cls.problems = {p['problem_id']: p for p in snapshot['problems']}

    def action(self, problem_id, template_id):
        return next(a for a in self.actions if a['problem_id'] == problem_id and a['template_id'] == template_id)

    def test_every_action_has_the_management_sections(self):
        self.assertEqual(len(self.actions), 29)
        for action in self.actions:
            detail = action['detail']
            for key in REQUIRED:
                self.assertIn(key, detail, action['action_id'])
            self.assertTrue(detail['executive_summary'].strip())
            self.assertTrue(detail['steps'])
            self.assertTrue(detail['success_criteria'])
            for criterion in detail['success_criteria']:
                self.assertTrue(all(criterion.get(k) for k in ('measure', 'how', 'target', 'by', 'evidence')))
            for key in ('responsible', 'approver_role', 'review_by', 'documentation', 'escalation'):
                self.assertTrue(detail['follow_up'].get(key), (action['action_id'], key))
            self.assertNotIn('{', action['title'] + detail['executive_summary'])

    def test_evidence_ids_are_traceable_to_the_published_snapshot(self):
        for action in self.actions:
            allowed = set(self.problems[action['problem_id']].get('evidence_ids', [])) | set(action['evidence_ids'])
            for record in action['detail']['evidence']:
                self.assertIn(record['evidence_id'], self.evidence)
                self.assertIn(record['evidence_id'], allowed)
                self.assertEqual(record['kind'], self.evidence[record['evidence_id']]['kind'])
                self.assertTrue(record['source'] and record['period'] and record['relevance'])
                for row in record['rows']:
                    self.assertEqual(len(row), len(record['columns']))

    def test_observed_counts_and_derived_expected_levels_match_the_evidence(self):
        for action in self.actions:
            for record in action['detail']['evidence']:
                if record['kind'] != 'ml_anomaly' or record['signal_metric'] != 'request_volume':
                    continue
                value = self.evidence[record['evidence_id']]['value']
                counts = json.loads(value['recent_counts'])
                deviations = json.loads(value['recent_deviation_pct'])
                observed = [ints(r[1]) for r in record['rows']]
                self.assertEqual(observed, counts)
                for row, count, dev in zip(record['rows'], counts, deviations):
                    self.assertEqual(ints(row[2]), round(count / (1 + dev / 100)))
                    self.assertEqual(ints(row[3]), count - ints(row[2]))
                if value.get('excess_vs_expected_last_3_months'):
                    excess = float(value['excess_vs_expected_last_3_months'])
                    self.assertLessEqual(abs(sum(ints(r[3]) for r in record['rows']) - excess), len(counts))

    def test_queens_spike_is_described_as_september_only(self):
        detail = self.action(QUEENS, 'investigate_demand')['detail']
        self.assertEqual(self.action(QUEENS, 'investigate_demand')['title'],
                         'Investigate the September spike in Damaged Tree requests in Queens')
        primary = detail['evidence'][0]
        self.assertEqual(primary['evidence_id'], 'e41')
        self.assertEqual([r[2] for r in primary['rows']], ['1,613', '1,312', '1,116'])
        self.assertEqual(primary['footer'][3], '+1,853')
        self.assertIn('2,425 in September 2026, 117.3% above the expected level of 1,116', detail['executive_summary'])
        self.assertIn('within normal variation', detail['executive_summary'])
        self.assertIn('has not established why', detail['executive_summary'])
        self.assertTrue(any('derived here' in n for n in primary['notes']))

    def test_interpretation_separates_observed_interpretation_unverified_and_missing(self):
        interp = self.action(QUEENS, 'investigate_demand')['detail']['interpretation']
        self.assertEqual(set(interp), {'observed', 'interpretation', 'unverified', 'missing'})
        self.assertTrue(all(interp[k] for k in interp))
        self.assertTrue(any('does not show that one caused the other' in x for x in interp['interpretation']))
        self.assertTrue(any('AI-generated, unverified' in x for x in interp['unverified']))
        for action in self.actions:
            text = json.dumps(action['detail']).lower()
            self.assertNotIn('caused by', text)

    def test_forecast_models_that_disagree_are_shown(self):
        action = self.action(DOT, 'plan_capacity')
        self.assertEqual(action['title'],
                         'Compare capacity plans with forecast demand for DOT service requests citywide, Oct – Dec 2026')
        text = json.dumps(action['detail'], ensure_ascii=False)
        self.assertIn('7,510', text)
        self.assertIn('4,829', text)
        self.assertIn('not observed demand', text)

    def test_percentages_are_withheld_on_small_bases(self):
        for action in self.actions:
            for record in action['detail']['evidence']:
                if record['kind'] != 'open_workload':
                    continue
                for row in record['rows'][1:]:
                    previous = ints(record['rows'][record['rows'].index(row) - 1][1])
                    if previous < ad.MIN_BASE_FOR_PCT:
                        self.assertNotIn('%', row[2])

    def test_small_survey_samples_are_flagged_in_evidence(self):
        notes = [n for a in self.actions for r in a['detail']['evidence'] if r['kind'] == 'resolution_experience'
                 for n in r['notes']]
        self.assertIn('Fewer than 30 responses in July 2026 (21), August 2026 (28) and September 2026 (9): '
                      'satisfaction for those months is not reliable on its own.', notes)
        self.assertTrue(any('at least 30' in n for n in notes))

    def test_no_people_are_invented_as_owners(self):
        names = ('Aya', 'Rana', 'Asiya', 'Frdose')
        for action in self.actions:
            responsible = action['detail']['follow_up']['responsible']
            self.assertFalse(any(n in responsible for n in names))
            self.assertFalse(re.search(r'\b(Mr|Ms|Mrs|Dr)\.? ', responsible))

    def test_detail_is_plain_json(self):
        json.loads(json.dumps([a['detail'] for a in self.actions]))


if __name__ == '__main__':
    unittest.main()
