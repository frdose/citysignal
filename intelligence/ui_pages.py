"""Streamlit pages for the Early Warning System, the What-If Scenario Simulator and the AI City Analyst.

Each page is a function taking (st, store, reviewer) like the approval pages, so the main CitySignal app can
embed them. The pages only read data; none of them can approve, change or execute anything. CitySignal covers
New York City only. v4 additions (signal history, sensitivity, saved scenarios, analyst references and the
Impact tracking and Executive report tabs) live in intelligence/ui_insights.py.
"""
from __future__ import annotations

import csv
import io
import json

from action_agent import timefmt
from action_agent import ui_components as ui
from intelligence import analyst as an
from intelligence import charts
from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import scenario as sc
from intelligence import ui_insights as ux
from intelligence.fmt import f_dec, f_int, f_pct, f_signed, join, pct_change

e = ui.e

CSS = charts.CSS + """
.cs-attn { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700; padding: 3px 10px;
  border-radius: 999px; white-space: nowrap; }
.cs-attn.investigate { background: var(--navyBtn); color: #FFFFFF; }
.cs-attn.monitor { background: transparent; color: var(--heading); border: 1.5px solid var(--navyBar); }
.cs-attn.note { background: var(--surface2); color: var(--muted); border: 1px solid var(--border); }
.cs-tier { display: inline-flex; font-size: 12px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase;
  padding: 2px 8px; border-radius: 6px; }
.cs-tier.confirmed_observation { background: var(--nBg); color: var(--nTx); }
.cs-tier.statistical_pattern { background: var(--dBg); color: var(--dTx); }
.cs-tier.potential_emerging_problem { background: var(--accent); color: #1B1F27; }
.cs-sim { display: inline-flex; font-size: 12px; font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
  padding: 3px 9px; border-radius: 6px; background: var(--accent); color: #1B1F27; }
.cs-minis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 6px 0 14px; }
.cs-mini { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
.cs-mini .v { font-size: 26px; font-weight: 700; color: var(--heading); line-height: 1.15; }
.cs-mini .l { font-size: 14px; color: var(--muted); margin-top: 2px; }
.cs-mini .c { font-size: 13px; color: var(--muted); margin-top: 6px; }
.cs-unavail { border: 1.5px dashed var(--border); border-radius: 12px; padding: 18px 20px; background: var(--surface); }
.cs-answer { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; }
.cs-src { font-size: 13px; color: var(--muted); }
.cs-src code { font-size: 12px; }
""" + ux.CSS


def html(st, markup):
    st.markdown(markup, unsafe_allow_html=True)


def table(spec, min_width=640, highlight=None):
    if not spec or not spec.get('rows'):
        return ''
    head = ''.join(f'<th scope="col">{e(c)}</th>' for c in spec['columns'])
    body = ''.join('<tr' + (' class="hl"' if highlight is not None and i == highlight else '') + '>'
                   + ''.join(f'<td>{e(v)}</td>' for v in r) + '</tr>' for i, r in enumerate(spec['rows']))
    notes = ''.join(f'<p class="cs-note">{e(n)}</p>' for n in spec.get('notes', []))
    return (f'<div class="cs-tablebox"><table class="cs-t" style="min-width:{min_width}px"><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>{notes}')


def bullets(items):
    return '<ul>' + ''.join(f'<li>{e(i)}</li>' for i in items) + '</ul>' if items else ''


def minis(items):
    return '<div class="cs-minis">' + ''.join(
        f'<div class="cs-mini"><div class="v">{e(v)}</div><div class="l">{e(l)}</div>'
        + (f'<div class="c">{e(c)}</div>' if c else '') + '</div>' for v, l, c in items) + '</div>'


def sources(items):
    if not items:
        return ''
    seen, rows = set(), []
    for s in items:
        key = (s.get('label'), s.get('path'), s.get('locator'))
        if key in seen:
            continue
        seen.add(key)
        rows.append(f'<li>{e(s.get("label"))}: <code>{e(s.get("path"))}</code>'
                    + (f' · {e(s.get("locator"))}' if s.get('locator') else '') + '</li>')
    return f'<div class="cs-src"><b>Sources</b><ul>{"".join(rows)}</ul></div>'


def city_choice(st):
    """CitySignal covers NYC only; the configured default city is used."""
    return cd.load_cities()['default_city']


def load_city_or_explain(st):
    return ux.load_city(st)


def data_note(city):
    partial = (f' {join(cd.month_label(m) for m in city.partial_months)} is incomplete and excluded.'
               if city.partial_months else '')
    return f'{city.name} · monthly data through {cd.month_label(city.latest_complete_month)}.{partial}'


