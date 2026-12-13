"""HTML building blocks for the approval interface (no Streamlit dependency).

Every function takes real records from ActionStore and returns escaped HTML on a
single line, so it can be rendered with st.markdown(..., unsafe_allow_html=True)
in this app or in a Stage 6 page. All text from the database is escaped.
"""
from __future__ import annotations

from html import escape

from action_agent import timefmt

RISK_LABELS = {'HIGH': 'HIGH', 'MEDIUM': 'MEDIUM', 'LOW': 'LOW', 'UNASSESSED': 'UNASSESSED'}
REVIEW_LABELS = {'PENDING_REVIEW': ('Awaiting review', 's-wait'), 'APPROVED': ('Approved', 's-ok'),
                 'APPROVED_MODIFIED': ('Approved with changes', 's-mod'), 'REJECTED': ('Rejected', 's-rej'),
                 'DEFERRED': ('Deferred', 's-def')}
STATUS_LABELS = {'PENDING': ('Not started', 's-wait'), 'IN_PROGRESS': ('In progress', 's-prog'),
                 'COMPLETED': ('Completed', 's-ok'), 'BLOCKED': ('Blocked', 's-block'),
                 'CANCELLED': ('Cancelled', 's-can')}
DECISION_LABELS = {'ESCALATE_FOR_REVIEW': 'Escalate for review', 'INVESTIGATE': 'Investigate', 'MONITOR': 'Monitor',
                   'REFRESH_EVIDENCE': 'Refresh evidence', 'REVIEW_EVIDENCE': 'Review evidence',
                   'NONE': 'No decision recorded'}
ROLE_LABELS = {'viewer': 'Viewer', 'operational_manager': 'Operational manager', 'tactical_manager': 'Tactical manager',
               'strategic_manager': 'Strategic manager'}
EVENT_LABELS = {'APPROVE': ('Approved', 's-ok'), 'MODIFY': ('Approved with changes', 's-mod'),
                'REJECT': ('Rejected', 's-rej'), 'DEFER': ('Deferred', 's-def'),
                'DECISION_ESCALATION': ('Escalation proposed', 's-block'),
                'REVIEW_OVERDUE': ('Review overdue', 's-block'), 'ACTION_BLOCKED': ('Escalation recorded', 's-block')}
ICONS = {
    'list': '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"></path>',
    'inbox': '<path d="M22 12h-6l-2 3h-4l-2-3H2"></path><path d="M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z"></path>',
    'alert': '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"></path><path d="M12 9v4M12 17h.01"></path>',
    'check': '<circle cx="12" cy="12" r="9"></circle><path d="M8 12l3 3 5-6"></path>',
    'clock': '<circle cx="12" cy="12" r="9"></circle><path d="M12 7v5l3 3"></path>',
    'arrow': '<path d="M5 12h14M13 6l6 6-6 6"></path>',
    'done': '<path d="M9 11l3 3L22 4"></path><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path>',
    'block': '<circle cx="12" cy="12" r="9"></circle><path d="M5.6 5.6l12.8 12.8"></path>',
}


def e(value):
    return escape('' if value is None else str(value))


def icon(name, size=20):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def risk_badge(risk):
    risk = risk if risk in RISK_LABELS else 'UNASSESSED'
    return f'<span class="cs-badge r-{risk}"><span class="cs-dot"></span>{RISK_LABELS[risk]}</span>'


def review_badge(review_status, deferred_until=None):
    label, cls = REVIEW_LABELS.get(review_status, (review_status, 's-wait'))
    if review_status == 'DEFERRED' and deferred_until:
        label = f'Deferred to {timefmt.day_label(deferred_until)}'
    return f'<span class="cs-badge {cls}">{e(label)}</span>'


def status_badge(status):
    if not status:
        return '<span class="cs-badge s-wait">Awaiting decision</span>'
    label, cls = STATUS_LABELS.get(status, (status, 's-wait'))
    return f'<span class="cs-badge {cls}">{e(label)}</span>'


def priority_chip(band, score=None):
    text = band if score is None else f'{band} · {score:g}'
    return f'<span class="cs-pri">{e(text)}</span>'


