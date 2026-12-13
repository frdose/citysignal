"""Phase 5b Action Agent: planning, gates, priorities, contracts and CLI, on the published Phase 5 run."""
import copy
import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from action_agent import action_agent as aa
from decision_agent.decision_agent import ContractError
from run_citysignal_agents import run_agents
from tests.action_test_support import (AS_OF, CONFIG, PUBLISHED, PUBLISHED_RUN, ROOT, escalation_phase5_report,
                                       published_report, rules_only_phase5_report, sha256)


def plan(report, config=None):
    return aa.plan_actions(report, config or aa.load_config(CONFIG), AS_OF)


def by_problem(actions, problem_id):
    return [a for a in actions if a['problem_id'] == problem_id]


class PublishedDecisionTests(unittest.TestCase):
    """Uses the team's actual published decisions (11 cases, run 2026-10-27_160256_phase5_a2d05802)."""

    @classmethod
    def setUpClass(cls):
        cls.digest_before = sha256(PUBLISHED)
        cls.report = published_report()
        cls.summaries, cls.actions, cls.errors = plan(cls.report)

    @classmethod
    def tearDownClass(cls):
        assert sha256(PUBLISHED) == cls.digest_before, 'Published Phase 5 output must never change'

    def test_published_run_is_selected_and_hashed(self):
        path, report, digest, _ = aa.select_phase5(PUBLISHED_RUN.parent)
        self.assertEqual(path, PUBLISHED.resolve())
        self.assertEqual(digest, self.digest_before)
        self.assertEqual(report['run_id'], '2026-10-27_160256_phase5_a2d05802')

    def test_every_decision_is_planned_without_errors(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(len(self.summaries), 11)
        self.assertEqual(Counter(s['decision'] for s in self.summaries),
                         Counter({'INVESTIGATE': 6, 'REFRESH_EVIDENCE': 4, 'MONITOR': 1}))
        self.assertTrue(all(s['action_ids'] for s in self.summaries))
        self.assertEqual(len(self.actions), 29)
        self.assertEqual(len({a['action_id'] for a in self.actions}), 29)

    def test_action_sets_follow_each_decision(self):
        for summary in self.summaries:
            templates = [a['template_id'] for a in by_problem(self.actions, summary['problem_id'])]
            if summary['decision'] == 'INVESTIGATE':
                self.assertIn('assign_owner', templates)
                self.assertIn('recheck_kpis', templates)
                self.assertTrue(set(templates) & {'investigate_demand', 'investigate_delay',
                                                  'review_dissatisfaction', 'plan_capacity'})
            elif summary['decision'] == 'MONITOR':
                self.assertEqual(templates, ['monitor_watch'])
            elif summary['decision'] == 'REFRESH_EVIDENCE':
                self.assertEqual(set(templates), {'refresh_metric', 'refresh_rerun'})

    def test_actions_are_specific_to_the_real_evidence(self):
        bronx_tree = {a['template_id']: a for a in by_problem(self.actions, 'p_3fde0b12907a3321')}
        self.assertIn('546, 526 and 376', bronx_tree['investigate_demand']['description'])
        self.assertIn('67.5%, 103.6% and 78.9% above the expected level', bronx_tree['investigate_demand']['description'])
        self.assertIn('DPR Damaged Tree', bronx_tree['investigate_demand']['description'])
        self.assertIn('529 (Jul 2026), 633 (Aug 2026) and 640 (Sep 2026)', bronx_tree['review_workload']['description'])
        dot = {a['template_id']: a for a in by_problem(self.actions, 'p_a5d0eaed5a3cac42')}
        self.assertIn('55.5% above the same months last year', dot['plan_capacity']['description'])
        parking = {a['template_id']: a for a in by_problem(self.actions, 'p_87cc9ab62d49066d')}
        self.assertIn('12.6%, 15.3% and 10.6%', parking['review_dissatisfaction']['description'])
        self.assertIn('NYPD', parking['assign_owner']['description'])
        for action in self.actions:
            self.assertTrue(action['rationale'].startswith('The Decision Agent recorded'))
            self.assertTrue(action['evidence_ids'] or action['category'] == 'DECISION_REQUIRED')
            self.assertNotIn('{', action['title'] + action['description'])

    def test_stale_high_risk_is_refreshed_not_escalated(self):
        for problem_id in ('p_3a760624c4f9ab89', 'p_e972bd9089b4c871'):
            actions = by_problem(self.actions, problem_id)
            self.assertTrue(actions)
            self.assertEqual({a['category'] for a in actions}, {'DATA_REFRESH'})
            self.assertTrue(all(a['risk_level'] == 'HIGH' and a['required_role'] == 'strategic_manager'
                                and not a['escalation']['required'] for a in actions))
            rerun = next(a for a in actions if a['template_id'] == 'refresh_rerun')
            self.assertIn('does not allow escalation on historical evidence', rerun['description'])
            refresh = next(a for a in actions if a['template_id'] == 'refresh_metric')
            self.assertIn('118 days before the decision', refresh['description'])

    def test_small_survey_samples_are_flagged(self):
        limitations = by_problem(self.actions, 'p_3fde0b12907a3321')[0]['limitations']
        self.assertTrue(any('below 30' in x and '9 in Sep 2026' in x for x in limitations))

    def test_gates_are_preserved(self):
        decisions = {d['problem_id']: d for d in self.report['decisions']}
        for action in self.actions:
            source = decisions[action['problem_id']]
            self.assertEqual(action['decision'], source['decision'])
            self.assertEqual(action['risk_level'], source['assessment']['risk_level'])
            self.assertEqual(action['decision_id'], source['decision_id'])
            if action['category'] in aa.OPERATIONAL_CATEGORIES:
                self.assertEqual(action['quality'], 'sufficient_for_review')
            self.assertFalse(action['category'] == 'ESCALATION')

    def test_priorities_are_ranked_by_urgency(self):
        self.assertEqual([a['global_rank'] for a in self.actions], list(range(1, 30)))
        score = {a['action_id']: a['priority_score'] for a in self.actions}
        self.assertEqual([a['priority_score'] for a in self.actions],
                         sorted(score.values(), reverse=True))
        monitor = next(a for a in self.actions if a['decision'] == 'MONITOR')
        self.assertEqual(monitor['global_rank'], 29)
        self.assertEqual(monitor['priority_band'], 'P4')
        investigations = [a for a in self.actions if a['category'] == 'INVESTIGATION']
        refresh_medium = [a for a in self.actions if a['decision'] == 'REFRESH_EVIDENCE' and a['risk_level'] == 'MEDIUM']
        self.assertLess(max(a['global_rank'] for a in investigations), min(a['global_rank'] for a in refresh_medium))

    def test_planning_is_deterministic(self):
        _, again, _ = plan(published_report())
        self.assertEqual(json.dumps(self.actions, sort_keys=True), json.dumps(again, sort_keys=True))

    def test_every_action_awaits_review_with_execution_disabled(self):
        for action in self.actions:
            self.assertEqual(action['review_status'], 'PENDING_REVIEW')
            self.assertIsNone(action['status'])
            self.assertTrue(action['approval_required'])
            self.assertEqual(action['execution'], aa.NOT_CONFIGURED)

    def test_published_report_and_acceptance(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)
            config = aa.load_config(CONFIG)
            report = aa.build_report(PUBLISHED, self.report, self.digest_before, config, CONFIG, AS_OF, 'run_t', [])
            report['integrity'] = {'changed_during_run': []}
            report['status'] = 'completed'
            acceptance = aa.publish(report, self.report, destination)
            self.assertEqual(acceptance['status'], 'pass', acceptance)
            with (destination / 'actions.csv').open(encoding='utf-8') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 29)
            self.assertEqual(list(rows[0]), aa.ACTION_CSV_FIELDS)
            self.assertEqual({r['execution_status'] for r in rows}, {'not_configured'})
            self.assertIn('no action is executed automatically', (destination / 'report.md').read_text())