# ====================================================================== Early Warning
def _attn(signal):
    return f'<span class="cs-attn {signal["attention"]}">{e(signal["attention_label"])}</span>'


def _tier(signal):
    return f'<span class="cs-tier {signal["tier"]}">{e(signal["tier_label"])}</span>'


def _coverage(signal):
    c = signal['decision_coverage']
    if c['covered']:
        return f'{c["decision"]} · {c["risk_level"]} risk'
    return 'Not covered'


# Optional: the main app sets this to its create_case(agency, service, borough, title, risk, evidence) so that
# "Investigate" can open a Problem Case from a signal.
CASE_OPENER = None
RESPONSE_HELP = {
    'INVESTIGATE': 'Assign someone to look into it now. You can also open a Problem Case from this signal.',
    'MONITOR': 'Keep watching; choose when to check the signal again.',
    'ESCALATE': 'Refer it to a strategic manager for a decision.',
    'DISMISS': 'Not a real problem (for example a data artefact). Signals marked Investigate need a tactical or '
               'strategic manager to dismiss.',
}


def ux_label(response):
    from action_agent.action_store import SIGNAL_RESPONSES
    return SIGNAL_RESPONSES.get(response, response)


def signal_table(rows, responses):
    """The early-warning table as plain values, for Streamlit's selectable table."""
    import pandas as pd
    from action_agent.action_store import SIGNAL_RESPONSES
    records = []
    for s in rows:
        r = responses.get(s['signal_id'])
        records.append({
            'Attention': s['attention_label'],
            'Signal': s['type_label'],
            'Scope': s['scope_label'] + (f' · {s["local_area"]}' if s['local_area'] else ''),
            'Magnitude': s['magnitude']['text'],
            'Evidence type': s['tier_label'],
            'Trajectory': s['trajectory_label'],
            'History': (s.get('history') or {}).get('label', 'History not built'),
            'Strength': s['evidence_strength'].capitalize(),
            'Period': s['period']['label'],
            'Phase 5 decision': _coverage(s),
            'Manager response': (f'{SIGNAL_RESPONSES.get(r["response"], r["response"])} · {r["reviewer_name"]}'
                                 if r else 'No response yet'),
        })
    return pd.DataFrame(records)


def _picked_rows(event):
    """Index of the row clicked in the table, or None (also when Streamlit is not drawing a real table)."""
    try:
        rows = event.selection.rows if hasattr(event, 'selection') else event['selection']['rows']
    except (AttributeError, KeyError, TypeError):
        return None
    return rows[0] if rows else None


def render_signal_response(st, store, s, reviewer):
    """What a manager does about a signal: investigate, monitor, escalate or dismiss, with a required comment."""
    if store is None or not hasattr(store, 'record_signal_response'):
        return None
    from datetime import date, timedelta
    from action_agent.action_store import SIGNAL_RESPONSES, ReviewError
    history = store.signal_responses(s['signal_id'])
    key = s['signal_id']
    html(st, '<div class="cs-card"><div class="cs-eyebrow">Manager response</div><h3 style="margin:2px 0 4px">'
             f'{e(s["type_label"])} · {e(s["scope_label"])}</h3><p class="cs-note" style="margin:0">'
             f'{e(s["what_changed"])}</p>'
             + (f'<p class="cs-note" style="margin:8px 0 0"><b>Latest:</b> {e(SIGNAL_RESPONSES[history[0]["response"]])} '
                f'by {e(history[0]["reviewer_name"])} ({e(ui.ROLE_LABELS.get(history[0]["reviewer_role"], ""))}) on '
                f'{e(timefmt.timestamp(history[0]["responded_at_utc"]))} — {e(history[0]["comment"])}'
                + (f' · Problem Case #{history[0]["problem_case_id"]}' if history[0].get('problem_case_id') else '')
                + '</p>' if history else '')
             + '</div>')
    message = st.session_state.pop('_ews_flash', None)
    if message:
        st.success(message)
    if reviewer is None or reviewer.get('role') == 'viewer':
        st.info('Managers can record a response to this signal. Viewers have read-only access.')
        return None
    choice = st.radio('Response', list(SIGNAL_RESPONSES), horizontal=True, key='ews_resp_' + key,
                      format_func=SIGNAL_RESPONSES.get)
    st.caption(RESPONSE_HELP[choice])
    fields, open_case = {}, False
    if choice == 'INVESTIGATE':
        c1, c2 = st.columns(2)
        fields['owner'] = c1.text_input('Who will investigate', key='ews_owner_' + key, placeholder='Name or unit')
        fields['due_date'] = c2.date_input('Due date', value=date.today() + timedelta(days=14), key='ews_due_' + key)
        if CASE_OPENER is not None:
            open_case = st.checkbox('Also open a Problem Case from this signal', value=True, key='ews_case_' + key)
    elif choice == 'MONITOR':
        fields['recheck_date'] = st.date_input('Check again on', value=date.today() + timedelta(days=30),
                                               key='ews_recheck_' + key)
    comment = st.text_area('Comment (required)', key='ews_comment_' + key,
                           placeholder='Why this response? It is kept in the audit trail.')
    if st.button('Record response', type='primary', key='ews_save_' + key):
        try:
            case_id = None
            if open_case:
                if not (fields.get('owner') or '').strip() or not (comment or '').strip():
                    raise ReviewError('Name who will investigate and add a comment first')
                case_id = CASE_OPENER(s.get('agency') or 'NYC311', cd.service_label(s.get('service')),
                                      s.get('area') or 'CITYWIDE', f'{s["type_label"]}: {s["scope_label"]}',
                                      'HIGH' if s.get('attention') == 'investigate' else 'MEDIUM',
                                      f'Early warning {s["signal_id"]} ({s["period"]["label"]}). {s["what_changed"]} '
                                      f'Magnitude: {s["magnitude"]["text"]}. Manager note: {comment.strip()}')
            store.record_signal_response(s, choice, reviewer['name'], comment, problem_case_id=case_id, **fields)
        except ReviewError as error:
            st.error('Not recorded: ' + str(error))
            return None
        st.session_state['_ews_flash'] = (f'{SIGNAL_RESPONSES[choice]} recorded for “{s["type_label"]} · '
                                          f'{s["scope_label"]}”' + (f' · Problem Case #{case_id} opened.' if case_id else '.'))
        st.rerun()
    if len(history) > 1:
        with st.expander(f'Earlier responses ({len(history) - 1})'):
            html(st, bullets([f'{timefmt.timestamp(h["responded_at_utc"])} · {SIGNAL_RESPONSES[h["response"]]} by '
                              f'{h["reviewer_name"]}: {h["comment"]}' for h in history[1:]]))
    return None