def initials(name):
    parts = [p for p in str(name).replace('.', ' ').split() if p]
    if not parts:
        return '?'
    return (parts[0][:2] if len(parts) == 1 else parts[0][0] + parts[-1][0]).upper()


def avatar(name, color, small=False):
    if name in (None, 'system', 'CitySignal'):
        return f'<span class="cs-avatar{" sm" if small else ""} cs-sys" aria-label="System">SYS</span>'
    return (f'<span class="cs-avatar{" sm" if small else ""}" style="background: {e(color or "#E3E9F4")}" '
            f'aria-hidden="true">{e(initials(name))}</span>')


def person(name, colors, role=None, small=True):
    if not name:
        return '<span class="cs-sub">—</span>'
    role_text = f' <span class="cs-sub">· {e(ROLE_LABELS.get(role, role))}</span>' if role else ''
    return f'<span class="cs-person">{avatar(name, colors.get(name), small)}{e(name)}</span>{role_text}'


# ------------------------------------------------------------------ top bar and KPIs
def topbar(reviewer, colors):
    who = ''
    if reviewer:
        who = (f'<div class="cs-row" style="margin-left:auto">{avatar(reviewer["name"], reviewer.get("color"))}'
               f'<div><div style="font-weight:600;color:#FFFFFF;line-height:1.2">{e(reviewer["name"])}</div>'
               f'<div class="cs-brandsub">{e(ROLE_LABELS.get(reviewer["role"], reviewer["role"]))}'
               f'{" · Administrator" if reviewer.get("is_admin") else ""}</div></div></div>')
    else:
        who = '<div class="cs-brandsub" style="margin-left:auto">Not signed in</div>'
    return (f'<div class="cs-topbar"><div class="cs-mark" aria-hidden="true">CS</div><div><div class="cs-brand">'
            f'CitySignal</div><div class="cs-brandsub">Urban intelligence · decision support</div></div>{who}</div>')


def kpi_values(summary):
    """The eight headline indicators, computed only from tracker records."""
    s = summary
    next_due = timefmt.day_label(s.get('next_review_due')) if s.get('next_review_due') else None
    return [
        {'key': 'total', 'label': 'Total proposed actions', 'value': s['total_actions'], 'tone': 't-navy',
         'icon': 'list', 'context': f'From {s.get("decisions", 0)} published Phase 5 decisions'},
        {'key': 'awaiting', 'label': 'Awaiting review', 'value': s['pending_review'], 'tone': 't-amber',
         'icon': 'inbox', 'context': (f'Includes {s.get("deferred", 0)} deferred' +
                                      (f' · next deadline {next_due}' if next_due else ''))},
        {'key': 'high', 'label': 'HIGH-risk actions', 'value': s.get('high_risk_open', 0), 'tone': 't-red',
         'icon': 'alert', 'context': f'{s["pending_high_risk"]} awaiting strategic-manager review'},
        {'key': 'approved', 'label': 'Approved actions', 'value': s['approved'], 'tone': 't-green', 'icon': 'check',
         'context': f'Includes {s.get("approved_modified", 0)} with changes · {s["rejected"]} rejected'},
        {'key': 'overdue', 'label': 'Overdue reviews', 'value': s['overdue_reviews'],
         'tone': 't-amber' if s['overdue_reviews'] else 't-grey', 'icon': 'clock',
         'context': 'Past their review deadline' if s['overdue_reviews'] else 'No review past its deadline'},
        {'key': 'in_progress', 'label': 'Actions in progress', 'value': s['in_progress'], 'tone': 't-navy',
         'icon': 'arrow', 'context': f'{s.get("not_started", 0)} approved, not started'},
        {'key': 'completed', 'label': 'Completed actions', 'value': s['completed'], 'tone': 't-green', 'icon': 'done',
         'context': f'{s.get("cancelled", 0)} cancelled'},
        {'key': 'blocked', 'label': 'Blocked actions', 'value': s['blocked'], 'tone': 't-red', 'icon': 'block',
         'context': 'Escalation recorded for each' if s['blocked'] else 'Nothing blocked'},
    ]


