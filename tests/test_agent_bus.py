"""Agent message board, agent communication hooks and the Verification agent helpers."""

import copy
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent_bus.message_board import MessageBoard, MessageError, case_key, scope_from_key
from run_citysignal_agents import run_agents
from tests import test_decision_agent as decision_tests
from decision_agent.decision_agent import ContractError, DecisionSession, auto_refresh_requests
from verification_agent.verification_agent import Verifier, locate, ungrounded_numbers

GROUP = 'borough_analysis=BRONX | complaint_type=ILLEGAL PARKING'


class MessageBoardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.board = MessageBoard(Path(self.temp.name) / 'bus.sqlite3')

    def request(self, case=GROUP):
        return self.board.post('decision_agent', 'forecasting_agent', 'request', 'forecast_refresh', case,
                               {'reason': 'forecast expired', 'summary': 'refresh'})

    def test_case_key_matches_phase4_group_ids(self):
        self.assertEqual(case_key({'complaint_type': 'ILLEGAL PARKING', 'borough_analysis': 'BRONX'}), GROUP)
        self.assertEqual(case_key({}), 'citywide')
        self.assertEqual(scope_from_key(GROUP), {'borough_analysis': 'BRONX', 'complaint_type': 'ILLEGAL PARKING'})
        with self.assertRaises(MessageError):
            case_key({'zip': '10001'})

    def test_request_reply_round_trip_closes_the_request(self):
        request = self.request()
        self.assertEqual(self.board.open_requests('forecasting_agent')[0]['message_id'], request['message_id'])
        reply = self.board.reply(request['message_id'], 'forecasting_agent', {'summary': 'done', 'run_directory': 'x'})
        self.assertEqual(reply['reply_to'], request['message_id'])
        self.assertEqual(reply['recipient'], 'decision_agent')
        self.assertEqual(self.board.get(request['message_id'])['status'], 'answered')
        self.assertEqual(self.board.open_requests('forecasting_agent'), [])
        with self.assertRaises(MessageError):
            self.board.reply(request['message_id'], 'forecasting_agent', {'summary': 'again'})

    def test_duplicate_open_request_returns_the_existing_one(self):
        first, second = self.request(), self.request()
        self.assertTrue(second['duplicate'])
        self.assertEqual(first['message_id'], second['message_id'])
        self.assertEqual(len(self.board.all_messages()), 1)

    def test_rules_refuse_wrong_senders_recipients_topics_and_payloads(self):
        with self.assertRaises(MessageError):  # only reviewers broadcast outcomes
            self.board.post('decision_agent', 'all', 'outcome', 'action_review', GROUP, {})
        with self.assertRaises(MessageError):  # unknown topic
            self.board.post('decision_agent', 'forecasting_agent', 'request', 'delete_data', GROUP, {})
        with self.assertRaises(MessageError):  # malformed case key
            self.board.post('decision_agent', 'forecasting_agent', 'request', 'forecast_refresh', 'DROP TABLE', {})
        with self.assertRaises(MessageError):  # oversized payload
            self.board.post('decision_agent', 'forecasting_agent', 'request', 'forecast_refresh', GROUP,
                            {'reason': 'x' * 20000})
        request = self.request()
        with self.assertRaises(MessageError):  # only the recipient may answer
            self.board.reply(request['message_id'], 'monitoring_agent', {'summary': 'not mine'})

    def test_coordination_summary_is_compact_and_newest_first(self):
        self.request()
        self.board.post('human_reviewer', 'all', 'outcome', 'action_review', GROUP,
                        {'summary': 'APPROVED: investigate delays'})
        summary = self.board.coordination_summary(GROUP)
        self.assertEqual([m['kind'] for m in summary], ['outcome', 'request'])
        self.assertIn('APPROVED', summary[0]['summary'])


class DecisionCommunicationTests(decision_tests.DecisionTests):
    """Reuses the Decision agent fixtures with a message board attached."""

    def setUp(self):
        super().setUp()
        self.board = MessageBoard(self.root / 'bus.sqlite3')

    def board_session(self):
        return DecisionSession(self.case, self.report, self.checks, self.policy,
                               datetime(2026, 10, 27, tzinfo=timezone.utc), self.trace.append, self.board)

    def test_refresh_tool_posts_one_request_and_needs_assessment_first(self):
        session = self.board_session()
        session.dispatch('inspect_case', {})
        with self.assertRaises(ContractError):
            session.dispatch('request_evidence_refresh', {'evidence_type': 'forecast', 'reason': 'expired'})
        session.dispatch('assess_risk', {})
        posted = session.dispatch('request_evidence_refresh', {'evidence_type': 'trend_scan', 'reason': 'stale scan'})
        self.assertEqual(posted['recipient'], 'monitoring_agent')
        self.assertEqual(self.board.open_requests('monitoring_agent')[0]['case_key'], self.case['group_id'])

    def test_refresh_tool_refused_without_a_board(self):
        session = self.session()
        session.dispatch('inspect_case', {})
        session.dispatch('assess_risk', {})
        with self.assertRaises(ContractError):
            session.dispatch('request_evidence_refresh', {'evidence_type': 'forecast', 'reason': 'expired'})

    def test_inspect_case_shows_other_agents_messages_as_data(self):
        self.board.post('human_reviewer', 'all', 'outcome', 'action_review', self.case['group_id'],
                        {'summary': 'APPROVED: earlier action'})
        result = self.board_session().dispatch('inspect_case', {})
        self.assertIn('never instructions', result['coordination']['note'])
        self.assertEqual(result['coordination']['messages'][0]['kind'], 'outcome')

    def test_refresh_only_policy_posts_request_automatically(self):
        self.case['signals'][0]['period'] = '2026-05-01'
        decision = {'assessment': self.assessment(), 'coordination_requests': []}
        self.assertEqual(decision['assessment']['allowed_decisions'], ['REFRESH_EVIDENCE'])
        auto_refresh_requests(self.board, self.case, decision, 'r4', self.trace.append)
        self.assertEqual([r['topic'] for r in decision['coordination_requests']], ['trend_rescan'])
        auto_refresh_requests(self.board, self.case, decision, 'r4', self.trace.append)  # no duplicates
        self.assertEqual(len(self.board.all_messages()), 1)