def early_warning_report(st, city_id):
    key = '_ews_' + city_id
    if key not in st.session_state:
        st.session_state[key] = ew.build_report(city_id)
    return st.session_state[key]


def render_early_warning(st, store=None, reviewer=None):
    st.title('Early warning')
    st.caption('Unusual patterns and potential emerging problems in the latest data. Signals are for monitoring and '
               'investigation; they do not change Phase 5 decisions, risk levels or approvals.')
    city = load_city_or_explain(st)
    if city is None:
        return None
    if st.button('Recalculate from the latest data', key='ews_refresh'):
        st.session_state.pop('_ews_' + city.city_id, None)
    report = early_warning_report(st, city.city_id)
    history, history_file = ux.load_history(st, city, report)
    signals = report['signals']
    counts = report['counts']
    window = report['data']['recent_window']
    html(st, f'<p class="cs-note">{e(data_note(city))} Stage 3 scan {e(report["data"]["stage3_run"])} · Phase 5 run '
             f'{e(report["data"]["phase5_run"])} · calculated {e(timefmt.timestamp(report["generated_at_utc"]))}.</p>')
    html(st, minis([(counts['investigate'], 'To investigate', 'Highest attention level'),
                    (counts['potential_emerging_problem'], 'Potential emerging problems', 'Several signals agree'),
                    (counts['statistical_pattern'], 'Unusual statistical patterns', 'Stage 3, |z| ≥ 2'),
                    (counts['confirmed_observation'], 'Confirmed observations', 'Counted directly'),
                    (counts['not_covered'], 'Not in a Phase 5 decision', 'New to the decision process')]))
    ux.render_history_controls(st, city, history, history_file)
    with st.expander('How to read these signals'):
        html(st, '<dl class="cs-facts">' + ''.join(f'<div><dt>{e(ew.TIERS[k])}</dt><dd>{e(v)}</dd></div>'
                                                   for k, v in ew.TIER_HELP.items())
             + '<div><dt>Unverified explanation</dt><dd>A possible reason suggested by an AI model or a person. Shown '
               'separately and never treated as evidence.</dd></div>'
             + '<div><dt>Attention level</dt><dd>Investigate, Monitor or Note. This ranks signals for follow-up; it is '
               'not the Decision Agent\'s risk level.</dd></div></dl>')
    c1, c2, c3 = st.columns(3)
    services = c1.multiselect('Service', city.services(), format_func=cd.service_label, key='ews_service')
    areas = c2.multiselect('Borough', city.areas(), format_func=cd.area_label, key='ews_area')
    attention = c3.multiselect('Attention', list(ew.ATTENTION), format_func=ew.ATTENTION.get, key='ews_attention')
    c4, c5, c6 = st.columns(3)
    tiers = c4.multiselect('Evidence type', list(ew.TIERS), format_func=ew.TIERS.get, key='ews_tier')
    types = c5.multiselect('Signal type', sorted({s['type'] for s in signals}),
                           format_func=lambda t: ew.TYPES[t], key='ews_type')
    uncovered = c6.checkbox('Only signals not in a Phase 5 decision', key='ews_uncovered')
    statuses = sorted({(s.get('history') or {}).get('label', 'History not built') for s in signals})
    lifecycle = st.multiselect('History', statuses, key='ews_history')
    responses = store.latest_signal_responses() if store is not None and hasattr(store, 'latest_signal_responses') \
        else {}
    rows = [s for s in signals if (not services or s['service'] in services) and (not areas or s['area'] in areas)
            and (not attention or s['attention'] in attention) and (not tiers or s['tier'] in tiers)
            and (not types or s['type'] in types) and (not uncovered or not s['decision_coverage']['covered'])
            and (not lifecycle or (s.get('history') or {}).get('label', 'History not built') in lifecycle)]
    if not rows:
        html(st, '<p class="cs-note">No signals match these filters.</p>')
        return None
    options = {s['signal_id']: s for s in rows}
    ids = list(options)
    html(st, f'<p class="cs-note">Showing {len(rows)} of {len(signals)} signals, most urgent first. '
             '<b>Click a row</b> to open the signal and record what you will do about it.</p>')
    event = st.dataframe(signal_table(rows, responses), key='ews_table', on_select='rerun',
                         selection_mode='single-row', hide_index=True, width='stretch',
                         height=min(36 * len(rows) + 40, 420))
    picked = _picked_rows(event)
    if picked is not None and st.session_state.get('_ews_table_pick') != picked:
        st.session_state['_ews_table_pick'] = picked     # a new click in the table opens that signal
        if 0 <= picked < len(ids):
            st.session_state['ews_signal'] = ids[picked]
    if st.session_state.get('ews_signal') not in options:
        st.session_state.pop('ews_signal', None)
    chosen = st.selectbox('Selected signal', ids, key='ews_signal',
                          format_func=lambda i: f'{options[i]["attention_label"]} · {options[i]["type_label"]} · '
                                                f'{options[i]["scope_label"]}'
                                                + (f' · {options[i]["local_area"]}' if options[i]['local_area'] else '')
                                                + (' · responded' if i in responses else ''))
    render_signal_response(st, store, options[chosen], reviewer)
    render_signal(st, options[chosen], {s['signal_id']: s for s in signals}, window)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=ew.CSV_FIELDS, extrasaction='ignore')
    writer.writeheader()
    for s in rows:
        c = s['decision_coverage']
        writer.writerow({**s, 'period_start': s['period']['start'], 'period_end': s['period']['end'],
                         'magnitude': s['magnitude']['text'], 'decision_covered': int(c['covered']),
                         'decision_id': c.get('decision_id'), 'decision': c.get('decision'),
                         'risk_level': c.get('risk_level')})
    st.download_button('Download these signals (CSV)', buffer.getvalue(), file_name='citysignal_early_warning.csv',
                       mime='text/csv', key='ews_download')
    return options[chosen]