class OtherDecisionPathTests(unittest.TestCase):
    def test_fresh_high_risk_escalation_from_real_decision_agent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = escalation_phase5_report(directory)
            _, report, _, _ = aa.select_phase5(None, path)
            record = report['decisions'][0]
            self.assertEqual((record['decision'], record['risk_level']), ('ESCALATE_FOR_REVIEW', 'HIGH'))
            self.assertEqual(record['review_role'], 'strategic_manager')
            summaries, actions, errors = plan(report)
            self.assertEqual(errors, [])
            templates = [a['template_id'] for a in actions]
            self.assertEqual(templates[0], 'escalation_brief')
            self.assertEqual(set(templates), {'escalation_brief', 'investigate_delay', 'review_dissatisfaction',
                                              'assign_owner', 'recheck_kpis'})
            brief = actions[0]
            self.assertEqual(brief['priority_band'], 'P1')
            self.assertTrue(brief['escalation']['required'])
            self.assertEqual(brief['escalation']['to_role'], 'strategic_manager')
            self.assertTrue(all(a['required_role'] == 'strategic_manager' for a in actions))
            delay = next(a for a in actions if a['template_id'] == 'investigate_delay')
            self.assertIn('96.0, 104.5 and 121.0 hours', delay['description'])
            self.assertIn('NYPD Illegal Parking', delay['description'])

    def test_rules_only_records_yield_no_operational_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = rules_only_phase5_report(directory)
            with self.assertRaises(ContractError):
                aa.select_phase5(None, path)  # partial needs explicit opt-in
            _, report, _, _ = aa.select_phase5(None, path, allow_partial=True)
            self.assertTrue(all('decision' not in d for d in report['decisions']))
            summaries, actions, errors = plan(report)
            self.assertEqual(errors, [])
            self.assertEqual(len(actions), len(report['decisions']))
            self.assertEqual({a['category'] for a in actions}, {'DECISION_REQUIRED'})
            self.assertTrue(all(a['decision'] == 'NONE' and a['risk_level'] == 'UNASSESSED' for a in actions))
            self.assertIn('outside_trusted_roots', actions[0]['description'])


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.report = published_report()

    def assert_rejected(self, report, allow_partial=False):
        with self.assertRaises(ContractError):
            aa.validate_phase5(report, allow_partial)

    def test_published_report_is_valid(self):
        aa.validate_phase5(self.report)

    def test_decision_outside_policy_is_rejected(self):
        report = copy.deepcopy(self.report)
        report['decisions'][0]['decision'] = 'ESCALATE_FOR_REVIEW'
        self.assert_rejected(report)

    def test_enabled_execution_is_rejected(self):
        report = copy.deepcopy(self.report)
        report['decisions'][0]['execution'] = {'status': 'configured', 'enabled': True, 'action': 'dispatch'}
        self.assert_rejected(report)
        report = copy.deepcopy(self.report)
        report['execution'] = {'status': 'configured', 'enabled': True, 'action': None}
        self.assert_rejected(report)

    def test_unknown_evidence_and_problem_are_rejected(self):
        report = copy.deepcopy(self.report)
        report['decisions'][0]['evidence_ids'].append('e_invented')
        self.assert_rejected(report)
        report = copy.deepcopy(self.report)
        report['decisions'][0]['problem_id'] = 'p_invented'
        self.assert_rejected(report)

    def test_risk_tampering_is_rejected(self):
        report = copy.deepcopy(self.report)
        report['decisions'][0]['risk_level'] = 'HIGH'
        self.assert_rejected(report)

    def test_wrong_phase_partial_and_failed_acceptance(self):
        report = copy.deepcopy(self.report)
        report['phase'] = 4
        self.assert_rejected(report)
        report = copy.deepcopy(self.report)
        report['status'] = 'partial'
        self.assert_rejected(report)
        aa.validate_phase5(report, allow_partial=True)
        report = copy.deepcopy(self.report)
        report['acceptance']['status'] = 'pending_or_failed'
        self.assert_rejected(report)

    def test_policy_cannot_weaken_approval_or_survey_guard(self):
        config = aa.read_json(CONFIG)
        with tempfile.TemporaryDirectory() as directory:
            for change in (('approval', 'high_risk_required_role', 'operational_manager'),
                           (None, 'minimum_survey_responses', 10),
                           ('priority', 'bands', {'P1': 10, 'P2': 20, 'P3': 30, 'P4': 0})):
                bad = copy.deepcopy(config)
                (bad[change[0]] if change[0] else bad)[change[1]] = change[2]
                path = Path(directory) / 'bad.json'
                path.write_text(json.dumps(bad))
                with self.assertRaises(ContractError):
                    aa.load_config(path)


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, '-B', str(ROOT / 'run_citysignal_action_agent.py'), *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True, timeout=120)

    def test_end_to_end_run_writes_outputs_and_tracker(self):
        before = sha256(PUBLISHED)
        with tempfile.TemporaryDirectory() as directory:
            out, db = Path(directory) / 'out', Path(directory) / 'action_tracking.db'
            result = self.run_cli('--phase5-file', PUBLISHED, '--output-dir', out, '--db', db,
                                  '--as-of', '2026-10-31T12:00:00+00:00')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            run = next(out.iterdir())
            for name in ('actions.json', 'actions.csv', 'review_queue.csv', 'report.md', 'acceptance.json', 'agent.log'):
                self.assertTrue((run / name).exists(), name)
            self.assertEqual(json.loads((run / 'acceptance.json').read_text())['status'], 'pass')
            con = sqlite3.connect(db)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM actions WHERE review_status='PENDING_REVIEW'").fetchone()[0], 29)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM action_reviews').fetchone()[0], 0)
            con.close()
            again = self.run_cli('--phase5-file', PUBLISHED, '--output-dir', out, '--db', db)
            self.assertEqual(again.returncode, 0)
            con = sqlite3.connect(db)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM actions').fetchone()[0], 29)
            con.close()
        self.assertEqual(sha256(PUBLISHED), before)

    def test_output_cannot_be_written_into_decision_outputs(self):
        target = PUBLISHED_RUN.parent / 'should_not_exist'
        result = self.run_cli('--phase5-file', PUBLISHED, '--output-dir', target, '--no-db')
        self.assertEqual(result.returncode, 2)
        self.assertFalse(target.exists())