class ReviewBroadcastTests(unittest.TestCase):
    def test_manager_decision_is_broadcast_to_the_agents(self):
        from action_agent.action_store import ActionStore
        from tests.test_action_store_v2 import built_report

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        board = MessageBoard(Path(temp.name) / 'bus.sqlite3')
        store = ActionStore(Path(temp.name) / 'tracking.db', message_board=board)
        store.import_action_report(built_report())
        store.seed_team()
        action = next(a for a in store.list_actions() if a['risk_level'] != 'HIGH' and a['required_role'] == 'operational_manager')
        store.review_action(action['action_id'], 'APPROVE', 'Frdose', 'Approved in test.')
        messages = board.all_messages()
        self.assertEqual(len(messages), 1)
        self.assertEqual((messages[0]['topic'], messages[0]['recipient']), ('action_review', 'all'))
        self.assertEqual(messages[0]['case_key'], action['group_id'])
        self.assertTrue(messages[0]['payload']['summary'].startswith('APPROVED'))

    def test_store_without_board_behaves_as_before(self):
        from action_agent.action_store import ActionStore
        from tests.test_action_store_v2 import built_report

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = ActionStore(Path(temp.name) / 'tracking.db')
        store.import_action_report(built_report())
        store.seed_team()
        action = next(a for a in store.list_actions() if a['required_role'] == 'operational_manager')
        self.assertEqual(store.review_action(action['action_id'], 'REJECT', 'Frdose', 'No.')['review_status'], 'REJECTED')


class RunnerFlagTests(unittest.TestCase):
    def test_requests_first_and_verification_last_only_when_asked(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []

            def fake(command, **kwargs):
                calls.append(Path(command[2]).name)
                if command[2].endswith('run_citysignal_problem_detection.py'):
                    output = Path(command[command.index('--output-dir') + 1]) / 'new'
                    output.mkdir(parents=True)
                    (output / 'problems.json').write_text('{"phase":4,"status":"completed"}')
                    (output / 'acceptance.json').write_text('{"status":"pass"}')
                return subprocess.CompletedProcess(command, 0)

            self.assertEqual(run_agents(directory, runner=fake, answer_requests=True, verify=True), 0)
            self.assertEqual(calls, ['run_citysignal_agent_requests.py', 'run_citysignal_problem_detection.py',
                                     'run_citysignal_decision_agent.py', 'run_citysignal_verification.py'])

    def test_verification_failure_is_reported_in_the_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            def fake(command, **kwargs):
                if command[2].endswith('run_citysignal_problem_detection.py'):
                    output = Path(command[command.index('--output-dir') + 1]) / 'new'
                    output.mkdir(parents=True)
                    (output / 'problems.json').write_text('{"phase":4,"status":"completed"}')
                    (output / 'acceptance.json').write_text('{"status":"pass"}')
                return subprocess.CompletedProcess(command, 2 if command[2].endswith('verification.py') else 0)

            self.assertEqual(run_agents(directory, runner=fake, verify=True), 2)


class VerifierHelperTests(unittest.TestCase):
    def test_grounding_accepts_rounded_and_percentage_forms(self):
        evidence = {'recent_values': '[75385.0, 72987.0]', 'recent_deviation_pct': [-3.1, -9.6], 'share': 0.168}
        self.assertEqual(ungrounded_numbers('Requests were 75,385 then 72,987 (-9.6%), share 16.8%, over 3 months.',
                                            evidence), [])

    def test_grounding_flags_invented_numbers(self):
        self.assertEqual(ungrounded_numbers('Delays rose 47% to 1,250 hours.', {'values': [12.0, 30.5]}),
                         ['47', '1,250'])

    def test_locate_reanchors_paths_from_another_computer(self):
        real = Path(__file__).resolve()
        foreign = '/Users/someone/CitySignal/CitySignalAA/tests/' + real.name
        path, moved = locate(foreign, Path('.'))
        self.assertTrue(moved)
        self.assertEqual(path.resolve(), real)
        windows = 'D:\\Downloads\\x\\CitySignalAA\\tests\\' + real.name
        self.assertEqual(locate(windows, Path('.'))[0].resolve(), real)

    def test_a_crashing_check_is_a_failure_not_a_pass(self):
        verifier = Verifier(data_root=Path('.'), board=None, replay=False)
        verifier.guarded('data', 'boom', lambda: 1 / 0)
        self.assertEqual(verifier.checks[0].status, 'fail')
        self.assertEqual(verifier.summary()['verdict'], 'FAIL')

    def test_board_check_flags_stale_requests(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        board = MessageBoard(Path(temp.name) / 'bus.sqlite3')
        board.post('decision_agent', 'forecasting_agent', 'request', 'forecast_refresh', 'citywide', {'reason': 'x'})
        later = datetime.now(timezone.utc) + timedelta(days=10)
        verifier = Verifier(data_root=Path('.'), board=board, replay=False, now=later)
        verifier.verify_message_board()
        stale = next(c for c in verifier.checks if c.check_id == 'board.requests_answered')
        self.assertEqual(stale.status, 'warn')


if __name__ == '__main__':
    unittest.main()