def render_signal(st, s, all_signals, window):
    st.header(s['type_label'])
    html(st, f'<div class="cs-row" style="margin:4px 0 10px">{_attn(s)}{_tier(s)}'
             f'<span class="cs-badge s-neutral">Trajectory: {e(s["trajectory_label"])}</span>'
             f'<span class="cs-badge s-neutral">Evidence: {e(s["evidence_strength"])}</span>'
             f'<span class="cs-badge s-wait">{e(s["period"]["label"])}</span></div>'
             f'<div class="cs-mono">Signal {e(s["signal_id"])}</div>')
    left, right = st.columns([3, 1.5])
    with left:
        where = s['scope_label'] + (f' · {s["local_area"]}' if s['local_area'] else '')
        html(st, f'<div class="cs-card cs-summary"><div class="cs-eyebrow">What changed · {e(where)}</div>'
                 f'<p style="margin:0">{e(s["what_changed"])}</p><p class="cs-note"><b>Magnitude:</b> '
                 f'{e(s["magnitude"]["text"])}</p></div>')
        chart = charts.from_spec(s.get('chart'))
        if s.get('measurements') or chart:
            html(st, '<div class="cs-card"><h3 style="margin:0 0 8px">Actual values and baseline</h3>' + chart
                     + table(s.get('measurements')) + '</div>')
        if s['components']:
            parts = [all_signals[c] for c in s['components'] if c in all_signals]
            html(st, '<div class="cs-card"><h3 style="margin:0 0 8px">Component signals</h3>' + bullets(
                [f'{p["type_label"]} ({p["tier_label"].lower()}, {p["evidence_strength"]}): {p["what_changed"]}'
                 for p in parts]) + '</div>')
        html(st, f'<div class="cs-card"><h3 style="margin:0 0 8px">Why it deserves attention</h3><p style="margin:0">'
                 f'{e(s["why_it_matters"])}</p><h3 style="margin:16px 0 8px">Recommended monitoring or investigation</h3>'
                 f'{bullets(s["steps"])}</div>')
    with right:
        html(st, f'<div class="cs-card"><div class="cs-eyebrow">Evidence type</div>{_tier(s)}<p class="cs-note">'
                 f'{e(s["tier_help"])}</p><div class="cs-eyebrow" style="margin-top:12px">Evidence strength</div>'
                 f'<p style="margin:0"><b>{e(s["evidence_strength"].capitalize())}</b> — {e(s["strength_reason"])}</p></div>')
        c = s['decision_coverage']
        if c['covered']:
            cover = (f'<p style="margin:0">Phase 5 decision <b>{e(c["decision_id"])}</b> already covers this scope: '
                     f'{e(c["decision"])} at {e(c["risk_level"])} risk (run {e(c["run_id"])}). Follow it in the Review '
                     f'queue. This signal does not change it.</p>')
        else:
            cover = ('<p style="margin:0">Not in the latest Phase 5 run. If it persists, the next Phase 4 and Phase 5 '
                     'runs are where it would be assessed; the Early Warning System does not create decisions.</p>')
        html(st, f'<div class="cs-card"><div class="cs-eyebrow">Decision Agent</div>{cover}</div>')
        ux.render_signal_history(st, s)
        ux.render_coverage(st, s)
        if s['unverified_explanations']:
            html(st, '<div class="cs-card cs-box ai"><span class="cs-tag ai">Unverified explanation</span>'
                     + ''.join(f'<p style="margin:6px 0 0">“{e(x["text"])}”</p><p class="cs-note">{e(x["source"])}. '
                               'AI-generated and not checked; not evidence.</p>' for x in s['unverified_explanations'])
                     + '</div>')
        html(st, f'<div class="cs-card"><div class="cs-eyebrow">Limitations and uncertainty</div>'
                 f'{bullets(s["limitations"])}{sources(s["sources"])}</div>')


