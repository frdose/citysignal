"""The CitySignal intelligence pages (Early warning, What-if simulator, City analyst, Recent activity, Impact tracking,
Executive report) and the dashboard separation."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from action_agent import approval_ui
from action_agent.approval_ui import PAGES, page_values, render_app
from intelligence import saved_scenarios as ss
from intelligence import signal_history as sh
from tests.action_test_support import ROOT, FakeStreamlit, Rerun
from tests.test_action_approval_ui import make_store, visible
from tests.data_support import needs_city_data


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@needs_city_data
class IntelligencePageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = make_store(self.temp.name)
        self.previous = os.environ.get('CITYSIGNAL_ACTION_DB')
        os.environ['CITYSIGNAL_ACTION_DB'] = str(self.store.path)
        self.saved_store = ss.STORE
        ss.STORE = Path(self.temp.name) / 'saved_scenarios'      # never write into the project during tests

    def tearDown(self):
        ss.STORE = self.saved_store
        if self.previous is None:
            os.environ.pop('CITYSIGNAL_ACTION_DB', None)
        else:
            os.environ['CITYSIGNAL_ACTION_DB'] = self.previous
        self.temp.cleanup()

    def render(self, page, clicks=(), state=None, **values):
        fake = FakeStreamlit({**page_values(page), 'reviewer_name': values.pop('reviewer', 'Aya'),
                              'analyst_use_model': False, **values}, clicks)
        if state is not None:
            fake.session_state = state
        try:
            render_app(fake, self.store)
            fake.reran = False
        except Rerun:
            fake.reran = True
        return fake

    # ------------------------------------------------------------------ navigation and Power BI removal
    def test_navigation_has_the_new_features_and_no_dashboard_section(self):
        self.assertEqual(PAGES, ('Overview', 'Early warning', 'What-if simulator', 'City analyst', 'Review queue',
                                 'Action tracker', 'Impact tracking', 'Executive report', 'Reviewers'))
        for page in PAGES:
            self.assertNotIn('power bi', page.lower())
            self.assertNotIn('dashboard', page.lower())
        for page in PAGES:
            fake = self.render(page)
            text = visible(fake).lower()
            self.assertNotIn('power bi', text, page)
            self.assertNotIn('export_pbi', fake.rendered_keys)
        source = Path(approval_ui.__file__).read_text(encoding='utf-8')
        self.assertNotIn('export_pbi', source)
        self.assertNotIn("st.button('Export Power BI", source)

    def test_new_york_only_no_city_selector(self):
        for page in ('Early warning', 'What-if simulator', 'City analyst'):
            fake = self.render(page)
            self.assertNotIn('city', fake.rendered_keys)
            text = visible(fake)
            self.assertNotIn('not available', text)
            self.assertNotIn('Data needed to enable', text)
            self.assertIn('New York City', text)

    def test_links_open_the_target_page_with_the_record_selected(self):
        report = self.render('Early warning').session_state
        signal = next(k for k in report if k.startswith('_ews_') and not k.startswith('_ews_history'))
        target = report[signal]['signals'][5]['signal_id']
        fake = FakeStreamlit({'reviewer_name': 'Aya', 'analyst_use_model': False})
        fake.session_state = {'auth_user': 'Aya',
                              '_nav_request': {'page': 'Early warning', 'state': {'ews_signal': target}}}
        render_app(fake, self.store)
        self.assertEqual(fake.session_state['section'], 'Intelligence')
        self.assertEqual(fake.session_state['intel_tab'], 'Early warning')
        self.assertEqual(fake.session_state['ews_signal'], target)
        self.assertNotIn('_nav_request', fake.session_state)

    # ------------------------------------------------------------------ early warning
    def test_early_warning_lists_signals_and_opens_one(self):
        fake = self.render('Early warning')
        text = visible(fake)
        for expected in ('To investigate', 'Potential emerging problems', 'Unusual statistical patterns',
                         'Confirmed observations', 'Not in a Phase 5 decision', 'What changed', 'Why it deserves attention',
                         'Recommended monitoring or investigation', 'Evidence strength', 'Limitations and uncertainty',
                         'Decision Agent', 'Sources'):
            self.assertIn(expected, text)
        self.assertIn('ews_signal', fake.rendered_keys)
        filtered = visible(self.render('Early warning', ews_tier=['confirmed_observation'],
                                       ews_service=['STREET CONDITION']))
        self.assertIn('Growing open workload', filtered)
        self.assertNotIn('Unusual rise in requests', filtered.split('Showing')[1].split('Open signal')[0])

    def test_early_warning_shows_history_or_says_it_is_not_built(self):
        history, path, _ = sh.load_or_build(build=False)
        fake = self.render('Early warning')
        text = visible(fake)
        self.assertIn('History', text)
        if history is None:
            self.assertIn('Signal history not built for the current data', text)
            self.assertIn('ews_build_history', fake.rendered_keys)
        else:
            self.assertIn(path.name, text)
            self.assertNotIn('ews_build_history', fake.rendered_keys)
        self.assertIn('Phase 5 and actions', text)

    # ------------------------------------------------------------------ simulator
    def test_simulator_templates_render_results_and_assumptions(self):
        for template in ('capacity_up', 'reallocate', 'demand_up', 'demand_growth', 'custom'):
            text = visible(self.render('What-if simulator', sim_template=template, sim_service='DAMAGED TREE'))
            for expected in ('Simulated estimate — not a forecast or a validated prediction', 'Baseline: open at end of',
                             'By borough', 'How this was calculated', 'Assumptions, uncertainty and limitations',
                             'Simulated →'):
                self.assertIn(expected, text, template)

    def test_unsupported_priority_scenario_explains_the_data_needed(self):
        text = visible(self.render('What-if simulator', sim_template='priority_first'))
        self.assertIn('Not supported by the available data', text)
        self.assertIn('What would be needed', text)
        self.assertNotIn('Baseline: open at end of', text)

    def test_scenarios_are_saved_only_on_request_and_compared(self):
        self.render('What-if simulator', sim_template='capacity_up', sim_service='DAMAGED TREE')
        self.assertEqual(ss.list_saved('Aya'), [])                 # nothing is saved automatically
        self.render('What-if simulator', clicks={'sim_save'}, sim_template='capacity_up', sim_service='DAMAGED TREE',
                    sim_name='More crews')
        self.render('What-if simulator', clicks={'sim_save'}, sim_template='demand_up', sim_service='DAMAGED TREE',
                    sim_name='Storm season')
        saved = ss.list_saved('Aya')
        self.assertEqual(sorted(x['name'] for x in saved), ['More crews', 'Storm season'])
        self.assertTrue(all(x['created_at_utc'] and x['modified_at_utc'] for x in saved))
        text = visible(self.render('What-if simulator', sim_template='capacity_up', sim_service='DAMAGED TREE'))
        for expected in ('Saved scenarios · Aya', 'Created', 'Last modified', 'Open requests by scenario (simulated)'):
            self.assertIn(expected, text)
        self.render('What-if simulator', clicks={'sim_delete'}, sim_template='capacity_up', sim_service='DAMAGED TREE',
                    sim_delete_name='Storm season')
        self.assertEqual([x['name'] for x in ss.list_saved('Aya')], ['More crews'])

    def test_simulator_compares_side_by_side_and_shows_sensitivity(self):
        fake = self.render('What-if simulator', sim_template='capacity_up', sim_service='DAMAGED TREE')
        text = visible(fake)
        for expected in ('Baseline vs simulated scenario', 'Baseline (simulated)', 'Scenario (simulated)',
                         'Which assumptions matter most', 'Download this scenario (CSV, simulated)'):
            self.assertIn(expected, text)
        reset = self.render('What-if simulator', clicks={'sim_reset'}, state=dict(fake.session_state),
                            sim_template='capacity_up')
        self.assertTrue(reset.reran)
        self.assertFalse([k for k in reset.session_state if k.startswith(('sim_', '_keep:sim_')) and k != 'sim_template'
                          and not k.endswith('sim_template')])

    def test_simulator_never_writes_to_the_tracker(self):
        before = sha(self.store.path)
        self.render('What-if simulator', sim_template='demand_up', sim_service='HEAT/HOT WATER')
        self.assertEqual(sha(self.store.path), before)

    # ------------------------------------------------------------------ analyst
    def test_analyst_answers_with_figures_and_sources(self):
        first = self.render('City analyst', analyst_input='Which actions are awaiting approval?')
        self.assertTrue(first.reran)
        state = first.session_state
        text = visible(self.render('City analyst', state=state))
        self.assertIn('29 action(s) are awaiting review', text)
        self.assertIn('Sources', text)
        self.assertIn('Answered by: deterministic', text)

    def test_analyst_refuses_to_approve(self):
        before = sha(self.store.path)
        action = self.store.pending_queue()[0]['action_id']
        first = self.render('City analyst', analyst_input=f'Approve {action} now')
        text = visible(self.render('City analyst', state=first.session_state))
        self.assertIn('approve, reject, modify, assign or execute anything', text)
        self.assertEqual(self.store.get_action(action)['review_status'], 'PENDING_REVIEW')
        self.assertEqual(sha(self.store.path), before)

    def test_suggested_questions_ask_the_question(self):
        fake = self.render('City analyst', clicks={'an_s_Trends_0'})
        self.assertTrue(fake.reran)
        self.assertEqual(fake.session_state['analyst_pending'], 'Why did damaged-tree requests increase in Queens?')

    def test_analyst_follow_up_and_reference_buttons(self):
        first = self.render('City analyst', analyst_input='Why did damaged-tree requests increase in Queens?')
        second = self.render('City analyst', state=first.session_state, analyst_input='and in Brooklyn?')
        text = visible(self.render('City analyst', state=second.session_state))
        self.assertIn('kept from the previous question', text)
        self.assertIn('Damaged Tree requests in Brooklyn', text)
        state = second.session_state
        clicked = self.render('City analyst', state=state, clicks={'an_ref_0_0'})
        self.assertTrue(clicked.reran)
        self.assertIn(clicked.session_state['_nav_request']['page'], PAGES)

    # ------------------------------------------------------------------ v4 pages
    def test_recent_activity_map_keeps_every_request_in_counts(self):
        # The map module is kept (not linked in the app since v4.1); its counts still follow the data rules.
        from intelligence import activity_map as am
        from intelligence import citydata as cd
        city = cd.load_city()
        rows = am.select(city)
        info = am.summary(rows)
        quality = city.recent_quality()
        self.assertEqual(info['requests'], quality['distinct_requests'])          # all requests stay in counts
        self.assertEqual(info['mapped'], quality['valid_coordinates'])
        self.assertEqual(info['no_coordinates'], quality['missing_coordinates'])
        self.assertIn('not a ZIP boundary', am.ZIP_NOTE)
        markup, _ = am.svg(city, rows, 'repeat')
        self.assertIn('possible repeat reports', markup.lower())
        self.assertNotIn('Recent activity', PAGES)

    def test_impact_page_states_waiting_or_insufficient_without_claiming_causation(self):
        text = visible(self.render('Impact tracking'))
        self.assertIn('No action has been approved yet', text)
        action = self.store.pending_queue()[0]['action_id']
        self.store.review_action(action, 'APPROVE', 'Aya', 'Test approval')
        text = visible(self.render('Impact tracking'))
        self.assertIn('A change after an action is not evidence that the action caused it.', text)
        self.assertNotIn('caused by the action', text)

    def test_executive_report_builds_a_pdf_and_appendix_is_optional(self):
        fake = self.render('Executive report', clicks={'report_build'})
        pdf = fake.session_state.get('report_pdf')
        self.assertTrue(pdf and pdf.startswith(b'%PDF'))
        self.assertFalse(fake.session_state.get('report_appendix'))      # off by default


class DashboardSeparationTests(unittest.TestCase):
    def test_dashboards_are_a_separate_project(self):
        project = ROOT.parent / 'CitySignal_Dashboards'
        self.assertTrue((project / 'dashboards_app.py').exists())
        self.assertTrue((project / 'requirements.txt').exists())
        app_sources = [ROOT / 'citysignal_app.py', ROOT / 'action_agent/approval_app.py',
                       ROOT / 'action_agent/approval_ui.py'] + list((ROOT / 'intelligence').glob('*.py'))
        for path in app_sources:
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('import dashboards', text, path)
            self.assertNotIn('from dashboards', text, path)
            self.assertNotIn(':8502', text, path)
            self.assertNotIn('<iframe', text, path)


if __name__ == '__main__':
    unittest.main()
