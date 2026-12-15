"""CitySignal application (Streamlit). Sidebar sections: Overview, Intelligence (Early warning, What-if simulator,
City analyst), Operations (Review queue, Action tracker, Impact tracking, Executive report) and Reviewers.

Each page is a function taking the Streamlit module (`st`), an ActionStore and the
current reviewer, so pages can be embedded in the main CitySignal application.
All rules - roles, administrator rights, mandatory comments, status transitions,
audit records - are enforced by ActionStore; these pages only present them.
Approving an action records a management decision; this page itself carries out nothing.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from action_agent import timefmt
from action_agent import ui_components as ui
from action_agent.action_store import (APPROVED, MIN_PASSWORD, REVIEWABLE, ROLES, TEAM, TRANSITIONS, ActionStore,
                                       ReviewError)
from action_agent.agent_launcher import start_after_approval
from action_agent.ui_theme import css
from intelligence import ui_insights
from intelligence.ui_pages import CSS as intelligence_css
from intelligence.ui_pages import render_analyst, render_early_warning, render_simulator

SECTIONS = ('Overview', 'Intelligence', 'Operations', 'Reviewers')
TABS = {'Intelligence': ('Early warning', 'What-if simulator', 'City analyst'),
        'Operations': ('Review queue', 'Action tracker', 'Impact tracking', 'Executive report')}
TAB_KEYS = {'Intelligence': 'intel_tab', 'Operations': 'ops_tab'}
TAB_ICONS = {'Overview': ':material/space_dashboard:', 'Intelligence': ':material/insights:',
             'Operations': ':material/task_alt:', 'Reviewers': ':material/group:'}
# Every page and where it lives (section, tab); used by links between pages.
PAGES = ('Overview',) + TABS['Intelligence'] + TABS['Operations'] + ('Reviewers',)
LOCATION = {**{p: (p, None) for p in ('Overview', 'Reviewers')},
            **{p: (section, p) for section, pages in TABS.items() for p in pages}}
INTELLIGENCE_PAGES = TABS['Intelligence'] + ('Impact tracking', 'Executive report')
# Widget values remembered while another tab is open (Streamlit forgets widgets that are not drawn).
# Only value widgets are listed; buttons cannot be restored and are never kept.
KEEP_EXACT = {'ews_service', 'ews_area', 'ews_attention', 'ews_tier', 'ews_type', 'ews_uncovered', 'ews_history',
              'ews_signal', 'analyst_use_model', 'q_search', 'q_risk', 'q_band', 'q_decision', 'q_agency', 'q_borough',
              'q_show', 'q_mine', 'queue_action', 't_view', 't_search', 't_reviewer', 't_risk', 'tracker_action',
              'impact_action', 'report_appendix'}
KEEP_PREFIXES = ('sim_', 'decision_', 'title_', 'desc_', 'owner_', 'due_', 'defer_', 'comment_', 'ack_', 'to_',
                 'towner_', 'tdue_', 'note_')
NOT_KEPT = {'sim_save', 'sim_reset', 'sim_delete', 'sim_dl_csv', 'sim_dl_json', 'sim_saved_csv', 'sim_download',
            'sim_delete_name'}
KEEP = '_keep:'
NO_EXECUTION = ('Approving an action records a management decision and adds it to the tracker. CitySignal does not '
                'send messages, deploy crews, change budgets or modify any agency system.')
DECISION_HELP = {
    'APPROVE': 'Accept the action as proposed; it moves to the Action tracker as Not started.',
    'MODIFY': 'Accept with your changes; the original proposal stays in the audit trail.',
    'REJECT': 'Do not pursue this action. This decision is final.',
    'DEFER': 'Return the action to the queue for a later decision.',
}
CONFIRM_LABELS = {'APPROVE': 'Confirm approval', 'MODIFY': 'Confirm modified approval', 'REJECT': 'Confirm rejection',
                  'DEFER': 'Confirm deferral'}
NO_REVIEWER = None          # kept for older imports: "nobody signed in"
AUTH_KEY = 'auth_user'      # session key holding the signed-in reviewer's name
LOGIN_KEYS = ('login_email', 'login_password', 'login_new_password', 'login_confirm_password')
TRACKER_VIEWS = {
    'All approved': ('review', list(APPROVED), None),
    'Not started': ('review', list(APPROVED), ['PENDING']),
    'In progress': ('review', list(APPROVED), ['IN_PROGRESS']),
    'Blocked': ('review', list(APPROVED), ['BLOCKED']),
    'Completed': ('review', list(APPROVED), ['COMPLETED']),
    'Cancelled': ('review', list(APPROVED), ['CANCELLED']),
    'Approved with changes': ('review', ['APPROVED_MODIFIED'], None),
    'Rejected': ('review', ['REJECTED'], None),
    'Deferred': ('review', ['DEFERRED'], None),
}


def html(st, markup):
    st.markdown(markup, unsafe_allow_html=True)


def flash(st, kind=None, text=None):
    """Messages that survive st.rerun()."""
    if kind:
        st.session_state['_flash'] = (kind, text)
        return
    message = st.session_state.pop('_flash', None)
    if message:
        getattr(st, message[0])(message[1])


def keep_valid(st, key, options):
    """Forget a remembered selection that is no longer offered (e.g. an action that left the queue)."""
    if key in st.session_state and st.session_state[key] not in options:
        del st.session_state[key]


# ----------------------------------------------------------------------------- frame: sign-in, theme, navigation
def signed_in_reviewer(st, store):
    """The reviewer signed in this session, or None. A deactivated reviewer is signed out at once."""
    name = st.session_state.get(AUTH_KEY)
    reviewer = store.get_reviewer(name) if name else None
    if reviewer is None or not reviewer['active']:
        st.session_state.pop(AUTH_KEY, None)
        return None
    return reviewer


def _sign_in_as(st, reviewer):
    for key in LOGIN_KEYS:
        st.session_state.pop(key, None)
    st.session_state[AUTH_KEY] = reviewer['name']
    st.session_state.pop('_prefs_for', None)
    st.rerun()


def render_sign_in(st, store):
    """Email and password. On a first sign-in the reviewer creates their password."""
    st.sidebar.markdown('### CitySignal')
    st.sidebar.caption('Urban intelligence · Human-in-the-Loop decisions')
    _, middle, _ = st.columns([1, 1.6, 1])
    with middle:
        st.title('Sign in')
        st.caption('Use the email address registered for you in CitySignal. Your role (strategic, tactical or '
                   'operational manager) decides what you can approve.')
        email = st.text_input('Email', key='login_email', placeholder='name@example.com')
        status = store.account_status(email) if (email or '').strip() else None
        if status == 'needs_password':
            st.info(f'First sign-in for this account: create a password (at least {MIN_PASSWORD} characters).')
            new = st.text_input('New password', type='password', key='login_new_password')
            confirm = st.text_input('Confirm password', type='password', key='login_confirm_password')
            if st.button('Create password and sign in', type='primary', key='login_create'):
                try:
                    reviewer = store.set_password(email, new, confirm=confirm)
                except ReviewError as error:
                    st.error(str(error))
                else:
                    _sign_in_as(st, reviewer)
            return None
        password = st.text_input('Password', type='password', key='login_password')
        if st.button('Sign in', type='primary', key='login_submit'):
            if status == 'inactive':
                st.error('This account has been deactivated. Ask an administrator.')
                return None
            try:
                reviewer = store.authenticate(email, password)
            except ReviewError as error:
                st.error(str(error) + '.')
            else:
                _sign_in_as(st, reviewer)
        st.caption('Forgot your password? An administrator can reset it from the Reviewers page.')
    return None


def render_account(st, store, reviewer):
    """Sidebar: who is signed in, and sign out."""
    st.sidebar.markdown('### CitySignal')
    st.sidebar.caption('Urban intelligence · Human-in-the-Loop decisions')
    st.sidebar.markdown(f"**{reviewer['name']}** · {ui.ROLE_LABELS.get(reviewer['role'], reviewer['role'])}"
                        + (' · Administrator' if reviewer.get('is_admin') else ''))
    if st.sidebar.button('Sign out', key='sign_out'):
        for key in (AUTH_KEY, '_prefs_for'):
            st.session_state.pop(key, None)
        st.rerun()


def load_preferences(st, store, reviewer):
    """Apply the reviewer's saved theme once per reviewer selection. Typography is the standard default; a stored
    text-size preference is left untouched in the database but no longer used."""
    owner = reviewer['name'] if reviewer else None
    if st.session_state.get('_prefs_for', '__unset__') != owner:
        prefs = store.get_preferences(owner) if owner else {'theme': st.session_state.get('_theme', 'light')}
        st.session_state['theme_choice'] = 'Dark' if prefs['theme'] == 'dark' else 'Light'
        st.session_state['_prefs_for'] = owner
    theme = 'dark' if st.session_state.get('theme_choice', 'Light') == 'Dark' else 'light'
    st.session_state['_theme'] = theme
    return theme


def render_header(st, store, reviewer):
    """Brand bar with an icon-only theme toggle (sun / moon, tooltips on hover)."""
    left, right = st.columns([12, 1.4], vertical_alignment='center')
    with left:
        html(st, ui.topbar(reviewer, store.reviewer_colors()))
    current = st.session_state.get('theme_choice', 'Light')
    with right:
        sun, moon = st.columns(2, gap='small')
        light = sun.button('☀', key='theme_light', help='Light theme', type='primary' if current == 'Light' else 'secondary')
        dark = moon.button('☾', key='theme_dark', help='Dark theme', type='primary' if current == 'Dark' else 'secondary')
    choice = 'Light' if light else 'Dark' if dark else current
    theme = 'dark' if choice == 'Dark' else 'light'
    if reviewer and store.get_preferences(reviewer['name'])['theme'] != theme:
        store.set_preferences(reviewer['name'], theme=theme)
    if choice != current:
        st.session_state['theme_choice'] = choice
        st.rerun()
    return theme


def page_values(page):
    """Widget values that open `page` (used by tests and links)."""
    section, tab = LOCATION[page]
    return {'section': section, **({TAB_KEYS[section]: tab} if tab else {})}


def restore_kept(st):
    for key in [k for k in st.session_state if str(k).startswith(KEEP)]:
        name = key[len(KEEP):]
        if name not in st.session_state:
            st.session_state[name] = st.session_state[key]


def keep_values(st):
    for key in list(st.session_state):
        key = str(key)
        if key.startswith('_') or key in NOT_KEPT:
            continue
        if key in KEEP_EXACT or key.startswith(KEEP_PREFIXES):
            st.session_state[KEEP + key] = st.session_state[key]


def render_tabs(st, section):
    """Horizontal tabs inside a section; only the selected tab is drawn."""
    tabs = TABS[section]
    return st.radio(section, list(tabs), horizontal=True, key=TAB_KEYS[section], label_visibility='collapsed')


def render_app(st, store, export_dir=None):
    """The whole CitySignal application; pages can also be embedded individually.

    Dashboards are a separate product (CitySignal_Dashboards) and are deliberately not part of this app.
    `export_dir` is accepted for backward compatibility and no longer used: the Power BI export panel was removed
    from the screens; the export stays available from the command line (run_citysignal_action_review.py
    export-powerbi)."""
    reviewer = signed_in_reviewer(st, store)
    theme = load_preferences(st, store, reviewer)
    html(st, css(theme).replace('</style>', intelligence_css + '</style>'))
    if reviewer is None:
        flash(st)
        render_sign_in(st, store)
        return 'Sign in'
    render_account(st, store, reviewer)
    ui_insights.apply_navigation(st, LOCATION, TAB_KEYS)   # links from other pages, applied before widgets are drawn
    restore_kept(st)
    section = st.sidebar.radio('Section', list(SECTIONS), key='section', label_visibility='collapsed',
                               format_func=lambda s: f'{TAB_ICONS[s]} {s}')
    st.sidebar.divider()
    st.sidebar.caption('New York City · NYC 311 data')
    st.sidebar.caption(NO_EXECUTION)
    render_header(st, store, reviewer)
    flash(st)
    page = render_tabs(st, section) if section in TABS else section
    pages = {'Overview': render_overview, 'Early warning': render_early_warning, 'What-if simulator': render_simulator,
             'City analyst': render_analyst, 'Impact tracking': ui_insights.render_impact,
             'Executive report': ui_insights.render_report, 'Review queue': render_review_queue,
             'Action tracker': render_tracker, 'Reviewers': render_reviewers}
    try:
        pages[page](st, store, reviewer)
    finally:
        keep_values(st)
    return page


# ----------------------------------------------------------------------------- overview
def _reviews_today(store):
    today = datetime.now(timezone.utc)
    dubai_today = timefmt.to_zone(today, 'Asia/Dubai')[0].date()
    counts = {}
    for ev in store.audit_trail():
        if ev['event_type'] != 'REVIEW':
            continue
        local = timefmt.to_zone(timefmt.parse_utc(ev['occurred_at_utc']), 'Asia/Dubai')[0].date()
        if local == dubai_today:
            counts[ev['actor_name']] = counts.get(ev['actor_name'], 0) + 1
    return counts


def render_overview(st, store, reviewer):
    st.title('Overview')
    summary = store.summary()
    st.caption(f'{summary["decisions"]} published Phase 5 decisions · {summary["total_actions"]} proposed actions · '
               f'figures from the tracking database')
    html(st, ui.kpi_cards(summary))
    left, right = st.columns([3, 1.3])
    colors = store.reviewer_colors()
    with left:
        queue = store.pending_queue()
        html(st, '<div class="cs-card"><h3 style="margin:0 0 6px">Needs a decision</h3>'
                 f'<p class="cs-note">HIGH risk first, then MEDIUM · showing {min(len(queue), 7)} of {len(queue)} awaiting review'
                 '</p>' + ui.queue_table(queue[:7], colors) + '</div>')
    with right:
        html(st, ui.risk_mix(summary))
        today = _reviews_today(store)
        people = ''.join(f'<div class="cs-row" style="padding:6px 0">{ui.person(r["name"], colors, r["role"], small=False)}'
                         f'<span class="cs-sub" style="margin-left:auto">{today.get(r["name"], 0)} today</span></div>'
                         for r in store.list_reviewers())
        html(st, f'<div class="cs-card"><div class="cs-eyebrow">Reviewers · decisions today (Dubai)</div>'
                 f'{people or "<p class=cs-note>No reviewers registered.</p>"}</div>')


# ----------------------------------------------------------------------------- review queue and action page
def queue_filters(st, store):
    everything = store.list_actions()
    agencies = sorted({a['agency'] for a in everything if a['agency']})
    boroughs = sorted({a['borough'] for a in everything if a['borough']})
    c1, c2, c3 = st.columns([2, 1, 1])
    search = c1.text_input('Search', key='q_search', placeholder='Title, scope, action or problem ID')
    risks = c2.multiselect('Risk level', ['HIGH', 'MEDIUM', 'LOW', 'UNASSESSED'], key='q_risk')
    bands = c3.multiselect('Priority', ['P1', 'P2', 'P3', 'P4'], key='q_band')
    c4, c5, c6, c7 = st.columns(4)
    decisions = c4.multiselect('Decision type', list(ui.DECISION_LABELS), format_func=ui.DECISION_LABELS.get,
                               key='q_decision')
    agency = c5.multiselect('Agency', agencies, key='q_agency')
    borough = c6.multiselect('Borough', boroughs, format_func=lambda b: b.title(), key='q_borough')
    show = c7.selectbox('Show', ['All awaiting review', 'Not yet reviewed', 'Deferred'], key='q_show')
    return {'search': search, 'risk_levels': risks or None, 'bands': bands or None, 'decisions': decisions or None,
            'agencies': agency or None, 'boroughs': borough or None,
            'review_statuses': {'All awaiting review': list(REVIEWABLE), 'Not yet reviewed': ['PENDING_REVIEW'],
                                'Deferred': ['DEFERRED']}[show]}


def render_review_queue(st, store, reviewer):
    st.title('Review queue')
    summary = store.summary()
    html(st, ui.kpi_cards(summary))
    filters = queue_filters(st, store)
    mine = st.checkbox('Only actions I can decide', key='q_mine', disabled=reviewer is None)
    rows = store.list_actions(**filters)
    rows.sort(key=lambda a: {'HIGH': 0, 'MEDIUM': 1}.get(a['risk_level'], 2))  # HIGH, then MEDIUM, then LOW (stable)
    if mine and reviewer:
        rows = [a for a in rows if store.can_review(reviewer['role'], a['required_role'])]
    colors = store.reviewer_colors()
    html(st, f'<p class="cs-note">Showing {len(rows)} of {summary["pending_review"]} actions awaiting review, '
             f'HIGH risk first, then MEDIUM.</p><div class="cs-scroll">' + ui.queue_table(rows, colors) + '</div>')
    if not rows:
        return None
    options = {a['action_id']: a for a in rows}
    keep_valid(st, 'queue_action', list(options))
    selected = st.selectbox('Open action', list(options), key='queue_action',
                            format_func=lambda i: f"{options[i]['priority_band']} · {options[i]['risk_level']} · "
                                                  f"{options[i]['final_title']}")
    action = store.get_action(selected)
    st.divider()
    render_action_page(st, store, action, reviewer)
    return action


def render_action_page(st, store, action, reviewer):
    """Management-ready detail for one action plus the decision panel."""
    colors = store.reviewer_colors()
    st.header(action['final_title'])
    html(st, ui.action_header(action))
    if action.get('superseded_by_phase5_run'):
        st.warning(f"A newer Phase 5 run ({action['superseded_by_phase5_run']}) exists for this scope. Check whether "
                   'this action is still relevant before deciding.')
    left, right = st.columns([3, 1.6])
    detail = action.get('detail')
    with left:
        if not detail:
            st.info('Detailed evidence is not stored for this action yet. Re-run the Action Agent '
                    '(run_citysignal_action_agent.py) to add it; existing reviews are kept.')
            html(st, f'<div class="cs-card"><p style="margin:0">{ui.e(action["final_description"])}</p>'
                     f'<p class="cs-note">{ui.e(action["rationale"])}</p></div>')
        else:
            html(st, ui.executive_summary(detail))
            html(st, ui.detected_problem(detail))
            st.subheader('Evidence and supporting data')
            st.caption('Every value comes from the published Phase 5 evidence snapshot; derived values are labelled.')
            for i, record in enumerate(detail['evidence']):
                title = (f"{i + 1} · {record['title']} · {record['evidence_id']} · {record['period']}"
                         + (' · cited' if record['cited'] else ''))
                with st.expander(title, expanded=record['primary'] or i < 2):
                    html(st, ui.evidence_record(record))
            if detail.get('other_evidence_ids'):
                st.caption('Other case evidence (not tabulated): ' + ', '.join(detail['other_evidence_ids']))
            html(st, ui.interpretation(detail))
            html(st, ui.why_recommended(detail))
            html(st, ui.steps(detail))
            html(st, ui.success(detail))
            html(st, ui.limitations(detail))
            html(st, ui.follow_up(detail))
    with right:
        render_decision_panel(st, store, action, reviewer)


def render_decision_panel(st, store, action, reviewer):
    """Approve / Modify / Reject / Defer with a required comment and a confirmation step."""
    st.subheader('Manager decision')
    key = action['action_id']
    if reviewer is None:
        st.info('Sign in to record a decision.')
        return None
    if action['review_status'] not in REVIEWABLE:
        st.info(f"This action is {ui.REVIEW_LABELS[action['review_status']][0].lower()}; review decisions are final.")
        return None
    if not store.can_review(reviewer['role'], action['required_role']):
        html(st, ui.locked_notice(action, reviewer))
        return None
    decision = st.radio('Decision', ['APPROVE', 'MODIFY', 'REJECT', 'DEFER'], horizontal=True, key='decision_' + key,
                        format_func=lambda d: d.title())
    st.caption(DECISION_HELP[decision])
    fields = {}
    if decision == 'MODIFY':
        fields['modified_title'] = st.text_input('Modified title', value=action['final_title'], key='title_' + key)
        fields['modified_description'] = st.text_area('Modified description', value=action['final_description'],
                                                      key='desc_' + key, height=140)
    if decision in ('APPROVE', 'MODIFY'):
        fields['owner'] = st.text_input('Accountable owner (optional)', key='owner_' + key,
                                        placeholder='Department or unit')
        suggested = date.fromisoformat(action['suggested_due_date']) if action.get('suggested_due_date') else None
        fields['due_date'] = st.date_input('Due date', value=suggested, key='due_' + key)
    if decision == 'DEFER':
        fields['deferred_until'] = st.date_input('Revisit on (optional)', value=None, key='defer_' + key)
    label = {'REJECT': 'Reason for rejection (required)', 'DEFER': 'Reason for deferral (required)'}.get(
        decision, 'Comment (required)')
    comment = st.text_area(label, key='comment_' + key, placeholder='Explain the decision for the audit trail')
    acknowledged = st.checkbox('I understand that my decision is recorded, and that approving lets the agent do its own analysis tasks.',
                               key='ack_' + key)
    pending = st.session_state.get('confirm_' + key)
    if pending is None:
        if st.button('Review and confirm', type='primary', key='submit_' + key):
            if not acknowledged:
                st.error('Tick the confirmation box first.')
                return None
            if not (comment or '').strip():
                st.error('Not recorded: a comment is required for every decision.')
                return None
            st.session_state['confirm_' + key] = {'decision': decision, 'comment': comment, 'fields': fields}
            st.rerun()
        return None
    html(st, f'<div class="cs-confirm"><b>{CONFIRM_LABELS[pending["decision"]]}?</b><p class="cs-note">'
             f'{ui.e(pending["decision"].title())} “{ui.e(action["final_title"])}” as {ui.e(reviewer["name"])} '
             f'({ui.e(ui.ROLE_LABELS[reviewer["role"]])}). {NO_EXECUTION}</p></div>')
    c1, c2 = st.columns(2)
    if c1.button(CONFIRM_LABELS[pending['decision']], type='primary', key='confirm_btn_' + key):
        try:
            result = store.review_action(key, pending['decision'], reviewer['name'], pending['comment'],
                                         **pending['fields'])
        except ReviewError as error:
            st.session_state.pop('confirm_' + key, None)
            st.error('Not recorded: ' + str(error))
            return None
        st.session_state.pop('confirm_' + key, None)
        flash(st, 'success', f"{CONFIRM_LABELS[pending['decision']].replace('Confirm ', '').capitalize()} recorded for "
                             f"“{result['final_title']}” → {ui.REVIEW_LABELS[result['review_status']][0]}"
                             + (' · now in the Action tracker as Not started. ' if result['status'] else '. ')
                             + (start_after_approval(store, result) or ''))
        st.rerun()
        return result
    if c2.button('Back', key='back_' + key):
        st.session_state.pop('confirm_' + key, None)
        st.rerun()
    return None


# ----------------------------------------------------------------------------- action tracker
def render_tracker(st, store, reviewer):
    st.title('Action tracker')
    st.caption('Approved actions and their progress, plus rejected and deferred decisions. Approved actions stay here '
               'until completed or cancelled.')
    summary = store.summary()
    html(st, ui.kpi_cards(summary))
    reviewers = [r['name'] for r in store.list_reviewers(active_only=False)]
    c1, c2, c3, c4 = st.columns([1.3, 2, 1.2, 1])
    view = c1.selectbox('View', list(TRACKER_VIEWS), key='t_view')
    search = c2.text_input('Search', key='t_search', placeholder='Title, scope or action ID')
    who = c3.multiselect('Decided by', reviewers, key='t_reviewer')
    risks = c4.multiselect('Risk level', ['HIGH', 'MEDIUM', 'LOW'], key='t_risk')
    _, review_statuses, statuses = TRACKER_VIEWS[view]
    rows = store.list_actions(review_statuses=review_statuses, statuses=statuses, search=search,
                              reviewers=who or None, risk_levels=risks or None)
    colors = store.reviewer_colors()
    html(st, f'<p class="cs-note">{len(rows)} action(s) in “{ui.e(view)}”.</p><div class="cs-scroll">'
         + ui.tracker_table(rows, colors) + '</div>')
    if not rows:
        return None
    options = {a['action_id']: a for a in rows}
    keep_valid(st, 'tracker_action', list(options))
    selected = st.selectbox('Open tracked action', list(options), key='tracker_action',
                            format_func=lambda i: f"{options[i]['final_title']} · {options[i]['scope_label']}")
    action = store.get_action(selected)
    st.divider()
    st.header(action['final_title'])
    html(st, ui.action_header(action))
    left, right = st.columns([3, 1.6])
    with left:
        html(st, ui.compare_versions(action, colors))
        last_review = action['reviews'][-1] if action['reviews'] else None
        completion = next((ev for ev in reversed(action['status_events']) if ev['to_status'] == 'COMPLETED'), None)
        facts = [('Decision', ui.REVIEW_LABELS[action['review_status']][0]),
                 ('Decided by', (f"{last_review['reviewer_name']} · {ui.ROLE_LABELS[last_review['reviewer_role']]}"
                                 if last_review else '—')),
                 ('Decision time', timefmt.timestamp(last_review['reviewed_at_utc']) if last_review else '—'),
                 ('Reviewer comment', last_review['comment'] if last_review else '—'),
                 ('Owner', action['owner'] or 'Not yet assigned'),
                 ('Due', timefmt.deadline(action['due_date']) if action.get('due_date') else '—'),
                 ('Re-check', timefmt.deadline(action['recheck_date'])),
                 ('Completion evidence', completion['note'] if completion else 'Recorded when marked Completed')]
        html(st, '<div class="cs-card"><dl class="cs-facts">' + ''.join(
            f'<div><dt>{ui.e(k)}</dt><dd>{ui.e(v)}</dd></div>' for k, v in facts) + '</dl></div>')
        if action.get('detail'):
            with st.expander('Executive summary and recommended steps'):
                html(st, ui.executive_summary(action['detail']) + ui.steps(action['detail']))
    with right:
        if action['review_status'] in APPROVED:
            st.subheader('Update progress')
            render_status_form(st, store, action, reviewer)
            try:
                ui_insights.render_impact_panel(st, action)
            except FileNotFoundError:
                pass
    return action


def render_status_form(st, store, action, reviewer):
    if reviewer is None or ROLES[reviewer['role']] < ROLES['operational_manager']:
        st.info('A signed-in operational, tactical or strategic manager can update progress. Viewers have read-only '
                'access.')
        return None
    allowed = TRANSITIONS[action['status']]
    if not allowed:
        st.info(f"{ui.STATUS_LABELS[action['status']][0]} is a final status.")
        return None
    key = action['action_id']
    new_status = st.selectbox('Move to', list(allowed), key='to_' + key, format_func=lambda s: ui.STATUS_LABELS[s][0])
    owner = st.text_input('Owner', value=action.get('owner') or '', key='towner_' + key)
    current_due = date.fromisoformat(action['due_date']) if action.get('due_date') else None
    due = st.date_input('Due date', value=current_due, key='tdue_' + key)
    required = new_status in ('COMPLETED', 'BLOCKED', 'CANCELLED')
    note = st.text_area('Completion evidence (required)' if new_status == 'COMPLETED' else
                        'Note' + (' (required)' if required else ''), key='note_' + key,
                        placeholder='Progress, blocker or outcome')
    if st.button('Update progress', type='primary', key='update_' + key):
        try:
            result = store.update_status(key, new_status, reviewer['name'], note, owner or None, due)
        except ReviewError as error:
            st.error('Not recorded: ' + str(error))
            return None
        flash(st, 'success', f"Progress updated to {ui.STATUS_LABELS[result['status']][0]}.")
        st.rerun()
        return result
    return None


# ----------------------------------------------------------------------------- reviewers
def render_reviewers(st, store, reviewer):
    st.title('Reviewers and roles')
    st.caption('Strategic managers decide every action and are required for HIGH-risk and escalation actions. '
               'Tactical managers decide MEDIUM-risk actions. Operational managers decide LOW-risk actions and update '
               'progress. Viewers have read-only access. Everyone signs in with their email; roles are enforced by the '
               'tracking database.')
    everyone = store.list_reviewers(active_only=False)
    colors = store.reviewer_colors()
    body = ''.join(
        f'<tr><td>{ui.person(r["name"], colors, small=False)}</td><td>{ui.e(ui.ROLE_LABELS[r["role"]])}</td>'
        f'<td>{ui.e(r.get("email") or "—")}</td>'
        f'<td>{"Password set" if r.get("has_password") else ("Not yet signed in" if r.get("email") else "No email")}</td>'
        f'<td>{"Administrator" if r["is_admin"] else "—"}</td><td>{"Active" if r["active"] else "Inactive"}</td>'
        f'<td><span class="cs-mono">{ui.e(r["color"])}</span></td></tr>' for r in everyone)
    html(st, '<div class="cs-tablebox"><table class="cs-t"><thead><tr><th scope="col">Reviewer</th><th scope="col">Role</th>'
             '<th scope="col">Sign-in email</th><th scope="col">Sign-in</th>'
             '<th scope="col">Administration</th><th scope="col">Status</th><th scope="col">Identity colour</th></tr>'
             f'</thead><tbody>{body}</tbody></table></div>' if everyone else '<p class="cs-note">No reviewers yet.</p>')
    has_admin = any(r['is_admin'] and r['active'] for r in everyone)
    is_admin = bool(reviewer and reviewer.get('is_admin'))
    actor = reviewer['name'] if reviewer else None
    if not has_admin:
        st.warning('No administrator exists yet (first-time setup). Add the team, then administrators manage reviewers.')
    if is_admin or not has_admin:
        missing = [n for n, *_ in TEAM
                   if n.lower() not in {r['name'].lower() for r in everyone}]
        if missing and st.button('Add the CitySignal team (' + ', '.join(missing) + ')', key='seed_team'):
            try:
                result = store.seed_team(actor=actor)
            except ReviewError as error:
                st.error('Not added: ' + str(error))
            else:
                flash(st, 'success', 'Added ' + (', '.join(result['added']) or 'nobody') + '.')
                st.rerun()
        st.subheader('Add a reviewer')
        c1, c2, c3, c4 = st.columns([1.6, 2, 1.4, 1])
        name = c1.text_input('Name', key='new_reviewer_name')
        new_email = c2.text_input('Sign-in email', key='new_reviewer_email', placeholder='name@example.com')
        role = c3.selectbox('Role', list(ROLES), format_func=ui.ROLE_LABELS.get, key='new_reviewer_role')
        admin = c4.checkbox('Administrator', key='new_reviewer_admin')
        st.caption('New reviewers create their own password the first time they sign in with this email.')
        if st.button('Add reviewer', key='register_reviewer'):
            try:
                created = store.register_reviewer(name, role, actor=actor, is_admin=admin,
                                                  created_by=actor or 'administrator')
                if (new_email or '').strip():
                    created = store.set_reviewer_email(created['name'], new_email, actor=actor or created['name'])
            except ReviewError as error:
                st.error('Not added: ' + str(error))
            else:
                flash(st, 'success', f'Added {created["name"]} as {ui.ROLE_LABELS[created["role"]]} with colour '
                                     f'{created["color"]}.')
                st.rerun()
        if everyone:
            st.subheader('Update a reviewer')
            names = [r['name'] for r in everyone]
            keep_valid(st, 'manage_name', names)
            target = st.selectbox('Reviewer', names, key='manage_name')
            current = next(r for r in everyone if r['name'] == target)
            c1, c2, c3, c4 = st.columns(4)
            new_role = c1.selectbox('Role', list(ROLES), index=list(ROLES).index(current['role']),
                                    format_func=ui.ROLE_LABELS.get, key='manage_role_' + target)
            new_color = c2.color_picker('Identity colour', value=current['color'], key='manage_color_' + target)
            new_admin = c3.checkbox('Administrator', value=bool(current['is_admin']), key='manage_admin_' + target)
            new_active = c4.checkbox('Active', value=bool(current['active']), key='manage_active_' + target)
            email = st.text_input('Sign-in email', value=current.get('email') or '', key='manage_email_' + target)
            if st.button('Save changes', key='save_reviewer'):
                try:
                    if (email or '').strip().lower() != (current.get('email') or ''):
                        store.set_reviewer_email(target, email, actor=actor)
                    if new_role != current['role']:
                        store.set_reviewer_role(target, new_role, actor=actor)
                    if new_color.upper() != (current['color'] or '').upper():
                        store.set_reviewer_color(target, new_color, actor=actor)
                    if bool(new_admin) != bool(current['is_admin']):
                        store.set_reviewer_admin(target, new_admin, actor=actor)
                    if bool(new_active) != bool(current['active']):
                        store.set_reviewer_active(target, new_active, actor=actor)
                except ReviewError as error:
                    st.error('Not saved: ' + str(error))
                else:
                    flash(st, 'success', f'Saved changes for {target}.')
                    st.rerun()
            if current.get('has_password') and st.button(f'Reset {target}\'s password', key='reset_password'):
                try:
                    store.reset_password(target, actor=actor)
                except ReviewError as error:
                    st.error('Not reset: ' + str(error))
                else:
                    flash(st, 'success', f'Password reset. {target} creates a new one at their next sign-in.')
                    st.rerun()
    elif reviewer:
        st.info('Only administrators can add reviewers or change roles. You can change your own identity colour.')
        color = st.color_picker('My identity colour', value=reviewer['color'], key='my_color')
        if st.button('Save my colour', key='save_my_color'):
            try:
                store.set_reviewer_color(reviewer['name'], color, actor=reviewer['name'])
            except ReviewError as error:
                st.error('Not saved: ' + str(error))
            else:
                flash(st, 'success', 'Colour saved.')
                st.rerun()
    if reviewer:
        render_change_password(st, store, reviewer)
    history = store.reviewer_history()
    if history:
        with st.expander('Reviewer change history'):
            html(st, '<ol class="cs-tl">' + ''.join(
                f'<li><div class="cs-time">{ui.e(timefmt.timestamp(h["occurred_at_utc"]))}</div>'
                f'{ui.avatar(h["reviewer_name"], colors.get(h["reviewer_name"]), small=True)}<div><b>'
                f'{ui.e(h["reviewer_name"])}</b> · {ui.e(h["event"].replace("_", " ").lower())}'
                f'{(" · " + ui.e(h["old_value"]) + " → ") if h["old_value"] else (" · " if h["new_value"] else "")}'
                f'{ui.e(h["new_value"] or "")}<div class="cs-note">by {ui.e(h["actor_name"])}</div></div></li>'
                for h in history[:100]) + '</ol>')
    with st.expander('Time zones and data'):
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        zones = timefmt.both(now)
        html(st, f'<div class="cs-card"><dl class="cs-facts"><div><dt>Dubai (Asia/Dubai)</dt><dd>{ui.e(zones["Dubai"])}</dd></div>'
                 f'<div><dt>New York (America/New_York)</dt><dd>{ui.e(zones["New York"])}</dd></div>'
                 f'<div><dt>Stored as</dt><dd>{ui.e(zones["UTC"])}</dd></div><div><dt>Time zone data</dt>'
                 f'<dd>{ui.e(timefmt.TZ_SOURCE)}</dd></div></dl><p class="cs-note">Deadlines are shown as the end of the '
                 f'stated day in Dubai (23:59 GST) with the same moment in New York.</p></div>')
        html(st, f'<div class="cs-card"><dl class="cs-facts"><div><dt>Tracking database</dt><dd class="cs-mono">'
                 f'{ui.e(store.path)}</dd></div><div><dt>Backup made by the last upgrade</dt><dd class="cs-mono">'
                 f'{ui.e(store.backup_path or "none this session")}</dd></div></dl></div>')


def render_change_password(st, store, reviewer):
    with st.expander('Change my password'):
        current = st.text_input('Current password', type='password', key='pw_current')
        new = st.text_input('New password', type='password', key='pw_new')
        confirm = st.text_input('Confirm new password', type='password', key='pw_confirm')
        if st.button('Change password', key='pw_change'):
            try:
                store.set_password(reviewer['email'], new, current, confirm=confirm)
            except ReviewError as error:
                st.error('Not changed: ' + str(error))
            else:
                for key in ('pw_current', 'pw_new', 'pw_confirm'):
                    st.session_state.pop(key, None)
                flash(st, 'success', 'Password changed.')
                st.rerun()


def open_store(path):
    from agent_bus.message_board import default_board

    # Review outcomes are broadcast to the other agents (CITYSIGNAL_AGENT_BUS=off disables it).
    return ActionStore(path, message_board=default_board())
