"""Phase 5b Human Approval interface: screens and interactions against a real action_tracking.db.

UiScreenTests drive the screen functions with a recording Streamlit stand-in (no Streamlit needed).
StreamlitAppTests run the real app with Streamlit's AppTest; they are skipped if Streamlit is not installed.
"""
import importlib.util
import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from action_agent import action_agent as aa
from action_agent import ui_theme
from action_agent.action_store import ActionStore
from action_agent.approval_ui import NO_REVIEWER, PAGES, SECTIONS, TABS, page_values, render_app
from tests.action_test_support import AS_OF, CONFIG, PUBLISHED, ROOT, FakeStreamlit, Rerun, published_report, sha256

HAS_STREAMLIT = importlib.util.find_spec('streamlit') is not None
BRONX_DEMAND = 'Investigate the sustained increase in Damaged Tree requests in the Bronx'


def make_store(directory):
    """Real published decisions, the CitySignal team (Aya and Rana administrators) and a read-only viewer."""
    report = published_report()
    built = aa.build_report(PUBLISHED, report, sha256(PUBLISHED), aa.load_config(CONFIG), CONFIG, AS_OF, 'ui_run', [])
    built['integrity'] = {'changed_during_run': []}
    built['status'] = 'completed'
    built['acceptance'] = aa.acceptance_checks(built, report)
    store = ActionStore(Path(directory) / 'action_tracking.db')
    store.import_action_report(built)
    store.seed_team()
    store.register_reviewer('Analyst', 'viewer', actor='Aya')
    store.register_reviewer('Tala', 'tactical_manager', actor='Aya')   # decides MEDIUM-risk actions
    return store


def visible(fake):
    """Rendered text without the injected stylesheet."""
    parts = []
    for _, args, kwargs in fake.calls:
        parts.extend(str(a) for a in list(args) + list(kwargs.values()) if not str(a).lstrip().startswith('<style'))
    return '\n'.join(parts)


class UiScreenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = make_store(self.temp.name)
        queue = self.store.pending_queue()
        self.bronx = next(a for a in queue if a['proposed_title'] == BRONX_DEMAND)
        self.high = next(a for a in queue if a['risk_level'] == 'HIGH')

    def tearDown(self):
        self.temp.cleanup()

    def render(self, page='Review queue', reviewer='Tala', clicks=(), state=None, **values):
        fake = FakeStreamlit({**page_values(page), 'reviewer_name': reviewer, **values}, clicks)
        if state is not None:
            fake.session_state = state
            if reviewer:
                state['auth_user'] = reviewer
        try:
            render_app(fake, self.store, export_dir=Path(self.temp.name) / 'exports')
            fake.reran = False
        except Rerun:
            fake.reran = True
        return fake

    def open(self, action, **kwargs):
        return self.render(queue_action=action['action_id'], **kwargs)

    def decide(self, action, decision, comment, reviewer='Tala', ack=True, **fields):
        """Two steps, as in the app: 'Review and confirm', then the confirmation button."""
        aid = action['action_id']
        values = {'decision_' + aid: decision, 'comment_' + aid: comment, 'ack_' + aid: ack,
                  **{f'{k}_{aid}': v for k, v in fields.items()}}
        first = self.open(action, reviewer=reviewer, clicks={'submit_' + aid}, **values)
        if not first.reran:
            return first
        second = self.open(action, reviewer=reviewer, clicks={'confirm_btn_' + aid}, state=first.session_state,
                           **values)
        return second

    # ------------------------------------------------------------------ action detail
    def test_action_page_shows_management_sections_with_traceable_evidence(self):
        text = visible(self.open(self.bronx))
        for expected in (BRONX_DEMAND, 'Executive summary', 'Detected problem', 'Observed · verified by Phase 4',
                         'AI reasoning · unverified', 'Evidence and supporting data', 'e1', '546', '526', '376',
                         'Confirmed observations', 'Not verified', 'Not available in CitySignal', 'Why this action is recommended', 'Recommended operational steps',
                         'Expected outcome', 'How success is measured', 'Limitations and uncertainty',
                         'Proposed follow-up', 'Fewer than 30 responses', 'Dubai', 'New York',
                         'Approving an action records a management decision'):
            self.assertIn(expected, text)

    def test_kpi_cards_show_the_eight_indicators(self):
        text = visible(self.render(page='Overview'))
        for label in ('Total proposed actions', 'Awaiting review', 'HIGH-risk actions', 'Approved actions',
                      'Overdue reviews', 'Actions in progress', 'Completed actions', 'Blocked actions'):
            self.assertIn(label, text)
        self.assertIn('From 11 published Phase 5 decisions', text)

    # ------------------------------------------------------------------ decisions
    def test_approve_needs_confirmation_and_records_reviewer_role_comment(self):
        aid = self.bronx['action_id']
        first = self.open(self.bronx, clicks={'submit_' + aid}, **{'decision_' + aid: 'APPROVE', 'ack_' + aid: True,
                                                                  'comment_' + aid: 'Verify drivers first.',
                                                                  'owner_' + aid: 'DPR Bronx operations'})
        self.assertTrue(first.reran)
        self.assertEqual(self.store.get_action(aid)['review_status'], 'PENDING_REVIEW')  # nothing recorded yet
        confirm = self.open(self.bronx, state=first.session_state)
        self.assertIn('Confirm approval?', visible(confirm))
        self.assertIn('confirm_btn_' + aid, confirm.rendered_keys)
        done = self.open(self.bronx, clicks={'confirm_btn_' + aid}, state=first.session_state)
        self.assertTrue(done.reran)
        action = self.store.get_action(aid)
        self.assertEqual((action['review_status'], action['status'], action['owner']),
                         ('APPROVED', 'PENDING', 'DPR Bronx operations'))
        review = action['reviews'][0]
        self.assertEqual((review['reviewer_name'], review['reviewer_role'], review['comment']),
                         ('Tala', 'tactical_manager', 'Verify drivers first.'))
        after = self.render(state=done.session_state)
        self.assertIn('Approval recorded', visible(after))
        self.assertIn('Not started', visible(after))

    def test_back_cancels_the_confirmation(self):
        aid = self.bronx['action_id']
        first = self.open(self.bronx, clicks={'submit_' + aid}, **{'decision_' + aid: 'REJECT', 'ack_' + aid: True,
                                                                  'comment_' + aid: 'Duplicate.'})
        back = self.open(self.bronx, clicks={'back_' + aid}, state=first.session_state)
        self.assertTrue(back.reran)
        self.assertNotIn('confirm_' + aid, back.session_state)
        self.assertEqual(self.store.get_action(aid)['review_status'], 'PENDING_REVIEW')

    def test_missing_comment_or_acknowledgement_is_refused(self):
        aid = self.bronx['action_id']
        fake = self.decide(self.bronx, 'APPROVE', '')
        self.assertFalse(fake.reran)
        self.assertIn('a comment is required', visible(fake))
        fake = self.decide(self.bronx, 'APPROVE', 'Fine.', ack=False)
        self.assertIn('Tick the confirmation box first', visible(fake))
        self.assertEqual(self.store.get_action(aid)['review_status'], 'PENDING_REVIEW')

    def test_high_risk_needs_strategic_manager(self):
        aid = self.high['action_id']
        fake = self.open(self.high)
        self.assertIn('This action needs a <b>Strategic manager</b>', visible(fake))
        self.assertNotIn('submit_' + aid, fake.rendered_keys)
        self.decide(self.high, 'APPROVE', 'Refresh before the November review.', reviewer='Rana')
        review = self.store.get_action(aid)['reviews'][0]
        self.assertEqual((review['reviewer_name'], review['reviewer_role']), ('Rana', 'strategic_manager'))

    def test_viewer_and_unselected_reviewer_cannot_decide(self):
        aid = self.bronx['action_id']
        viewer = self.open(self.bronx, reviewer='Analyst')
        self.assertNotIn('submit_' + aid, viewer.rendered_keys)
        self.assertIn('This action needs', visible(viewer))
        fake = self.open(self.bronx, reviewer=NO_REVIEWER)
        self.assertIn('Sign in', visible(fake))
        self.assertNotIn('submit_' + aid, fake.rendered_keys)
        self.assertNotIn('queue_action', fake.rendered_keys)       # nothing but the sign-in page

    def test_sign_in_replaces_the_reviewer_picker(self):
        email = 'frdose@example.com'
        page = self.render(reviewer=None)
        self.assertNotIn('reviewer_name', page.rendered_keys)               # no "Reviewing as" choice any more
        self.assertIn('login_email', page.rendered_keys)
        first = self.render(reviewer=None, login_email=email, login_new_password='capstone2026',
                            login_confirm_password='capstone2026', clicks={'login_create'})
        self.assertTrue(first.reran)
        self.assertEqual(first.session_state['auth_user'], 'Frdose')
        inside = self.render(reviewer=None, state=first.session_state)
        self.assertIn('**Frdose** · Strategic manager', visible(inside))
        out = self.render(reviewer=None, state=inside.session_state, clicks={'sign_out'})
        self.assertTrue(out.reran)
        self.assertNotIn('auth_user', out.session_state)
        wrong = self.render(reviewer=None, login_email=email, login_password='not it', clicks={'login_submit'})
        self.assertIn('Email or password is incorrect', visible(wrong))
        self.assertNotIn('auth_user', wrong.session_state)
        again = self.render(reviewer=None, login_email=email, login_password='capstone2026', clicks={'login_submit'})
        self.assertEqual(again.session_state['auth_user'], 'Frdose')

    def test_modify_reject_and_defer(self):
        queue = self.store.pending_queue()
        modify, reject, defer = [a for a in queue if a['risk_level'] == 'MEDIUM'][:3]
        self.decide(modify, 'MODIFY', 'Tighter scope.', title=modify['proposed_title'] + ' (top 3 districts)')
        m = self.store.get_action(modify['action_id'])
        self.assertEqual(m['review_status'], 'APPROVED_MODIFIED')
        self.assertTrue(m['final_title'].endswith('(top 3 districts)'))
        self.assertEqual(m['title'], modify['proposed_title'])  # the original proposal is kept
        self.decide(reject, 'REJECT', 'Duplicate.', reviewer='Frdose')
        self.assertEqual(self.store.get_action(reject['action_id'])['review_status'], 'REJECTED')
        self.decide(defer, 'DEFER', 'Next month.', defer=date(2030, 1, 1))
        deferred = self.store.get_action(defer['action_id'])
        self.assertEqual((deferred['review_status'], deferred['deferred_until']), ('DEFERRED', '2030-01-01'))
        queue_ids = {a['action_id'] for a in self.store.pending_queue()}
        self.assertNotIn(reject['action_id'], queue_ids)
        self.assertIn(defer['action_id'], queue_ids)
        tracker = visible(self.render(page='Action tracker', t_view='Approved with changes',
                                      tracker_action=modify['action_id']))
        self.assertIn('Original proposal · Action Agent', tracker)
        self.assertIn('Final approved version · Tala', tracker)

    def test_queue_filters(self):
        fake = self.render(q_risk=['HIGH'])
        self.assertIn('Showing 4 of 29 actions awaiting review', visible(fake))
        fake = self.render(q_search='Bronx')
        self.assertIn(BRONX_DEMAND, visible(fake))
        mine = self.render(q_mine=True)
        self.assertIn('Showing 25 of 29', visible(mine))

    # ------------------------------------------------------------------ tracking
    def test_tracker_status_updates_and_escalation(self):
        aid = self.bronx['action_id']
        empty = self.render(page='Action tracker')
        self.assertIn('0 action(s)', visible(empty))
        self.store.review_action(aid, 'APPROVE', 'Tala', 'Go.')
        fake = self.render(page='Action tracker', tracker_action=aid, clicks={'update_' + aid},
                           **{'to_' + aid: 'IN_PROGRESS', 'note_' + aid: 'Pulled the work-order queue.'})
        self.assertTrue(fake.reran)
        self.assertEqual(self.store.get_action(aid)['status'], 'IN_PROGRESS')
        fake = self.render(page='Action tracker', tracker_action=aid, clicks={'update_' + aid},
                           **{'to_' + aid: 'BLOCKED'})
        self.assertIn('Note is required', visible(fake))
        self.render(page='Action tracker', tracker_action=aid, clicks={'update_' + aid},
                    **{'to_' + aid: 'BLOCKED', 'note_' + aid: 'Waiting for GIS extract.'})
        self.assertEqual(self.store.get_action(aid)['status'], 'BLOCKED')
        # Blocking still records an escalation in the database (unchanged logic), without any escalation screen.
        self.assertEqual([e['reason_code'] for e in self.store.get_action(aid)['escalations']], ['ACTION_BLOCKED'])
        viewer = self.render(page='Action tracker', reviewer='Analyst', t_view='Blocked', tracker_action=aid)
        self.assertNotIn('update_' + aid, viewer.rendered_keys)

    # ------------------------------------------------------------------ removed pages (UI only)
    def test_escalation_audit_and_settings_screens_are_gone_but_records_remain(self):
        self.store.review_action(self.bronx['action_id'], 'APPROVE', 'Tala', 'Audit me.')
        self.assertEqual(SECTIONS, ('Overview', 'Intelligence', 'Operations', 'Reviewers'))
        for removed in ('Escalations', 'Audit trail', 'Settings', 'Recent activity'):
            self.assertNotIn(removed, PAGES)
        source = Path(render_app.__code__.co_filename).read_text(encoding='utf-8')
        for gone in ('render_escalations', 'render_audit', 'render_settings', 'refresh_escalations', 'esc_refresh',
                     'audit_download', 'text_size_choice', "st.subheader('History')"):
            self.assertNotIn(gone, source)
        for page in PAGES:
            fake = self.render(page=page, reviewer='Aya')
            text = visible(fake)
            self.assertNotIn('Audit trail', text)
            self.assertNotIn('Escalations', text)
            self.assertNotIn('Text size', text)
            self.assertNotIn('export_pbi', fake.rendered_keys)
        # The records and the store functions are unchanged and still available (CLI, dashboards, exports).
        self.assertEqual(self.store.audit_trail()[0]['comment'], 'Audit me.')
        self.assertIsInstance(self.store.list_escalations(), list)
        written = self.store.export_powerbi(Path(self.temp.name) / 'exports')
        self.assertIn('fact_audit_trail.csv', written)

    def test_tabs_open_their_pages_and_review_queue_is_the_default(self):
        fake = self.render(page='Overview', section='Operations')
        self.assertEqual(fake.session_state['ops_tab'], 'Review queue')
        self.assertIn('Review queue', visible(fake))
        fake = self.render(page='Overview', section='Intelligence')
        self.assertEqual(fake.session_state['intel_tab'], 'Early warning')
        for section, tabs in TABS.items():
            for tab in tabs:
                self.assertEqual(page_values(tab)['section'], section)

    def test_switching_tabs_keeps_selections_and_drafts(self):
        aid = self.bronx['action_id']
        first = self.render(page='Review queue', queue_action=aid, q_search='Bronx',
                            **{'comment_' + aid: 'Draft comment'})
        state = first.session_state
        for key in ('queue_action', 'q_search', 'comment_' + aid):
            del state[key]                       # Streamlit forgets widgets that are not drawn on the other tab
        other = FakeStreamlit({**page_values('Action tracker'), 'reviewer_name': 'Tala'})
        other.session_state = state
        render_app(other, self.store)
        back = FakeStreamlit({**page_values('Review queue'), 'reviewer_name': 'Tala'})
        back.session_state = other.session_state
        render_app(back, self.store)
        self.assertEqual(back.session_state['queue_action'], aid)
        self.assertEqual(back.session_state['q_search'], 'Bronx')
        self.assertEqual(back.session_state['comment_' + aid], 'Draft comment')

    # ------------------------------------------------------------------ reviewers
    def test_administrator_adds_reviewer_with_distinct_colour(self):
        fake = self.render(page='Reviewers', reviewer='Aya', clicks={'register_reviewer'},
                           new_reviewer_name='Lina', new_reviewer_role='operational_manager')
        self.assertTrue(fake.reran)
        lina = self.store.get_reviewer('Lina')
        self.assertEqual(lina['role'], 'operational_manager')
        colors = self.store.reviewer_colors()
        self.assertEqual(len(set(colors.values())), len(colors))
        fake = self.render(page='Reviewers', reviewer='Rana', clicks={'save_reviewer'}, manage_name='Lina',
                           manage_role_Lina='strategic_manager')
        self.assertTrue(fake.reran)
        self.assertEqual(self.store.get_reviewer('Lina')['role'], 'strategic_manager')

    def test_non_administrators_cannot_manage_reviewers(self):
        fake = self.render(page='Reviewers', reviewer='Asiya')
        self.assertNotIn('register_reviewer', fake.rendered_keys)
        self.assertIn('Only administrators can add reviewers', visible(fake))
        fake = self.render(page='Reviewers', reviewer='Asiya', clicks={'save_my_color'}, my_color='#E0D4F7')
        self.assertEqual(self.store.get_reviewer('Asiya')['color'], '#E0D4F7')
        fake = self.render(page='Reviewers', reviewer='Analyst')
        self.assertNotIn('register_reviewer', fake.rendered_keys)

    def test_identity_colours_appear_for_the_team(self):
        text = visible(self.render(page='Reviewers'))
        for color in ('#F8C8DC', '#BFE0F7', '#D9C7F2', '#C6EBC9'):
            self.assertIn(color, text)

    # ------------------------------------------------------------------ theme
    def test_dark_mode_toggle_is_remembered_per_reviewer(self):
        light = self.render(page='Overview', reviewer='Aya')
        self.assertIn(ui_theme.LIGHT['bg'], light.text())
        self.assertIn('theme_dark', light.rendered_keys)
        buttons = [(c[1][0], c[2].get('help')) for c in light.calls if c[0] == 'button' and c[1][0] in ('☀', '☾')]
        self.assertEqual(buttons, [('☀', 'Light theme'), ('☾', 'Dark theme')])   # icons only, tooltips on hover
        clicked = self.render(page='Overview', reviewer='Aya', state=light.session_state, clicks={'theme_dark'})
        self.assertTrue(clicked.reran)
        dark = self.render(page='Overview', reviewer='Aya', state=clicked.session_state)
        self.assertIn(ui_theme.DARK['bg'], dark.text())
        self.assertEqual(self.store.get_preferences('Aya')['theme'], 'dark')
        later = self.render(page='Overview', reviewer='Aya')  # new session
        self.assertEqual(later.session_state['theme_choice'], 'Dark')
        self.assertIn(ui_theme.DARK['bg'], later.text())
        other = self.render(page='Overview', reviewer='Rana')
        self.assertEqual(other.session_state['theme_choice'], 'Light')

    def test_standard_text_size_and_time_zone_information(self):
        self.store.set_preferences('Rana', text_size='large')       # an older stored preference is ignored
        self.assertNotIn('16.5px', self.render(page='Overview', reviewer='Rana').text())
        self.assertEqual(self.store.get_preferences('Rana')['text_size'], 'large')   # not deleted or changed
        page = visible(self.render(page='Reviewers', reviewer='Rana'))
        for expected in ('Time zones and data', 'Asia/Dubai', 'America/New_York', '23:59'):
            self.assertIn(expected, page)

    # ------------------------------------------------------------------ safety
    def test_every_page_renders_for_every_role(self):
        for page in PAGES:
            for reviewer in ('Aya', 'Tala', 'Asiya', 'Analyst', NO_REVIEWER):
                self.render(page=page, reviewer=reviewer)

    def test_screens_never_write_outside_tracking_database(self):
        before = sha256(PUBLISHED)
        self.decide(self.bronx, 'APPROVE', 'ok')
        self.assertEqual(self.store.get_action(self.bronx['action_id'])['review_status'], 'APPROVED')
        self.assertEqual(sha256(PUBLISHED), before)
        con = sqlite3.connect(self.store.path)
        self.assertEqual(con.execute('SELECT DISTINCT execution_enabled FROM actions').fetchall(), [(0,)])
        con.close()


