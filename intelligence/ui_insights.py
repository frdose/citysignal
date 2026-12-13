"""Streamlit parts added in v4: signal history, sensitivity, saved scenarios, analyst references, navigation,
and the Impact tracking and Executive report tabs (Operations section).

Like the other pages they only read data. The only things written are explicitly saved What-if scenarios
(intelligence/saved_scenarios/, never the tracker), the signal history file (a new file per data version, only
when the reviewer asks for it), and the PDF the reviewer downloads.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from action_agent import timefmt
from action_agent import ui_components as ui
from intelligence import analyst as an
from intelligence import charts
from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import impact as im
from intelligence import saved_scenarios as ss
from intelligence import scenario as sc
from intelligence import signal_history as sh
from intelligence.fmt import f_dec, f_int, f_pct, f_signed, join

e = ui.e
NAV_KEY = '_nav_request'

CSS = """
.cs-hist { display: inline-flex; font-size: 12px; font-weight: 700; padding: 2px 9px; border-radius: 999px;
  border: 1px solid var(--border); background: var(--surface2); color: var(--heading); white-space: nowrap; }
.cs-hist.new { background: var(--accent); color: #1B1F27; border-color: var(--accent); }
.cs-hist.persistent { background: var(--navyBtn); color: #FFFFFF; border-color: var(--navyBtn); }
.cs-hist.recurring { border: 1.5px solid var(--navyBar); }
.cs-strip { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(26px, 1fr); gap: 3px; margin: 8px 0 4px; }
.cs-strip div { height: 26px; border-radius: 4px; background: var(--surface2); border: 1px solid var(--border); }
.cs-strip div.f { background: var(--navyBar); border-color: var(--navyBar); }
.cs-strip div.na { background: transparent; border-style: dashed; }
.cs-striplab { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(26px, 1fr); gap: 3px;
  font-size: 11px; color: var(--muted); text-align: center; }
.cs-tornado { display: grid; grid-template-columns: minmax(180px, 2.2fr) 4fr minmax(120px, 1fr); gap: 6px 12px;
  align-items: center; font-size: 14px; }
.cs-tornado .bar { position: relative; height: 18px; background: var(--surface2); border-radius: 4px; }
.cs-tornado .bar span { position: absolute; top: 0; bottom: 0; background: var(--navyBar); border-radius: 4px; }
.cs-tornado .bar i { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--accent); }
.cs-cannot { border: 1.5px dashed var(--border); border-radius: 12px; padding: 14px 16px; background: var(--surface); }
.cs-interp { font-size: 13px; color: var(--muted); margin: 0 0 6px; }
.cs-state { display: inline-flex; font-size: 12px; font-weight: 700; padding: 2px 9px; border-radius: 6px;
  background: var(--surface2); color: var(--heading); border: 1px solid var(--border); }
.cs-state.within { background: var(--nBg); color: var(--nTx); }
.cs-state.higher, .cs-state.lower { background: var(--mBg); color: var(--mTx); }
"""


def html(st, markup):
    st.markdown(markup, unsafe_allow_html=True)


def bullets(items):
    return '<ul>' + ''.join(f'<li>{e(i)}</li>' for i in items) + '</ul>' if items else ''


def table(columns, rows, min_width=640, notes=()):
    if not rows:
        return ''
    head = ''.join(f'<th scope="col">{e(c)}</th>' for c in columns)
    body = ''.join('<tr>' + ''.join(f'<td>{e(v)}</td>' for v in r) + '</tr>' for r in rows)
    extra = ''.join(f'<p class="cs-note">{e(n)}</p>' for n in notes)
    return (f'<div class="cs-scroll"><div class="cs-tablebox"><table class="cs-t" style="min-width:{min_width}px">'
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></div>{extra}')


def load_city(st):
    """NYC data (the only configured city); an error message instead of figures when files are missing."""
    try:
        return cd.load_city()
    except FileNotFoundError as error:
        st.error(str(error))
        return None


# ====================================================================== navigation between pages
def request_navigation(st, page, state=None):
    """Ask the app to open another page (handled in render_app before the navigation radio is drawn)."""
    st.session_state[NAV_KEY] = {'page': page, 'state': dict(state or {})}
    st.rerun()


def apply_navigation(st, location, tab_keys):
    """Called by render_app before any widget is drawn: opens the section and tab of a pending link.
    `location` maps a page name to (section, tab); `tab_keys` maps a section to its tab widget key."""
    request = st.session_state.pop(NAV_KEY, None)
    if not request or request.get('page') not in location:
        return None
    section, tab = location[request['page']]
    st.session_state['section'] = section
    if tab:
        st.session_state[tab_keys[section]] = tab
    for key, value in request.get('state', {}).items():
        st.session_state[key] = value
    return request['page']


def action_target(action_id):
    """Which page shows an action, from its review status in the tracker (read-only)."""
    rows = cd.tracker_rows('SELECT review_status FROM v_action_dashboard WHERE action_id = ?', (action_id,))
    if not rows:
        return None
    status = rows[0]['review_status']
    if status in ('PENDING_REVIEW', 'DEFERRED'):
        return 'Review queue', {'queue_action': action_id, 'q_search': '', 'q_show': 'All awaiting review',
                                'q_risk': [], 'q_band': [], 'q_decision': [], 'q_agency': [], 'q_borough': [],
                                'q_mine': False}
    view = {'APPROVED': 'All approved', 'APPROVED_MODIFIED': 'All approved', 'REJECTED': 'Rejected'}.get(status,
                                                                                                         'All approved')
    return 'Action tracker', {'tracker_action': action_id, 't_view': view, 't_search': '', 't_reviewer': [],
                              't_risk': []}


def simulator_settings(params, horizon=None):
    """Widget values that open the custom What-if scenario with these settings (keys match render_simulator)."""
    params, state = dict(params or {}), {}
    if horizon:
        state['sim_horizon'] = int(horizon)
    for key, widget, cast in (('demand_change_pct', 'sim_demand_custom', int), ('capacity_change_pct', 'sim_cap_custom', int),
                              ('demand_growth_monthly_pct', 'sim_growth_custom', float)):
        if key in params:
            state[widget] = cast(params[key])
    if params.get('reallocate'):
        state['sim_move'] = True
        state['sim_realloc_pct'] = int(round(params.get('reallocate_pct', 10) / 5) * 5)
        if params['reallocate'] == 'auto':
            state['sim_realloc_mode'] = 'Automatically'
        else:
            state.update({'sim_realloc_mode': 'Manually', 'sim_from': params['reallocate'][0],
                          'sim_to': params['reallocate'][1]})
    return state


def reference_target(ref):
    if ref['kind'] == 'simulator':
        state = {'sim_template': 'custom', 'sim_areas': list(ref.get('areas') or ([ref['area']] if ref.get('area') else []))}
        if ref.get('service'):
            state['sim_service'] = ref['service']
        return 'What-if simulator', {**state, **simulator_settings(ref.get('params'), ref.get('horizon'))}
    if ref['kind'] == 'decision':
        return 'Decision case', {'decision_id': ref['decision_id']}
    if ref['kind'] == 'signal':
        return 'Early warning', {'ews_signal': ref['signal_id'], 'ews_service': [], 'ews_area': [], 'ews_attention': [],
                                 'ews_tier': [], 'ews_type': [], 'ews_uncovered': False, 'ews_history': []}
    if ref['kind'] == 'action':
        return action_target(ref['action_id'])
    return None


# ====================================================================== Early warning: history
def history_badge(signal):
    h = signal.get('history') or {}
    status = h.get('status', 'no_history')
    return f'<span class="cs-hist {e(status)}">{e(h.get("label", "History not built"))}</span>'


def load_history(st, city, report):
    key = '_ews_history_' + sh.data_version(city)
    if key not in st.session_state:
        history, path, _ = sh.load_or_build(city.city_id, build=False)
        st.session_state[key] = (history, path)
    history, path = st.session_state[key]
    sh.attach(report, history)
    return history, path


def render_history_controls(st, city, history, path):
    if history is not None:
        html(st, f'<p class="cs-note">Signal history: Stage 3 re-run month by month for '
                 f'{e(cd.month_label(history["months"][0]))} – {e(cd.month_label(history["months"][-1]))} with the '
                 f'same method and thresholds (file <code>{e(path.name)}</code>).</p>')
        return
    html(st, '<div class="cs-unavail"><div class="cs-eyebrow">Signal history not built for the current data</div>'
             '<p style="margin:0">History is reconstructed by re-running the Stage 3 scans as they would have run at '
             'the end of each month since January 2025, with the same method. It is saved as a new file and never '
             'overwrites earlier ones. Building takes about a minute.</p></div>')
    if st.button('Build signal history', key='ews_build_history'):
        with st.spinner('Re-running Stage 3 month by month…'):
            sh.load_or_build(city.city_id, build=True)
        for key in [k for k in st.session_state if str(k).startswith('_ews_history_')]:
            del st.session_state[key]
        st.rerun()


def render_signal_history(st, s):
    h = s.get('history') or {}
    if h.get('status') == 'no_history' or not h.get('timeline'):
        reason = h.get('reason') or ('History has not been built for the current data.' if h.get('label') ==
                                     'History not built' else 'No earlier record for this signal.')
        html(st, f'<div class="cs-card"><div class="cs-eyebrow">History</div>{history_badge(s)}'
                 f'<p class="cs-note">{e(reason)}</p></div>')
        return
    timeline = h['timeline']
    strip = ''.join(f'<div class="{"f" if p["state"] == "flagged" else "na" if p["state"] == "not_assessable" else ""}" '
                    f'title="{e(cd.month_label(p["month"]))}: {e(p["state"].replace("_", " "))}'
                    f'{(" · " + e(p.get("classification") or "")) if p["state"] == "flagged" else ""}"></div>'
                    for p in timeline)
    labels = ''.join(f'<span>{e(cd.month_label(p["month"], True)) if i % 3 == 0 or i == len(timeline) - 1 else ""}'
                     f'</span>' for i, p in enumerate(timeline))
    eps = h.get('episodes') or []
    current = h.get('current_episode')
    rows = [[cd.month_label(x['start']), cd.month_label(x['end']), x['months'],
             join(sorted({c.replace('_', ' ') for c in x.get('classifications') or [] if c})) or '—',
             x.get('peak_text') or '—',
             'Current' if current and x['start'] == current['start'] else 'Earlier'] for x in eps]
    direction = {'strengthening': 'The deviation is larger than last month.', 'easing': 'The deviation is smaller '
                 'than last month.', 'unchanged': 'The deviation is the same as last month.'}.get(h.get('direction'), '')
    previous = h.get('previous_episodes') or []
    compare = ''
    if previous and current:
        last = previous[-1]
        compare = (f'<p style="margin:8px 0 0"><b>Compared with the previous occurrence:</b> '
                   f'{e(cd.month_label(last["start"]))} – {e(cd.month_label(last["end"]))} lasted {last["months"]} '
                   f'month(s), largest deviation: {e(last.get("peak_text") or "—")}. The current one has lasted '
                   f'{current["months"]} month(s) so far, largest deviation: {e(current.get("peak_text") or "—")}.</p>')
    html(st, f'<div class="cs-card"><div class="cs-eyebrow">History · {len(timeline)} months</div>{history_badge(s)}'
             f'<div class="cs-strip">{strip}</div><div class="cs-striplab">{labels}</div>'
             '<p class="cs-note">Navy: flagged that month · light: checked, not flagged · dashed: not enough history '
             f'to assess that month. Reconstructed with today\'s data, so it is not a record of what was flagged at the '
             f'time.</p>{compare}<p class="cs-note">{e(direction)}</p>'
             + table(['From', 'To', 'Months', 'Classification', 'Largest deviation', ''], rows, 640) + '</div>')


def render_coverage(st, s):
    if not s.get('service') and not s.get('area') and s['type'] not in ('CALL_CENTRE_DECLINE', 'CALL_CENTRE_IMPROVEMENT'):
        return
    cover = sh.coverage(s.get('service'), s.get('area'))
    decision = cover['decision']
    if decision is None:
        html(st, f'<div class="cs-card"><div class="cs-eyebrow">Phase 5 and actions</div><p style="margin:0">No decision '
                 f'for this scope in Phase 5 run {e(cover["run_id"] or "—")}, so no actions exist for it.</p></div>')
        return
    rows = [[a['final_title'], a['review_status'].replace('_', ' ').title(),
             (a['implementation_status'] or '—').replace('_', ' ').title(), a['risk_level']] for a in cover['actions']]
    html(st, f'<div class="cs-card"><div class="cs-eyebrow">Phase 5 and actions</div><p style="margin:0">Decision '
             f'<b>{e(decision["decision_id"])}</b>: {e(decision["decision"])} at {e(decision["risk_level"])} risk — '
             f'{e(decision.get("verified_summary") or "")}.</p>'
             + (table(['Action', 'Review', 'Progress', 'Risk'], rows, 520) if rows else
                '<p class="cs-note">No actions for this decision in the tracker'
                + (' (tracker not found).' if not cd.tracker_path().exists() else '.') + '</p>') + '</div>')
    for i, a in enumerate(cover['actions'][:4]):
        if st.button(f'Open action: {a["final_title"][:70]}', key=f'ews_open_action_{s["signal_id"]}_{i}'):
            target = action_target(a['action_id'])
            if target:
                request_navigation(st, *target)


# ====================================================================== What-if: comparison, sensitivity, saved
SIM_PREFIXES = ('sim_',)


def reset_simulator(st):
    remembered = tuple('_keep:' + p for p in SIM_PREFIXES)      # values kept while another tab was open
    for key in [k for k in st.session_state if str(k).startswith(SIM_PREFIXES + remembered) and k != 'sim_saved']:
        del st.session_state[key]


def render_side_by_side(st, r):
    total = r['total']
    b, s = total['baseline_summary'], total['scenario_summary']
    end = cd.month_label(r['months'][-1])
    rows = [['New requests over the horizon', f_int(b['total_new']), f_int(s['total_new'])],
            ['Requests closed over the horizon', f_int(b['total_closed']), f_int(s['total_closed'])],
            [f'Open at end of {end}', f_int(b['open_end']), f_int(s['open_end'])],
            ['Requests closed vs new', f_pct(b['clearance_pct'], 0, False), f_pct(s['clearance_pct'], 0, False)],
            ['Approx. months of work queued', f_dec(b['queue_months']) if b['queue_months'] is not None else '—',
             f_dec(s['queue_months']) if s['queue_months'] is not None else '—'],
            ['Uncertainty range, open at end', '—', f'{f_int(total["band"]["low"][-1])} – '
                                                    f'{f_int(total["band"]["high"][-1])}']]
    html(st, '<div class="cs-card"><h3 style="margin:0 0 4px">Baseline vs simulated scenario</h3><p class="cs-note" '
             'style="margin:0 0 8px">Both columns are simulated from the same starting point (actual open requests at the '
             f'end of {e(cd.month_label(r["start_from"]))}). Baseline = nothing changes; scenario = '
             f'{e(sc.describe(r["params"]))}.</p>'
             + table(['', 'Baseline (simulated)', 'Scenario (simulated)'], rows, 560) + '</div>')


def render_sensitivity(st, city, service, areas, horizon, params):
    with st.expander('Which assumptions matter most'):
        try:
            sens = sc.sensitivity(city, service, areas, horizon, params)
        except ValueError as error:
            st.caption(str(error))
            return None
        values = [v for r in sens['rows'] for v in (r['low'], r['high'])] + [sens['centre']]
        lo, hi = min(values), max(values)
        span = (hi - lo) or 1
        centre = (sens['centre'] - lo) / span * 100
        body = ''.join(
            f'<div>{e(r["input"])}</div><div class="bar"><span style="left:{(r["low"] - lo) / span * 100:.1f}%;'
            f'width:{max((r["high"] - r["low"]) / span * 100, 0.6):.1f}%"></span><i style="left:{centre:.1f}%"></i></div>'
            f'<div>{f_int(r["low"])} – {f_int(r["high"])}</div>' for r in sens['rows'])
        html(st, f'<span class="cs-sim">{e(sens["label"])}</span><p class="cs-note">{e(sens["note"])} Yellow line: the '
                 f'scenario result ({f_int(sens["centre"])} open at the end of the horizon).</p>'
                 f'<div class="cs-tornado">{body}</div>'
                 + table(['Input', 'Why it is varied', 'Range of the result'],
                         [[r['input'], r['explanation'], f'{f_int(r["low"])} – {f_int(r["high"])} (swing '
                                                         f'{f_int(r["swing"])})'] for r in sens['rows']], 760))
        return sens


def render_downloads(st, r):
    c1, c2 = st.columns(2)
    c1.download_button('Download this scenario (CSV, simulated)', sc.summary_csv([r]),
                       file_name='citysignal_simulation.csv', mime='text/csv', key='sim_dl_csv')
    c2.download_button('Download this scenario (JSON, simulated)', json.dumps(sc.summary_json([r]), indent=2,
                                                                            default=str),
                       file_name='citysignal_simulation.json', mime='application/json', key='sim_dl_json')


def owner_of(reviewer):
    return reviewer['name'] if reviewer else None


def render_save_controls(st, city, r, reviewer):
    """Save (or update) the current scenario in the reviewer's saved list - only on an explicit click."""
    owner = owner_of(reviewer)
    if owner is None:
        st.caption('Select a reviewer to save scenarios for later and for the PDF appendix.')
        return
    c1, c2 = st.columns([3, 1])
    name = c1.text_input('Scenario name', value=r['name'], key='sim_name')
    if c2.button('Save scenario', key='sim_save'):
        try:
            existed = any(x['name'].lower() == (name or '').strip().lower() for x in ss.list_saved(owner))
            ss.save(owner, name, r['service'], r['areas'] if len(r['areas']) < len(city.areas()) else [], r['horizon'],
                    r['params'], city.latest_complete_month)
            st.success(('Updated' if existed else 'Saved') + f' "{name}".')
        except ValueError as error:
            st.error(str(error))


def render_saved_scenarios(st, city, reviewer):
    owner = owner_of(reviewer)
    if owner is None:
        return []
    saved = ss.list_saved(owner)
    if not saved:
        st.caption('No saved scenarios yet. Saved scenarios can be compared here and added to the PDF report '
                   '(Appendix A).')
        return []
    st.subheader(f'Saved scenarios · {owner}')
    results = []
    for record in saved:
        try:
            results.append(ss.rerun(city, record))
        except ValueError as error:
            st.warning(f'{record["name"]}: {error}')
    rows = [[x['name'], x['service_label'], 'All five' if len(x['areas']) >= 5 else join(cd.area_label(a) for a in x['areas']),
             x['horizon'], f_int(x['total']['baseline_summary']['open_end']), f_int(x['total']['scenario_summary']['open_end']),
             f'{f_int(x["total"]["band"]["low"][-1])} – {f_int(x["total"]["band"]["high"][-1])}',
             timefmt.timestamp(x['saved']['created_at_utc']), timefmt.timestamp(x['saved']['modified_at_utc']),
             'Yes — re-simulated on newer data' if x['saved']['data_changed'] else 'No'] for x in results]
    html(st, '<span class="cs-sim">Simulated estimates — re-run from the current data</span>'
         + table(['Scenario', 'Service', 'Boroughs', 'Months', 'Baseline open at end', 'Scenario open at end', 'Range',
                  'Created', 'Last modified', 'Data changed since saved'], rows, 1300))
    c1, c2 = st.columns([3, 1])
    victim = c1.selectbox('Delete a saved scenario', [x['name'] for x in saved], key='sim_delete_name')
    if c2.button('Delete', key='sim_delete'):
        ss.delete(owner, victim)
        st.rerun()
    if results:
        st.download_button('Download saved scenarios (CSV, simulated)', sc.summary_csv(results),
                           file_name='citysignal_saved_scenarios.csv', mime='text/csv', key='sim_saved_csv')
    return results


# ====================================================================== City analyst
def render_suggestions(st):
    st.markdown('**Suggested questions**')
    for group, questions in an.SUGGESTED.items():
        st.caption(group)
        cols = st.columns(min(len(questions), 3))
        for i, q in enumerate(questions):
            if cols[i % len(cols)].button(q, key=f'an_s_{group}_{i}'):
                st.session_state['analyst_pending'] = q
                st.rerun()


def render_cannot(st, answer):
    d = answer.get('cannot_detail')
    if not d:
        return
    html(st, f'<div class="cs-cannot"><div class="cs-eyebrow">Cannot answer from the available data</div>'
             f'<p style="margin:0 0 6px"><b>Asked:</b> {e(d["asked"])}</p><p style="margin:0 0 6px"><b>Why not:</b> '
             f'{e(d["why"])}</p>' + (('<b>Data that would be needed</b>' + bullets(d['needed'])) if d['needed'] else '')
             + '</div>')


def render_references(st, answer, index):
    refs = answer.get('references') or []
    if not refs:
        return
    st.caption('Open the records behind this answer')
    for j, ref in enumerate(refs[:8]):
        if ref['kind'] == 'evidence':
            with st.expander(ref['label']):
                record = an.evidence_record(ref['evidence_id'])
                if record is None:
                    st.caption('This evidence record is not in the latest published Phase 5 run.')
                else:
                    html(st, f'<p class="cs-note">{e(record["kind"])} · source {e(record["source_id"])} · '
                             f'{e(record["locator"])}</p>' + table(['Field', 'Value'], record['rows'], 520))
            continue
        if st.button(ref['label'][:110], key=f'an_ref_{index}_{j}'):
            target = reference_target(ref)
            if target:
                request_navigation(st, *target)
            else:
                st.warning('That record is no longer available.')


# ====================================================================== page: Impact tracking
STATE_CLASS = {'within': 'within', 'higher': 'higher', 'lower': 'lower'}


def _impact_table(results):
    rows = []
    for x in results:
        rows.append([x['title'], x['scope_label'], im.INDICATORS.get(x.get('indicator'), {}).get('label', '—'),
                     x['state_label'], im.describe(x) if x['state'] in ('higher', 'lower', 'within') else
                     x.get('reason', '')])
    return table(['Action', 'Scope', 'Indicator', 'Result', 'Detail'], rows, 1100)


def render_impact_detail(st, city, x):
    state = x['state']
    html(st, f'<div class="cs-card"><div class="cs-eyebrow">{e(x["title"])} · {e(x["scope_label"])}</div>'
             f'<span class="cs-state {STATE_CLASS.get(state, "")}">{e(x["state_label"])}</span>'
             f'<p style="margin:8px 0 0">{e(x.get("interpretation") or x.get("reason") or "")}</p>'
             f'<p class="cs-note"><b>{e(im.STATEMENT)}</b></p></div>')
    if state not in ('higher', 'lower', 'within'):
        return
    unit = x['unit']
    before = [[cd.month_label(p['month']), f_dec(p['actual']) if unit != 'requests' else f_int(p['actual']), '—']
              for p in x['before']]
    after = [[cd.month_label(p['month']), f_dec(p['actual']) if unit != 'requests' else f_int(p['actual']),
              (f_dec(p['expected']) if unit != 'requests' else f_int(p['expected'])) if p.get('expected') is not None
              else (f'{f_int(p.get("responses"))} responses' if p.get('responses') else '—')] for p in x['after']]
    labels = [cd.month_label(p['month'], True) for p in x['before'] + x['after']]
    actual = [p['actual'] for p in x['before'] + x['after']]
    expected = [None] * len(x['before']) + [p.get('expected') for p in x['after']]
    series = [{'name': 'Actual', 'values': actual, 'color': 'var(--navyBar)'}]
    if any(v is not None for v in expected):
        series.append({'name': 'Seasonal expectation (fitted before the start)', 'values': expected, 'dashed': True,
                       'color': 'var(--muted)'})
    html(st, '<div class="cs-card"><h3 style="margin:0 0 4px">' + e(x['indicator_label']) + '</h3><p class="cs-note">'
             f'Start month {e(cd.month_label(x["start_month"]))} ({e(x["start_basis"])}); the dashed line marks the '
             'start.</p>' + charts.line_chart(labels, series, divider=len(x['before']))
             + table(['Month', 'Actual', 'Expected / responses'], before + after, 520)
             + f'<p class="cs-note">Test: {e(x.get("test", ""))}.</p></div>')
    if x.get('citywide_context'):
        c = x['citywide_context']
        html(st, f'<p class="cs-note">Citywide context ({e(c["scope_label"])}): {e(im.STATES[c["state"]])}'
                 + (f', ratio {f_dec(c["ratio"], 2)}' if c.get('ratio') else '') + '. A change seen citywide as well '
                 'points to something other than the local action.</p>')


def render_impact(st, store=None, reviewer=None):
    st.title('Impact tracking')
    st.caption('What happened to the indicator an approved action addresses, compared with what the months before it '
               'would lead us to expect. ' + im.STATEMENT)
    city = load_city(st)
    if city is None:
        return None
    if not cd.tracker_path().exists():
        st.info('The action tracker has not been created yet, so there are no approved actions to follow. Run '
                '`python run_citysignal_action_agent.py` first.')
        return None
    results = im.assess_all(city)
    if not results:
        st.info('No action has been approved yet. Impact tracking starts once an action is approved.')
        return []
    counts = {}
    for x in results:
        counts[x['state_label']] = counts.get(x['state_label'], 0) + 1
    html(st, f'<p class="cs-note">{len(results)} approved action(s) · monthly data complete through '
             f'{e(cd.month_label(city.latest_complete_month))} · ' + e(join(f'{v} {k.lower()}' for k, v in counts.items()))
             + '</p>')
    html(st, _impact_table(results))
    options = {x['action_id']: x for x in results}
    keep = st.session_state.get('impact_action')
    if keep not in options:
        st.session_state.pop('impact_action', None)
    chosen = st.selectbox('Open action', list(options), key='impact_action',
                          format_func=lambda i: f'{options[i]["title"]} · {options[i]["state_label"]}')
    render_impact_detail(st, city, options[chosen])
    with st.expander('How impact is assessed'):
        html(st, bullets([
            'Only actions whose template targets a measured indicator are compared: investigate/monitor demand and plan '
            'capacity → new requests; review workload → requests open at month end; investigate delay → average '
            'resolution hours (mature months only); review dissatisfaction → satisfied survey respondents (≥ 30 '
            'responses). Process actions (assign an owner, re-check, refresh data) are tracked by their completion '
            'evidence.',
            f'Start = the first move to In progress, else the approval date. Before = the {im.BEFORE_MONTHS} complete '
            f'months before it; after = {im.MIN_AFTER} to {im.MAX_AFTER} complete months after it. Incomplete months are '
            'never used.',
            'Expected = the seasonal method of the What-if simulator, fitted only on data before the start. "Higher" or '
            '"lower" means outside the range the method has missed by in the past, widened so that, with no action, '
            'about 20% of past periods would be rated outside it (placebo calibration on real data).',
            im.STATEMENT + ' The citywide figure is shown for context: a change everywhere points elsewhere.']))
    target = action_target(chosen)
    if target and st.button('Open this action in the tracker', key='impact_open'):
        request_navigation(st, *target)
    return results


def render_impact_panel(st, action):
    """Small read-only panel for the Action tracker page."""
    if action['review_status'] not in im.APPROVED:
        return None
    city = cd.load_city()
    rows = [a for a in im.approved_actions() if a['action_id'] == action['action_id']]
    if not rows:
        return None
    x = im.assess(city, rows[0])
    html(st, f'<div class="cs-card"><div class="cs-eyebrow">Impact</div><span class="cs-state '
             f'{STATE_CLASS.get(x["state"], "")}">{e(x["state_label"])}</span><p class="cs-note" style="margin-top:6px">'
             f'{e(im.describe(x) if x["state"] in ("higher", "lower", "within") else x.get("reason", ""))}</p>'
             f'<p class="cs-note">{e(im.STATEMENT)}</p></div>')
    return x


# ====================================================================== page: Executive report
def render_report(st, store=None, reviewer=None):
    from intelligence import report_pdf
    st.title('Executive report')
    st.caption('A PDF summary of signals, service and borough changes, Phase 5 decisions, actions and impact, built from '
               'the actual NYC data with periods and sources.')
    city = load_city(st)
    if city is None:
        return None
    html(st, '<div class="cs-card"><div class="cs-eyebrow">Contents</div>' + bullets([
        '1 Data coverage and periods', '2 Key early-warning signals', '3 Service performance changes',
        '4 Borough findings', '5 Recent request-level activity (separate 17-day dataset)', '6 Phase 5 decisions',
        '7 Actions awaiting approval', '8 Approved and ongoing actions', '9 Impact results',
        '10 Data limitations and sources']) + '</div>')
    owner = owner_of(reviewer)
    saved = ss.list_saved(owner) if owner else []
    appendix = st.checkbox('Include Appendix A: my saved What-if scenarios (simulated, clearly separated)', value=False,
                           key='report_appendix', disabled=owner is None)
    if owner is None:
        st.caption('Select a reviewer to include saved scenarios.')
    elif appendix:
        st.caption(f'{len(saved)} saved scenario(s) will be re-simulated from the current data and added after the '
                   'report, each page marked SIMULATED.' if saved else
                   'You have no saved scenarios: the appendix will say so. Nothing is generated automatically.')
    if st.button('Create PDF', type='primary', key='report_build'):
        with st.spinner('Building the report…'):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'report.pdf'
                ews = st.session_state.get('_ews_' + city.city_id)
                report_pdf.build(path, include_appendix=bool(appendix and owner), owner=owner, ews_report=ews)
                st.session_state['report_pdf'] = path.read_bytes()
    if st.session_state.get('report_pdf'):
        st.download_button('Download the report (PDF)', st.session_state['report_pdf'],
                           file_name=f'citysignal_executive_report_{city.latest_complete_month}.pdf',
                           mime='application/pdf', key='report_download')
    return None