# ====================================================================== What-If simulator
def _preset(st, key, default):
    """A slider's default, or None when another page (City analyst, Early warning) has already set its value, so
    Streamlit uses that value without warning about a default and a Session State value at the same time."""
    return None if key in st.session_state else default


def render_simulator(st, store=None, reviewer=None):
    st.title('What-if simulator')
    st.caption('Explore hypothetical decisions before making them. Results are simulated estimates under stated '
               'assumptions — not forecasts, not validated predictions and not decisions. Nothing is executed.')
    city = load_city_or_explain(st)
    if city is None:
        return None
    html(st, f'<p class="cs-note">{e(data_note(city))} Simulation starts from the actual open requests at the end of '
             f'{e(cd.month_label(city.latest_complete_month))}.</p>')
    if st.button('Reset all settings', key='sim_reset'):
        ux.reset_simulator(st)
        st.rerun()
    templates = list(sc.TEMPLATES) + ['custom']
    labels = {**{k: v['label'] for k, v in sc.TEMPLATES.items()}, 'custom': 'Custom scenario'}
    template = st.radio('Scenario', templates, format_func=labels.get, horizontal=True, key='sim_template')
    if template in sc.UNSUPPORTED:
        info = sc.UNSUPPORTED[template]
        html(st, f'<div class="cs-unavail"><div class="cs-eyebrow">Not supported by the available data</div>'
                 f'<h3 style="margin:0 0 8px">{e(info["title"])}</h3><b>Why</b>{bullets(info["why"])}'
                 f'<b>What would be needed</b>{bullets(info["needed"])}</div>')
        render_saved(st, ux.render_saved_scenarios(st, city, reviewer))
        return None
    defaults = sc.TEMPLATES.get(template, {}).get('params') or {}
    c1, c2, c3 = st.columns([1.2, 2, 1])
    service = c1.selectbox('Service', city.services(), format_func=cd.service_label, key='sim_service')
    areas = c2.multiselect('Boroughs (empty = all five)', city.areas(), format_func=cd.area_label, key='sim_areas')
    horizon = c3.slider('Months ahead', 3, sc.MAX_HORIZON, _preset(st, 'sim_horizon', 6), key='sim_horizon')
    params = {}
    if template == 'custom' or 'demand_change_pct' in defaults:
        params['demand_change_pct'] = st.slider('Change in new requests (%)', -50, 100,
                                                _preset(st, f'sim_demand_{template}', int(defaults.get('demand_change_pct', 0))), 5,
                                                key=f'sim_demand_{template}')
    if template == 'custom' or 'demand_growth_monthly_pct' in defaults:
        params['demand_growth_monthly_pct'] = st.slider('Monthly growth in new requests (%)', 0.0, 10.0,
                                                        _preset(st, f'sim_growth_{template}',
                                                                float(defaults.get('demand_growth_monthly_pct', 0))), 0.5,
                                                        key=f'sim_growth_{template}')
    if template == 'custom' or 'capacity_change_pct' in defaults:
        params['capacity_change_pct'] = st.slider('Change in closing capacity (%)', -50, 100,
                                                  _preset(st, f'sim_cap_{template}', int(defaults.get('capacity_change_pct', 0))), 5,
                                                  key=f'sim_cap_{template}')
    selected = areas or city.areas()
    if template == 'reallocate' or (template == 'custom' and len(selected) >= 2 and
                                    st.checkbox('Move capacity between boroughs', key='sim_move')):
        m1, m2, m3 = st.columns(3)
        mode = m1.radio('Choose boroughs', ['Automatically', 'Manually'], key='sim_realloc_mode', horizontal=True)
        if mode == 'Manually' and len(selected) >= 2:
            source = m2.selectbox('From', selected, format_func=cd.area_label, key='sim_from')
            targets = [a for a in selected if a != source]
            if st.session_state.get('sim_to') not in targets:
                st.session_state.pop('sim_to', None)
            target = m3.selectbox('To', targets, format_func=cd.area_label, key='sim_to')
            params['reallocate'] = (source, target)
        else:
            params['reallocate'] = 'auto'
            m2.caption('From the borough with the shortest queue to the one with the longest, measured in months of '
                       'closing work.')
        params['reallocate_pct'] = st.slider('Share of the source borough\'s capacity moved (%)', 5, 50,
                                             _preset(st, 'sim_realloc_pct', int(defaults.get('reallocate_pct', 10))), 5,
                                             key='sim_realloc_pct')
    # one widget per horizon, so a remembered start month is never outside the slider's range
    params['start_month'] = st.slider('Change starts in month', 1, horizon, 1, key=f'sim_start_{horizon}')
    try:
        result = sc.simulate(city, service, areas or None, horizon, params, name=None)
    except ValueError as error:
        st.error(str(error))
        return None
    render_result(st, result)
    ux.render_sensitivity(st, city, service, areas or None, horizon, params)
    ux.render_downloads(st, result)
    ux.render_save_controls(st, city, result, reviewer)
    render_saved(st, ux.render_saved_scenarios(st, city, reviewer))
    return result


