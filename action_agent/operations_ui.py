"""Intelligence Operations panel for the CitySignal Decision Case page.

Drawn inside system/app.py with the page's own classes (dc-section, dc-card, dc-check, dc-pill,
dc-note) so it matches the existing design. Functions take `st` and `store`, like approval_ui.py,
so they can be tested with a Streamlit stand-in. Every button calls the real backend.
"""
from __future__ import annotations

import html

from action_agent import feasibility as fz
from action_agent import gmail_channel as gm
from action_agent.action_store import REVIEWABLE
from action_agent.operations import assess_all, display_status
from action_agent.operations_data import OperationalData

ESC = html.escape
PROVENANCE_STYLE = {  # (label, text colour, background) - neutral; risk colours are never reused here
    fz.VERIFIED: ('Verified', '#15785D', '#DFF5ED'), fz.CALCULATED: ('Calculated', '#2457A7', '#E8F0FF'),
    fz.ESTIMATED: ('Estimated', '#8A5A00', '#FFF2D6'), fz.CONFIGURED: ('Manager input', '#6B4FB0', '#F1EAFF'),
    fz.AI_GENERATED: ('AI-generated', '#9B3D6B', '#FCE8F1'), fz.MISSING: ('Missing', '#B42318', '#FDECEC'),
    fz.RULES: ('Agent rules', '#52647D', '#EEF2F7'),
}
STATUS_STYLE = {
    'Pending Approval': ('#9A6100', '#FFF0D1'), 'Automatically Approved': ('#15785D', '#DFF5ED'),
    'Human Approved': ('#15785D', '#DFF5ED'), 'Rejected': ('#B42318', '#FDECEC'), 'Modified': ('#2457A7', '#E8F0FF'),
    'Deferred': ('#6B4FB0', '#F1EAFF'), 'In Progress': ('#2457A7', '#E8F0FF'), 'Completed': ('#15785D', '#DFF5ED'),
    'Blocked': ('#B42318', '#FDECEC'), 'Cancelled': ('#52647D', '#EEF2F7'),
}
FEASIBILITY_STYLE = {fz.FEASIBLE: ('#15785D', '#DFF5ED'), fz.CONDITIONAL: ('#9A6100', '#FFF0D1'),
                     fz.NOT_FEASIBLE: ('#B42318', '#FDECEC'), fz.INSUFFICIENT: ('#52647D', '#EEF2F7')}

CSS = """
<style>
.op-table {width:100%; border-collapse:collapse; background:#FFFFFF; border:1px solid #DFE8F4; border-radius:14px;
           overflow:hidden; font-size:14px; color:#233C60; margin:6px 0 16px;}
.op-table th {background:#F4F7FC; color:#52647D; text-align:left; font-size:11px; letter-spacing:.8px;
              text-transform:uppercase; padding:10px 14px; font-weight:800;}
.op-table td {border-top:1px solid #EEF2F7; padding:10px 14px; vertical-align:top; line-height:1.6;
              overflow-wrap:anywhere;}
.op-num {font-weight:800; color:#2457A7; width:34px;}
.op-badge {display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:800;
           white-space:nowrap; color:var(--c); background:var(--b);}
.op-legend {font-size:12.5px; color:#52647D; margin:2px 0 12px; line-height:1.9;}
</style>
"""


def badge(text, colour, background):
    return f'<span class="op-badge" style="--c:{colour};--b:{background};">{ESC(text)}</span>'


def provenance_badge(key):
    label, colour, background = PROVENANCE_STYLE[key]
    return badge(label, colour, background)


def status_badge(label):
    colour, background = STATUS_STYLE.get(label, ('#52647D', '#EEF2F7'))
    return badge(label, colour, background)


def section(st, kicker, title, text):
    st.html(f'<div class="dc-section"><div class="dc-section-kicker">{ESC(kicker)}</div>'
            f'<div class="dc-section-title">{ESC(title)}</div><p class="dc-section-sub">{ESC(text)}</p></div>')


