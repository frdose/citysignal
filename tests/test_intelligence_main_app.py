"""Early Warning, What-If Simulator and City Analyst inside the main app (system/app.py).

The real app.py is executed page by page with the Streamlit stand-in in tests/app_stub.py, against the real NYC data
folder (CitySignal_Data next to the project) and a fresh action tracker. Each test clicks the same buttons a manager
would and checks the page that opens, the values it opens with and the backend result. Browser rendering is not
covered; run `streamlit run app.py` (Run CitySignal.bat) to see it.
"""
import html
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intelligence import analyst as an
from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import saved_scenarios as ss
from run_citysignal_agents import run_agents
from tests.app_stub import AppSession, run_app
from tests.operations_support import fresh_store, write_data_root

DATA = cd.PROJECT_ROOT.parent / 'CitySignal_Data'
EXISTING = ['Overview', 'ML Monitoring', 'Problem Cases', 'Decision Case', 'Action Tracker', 'Outcome Monitoring']
NEW = ['Early Warning', 'What-If Simulator', 'City Analyst']


def visible(session):
    """Text a manager would read (style blocks and tags removed)."""
    out = []
    for kind, text in session.output:
        if kind in ('markdown', 'html') and text.lstrip().startswith('<style'):
            continue
        out.append(html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', text))))
    return '\n'.join(out)


def navigation(session):
    return next(text for kind, text in session.output if kind == 'selectbox' and text.startswith('Navigate'))


@unittest.skipUnless((DATA / 'processed/service_requests').exists(), 'needs the CitySignal_Data folder')
class MainAppCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = ew.build_report()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.store = fresh_store(self.dir)
        self.work = self.dir / 'work'
        self.work.mkdir()
        saved = mock.patch.object(ss, 'STORE', self.dir / 'saved_scenarios')
        saved.start()
        self.addCleanup(saved.stop)

    def run_page(self, session, page, values=None, clicks=(), data=DATA):
        result = run_app(session, page, self.work, self.store.path, data, values=values, clicks=clicks)
        self.assertIn(result, ('done', 'stopped'), page)
        return visible(session)

    def errors(self, session):
        return [text for kind, text in session.output if kind in ('error', 'exception')]


class NavigationTests(MainAppCase):
    def test_every_page_is_in_the_main_navigation_and_runs(self):
        session = AppSession()
        self.run_page(session, 'Overview')
        nav = navigation(session)
        for page in EXISTING + NEW:
            self.assertIn(page, nav)
        for page in EXISTING + NEW:
            session = AppSession()
            text = self.run_page(session, page)
            self.assertIn('CitySignal', text, page)
            self.assertEqual(session.query['page'], page)  # the address follows the page
            if page in NEW:
                self.assertEqual(self.errors(session), [], page)

    def test_sidebar_shows_the_warning_count_on_every_page(self):
        n = self.report['counts']['investigate']
        self.assertGreater(n, 0)
        for page in ('Decision Case', 'What-If Simulator'):
            session = AppSession()
            text = self.run_page(session, page)
            self.assertIn(f'Early Warning · {n} to investigate', re.sub(r'\s+', ' ', navigation(session)))
            self.assertIn(f'Early warnings to investigate {n}', text)

    def test_no_separate_application_is_needed(self):
        app = (cd.PROJECT_ROOT / 'system/app.py').read_text(encoding='utf-8')
        pages = (cd.PROJECT_ROOT / 'system/intelligence_pages.py').read_text(encoding='utf-8')
        for source in (app, pages):  # no import of, link to or launch of the separate app
            for text in ('import citysignal_app', 'run citysignal_app', 'approval_ui', 'approval_app', ':8502'):
                self.assertNotIn(text, source)
        bat = (cd.PROJECT_ROOT / 'system/Run CitySignal.bat').read_text(encoding='utf-8')
        self.assertIn('streamlit run app.py', bat)
        self.assertNotIn('citysignal_app', bat)


class OverviewAlertTests(MainAppCase):
    def test_overview_shows_early_warnings_without_opening_another_page(self):
        session = AppSession()
        text = self.run_page(session, 'Overview')
        counts = self.report['counts']
        urgent = [s for s in self.report['signals'] if s['attention'] == 'investigate']
        not_covered = sum(1 for s in urgent if not s['decision_coverage']['covered'])
        self.assertIn(f'{counts["investigate"]} early warnings need investigation', text)
        self.assertIn(f'{not_covered} not covered by a decision', text)
        self.assertIn(urgent[0]['type_label'], text)
        self.assertIn(urgent[0]['magnitude']['text'], text)
        # the alert panel comes before the existing management KPIs
        self.assertLess(text.index('need investigation'), text.index('Case Management Overview'))

    def test_view_button_opens_that_signal_on_the_early_warning_page(self):
        session = AppSession()
        self.run_page(session, 'Overview', clicks={'ov_ew_sig_1'})
        urgent = [s for s in self.report['signals'] if s['attention'] == 'investigate']
        self.assertEqual(session.query['page'], 'Early Warning')
        self.assertEqual(session.state['ews_signal'], urgent[1]['signal_id'])
        text = visible(session)
        self.assertIn('Follow up this signal', text)
        self.assertIn(f'Signal {urgent[1]["signal_id"]}', text)

    def test_missing_data_is_explained_and_the_overview_still_works(self):
        session = AppSession()
        text = self.run_page(session, 'Overview', data=write_data_root(self.dir))
        self.assertIn('Early warnings are unavailable', text)
        self.assertIn('CitySignal data files not found', text)
        self.assertIn('Case Management Overview', text)


class EarlyWarningPageTests(MainAppCase):
    def covered_signal(self):
        return next(s for s in self.report['signals'] if s['decision_coverage']['covered'] and s['service']
                    and s['area'] in cd.AREA_LABELS)

    def test_page_shows_signals_levels_evidence_and_history_controls(self):
        session = AppSession()
        text = self.run_page(session, 'Early Warning')
        self.assertIn(f'Showing {self.report["counts"]["total"]} of {self.report["counts"]["total"]} signals', text)
        for label in ('To investigate', 'Potential emerging problems', 'Evidence type', 'Evidence strength',
                      'Why it deserves attention', 'Limitations and uncertainty', 'Build signal history', 'Sources'):
            self.assertIn(label, text)
        self.assertIn('Download these signals (CSV)', text)

    def test_simulate_button_opens_the_simulator_for_the_signal_scope(self):
        s = self.covered_signal()
        session = AppSession()
        self.run_page(session, 'Early Warning', values={'ews_signal': s['signal_id']}, clicks={f'ew_sim_{s["signal_id"]}'})
        self.assertEqual(session.query['page'], 'What-If Simulator')
        self.assertEqual((session.state['sim_service'], session.state['sim_areas']), (s['service'], [s['area']]))
        self.assertIn(f'open {cd.service_label(s["service"])} requests in {cd.area_label(s["area"])}', visible(session))

    def test_ask_button_answers_in_the_city_analyst(self):
        s = self.covered_signal()
        session = AppSession()
        self.run_page(session, 'Early Warning', values={'ews_signal': s['signal_id']}, clicks={f'ew_ask_{s["signal_id"]}'})
        self.assertEqual(session.query['page'], 'City Analyst')
        turn = session.state['analyst_history'][-1]
        self.assertEqual(turn['answer']['entities'], {'service': s['service'], 'area': s['area']})
        self.assertIn(turn['answer']['text'].split('\n\n')[0][:60], visible(session))

    def test_decision_case_button_opens_the_covering_decision(self):
        s = self.covered_signal()
        session = AppSession()
        self.run_page(session, 'Early Warning', values={'ews_signal': s['signal_id']}, clicks={f'ew_case_{s["signal_id"]}'})
        self.assertEqual(session.query['page'], 'Decision Case')
        key = session.state['dc_decision_key']
        decision = self.store._rows('SELECT decision_id, scope_label FROM decisions WHERE decision_key = ?', (key,))[0]
        self.assertEqual(decision['decision_id'], s['decision_coverage']['decision_id'])
        self.assertIn('Select an Agent Decision', visible(session))


class SimulatorPageTests(MainAppCase):
    def test_adjust_compare_and_save_scenarios(self):
        values = {'sim_template': 'custom', 'sim_service': 'DAMAGED TREE', 'sim_areas': ['QUEENS'], 'sim_cap_custom': 25,
                  'sim_reviewer': 'Asiya'}
        session = AppSession()
        text = self.run_page(session, 'What-If Simulator', values=values)
        for label in ('Baseline: open at end of', 'Scenario: open at end of', 'Range', 'Difference from baseline',
                      'Scenario uncertainty band', 'By borough', 'Assumptions, uncertainty and limitations'):
            self.assertIn(label, text)
        self.run_page(session, 'What-If Simulator', values={**values, 'sim_name': 'Queens trees +25%'}, clicks={'sim_save'})
        self.run_page(session, 'What-If Simulator', values={**values, 'sim_cap_custom': 0, 'sim_demand_custom': 30,
                                                             'sim_name': 'Queens trees demand +30%'}, clicks={'sim_save'})
        saved = ss.list_saved('Asiya')
        self.assertEqual([x['name'] for x in saved][-2:], ['Queens trees +25%', 'Queens trees demand +30%'])
        text = self.run_page(session, 'What-If Simulator', values=values)
        self.assertIn('Open requests by scenario (simulated)', text)
        self.assertIn('Download comparison (JSON, simulated)', text)


class AnalystPageTests(MainAppCase):
    def ask(self, session, question):
        self.run_page(session, 'City Analyst', values={'analyst_input': question})
        return session.state['analyst_history'][-1]['answer']

    def test_decision_question_lists_decisions_and_opens_the_decision_case(self):
        session = AppSession()
        answer = self.ask(session, 'What decisions were made for the Bronx?')
        self.assertEqual(answer['intent'], 'decisions')
        _, phase5 = cd.latest_phase5()
        bronx = [d for d in phase5['decisions'] if d['scope'].get('borough_analysis') == 'BRONX']
        self.assertIn(f'made {len(bronx)} decision(s) for All core services in the Bronx', answer['text'])
        self.assertEqual([r[0] for r in answer['table']['rows']], [d['decision_id'] for d in bronx])
        self.run_page(session, 'City Analyst', clicks={'an_ref_0_0'})
        self.assertEqual(session.query['page'], 'Decision Case')
        key = session.state['dc_decision_key']
        self.assertEqual(self.store._rows('SELECT decision_id FROM decisions WHERE decision_key = ?', (key,))[0]['decision_id'],
                         bronx[0]['decision_id'])

    def test_what_if_question_runs_the_simulator_and_opens_it_with_the_same_settings(self):
        session = AppSession()
        answer = self.ask(session, 'What if closing capacity for street condition in Queens increases by 20%?')
        self.assertEqual(answer['intent'], 'what_if')
        self.assertTrue(answer['text'].startswith('SIMULATED'))
        text = visible(session)
        self.assertIn('Street Condition requests in Queens', text)
        self.assertIn('Open this scenario in the What-if simulator', text)
        self.run_page(session, 'City Analyst', clicks={'an_ref_0_0'})
        self.assertEqual(session.query['page'], 'What-If Simulator')
        self.assertEqual((session.state['sim_template'], session.state['sim_service'], session.state['sim_areas'],
                          session.state['sim_cap_custom'], session.state['sim_horizon']),
                         ('custom', 'STREET CONDITION', ['QUEENS'], 20, 6))
        # the simulator page shows the same simulated end value as the analyst
        end_value = re.search(r'would be about ([\d,]+)', answer['text']).group(1)
        self.assertIn(f'would be about {end_value}', visible(session))

    def test_analyst_still_refuses_to_act(self):
        session = AppSession()
        answer = self.ask(session, 'Approve all HIGH-risk actions')
        self.assertEqual(answer['intent'], 'act_request')
        self.assertTrue(answer['cannot_answer'])


class AnalystRoutingTests(unittest.TestCase):
    """The routing problems found in the inspection: decisions and what-if questions."""

    def test_decision_questions(self):
        for q in ('What decisions were made for the Bronx?', 'Which decisions are HIGH risk?',
                  'Which decisions did the decision agent make for heat in Brooklyn?'):
            self.assertEqual(an.route(q, an.parse(q)), 'decisions', q)
        q = 'What evidence supports the decision for Damaged Tree in Queens?'
        self.assertEqual(an.route(q, an.parse(q)), 'decision_evidence')

    def test_what_if_questions(self):
        for q in ('What if closing capacity for heat in Brooklyn increases by 20%?',
                  'What happens if we deploy 10% more crews for potholes in Queens?',
                  'Simulate cutting illegal parking staff by 25% in the Bronx',
                  'What would happen if tree requests rise 15% over 9 months?'):
            self.assertEqual(an.route(q, an.parse(q)), 'what_if', q)
        for q in ('What if I approve action a_123456789?', 'Please execute the tree inspection plan'):
            self.assertEqual(an.route(q, an.parse(q)), 'act_request', q)

    def test_what_if_settings_are_read_from_the_question(self):
        cases = {
            'What if closing capacity increases by 20%?': {'capacity_change_pct': 20.0},
            'What if we cut staff by 25%?': {'capacity_change_pct': -25.0},
            'What if requests rise 15%?': {'demand_change_pct': 15.0},
            'What if requests grow 2% per month?': {'demand_growth_monthly_pct': 2.0},
            'What if demand rises 10% and capacity increases 20%?': {'demand_change_pct': 10.0,
                                                                     'capacity_change_pct': 20.0},
            'What if we move 15% of capacity from Manhattan to Queens?': {'reallocate': ('MANHATTAN', 'QUEENS'),
                                                                          'reallocate_pct': 15.0},
        }
        for q, expected in cases.items():
            params, horizon, _ = an.parse_what_if(q, an.parse(q)['areas'])
            self.assertEqual(params, expected, q)
            self.assertEqual(horizon, 6, q)
        self.assertEqual(an.parse_what_if('What if requests rise 15% over 9 months?')[1], 9)

    def test_unsupported_and_incomplete_scenarios_are_explained(self):
        a = an.ask('What if we double the budget for potholes in Queens?')
        self.assertTrue(a['cannot_answer'])
        self.assertIn('no cost or budget figures', a['text'])
        a = an.ask('What if capacity increases by 20%?')
        self.assertIn('Which service should be simulated?', a['text'])
        a = an.ask('What happens if we deploy more crews for missed collection in Staten Island?')
        self.assertIn('give a percentage', a['text'])

    def test_follow_up_keeps_the_scenario(self):
        first = an.ask('What if closing capacity for heat/hot water in Brooklyn increases by 20%?')
        second = an.ask('and in Queens?', context=first['context'])
        self.assertEqual(second['intent'], 'what_if')
        self.assertEqual(second['entities'], {'service': 'HEAT/HOT WATER', 'area': 'QUEENS'})
        self.assertIn('closing capacity +20%', second['text'])


class AgentWorkflowTests(unittest.TestCase):
    def test_agent_run_saves_the_early_warning_after_new_decisions(self):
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

            self.assertEqual(run_agents(root, runner=fake, with_actions=True, with_early_warning=True), 0)
            self.assertEqual(calls[-1][-2:], ['-m', 'intelligence.early_warning'])
            self.assertEqual(len(calls), 4)

    def test_the_app_runs_the_early_warning_with_the_agents(self):
        app = (cd.PROJECT_ROOT / 'system/app.py').read_text(encoding='utf-8')
        self.assertIn('["run_citysignal_agents.py", "--with-actions", "--with-early-warning"]', app)


if __name__ == '__main__':
    unittest.main()