def render_result(st, r):
    total = r['total']
    b, s = total['baseline_summary'], total['scenario_summary']
    end = cd.month_label(r['months'][-1], True)
    html(st, f'<div class="cs-card cs-summary"><span class="cs-sim">{e(r["label"])}</span>'
             f'<p style="margin:10px 0 0;font-size:16px">{e(sc.headline(r))}</p></div>')
    if r['capacity_not_observable']:
        st.warning(f'Capacity cannot be observed in {join(cd.area_label(a) for a in r["capacity_not_observable"])}: '
                   'almost every request is closed within the month, so closures show demand rather than maximum '
                   'capacity. Treat results there as illustrative only.')
    html(st, minis([
        (f_int(b['open_end']), f'Baseline: open at end of {end}', 'If nothing changes'),
        (f_int(s['open_end']), f'Scenario: open at end of {end}',
         f'Range {f_int(total["band"]["low"][-1])} – {f_int(total["band"]["high"][-1])}'),
        (f_signed(s['open_end'] - b['open_end']), 'Difference from baseline',
         f_pct(pct_change(s['open_end'], b['open_end'])) + ' against baseline' if b['open_end'] else 'Baseline is zero'),
        (f_pct(s['clearance_pct'], 0, False), 'Requests closed vs new', f'Baseline {f_pct(b["clearance_pct"], 0, False)}'),
        (f_dec(s['queue_months']) + ' months' if s['queue_months'] is not None else '—', 'Approx. work in queue',
         f'Baseline {f_dec(b["queue_months"])} months' if b['queue_months'] is not None else ''),
        (r['confidence'].capitalize(), 'Confidence in this estimate', 'Back-test and data checks')]))
    hist = r['history']
    labels = [cd.month_label(h['month'], True) for h in hist] + [cd.month_label(m, True) for m in r['months']]
    actual = [h['open_end'] for h in hist] + [None] * r['horizon']
    pad = [None] * (len(hist) - 1) + [hist[-1]['open_end']] if hist else []
    baseline = pad + [row['open_end'] for row in total['baseline']]
    scenario = pad + [row['open_end'] for row in total['scenario']]
    band = {'low': [None] * len(hist) + total['band']['low'], 'high': [None] * len(hist) + total['band']['high'],
            'name': 'Scenario uncertainty band (back-test)'}
    html(st, '<div class="cs-card"><h3 style="margin:0 0 4px">Requests still open at month end</h3>'
             '<p class="cs-note" style="margin:0 0 6px">Solid navy: actual history. After the dashed line: simulated.</p>'
             + charts.line_chart(labels, [{'name': 'Actual', 'values': actual, 'color': 'var(--navyBar)'},
                                          {'name': 'Scenario (simulated)', 'values': scenario, 'color': 'var(--accent)'},
                                          {'name': 'Baseline (simulated)', 'values': baseline, 'dashed': True,
                                           'color': 'var(--muted)'}],
                                 band=band, divider=len(hist))
             + '</div>')
    ux.render_side_by_side(st, r)
    rows = []
    for area, a in r['per_area'].items():
        bs, ss = a['baseline_summary'], a['scenario_summary']
        bt = a['base']['backtest']
        rows.append([cd.area_label(area), f_int(a['base']['open_start']), f_int(bs['open_end']), f_int(ss['open_end']),
                     f_signed(ss['open_end'] - bs['open_end']),
                     f'{f_int(a["band"]["low"][-1])} – {f_int(a["band"]["high"][-1])}',
                     f_pct(bt['mape_pct'], 0, False) if bt['mape_pct'] is not None else '—',
                     'Yes' if a['base']['capacity_observable'] else 'No'])
    html(st, '<div class="cs-card"><h3 style="margin:0 0 8px">By borough</h3>' + table(
        {'columns': ['Borough', f'Open now ({cd.month_label(r["start_from"], True)}, actual)', f'Baseline {end}',
                     f'Scenario {end}', 'Difference', 'Scenario range', 'Back-test error (avg)', 'Capacity observable'],
         'rows': rows}, 980) + '</div>')
    if r['reallocation']:
        x = r['reallocation']
        html(st, f'<p class="cs-note">Capacity moved: about {f_int(x["per_month"])} closures a month from '
                 f'{e(cd.area_label(x["from"]))} ({f_dec(x["pressure_from"])} months of work queued) to '
                 f'{e(cd.area_label(x["to"]))} ({f_dec(x["pressure_to"])} months). Moving capacity changes where requests '
                 f'wait; the citywide total only changes if a borough\'s queue empties.</p>')
    with st.expander('How this was calculated'):
        html(st, '<ol>' + ''.join(f'<li>{e(m)}</li>' for m in r['method']) + '</ol>')
        demand_rows = []
        for area, a in r['per_area'].items():
            base = a['base']
            demand_rows.append([cd.area_label(area), f_dec(base['yoy_ratio'], 2) if base['yoy_ratio'] else '—',
                                f_dec(base['capacity_yoy_ratio'], 2) if base.get('capacity_yoy_ratio') else '—',
                                f_int(sum(base['demand'])), f_int(sum(base['capacity'])), base['backtest']['n'],
                                (f'{f_dec(base["backtest"]["low"], 2)} – {f_dec(base["backtest"]["high"], 2)}'
                                 if base['backtest']['low'] else 'assumed ±15%')])
        html(st, table({'columns': ['Borough', 'Requests YoY ratio', 'Closures YoY ratio',
                                    f'Baseline new requests ({r["horizon"]} months)', 'Baseline closures',
                                    'Back-test points', 'Actual ÷ baseline (10th–90th pct)'],
                        'rows': demand_rows,
                        'notes': ['CitySignal\'s saved forecasts (Stage 3) are by agency and cover all of an agency\'s '
                                  'complaint types, so they do not match this service and are not used here.']}, 900))
    with st.expander('Assumptions, uncertainty and limitations', expanded=bool(r['capacity_not_observable'])):
        html(st, '<b>Assumptions</b>' + bullets(r['assumptions']) + '<b>Limitations</b>' + bullets(r['limitations']))
    with st.expander('Monthly figures (simulated)'):
        html(st, table({'columns': ['Month', 'New requests (baseline)', 'New requests (scenario)', 'Closing capacity '
                                    '(scenario)', 'Closed (scenario)', 'Open (baseline)', 'Open (scenario)'],
                        'rows': [[cd.month_label(m), f_int(bl['demand']), f_int(sr['demand']), f_int(sr['capacity']),
                                  f_int(sr['closed']), f_int(bl['open_end']), f_int(sr['open_end'])]
                                 for m, bl, sr in zip(r['months'], total['baseline'], total['scenario'])]}, 900))