def kpi_cards(summary):
    cards = ''.join(
        f'<div class="cs-kpi"><div class="cs-kpitop"><span class="cs-kicon {k["tone"]}">{icon(k["icon"])}</span>'
        f'<span class="cs-klabel">{e(k["label"])}</span></div><div class="cs-kvalue">{k["value"]}</div>'
        f'<div class="cs-kctx">{e(k["context"])}</div></div>' for k in kpi_values(summary))
    return f'<section class="cs-kpis" aria-label="Key indicators">{cards}</section>'


def risk_mix(summary):
    high, med, low = summary['pending_high_risk'], summary.get('pending_medium', 0), summary.get('pending_low', 0)
    total = high + med + low
    if not total:
        return '<div class="cs-card"><b>Risk mix · awaiting review</b><p class="cs-note">No actions await review.</p></div>'
    bar = ''.join(f'<div style="width:{v / total * 100:.1f}%;background:var({c})"></div>'
                  for v, c in ((high, '--hTx'), (med, '--mTx'), (low, '--lTx')) if v)
    return (f'<div class="cs-card"><div class="cs-eyebrow">Risk mix · awaiting review</div>'
            f'<div class="cs-riskbar" role="img" aria-label="{high} HIGH, {med} MEDIUM, {low} LOW">{bar}</div>'
            f'<div class="cs-row">{risk_badge("HIGH")}<span>{high}</span>{risk_badge("MEDIUM")}<span>{med}</span>'
            f'{risk_badge("LOW")}<span>{low}</span></div>'
            f'<p class="cs-note">Risk comes unchanged from the Decision Agent; priority (P1–P4) is the Action Agent\'s '
            f'urgency ranking.</p></div>')


# ------------------------------------------------------------------ queue and tracker tables
def queue_table(rows, colors):
    if not rows:
        return '<p class="cs-note">No actions match these filters.</p>'
    body = ''.join(
        f'<tr><td><div class="cs-atitle">{e(a["final_title"])}</div><div class="cs-ascope">{e(a["scope_label"])}'
        f' · <span class="cs-mono">{e(a["action_id"])}</span></div></td><td>{risk_badge(a["risk_level"])}</td>'
        f'<td>{e(DECISION_LABELS.get(a["decision"], a["decision"]))}</td><td>{priority_chip(a["priority_band"])}</td>'
        f'<td>{e(ROLE_LABELS.get(a["required_role"], a["required_role"]))}</td>'
        f'<td>{e(timefmt.deadline(a["review_due_date"]))}</td>'
        f'<td>{review_badge(a["review_status"])}</td></tr>' for a in rows)
    return (f'<div class="cs-tablebox"><table class="cs-t" style="min-width:980px"><thead><tr>'
            f'<th scope="col">Action</th><th scope="col">Risk</th><th scope="col">Decision</th>'
            f'<th scope="col">Priority</th><th scope="col">Approver</th><th scope="col">Review by</th>'
            f'<th scope="col">Status</th></tr></thead><tbody>{body}</tbody></table></div>')