LAUNCH_SIMULATION = r'''
import os, runpy, sys, types
root, script, tests, db = sys.argv[1:5]
# Exactly what `streamlit run action_agent/approval_app.py` does: the script's folder first on sys.path.
sys.path[:] = [os.path.dirname(script), root] + [p for p in sys.path if p not in ('', root)] + [tests]
from action_test_support import FakeStreamlit
fake = FakeStreamlit({'page': 'Overview'})
module = types.ModuleType('streamlit')
for name in ('title', 'caption', 'markdown', 'write', 'info', 'warning', 'error', 'success', 'metric', 'dataframe',
             'divider', 'subheader', 'header', 'set_page_config', 'download_button', 'selectbox', 'radio',
             'multiselect', 'checkbox', 'text_input', 'text_area', 'date_input', 'color_picker', 'button', 'rerun',
             'columns', 'expander', 'slider', 'chat_input', 'chat_message'):
    setattr(module, name, getattr(fake, name))
module.sidebar, module.session_state = fake, fake.session_state
sys.modules['streamlit'] = module
os.environ['CITYSIGNAL_ACTION_DB'] = db
runpy.run_path(script, run_name='__main__')
print('RENDERED' if 'Sign in' in fake.text() else 'NOT RENDERED')   # nobody signed in: the sign-in page
'''