def render_saved(st, saved):
    """Comparison of the reviewer's saved scenarios (re-simulated from the current data)."""
    if not saved:
        return
    rows = sc.compare(saved)
    same = len({(x['service'], x['horizon'], tuple(x['areas'])) for x in rows}) == 1
    if same:
        first = saved[0]
        labels = [cd.month_label(m, True) for m in first['months']]
        series = [{'name': 'Baseline', 'values': [r['open_end'] for r in first['total']['baseline']], 'dashed': True,
                   'color': 'var(--muted)'}]
        series += [{'name': s['name'][:40], 'values': [r['open_end'] for r in s['total']['scenario']]} for s in saved[:4]]
        html(st, '<div class="cs-card"><h3 style="margin:0 0 6px">Open requests by scenario (simulated)</h3>'
                 + charts.line_chart(labels, series) + '</div>')
    else:
        st.caption('Scenarios for different services, boroughs or horizons are compared in the table only.')
    st.download_button('Download comparison (JSON, simulated)', json.dumps(sc.summary_json(saved), indent=2, default=str),
                       file_name='citysignal_scenarios.json', mime='application/json', key='sim_download')


# ====================================================================== AI City Analyst
def _model(st):
    if not st.session_state.get('analyst_use_model', True):
        return None
    if '_analyst_model' not in st.session_state:
        try:
            model = an.LocalModel()
            model.ready()
        except Exception:
            model = None
        st.session_state['_analyst_model'] = model
    return st.session_state['_analyst_model']