class ChainTests(unittest.TestCase):
    def test_with_actions_runs_phase5b_on_the_new_phase5_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            calls = []

            def fake(command, **kwargs):
                calls.append(command)
                if len(calls) == 1:
                    output = Path(command[command.index('--output-dir') + 1]) / 'new_run'
                    output.mkdir(parents=True)
                    (output / 'problems.json').write_text(json.dumps({'phase': 4, 'status': 'completed'}))
                    (output / 'acceptance.json').write_text(json.dumps({'status': 'pass'}))
                if len(calls) == 2:
                    output = root / 'decision_agent/decision_outputs/new_phase5'
                    output.mkdir(parents=True)
                    (output / 'decisions.json').write_text('{}')
                return subprocess.CompletedProcess(command, 0)

            self.assertEqual(run_agents(root, runner=fake, with_actions=True), 0)
            self.assertEqual([Path(c[2]).name for c in calls], ['run_citysignal_problem_detection.py',
                                                                'run_citysignal_decision_agent.py',
                                                                'run_citysignal_action_agent.py'])
            self.assertEqual(Path(calls[2][calls[2].index('--phase5-file') + 1]).parent.name, 'new_phase5')

    def test_default_chain_and_diagnostics_do_not_run_phase5b(self):
        for diagnostics in (False, True):
            with tempfile.TemporaryDirectory() as directory:
                calls = []

                def fake(command, **kwargs):
                    calls.append(command)
                    if len(calls) == 1:
                        output = Path(command[command.index('--output-dir') + 1]) / 'run'
                        output.mkdir(parents=True)
                        status = 'partial' if diagnostics else 'completed'
                        (output / 'problems.json').write_text(json.dumps({'phase': 4, 'status': status}))
                        (output / 'acceptance.json').write_text(json.dumps({'status': 'pass'}))
                    return subprocess.CompletedProcess(command, 2 if diagnostics else 0)

                run_agents(directory, diagnostics=diagnostics, runner=fake, with_actions=diagnostics)
                self.assertEqual(len(calls), 2)


if __name__ == '__main__':
    unittest.main()