def tracker_table(rows, colors):
    if not rows:
        return '<p class="cs-note">No actions in this view.</p>'
    body = ''.join(
        f'<tr><td><div class="cs-atitle">{e(a["final_title"])}</div><div class="cs-ascope">{e(a["scope_label"])}</div>'
        f'<div style="margin-top:6px">{review_badge(a["review_status"])}</div></td>'
        f'<td>{risk_badge(a["risk_level"])}</td><td>{status_badge(a["implementation_status"])}</td>'
        f'<td>{person(a["last_reviewed_by"], colors)}<div class="cs-time">'
        f'{e(timefmt.timestamp(a["last_reviewed_at_utc"]))}</div></td>'
        f'<td>{e(a["owner"] or "Not yet assigned")}</td>'
        f'<td>{e(timefmt.deadline(a["due_date"]) if a.get("due_date") else "—")}</td></tr>' for a in rows)
    return (f'<div class="cs-tablebox"><table class="cs-t" style="min-width:980px"><thead><tr>'
            f'<th scope="col">Action</th><th scope="col">Risk</th><th scope="col">Progress</th>'
            f'<th scope="col">Decided by</th><th scope="col">Owner</th><th scope="col">Due</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


# ------------------------------------------------------------------ action detail
def _list(items):
    return '<ul>' + ''.join(f'<li>{e(i)}</li>' for i in items) + '</ul>' if items else '<p class="cs-note">None recorded.</p>'


def action_header(action):
    return (f'<div class="cs-row" style="margin:4px 0 6px">{risk_badge(action["risk_level"])}'
            f'<span class="cs-badge s-neutral">Decision: {e(DECISION_LABELS.get(action["decision"], action["decision"]))}</span>'
            f'{priority_chip(action["priority_band"], action["priority_score"])}{review_badge(action["review_status"], action.get("deferred_until"))}'
            f'{status_badge(action["status"]) if action.get("status") else ""}'
            f'<span class="cs-badge s-neutral">Approver: {e(ROLE_LABELS.get(action["required_role"]))}</span></div>'
            f'<div class="cs-mono">Action {e(action["action_id"])} · Decision {e(action.get("decision_id") or "none")} · '
            f'Problem {e(action["problem_id"])} · Phase 5 run {e(action["phase5_run_id"])}</div>')


def executive_summary(detail):
    return (f'<div class="cs-card cs-summary"><div class="cs-eyebrow">Executive summary</div>'
            f'<p style="font-size:16px;margin:0">{e(detail["executive_summary"])}</p></div>')


def detected_problem(detail):
    p = detail['problem']
    facts = [('Problem category', p['category']), ('Service and agency', p['service']), ('Geographic scope', p['scope']),
             ('Reporting period', p['reporting_period'] + (f'; signal month {p["signal_months"]}' if p.get('signal_months') else '')),
             ('Observed change', p['observed_change']), ('Decision classification', p['classification'])]
    dl = ''.join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k, v in facts)
    ai = ''
    if p.get('ai_reasoning'):
        ai = (f'<div class="cs-box ai"><span class="cs-tag ai">AI reasoning · unverified</span>'
              f'<p style="margin:0">“{e(p["ai_reasoning"])}”</p>{_list(p.get("ai_uncertainties") or [])}'
              f'<p class="cs-note">Decision Agent output. Not evidence; shown for context only.</p></div>')
    observed = (f'<div class="cs-box"><span class="cs-tag ok">Observed · verified by Phase 4</span>'
                f'<p style="margin:0">{e(p.get("verified_summary") or "—")}</p></div>')
    return (f'<div class="cs-card"><h3 style="margin:0">Detected problem</h3><dl class="cs-facts">{dl}</dl>'
            f'<div class="cs-grid2" style="margin-top:14px">{observed}{ai}</div></div>')


def _num(text):
    try:
        return float(str(text).replace(',', '').replace('+', '').replace('−', '-'))
    except ValueError:
        return None


def evidence_chart(record):
    cols = record['columns']
    if 'Expected level' not in cols or 'Observed requests' not in cols:
        return ''
    oi, ei = cols.index('Observed requests'), cols.index('Expected level')
    pairs = [(r[0], _num(r[oi]), _num(r[ei])) for r in record['rows']]
    if any(o is None or x is None for _, o, x in pairs):
        return ''
    top = max(max(o, x) for _, o, x in pairs) or 1
    groups = ''.join(f'<div class="cs-grp"><div class="cs-bars"><div class="cs-b cs-bo" style="height:{o / top * 130:.0f}px">'
                     f'</div><div class="cs-b cs-be" style="height:{x / top * 130:.0f}px"></div></div>{e(m.split()[0][:3])}</div>'
                     for m, o, x in pairs)
    label = '; '.join(f'{m}: observed {o:,.0f}, expected {x:,.0f}' for m, o, x in pairs)
    return (f'<div class="cs-chart" role="img" aria-label="{e(label)}">{groups}</div><div class="cs-row cs-sub">'
            f'<span><span class="cs-sq cs-bo"></span>Observed</span><span><span class="cs-sq cs-be"></span>'
            f'Expected level (derived)</span></div>')