class AppLaunchTests(unittest.TestCase):
    """Regression: `streamlit run action_agent/approval_app.py` must import the action_agent package,
    not action_agent/action_agent.py, whatever folder it is launched from."""

    def test_app_starts_like_streamlit_run(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as directory:
            for script in ('action_agent/approval_app.py', 'citysignal_app.py'):
                for cwd in (ROOT, ROOT / 'action_agent'):
                    result = subprocess.run(
                        [sys.executable, '-B', '-c', LAUNCH_SIMULATION, str(ROOT), str(ROOT / script),
                         str(ROOT / 'tests'), str(Path(directory) / 'action_tracking.db')],
                        cwd=cwd, capture_output=True, text=True, timeout=120)
                    self.assertIn('RENDERED', result.stdout,
                                  f'{script} launched from {cwd}:\n{result.stdout}{result.stderr}')
                    self.assertNotIn('NOT RENDERED', result.stdout)


@unittest.skipUnless(HAS_STREAMLIT, 'Streamlit is not installed; install requirements-approval.txt to run')
class StreamlitAppTests(unittest.TestCase):
    """Runs the real Streamlit app script against a temporary action_tracking.db."""

    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.temp = tempfile.TemporaryDirectory()
        self.store = make_store(self.temp.name)
        self.previous = os.environ.get('CITYSIGNAL_ACTION_DB')
        os.environ['CITYSIGNAL_ACTION_DB'] = str(self.store.path)
        self.app = AppTest.from_file(str(ROOT / 'action_agent/approval_app.py'), default_timeout=60)
        self.app.run()

    def tearDown(self):
        if self.previous is None:
            os.environ.pop('CITYSIGNAL_ACTION_DB', None)
        else:
            os.environ['CITYSIGNAL_ACTION_DB'] = self.previous
        self.temp.cleanup()

    def open_queue(self, reviewer, action_id):
        self.app.session_state['auth_user'] = reviewer
        self.app.run()
        self.app.sidebar.radio(key='section').set_value('Operations').run()
        self.app.radio(key='ops_tab').set_value('Review queue').run()
        self.app.selectbox(key='queue_action').select(action_id).run()

    def test_manager_approves_action_in_real_app(self):
        self.assertFalse(self.app.exception)
        action = next(a for a in self.store.pending_queue() if a['proposed_title'] == BRONX_DEMAND)
        aid = action['action_id']
        self.open_queue('Tala', aid)
        self.app.radio(key='decision_' + aid).set_value('APPROVE').run()
        self.app.text_area(key='comment_' + aid).input('Approved in the Streamlit app.').run()
        self.app.checkbox(key='ack_' + aid).check().run()
        self.app.button(key='submit_' + aid).click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.store.get_action(aid)['review_status'], 'PENDING_REVIEW')
        self.app.button(key='confirm_btn_' + aid).click().run()
        self.assertFalse(self.app.exception)
        review = self.store.get_action(aid)['reviews'][0]
        self.assertEqual((review['reviewer_name'], review['comment']), ('Tala', 'Approved in the Streamlit app.'))
        self.assertTrue(any('Approval recorded' in s.value for s in self.app.success))

    def test_operational_manager_cannot_approve_high_risk_in_real_app(self):
        action = next(a for a in self.store.pending_queue() if a['risk_level'] == 'HIGH')
        self.open_queue('Asiya', action['action_id'])
        self.assertFalse(self.app.exception)
        self.assertFalse([b for b in self.app.button if b.key == 'submit_' + action['action_id']])

    def test_theme_toggle_and_every_page_run_in_real_app(self):
        self.app.session_state['auth_user'] = 'Aya'
        self.app.run()
        self.app.button(key='theme_dark').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.store.get_preferences('Aya')['theme'], 'dark')
        for section in SECTIONS:
            self.app.sidebar.radio(key='section').set_value(section).run()
            self.assertFalse(self.app.exception, section)
            for tab in TABS.get(section, ()):
                self.app.radio(key={'Intelligence': 'intel_tab', 'Operations': 'ops_tab'}[section]).set_value(tab).run()
                self.assertFalse(self.app.exception, tab)


if __name__ == '__main__':
    unittest.main()