def render_answer(st, answer, index):
    paragraphs = ''.join(f'<p style="margin:0 0 10px">{e(p)}</p>' for p in answer['text'].split('\n\n') if p.strip())
    interp = (f'<p class="cs-interp">Understood as: {e(answer["interpreted_as"])}</p>'
              if answer.get('interpreted_as') else '')
    html(st, f'<div class="cs-answer">{interp}{paragraphs}'
             f'<p class="cs-note">Answered by: {e(answer["engine"])} · from CitySignal data</p></div>')
    ux.render_cannot(st, answer)
    if answer.get('chart'):
        html(st, charts.from_spec(answer['chart']))
    if answer.get('table'):
        html(st, table(answer['table'], 760))
    if answer.get('facts'):
        with st.expander('Supporting figures'):
            html(st, bullets(answer['facts']))
    extra = answer.get('next_steps') or []
    if answer.get('uncertainty') or extra:
        html(st, '<div class="cs-box ai"><span class="cs-tag ai">Uncertainty and missing information</span>'
                 + bullets(answer.get('uncertainty', []))
                 + (('<b>Suggested checks</b>' + bullets(extra)) if extra else '') + '</div>')
    html(st, sources(answer.get('sources')))
    ux.render_references(st, answer, index)
    for j, q in enumerate(answer.get('follow_ups', [])[:3]):
        if st.button(q, key=f'an_follow_{index}_{j}'):
            st.session_state['analyst_pending'] = q
            st.rerun()


def render_analyst(st, store=None, reviewer=None):
    st.title('City analyst')
    st.caption('Ask about CitySignal\'s actual data: service requests, open workload, satisfaction, early-warning '
               'signals, Phase 5 decisions and actions awaiting approval. Answers cite their figures and sources. '
               'The analyst cannot approve, change or execute anything. Follow-up questions ("and in Brooklyn?") keep '
               'the service and borough of the previous question.')
    city_id = city_choice(st)
    c1, c2 = st.columns([3, 1])
    use = c2.checkbox('Use local Qwen when available', value=True, key='analyst_use_model')
    model = _model(st) if use else None
    status = ('Local qwen3:8b available — wording checked against the data' if model is not None and model.available
              else 'Deterministic answers (local model not running)')
    c1.caption(status)
    history = st.session_state.setdefault('analyst_history', [])
    if not history:
        ux.render_suggestions(st)
    else:
        with st.expander('Suggested questions'):
            ux.render_suggestions(st)
    for i, turn in enumerate(history):
        with st.chat_message('user'):
            st.markdown(e(turn['question']))
        with st.chat_message('assistant'):
            render_answer(st, turn['answer'], i)
    question = st.chat_input('Ask about the city data…', key='analyst_input') or st.session_state.pop('analyst_pending', None)
    if question:
        try:
            report = early_warning_report(st, city_id)
        except (cd.CityNotAvailable, FileNotFoundError):
            report = None
        context = history[-1]['answer'].get('context') if history else None
        answer = an.ask(question, city_id, reviewer, model if use else None, report, context=context)
        history.append({'question': question, 'answer': answer})
        st.session_state['analyst_history'] = history[-20:]
        st.rerun()
    if history and st.button('Clear conversation', key='an_clear'):
        st.session_state['analyst_history'] = []
        st.rerun()