def evidence_table(record):
    head = ''.join(f'<th scope="col">{e(c)}</th>' for c in record['columns'])
    highlight = set(record.get('highlight') or [])
    hl = ' class="hl"'
    rows = ''.join('<tr' + (hl if i in highlight else '') + '>'
                   + ''.join(f'<td>{e(v)}</td>' for v in r) + '</tr>' for i, r in enumerate(record['rows']))
    foot = ''
    if record.get('footer'):
        foot = '<tfoot><tr>' + ''.join(f'<td>{e(v)}</td>' for v in record['footer']) + '</tr></tfoot>'
    return (f'<div class="cs-tablebox"><table class="cs-t num" style="min-width:600px"><thead><tr>{head}</tr></thead>'
            f'<tbody>{rows}</tbody>{foot}</table></div>')


def evidence_record(record):
    """One evidence item: what was measured, values, period, source, derivations and relevance."""
    tag = ('<span class="cs-tag ok">Cited by the Decision Agent</span>' if record['cited'] else
           '<span class="cs-tag int">Case evidence · not cited</span>')
    meta = (f'<div class="cs-evmeta"><span><b>Evidence</b> <span class="cs-mono">{e(record["evidence_id"])}</span></span>'
            f'<span><b>Source</b> {e(record["source"])}</span><span><b>Unit</b> {e(record["unit"])}</span>'
            f'<span><b>Period</b> {e(record["period"])}</span></div>')
    notes = ''.join(f'<p class="cs-note">{e(n)}</p>' for n in record.get('notes') or [])
    why = f'<p class="cs-why"><b>Why it matters:</b> {e(record["relevance"])}</p>' if record.get('relevance') else ''
    return f'{tag}{meta}{evidence_chart(record)}{evidence_table(record)}{notes}{why}'


def interpretation(detail):
    i = detail['interpretation']
    boxes = [('ok', 'Confirmed observations', i['observed']), ('int', 'Reasonable interpretation', i['interpretation']),
             ('ai', 'Not verified', i['unverified']), ('miss', 'Not available in CitySignal', i['missing'])]
    inner = ''.join(f'<div class="cs-box"><span class="cs-tag {c}">{t}</span>{_list(items)}</div>'
                    for c, t, items in boxes)
    return f'<div class="cs-card"><h3 style="margin:0 0 10px">What the evidence shows</h3><div class="cs-grid2">{inner}</div></div>'


def _rule_label(rule):
    """'decision:INVESTIGATE' -> 'Decision: investigate' (priority points, not risk)."""
    name, _, value = str(rule).partition(':')
    name = name.replace('_', ' ').capitalize()
    return f'{name}: {value.replace("_", " ").lower()}' if value else name


def why_recommended(detail):
    paras = ''.join(f'<p style="margin:0 0 8px">{e(p)}</p>' for p in detail['why_recommended'])
    chips = ''.join(f'<span class="cs-badge s-wait">{e(_rule_label(c["rule"]))} +{c["points"]:g}</span>'
                    for c in detail.get('priority_components') or [])
    return (f'<div class="cs-card"><h3 style="margin:0 0 8px">Why this action is recommended</h3>{paras}'
            f'<div class="cs-row" aria-label="Priority breakdown">{chips}</div></div>')


def steps(detail):
    items = ''.join(f'<li style="margin-bottom:8px">{e(s)}</li>' for s in detail['steps'])
    outcome = _list(detail['expected_outcome'])
    return (f'<div class="cs-card"><h3 style="margin:0 0 8px">Recommended operational steps</h3>'
            f'<ol style="margin:0;padding-left:22px">{items}</ol></div>'
            f'<div class="cs-card"><h3 style="margin:0 0 8px">Expected outcome</h3>{outcome}</div>')