def _table(headers, rows):
    head = ''.join(f'<th>{ESC(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in row) + '</tr>' for row in rows)
    return f'<table class="op-table"><tr>{head}</tr>{body}</table>'


def _cards(cards):
    return '<div class="dc-card-grid">' + ''.join(
        f'<div class="dc-card" style="--a:{a};--b:{b};"><div class="dc-card-top"><span class="dc-card-label">'
        f'{ESC(label)}</span><span class="dc-card-icon">{icon}</span></div><div class="dc-card-value">{ESC(value)}'
        f'</div><div class="dc-card-note">{ESC(note)}</div></div>' for label, value, note, icon, a, b in cards) + '</div>'


def render_controls(st, store, data=None, config_path=None, gmail_settings=None, gmail_factory=None):
    """Assess / send / receive buttons. Each one runs the real backend operation."""
    settings = gmail_settings or gm.GmailSettings.load()
    with st.expander('Feasibility assessment and Gmail approvals', expanded=False):
        st.caption('Assessment checks budget, facilities and resources for every proposed action and applies the '
                   'risk-based approval policy (action_agent/operations_config.json). HIGH-risk actions always need '
                   'a manager. Emails go only to authorised managers; replies are verified before anything changes.')
        if st.button('Assess feasibility and route approvals', type='primary', key='op_assess'):
            try:
                summary = assess_all(store, data or OperationalData(), fz.load_config(config_path))
            except (fz.ConfigError, OSError) as error:
                st.session_state['op_flash'] = ('error', f'Assessment stopped: {error}')
            else:
                st.session_state['op_flash'] = ('success', f"Assessed {summary['assessed']} action(s): "
                                                f"{summary['auto_approved']} approved automatically, "
                                                f"{summary['routed']} awaiting a manager.")
            st.rerun()
        if not settings.ready:
            st.info('Gmail is not set up yet: ' + '; '.join(settings.problems))
        col_send, col_poll = st.columns(2)
        send = col_send.button('Send approval emails', key='op_send', disabled=not settings.ready)
        poll = col_poll.button('Check Gmail for manager replies', key='op_poll', disabled=not settings.ready)
        if send or poll:
            try:
                client = (gmail_factory or (lambda s: gm.GmailClient(gm.GoogleTransport(s))))(settings)
                if send:
                    queued = gm.queue_approval_requests(store, settings)
                    result = gm.send_queued(store, client, settings)
                    st.session_state['op_flash'] = ('success', f"Approval emails: {len(queued)} queued, "
                                                    f"{result['sent']} sent, {result['failed']} failed.")
                else:
                    results = gm.process_replies(store, client, settings)
                    applied = sum(1 for _, outcome, _ in results if outcome == 'APPLIED')
                    st.session_state['op_flash'] = ('success', f'Processed {len(results)} new email(s); '
                                                    f'{applied} decision(s) applied.')
            except gm.GmailError as error:
                st.session_state['op_flash'] = ('error', f'Gmail: {error}')
            st.rerun()
    flash = st.session_state.pop('op_flash', None)
    if flash:
        getattr(st, flash[0])(flash[1])


def render_operations(st, store, decision_actions, selected_case=None, data=None, config_path=None,
                      gmail_settings=None, gmail_factory=None):
    """Feasibility, alternatives, approval route, notifications and decision history for one decision."""
    st.html(CSS)
    section(st, 'Intelligence Operations', 'Feasibility, Budget & Approval Route',
            'Whether each proposed intervention can realistically be implemented, what it needs, and who must '
            'approve it. Every value is labelled by where it comes from.')
    render_controls(st, store, data, config_path, gmail_settings, gmail_factory)
    if not decision_actions:
        st.info('No proposed actions for this decision yet.')
        return
    assessments = store.latest_assessments()
    refs = store.case_refs()
    counts = {}
    for action in decision_actions:
        label = display_status(action)
        counts[label] = counts.get(label, 0) + 1
        assessment = assessments.get(action['action_id'])
        if action['review_status'] in REVIEWABLE and assessment and assessment['approval']['route'] == fz.ASSESS:
            counts['Need more information'] = counts.get('Need more information', 0) + 1
    st.html('<div class="dc-meta-row">' + ''.join(
        f'<div class="dc-status-box"><span class="dc-status-label">{ESC(k)}</span>{status_badge(str(v))}</div>'
        for k, v in sorted(counts.items())) + '</div>')
    options = {a['action_id']: a for a in sorted(decision_actions, key=lambda a: a['sequence'])}
    if selected_case and st.session_state.get('op_case_opened') != selected_case:
        # An email link opens its case once; afterwards the manager can choose freely.
        wanted = store.action_id_for_case(selected_case)
        if wanted in options:
            st.session_state['op_action'] = wanted
            if options[wanted]['review_status'] in REVIEWABLE:
                st.session_state['dc_review_action'] = wanted
        st.session_state['op_case_opened'] = selected_case
    if st.session_state.get('op_action') not in options:
        st.session_state.pop('op_action', None)
    action_id = st.selectbox('Action', list(options), key='op_action',
                             format_func=lambda i: f"{refs.get(i, 'not assessed')} · {display_status(options[i])} · "
                                                   f"{options[i]['final_title']}")
    action = options[action_id]
    assessment = assessments.get(action_id)
    if not assessment:
        st.info('This action has not been assessed yet. Use “Assess feasibility and route approvals” above.')
        return
    feas = assessment['feasibility']
    budget = assessment['budget']
    f_colour, f_background = FEASIBILITY_STYLE[feas['status']]
    route = assessment['approval']['label']
    st.html(_cards([
        ('Case', refs.get(action_id, '—'), display_status(action), '#', '#2457A7', '#E8F0FF'),
        ('Estimated cost', fz.money(budget['estimated_cost']['value']),
         PROVENANCE_STYLE[budget['estimated_cost']['provenance']][0], '$', '#8668CF', '#F1EAFF'),
        ('Remaining budget', fz.money(budget['remaining_before']),
         PROVENANCE_STYLE[budget['available_budget']['provenance']][0], '▣', '#E6B445', '#FFF5DB'),
        ('Feasibility', feas['label'], route, '✓', f_colour, f_background),
    ]))
    st.html('<div class="op-legend">Labels: ' + ' '.join(provenance_badge(k) for k in PROVENANCE_STYLE) + '</div>')
    rows = [[f'<span class="op-num">{item["n"]}</span>', f'<strong>{ESC(item["title"])}</strong>', ESC(item['text']),
             provenance_badge(item['provenance'])] for item in assessment['explanation']]
    st.html(_table(['#', 'Item', 'Detail', 'Source'], rows))
    if assessment['missing_information']:
        st.html('<div class="dc-note"><strong>Missing information - automatic approval is not possible until it is '
                'supplied:</strong><br>' + '<br>'.join('• ' + ESC(m) for m in assessment['missing_information'])
                + '</div>')
    render_alternative(st, assessment)
    st.html('<div class="dc-label">Approval policy checks</div>' + ''.join(
        f'<div class="dc-check {"dc-check-yes" if r["passed"] else "dc-check-no"}"><span class="dc-check-icon">'
        f'{"✓" if r["passed"] else ("?" if r["passed"] is None else "✕")}</span>{ESC(r["rule"])} — '
        f'<span style="color:#657891;">{ESC(r["evidence"])}</span></div>' for r in assessment['approval']['rules']))
    st.html(f'<div class="dc-explanation"><span class="dc-explanation-tag">Approval route · {ESC(route)}</span><br>'
            f'{ESC(assessment["approval"]["recommendation"])}<br>'
            + ''.join(f'• {ESC(r)}<br>' for r in assessment['approval']['reasons']) + '</div>')
    render_notifications(st, store, action_id)
    render_history(st, store, action_id)


def render_alternative(st, assessment):
    alternative = assessment.get('alternative') or {}
    if alternative.get('status') != 'FOUND':
        if alternative.get('searched'):
            st.html('<div class="dc-note"><strong>Budget shortfall - no suitable alternative.</strong> '
                    'The case needs a manager decision.<br>' + '<br>'.join('• ' + ESC(r) for r in alternative['reasons'])
                    + '</div>')
        return
    original, other = assessment, alternative['evaluation']

    def facilities(result):
        f = result['facilities']
        return ESC('None required' if f['status'] == 'NOT_REQUIRED' else f['status'].replace('_', ' ').title())

    rows = [
        ['Intervention', 'Original recommendation', ESC(alternative['title'])],
        ['Estimated cost', fz.money(alternative['original_cost']), fz.money(alternative['estimated_cost']['value'])],
        ['Available budget', fz.money(alternative['available_budget']), fz.money(alternative['available_budget'])],
        ['Budget shortage', fz.money(alternative['shortfall']), fz.money(other['budget']['shortfall'] or 0)],
        ['Facilities', facilities(original), facilities(other)],
        ['Staff time', f"{original['resources']['required_staff_days']['value'] or 0:g} days",
         f"{other['resources']['required_staff_days']['value'] or 0:g} days"],
        ['Feasibility', ESC(original['feasibility']['label']), ESC(other['feasibility']['label'])],
        ['Expected outcome', ESC(assessment.get('expected_outcome') or 'See explanation item 16'),
         ESC(alternative.get('expected_outcome') or 'Not stated')],
        ['Effectiveness', '—', ESC(alternative.get('effectiveness_note') or 'Not stated')],
        ['Limitations', '—', ESC('; '.join(alternative.get('limitations') or []) or 'None stated')],
    ]
    st.html('<div class="dc-label">Original vs alternative (budget shortfall)</div>'
            + _table(['', 'Original', 'Alternative ' + provenance_badge(fz.CONFIGURED)], rows)
            + '<div class="dc-note">The alternative passed the same budget, facility and resource checks. It is never '
              'approved automatically; to adopt it choose <strong>Modify</strong> below (or reply “MODIFY - CASE - '
              'Use the alternative” by email).</div>')


def render_notifications(st, store, action_id):
    notes = store.notifications(action_id=action_id)
    if not notes:
        return
    rows = [[ESC(n['kind'].replace('_', ' ').title()), ESC(n['recipient']), ESC(n['status'].title()),
             ESC((n['sent_at_utc'] or n['created_at_utc'])[:16].replace('T', ' ') + ' UTC'), ESC(n['error'] or '')]
            for n in notes]
    st.html('<div class="dc-label">Email notifications</div>' + _table(['Email', 'To', 'Status', 'When', 'Note'], rows))


def render_history(st, store, action_id):
    events = store.decision_history(action_id=action_id)
    if not events:
        return
    rows = []
    for e in events:
        change = ''
        if e.get('changes'):
            change = '; '.join(f'{k}: {v[0][:60]} → {v[1][:60]}' if isinstance(v, list) and len(v) == 2 else f'{k}: {v}'
                               for k, v in e['changes'].items())
        rows.append([ESC(e['occurred_at_utc'][:16].replace('T', ' ') + ' UTC'),
                     ESC(e['event'].replace('_', ' ').title()),
                     ESC(f"{e['decision_type'].title()} · {e['channel']}"), ESC(e['actor_name']),
                     ESC(f"{e['previous_review_status']} → {e['new_review_status']}"
                         + (f" / {e['previous_status'] or '—'} → {e['new_status']}" if e['new_status'] else '')),
                     ESC(e['reason'][:300]) + (f'<br><em>{ESC(change)}</em>' if change else '')])
    st.html('<div class="dc-label">Decision history</div>'
            + _table(['When', 'Decision', 'Type', 'By', 'Status change', 'Reason / changes'], rows))


def alternative_for_modify(store, action_id):
    """Title and description of a found alternative, to prefill a Modify decision."""
    assessment = store.latest_assessment(action_id) or {}
    alternative = assessment.get('alternative') or {}
    if alternative.get('status') != 'FOUND':
        return None
    return alternative['title'], (alternative.get('description') or alternative['title'])


def pending_count(store):
    return sum(1 for a in store.list_actions() if a['review_status'] in REVIEWABLE)