def success(detail):
    rows = ''.join(f'<tr><td><b>{e(c["measure"])}</b></td><td>{e(c["how"])}</td><td>{e(c["target"])}</td>'
                   f'<td>{e(timefmt.deadline(c["by"]))}</td><td>{e(c["evidence"])}</td></tr>'
                   for c in detail['success_criteria'])
    note = f'<p class="cs-note">{e(detail["success_note"])}</p>' if detail.get('success_note') else ''
    return (f'<div class="cs-card"><h3 style="margin:0 0 8px">How success is measured</h3><div class="cs-tablebox">'
            f'<table class="cs-t" style="min-width:820px"><thead><tr><th scope="col">Measure</th><th scope="col">How</th>'
            f'<th scope="col">Expected result</th><th scope="col">By</th><th scope="col">Evidence of completion</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div>{note}</div>')


def limitations(detail):
    return (f'<div class="cs-card"><h3 style="margin:0 0 8px">Limitations and uncertainty</h3>'
            f'{_list(detail["limitations"])}</div>')


def follow_up(detail):
    f = detail['follow_up']
    facts = [('Responsible department', f['responsible']), ('Approver role', f['approver_role']),
             ('Review deadline', timefmt.deadline(f['review_by'])), ('Suggested due date', timefmt.deadline(f['due'])),
             ('Re-check date', timefmt.deadline(f['recheck'])), ('Required documentation', f['documentation']),
             ('Escalation conditions', f['escalation'])]
    dl = ''.join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k, v in facts)
    return f'<div class="cs-card"><h3 style="margin:0">Proposed follow-up</h3><dl class="cs-facts">{dl}</dl></div>'


def locked_notice(action, reviewer):
    who = (f'{e(reviewer["name"])} ({e(ROLE_LABELS.get(reviewer["role"]))})' if reviewer else 'You are not signed in')
    return (f'<div class="cs-locked">{risk_badge(action["risk_level"])}<p style="margin:8px 0 0">This action needs a '
            f'<b>{e(ROLE_LABELS.get(action["required_role"]))}</b>. {who} can read it, but Approve, Modify, Reject and '
            f'Defer are not available. The rule is enforced by the tracking database as well as this screen.</p></div>')


def compare_versions(action, colors):
    if (action['final_title'], action['final_description']) == (action['title'], action['description']):
        return ''
    return (f'<div class="cs-compare"><div class="cs-ver"><div class="cs-eyebrow">Original proposal · Action Agent</div>'
            f'<b>{e(action["title"])}</b><p class="cs-note">{e(action["description"])}</p></div>'
            f'<div class="cs-ver final"><div class="cs-eyebrow">Final approved version · {e(action.get("last_reviewed_by"))}</div>'
            f'<b>{e(action["final_title"])}</b><p class="cs-note">{e(action["final_description"])}</p></div></div>')


# ------------------------------------------------------------------ audit timeline
def timeline(events, colors, roles=None, titles=None):
    if not events:
        return '<p class="cs-note">No events recorded yet.</p>'
    titles = titles or {}
    items = []
    for ev in events:
        actor = ev.get('actor_name')
        if ev['event_type'] == 'STATUS':
            label, cls = STATUS_LABELS.get(ev['to_state'], (ev['to_state'], 's-wait'))
        else:
            label, cls = EVENT_LABELS.get(ev['event'], (ev['event'], 's-wait'))
        role = ROLE_LABELS.get(ev.get('actor_role'), ev.get('actor_role') or '')
        zones = timefmt.both(ev['occurred_at_utc']) or {}
        comment = f'<div class="cs-note">“{e(ev["comment"])}”</div>' if ev.get('comment') else ''
        what = titles.get(ev['action_id'], ev['action_id'])
        items.append(
            f'<li><div class="cs-time">{e(zones.get("Dubai", ""))}<br>{e(zones.get("New York", ""))}</div>'
            f'{avatar(actor if ev["event_type"] != "ESCALATION" else "system", colors.get(actor), small=True)}'
            f'<div><div class="cs-evline"><b>{e(actor if ev["event_type"] != "ESCALATION" else "CitySignal")}</b>'
            f'<span class="cs-sub">{e(role)}</span><span class="cs-badge {cls}">{e(label)}</span></div>'
            f'<div>{e(what)}</div>{comment}</div></li>')
    return '<ol class="cs-tl">' + ''.join(items) + '</ol>'
