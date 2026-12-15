"""Early Warning, What-If Simulator and City Analyst inside the main CitySignal app (system/app.py).

The features themselves live in the intelligence package (early_warning.py, scenario.py, analyst.py and their
Streamlit pages in ui_pages.py / ui_insights.py). This module only connects them to the main application:

* page headers in the main app's design and the shared component styles mapped onto the main app's colours;
* the Early Warning alert panel on the Overview and the warning count for the sidebar;
* navigation between pages (Overview -> Early Warning, Early Warning -> What-If / City Analyst / Decision Case,
  City Analyst references -> any of them), using the main app's own `?page=` navigation;
* one Early Warning report per session, rebuilt automatically when the data, Stage 3 or Phase 5 outputs change.

Nothing here approves, changes or executes anything.
"""
from __future__ import annotations

import html
import os
import sqlite3
from pathlib import Path

from action_agent import ui_theme
from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import ui_insights as ux
from intelligence import ui_pages as up

PAGES = ('Early Warning', 'What-If Simulator', 'City Analyst')
ICONS = {'Early Warning': '⚠', 'What-If Simulator': '⇄', 'City Analyst': '✦'}
# Page names used by the shared intelligence pages -> pages of the main app.
TARGETS = {'Early warning': 'Early Warning', 'What-if simulator': 'What-If Simulator', 'City analyst': 'City Analyst',
           'Review queue': 'Decision Case', 'Action tracker': 'Decision Case', 'Decision case': 'Decision Case'}
REPORT_KEY = '_ews_' + 'nyc'          # the key ui_pages.early_warning_report uses for the configured city
SIGNATURE_KEY = '_ews_signature'
ESC = html.escape

# The shared page components use theme variables; these values are the main app's palette, so the pages
# look like the rest of CitySignal (navy #152B4A, blue #2457A7, gold #F3C968, borders #DCE6F3).
MAIN_TOKENS = {
    **ui_theme.LIGHT,
    'bg': '#F8FAFE', 'surface': '#FFFFFF', 'surface2': '#F4F7FC', 'border': '#DCE6F3', 'text': '#152B4A',
    'heading': '#152B4A', 'muted': '#657891', 'accent': '#F3C968', 'link': '#2457A7', 'navyBtn': '#152B4A',
    'navyBtnHover': '#0E1F37', 'navyBar': '#2457A7', 'nBg': '#E8F0FF', 'nTx': '#2457A7', 'summaryBg': '#F7FAFF',
    'summaryBorder': '#C9D8EE', 'expBar': '#B9C8DE', 'hlBg': '#FFF7E0',
}

HERO_CSS = """
.ip-hero { position: relative; overflow: hidden; background: linear-gradient(115deg, #0B203B 0%, #152B4A 52%, #24497A 100%);
  border-radius: 22px; padding: 32px 38px; margin-bottom: 24px; border-left: 5px solid #F3C968;
  box-shadow: 0 12px 28px rgba(21,43,74,0.14); }
.ip-hero::after { content: ""; position: absolute; width: 280px; height: 280px; border-radius: 50%;
  border: 1px solid rgba(255,255,255,0.12); right: -80px; top: -130px;
  box-shadow: 0 0 0 44px rgba(255,255,255,0.035), 0 0 0 92px rgba(255,255,255,0.025); pointer-events: none; }
.ip-eyebrow { color: #F3C968; font-size: 12px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin-bottom: 12px; }
.ip-title { color: #FFFFFF; font-size: clamp(26px, 3vw, 36px); font-weight: 800; line-height: 1.2; margin-bottom: 10px; }
.ip-text { color: #DCE6F3; font-size: 15px; line-height: 1.7; margin: 0; max-width: 860px; }
.ip-tags { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; }
.ip-tag { display: inline-flex; align-items: center; gap: 8px; padding: 7px 13px; border: 1px solid rgba(255,255,255,0.19);
  border-radius: 30px; background: rgba(255,255,255,0.10); color: #FFFFFF; font-size: 13px; font-weight: 600; }
.ip-alert { background: #FFFFFF; border: 1px solid #DCE6F3; border-left: 5px solid #D45669; border-radius: 18px;
  padding: 22px 26px; margin: 6px 0 14px; box-shadow: 0 8px 22px rgba(21,43,74,0.07); }
.ip-alert.calm { border-left-color: #15977A; }
.ip-alert-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.ip-alert-kicker { color: #D45669; font-size: 12px; font-weight: 800; letter-spacing: 1.6px; text-transform: uppercase; }
.ip-alert.calm .ip-alert-kicker { color: #15977A; }
.ip-alert-title { color: #152B4A; font-size: 21px; font-weight: 800; margin: 4px 0 2px; }
.ip-alert-sub { color: #657891; font-size: 14px; margin: 0; }
.ip-counts { display: flex; flex-wrap: wrap; gap: 8px; }
.ip-count { border-radius: 999px; padding: 6px 12px; font-size: 13px; font-weight: 700; background: #EEF2F7; color: #152B4A; }
.ip-count.red { background: #FDECEC; color: #B42318; } .ip-count.gold { background: #FFF2D6; color: #8A5A00; }
.ip-sig { display: grid; grid-template-columns: 118px 1fr auto; gap: 14px; align-items: start; padding: 12px 0;
  border-top: 1px solid #EEF2F7; }
.ip-sig:first-of-type { margin-top: 12px; }
.ip-att { display: inline-flex; justify-content: center; font-size: 12px; font-weight: 800; padding: 4px 10px; border-radius: 999px;
  background: #152B4A; color: #FFFFFF; white-space: nowrap; }
.ip-att.monitor { background: #FFFFFF; color: #152B4A; border: 1.5px solid #2457A7; }
.ip-att.note { background: #F4F7FC; color: #657891; border: 1px solid #DCE6F3; }
.ip-sig-title { font-weight: 800; color: #152B4A; font-size: 15px; }
.ip-sig-scope { color: #526984; font-size: 13px; margin-top: 2px; }
.ip-sig-mag { color: #152B4A; font-size: 14px; margin-top: 4px; }
.ip-cover { font-size: 12px; font-weight: 700; border-radius: 8px; padding: 3px 9px; white-space: nowrap; }
.ip-cover.no { background: #FFF2D6; color: #8A5A00; } .ip-cover.yes { background: #E8F0FF; color: #2457A7; }
.ip-links { background: #F7FAFF; border: 1px solid #C9D8EE; border-radius: 14px; padding: 16px 20px; margin: 14px 0 8px; }
.ip-links-title { color: #152B4A; font-weight: 800; font-size: 15px; margin-bottom: 4px; }
.ip-links-sub { color: #657891; font-size: 13px; margin: 0; }
@media (max-width: 760px) { .ip-sig { grid-template-columns: 1fr; } }
"""


# ====================================================================== setup and styling
def configure(data_root, action_db):
    """Point the intelligence features at the same data folder and action database as the main app
    (an explicit CIVICPULSE_DATA_DIR / CITYSIGNAL_ACTION_DB setting is kept)."""
    if data_root and not os.environ.get('CIVICPULSE_DATA_DIR'):
        os.environ['CIVICPULSE_DATA_DIR'] = str(data_root)
    if action_db and not os.environ.get('CITYSIGNAL_ACTION_DB'):
        os.environ['CITYSIGNAL_ACTION_DB'] = str(action_db)


def set_case_opener(create_case):
    """Let managers open a Problem Case when they decide to investigate an early-warning signal."""
    up.CASE_OPENER = create_case


def component_css():
    """The shared page components (cards, tables, badges, charts) with the main app's colours. Only component
    classes are included, so the main app's global theme, sidebar and other pages are not affected."""
    full = ui_theme.css('light')
    components = full[full.index('/* components */'):full.rindex('</style>')]
    variables = '; '.join(f'--{k}: {v}' for k, v in MAIN_TOKENS.items())
    return (f'<style>:root {{ {variables}; }}\n{components}\n{up.CSS}\n'
            '.cs-card h3, .cs-answer h3 { color: #152B4A; }\n</style>')


def page_css():
    return f'<style>{HERO_CSS}</style>'


def hero(st, eyebrow, title, text, tags=()):
    st.markdown(page_css(), unsafe_allow_html=True)
    tag_html = ''.join(f'<span class="ip-tag">{ESC(t)}</span>' for t in tags)
    st.markdown(f'<div class="ip-hero"><div class="ip-eyebrow">{ESC(eyebrow)}</div><div class="ip-title">{ESC(title)}</div>'
                f'<p class="ip-text">{ESC(text)}</p>' + (f'<div class="ip-tags">{tag_html}</div>' if tags else '')
                + '</div>', unsafe_allow_html=True)


class MainAppST:
    """Passes everything to Streamlit, except the shared pages' own title and the caption under it: the main
    app draws its own page header instead."""

    def __init__(self, st):
        self._st = st
        self._skip_caption = False

    def title(self, *args, **kwargs):
        self._skip_caption = True

    def caption(self, *args, **kwargs):
        if self._skip_caption:
            self._skip_caption = False
            return None
        return self._st.caption(*args, **kwargs)

    def __getattr__(self, name):
        self._skip_caption = False
        return getattr(self._st, name)


# ====================================================================== the Early Warning report
def _newest(pattern):
    return max((p.as_posix() for p in cd.PROJECT_ROOT.glob(pattern)), default='')


def _signature():
    """Changes whenever an input of the report changes: monthly data, saved Stage 3 scans, Phase 4 or Phase 5."""
    parts = [_newest('ml/ml_outputs/trends_anomalies/*/trend_scan.csv'),
             _newest('decision_agent/decision_outputs/*/decisions.json'),
             _newest('problem_detection/problem_detection_outputs/*/problems.json'), str(cd.data_root())]
    try:
        city = cd.load_city()
        for path in sorted(str(city.root / v) for k, v in city.config['sources'].items() if not k.endswith('_glob')):
            p = Path(path)
            parts.append(f'{p.name}:{p.stat().st_mtime_ns}' if p.exists() else p.name)
    except (FileNotFoundError, cd.CityNotAvailable, KeyError):
        parts.append('no-city-data')
    return '|'.join(parts)


def current_report(st, refresh=False):
    """The session's Early Warning report (shared with the Early Warning page and the City Analyst).
    Returns (report, error_message)."""
    signature = _signature()
    if refresh or st.session_state.get(SIGNATURE_KEY) != signature:
        st.session_state.pop(REPORT_KEY, None)
        st.session_state[SIGNATURE_KEY] = signature
    try:
        return up.early_warning_report(st, cd.load_cities()['default_city']), None
    except (FileNotFoundError, cd.CityNotAvailable) as error:
        st.session_state.pop(SIGNATURE_KEY, None)
        return None, str(error)


def warning_counts(report):
    if not report:
        return {'investigate': 0, 'not_covered': 0, 'total': 0, 'new_uncovered': 0}
    signals = report['signals']
    return {'investigate': report['counts']['investigate'], 'total': report['counts']['total'],
            'not_covered': sum(1 for s in signals if s['attention'] == 'investigate'
                               and not s['decision_coverage']['covered']),
            'emerging': report['counts']['potential_emerging_problem']}


def nav_label(name, report):
    """Sidebar label; Early Warning carries the number of signals to investigate (a notification indicator)."""
    label = f'{ICONS.get(name, "")}   {name}'
    if name == 'Early Warning' and report and report['counts']['investigate']:
        label += f'  ·  {report["counts"]["investigate"]} to investigate'
    return label


def sidebar_pulse_rows(report, error):
    """Extra rows for the sidebar's System Pulse card."""
    if error or report is None:
        return '<div class="sb-stat"><span>Early warnings</span><b>—</b></div>'
    c = warning_counts(report)
    return (f'<div class="sb-stat"><span>Early warnings to investigate</span><b class="sb-amber">{c["investigate"]}</b></div>'
            f'<div class="sb-stat"><span>…not covered by a decision</span><b class="sb-amber">{c["not_covered"]}</b></div>')


# ====================================================================== navigation
def go(st, page, state=None):
    """Open a page of the main app (the sidebar follows the `page` query parameter)."""
    for key, value in (state or {}).items():
        st.session_state[key] = value
    st.query_params['page'] = page
    st.rerun()


def _decision_key(decision_id=None, action_id=None):
    """The action tracker's decision_key for a Phase 5 decision or an action (newest, non-superseded first)."""
    path = cd.tracker_path()
    if not path.exists():
        return None
    con = sqlite3.connect(f'file:{path.resolve().as_posix()}?mode=ro', uri=True)
    try:
        if action_id:
            row = con.execute('SELECT decision_key FROM actions WHERE action_id = ?', (action_id,)).fetchone()
        else:
            row = con.execute('SELECT decision_key FROM decisions WHERE decision_id = ? ORDER BY '
                              'superseded_by_phase5_run IS NOT NULL, phase5_run_id DESC LIMIT 1', (decision_id,)).fetchone()
    except sqlite3.OperationalError:
        row = None
    finally:
        con.close()
    return row[0] if row else None


def apply_pending_navigation(st):
    """Called by app.py before the sidebar is drawn: carries out a link clicked on an intelligence page
    (City Analyst references, 'Open action' on a signal). Returns the page to open, or None."""
    request = st.session_state.pop(ux.NAV_KEY, None)
    if not request:
        return None
    page = TARGETS.get(request.get('page'))
    if page is None:
        return None
    state = dict(request.get('state') or {})
    if page == 'Decision Case':
        key = _decision_key(decision_id=state.get('decision_id'),
                            action_id=state.get('queue_action') or state.get('tracker_action'))
        if key:
            st.session_state['dc_decision_key'] = key
            for name in [k for k in st.session_state if str(k).startswith('dc_filter_')]:
                del st.session_state[name]   # the opened decision must be in the list
        if 'case' in st.query_params:
            del st.query_params['case']
    else:
        for key, value in state.items():
            st.session_state[key] = value
    st.query_params['page'] = page
    return page


def signal_state(signal_id):
    """Session values that open one signal on the Early Warning page with no filter hiding it."""
    return {'ews_signal': signal_id, 'ews_service': [], 'ews_area': [], 'ews_attention': [], 'ews_tier': [],
            'ews_type': [], 'ews_uncovered': False, 'ews_history': []}


# ====================================================================== Overview: alert panel
def render_overview_alerts(st, report, error, limit=4):
    """Early Warning alerts at the top of the Overview, so managers see them without opening another page."""
    st.markdown(page_css(), unsafe_allow_html=True)
    if report is None:
        st.markdown(f'<div class="ip-alert calm"><div class="ip-alert-kicker">Early Warning System</div>'
                    f'<div class="ip-alert-title">Early warnings are unavailable</div>'
                    f'<p class="ip-alert-sub">{ESC(error or "The city data could not be read.")}</p></div>',
                    unsafe_allow_html=True)
        return
    c = warning_counts(report)
    urgent = [s for s in report['signals'] if s['attention'] == 'investigate']
    shown = (urgent or report['signals'])[:limit]
    month = cd.month_label(report['data']['latest_complete_month'])
    if not report['signals']:
        st.markdown(f'<div class="ip-alert calm"><div class="ip-alert-kicker">Early Warning System</div>'
                    f'<div class="ip-alert-title">No early-warning signals</div><p class="ip-alert-sub">No unusual '
                    f'pattern was found in the data through {ESC(month)}.</p></div>', unsafe_allow_html=True)
        return
    title = (f'{c["investigate"]} early warning{"s" if c["investigate"] != 1 else ""} need investigation'
             if c['investigate'] else f'{c["total"]} signal(s) to monitor')
    counts = (f'<span class="ip-count red">{c["investigate"]} to investigate</span>'
              f'<span class="ip-count gold">{c["not_covered"]} not covered by a decision</span>'
              + (f'<span class="ip-count">{c["emerging"]} potential emerging problem(s)</span>' if c['emerging'] else '')
              + f'<span class="ip-count">{c["total"]} signals in total</span>')
    rows = ''.join(
        f'<div class="ip-sig"><span class="ip-att {ESC(s["attention"])}">{ESC(s["attention_label"])}</span>'
        f'<div><div class="ip-sig-title">#{i + 1} · {ESC(s["type_label"])}</div><div class="ip-sig-scope">{ESC(s["scope_label"])}'
        + (f' · {ESC(s["local_area"])}' if s['local_area'] else '') + f' · {ESC(s["tier_label"])}</div>'
        f'<div class="ip-sig-mag">{ESC(s["magnitude"]["text"])}</div></div>'
        + ('<span class="ip-cover yes">In a Phase 5 decision</span>' if s['decision_coverage']['covered']
           else '<span class="ip-cover no">Not in any decision</span>') + '</div>' for i, s in enumerate(shown))
    st.markdown(f'<div class="ip-alert"><div class="ip-alert-head"><div><div class="ip-alert-kicker">⚠ Early Warning '
                f'System · data through {ESC(month)}</div><div class="ip-alert-title">{ESC(title)}</div>'
                f'<p class="ip-alert-sub">Unusual patterns and potential emerging problems, found automatically. '
                f'Signals are for investigation; they do not change decisions or approvals.</p></div>'
                f'<div class="ip-counts">{counts}</div></div>{rows}</div>', unsafe_allow_html=True)
    columns = st.columns(len(shown) + 1)
    if columns[0].button('Open Early Warning', key='ov_ew_open', type='primary'):
        go(st, 'Early Warning')
    for i, s in enumerate(shown):
        if columns[i + 1].button(f'View signal #{i + 1}', key=f'ov_ew_sig_{i}',
                                 help=f'{s["type_label"]} · {s["scope_label"]}'):
            go(st, 'Early Warning', signal_state(s['signal_id']))


# ====================================================================== pages
def render_early_warning(st, store, reviewer=None):
    st.markdown(component_css(), unsafe_allow_html=True)
    hero(st, 'Intelligence · Early Warning System', 'Early Warning',
         'Unusual patterns and potential emerging problems across request volume, resolution time, satisfaction, open '
         'workload and local hotspots — checked against the Decision Agent\'s latest decisions. Signals guide '
         'investigation; they never change decisions, risk levels or approvals.',
         ('Attention levels', 'Evidence and sources', 'Signal history', 'Decision coverage'))
    report, error = current_report(st)
    if report is None:
        st.error(error)
        return None
    if report['data']['stage3_run'] == ew.STAGE3_IN_MEMORY:
        st.info('No saved Stage 3 scan files were found, so the Stage 3 trend and anomaly scans were run in memory '
                'with the same code and thresholds. Run Stage 3 (trend and anomaly detection) to keep a record of them.')
    if not report['data']['recent_window']:
        st.caption('Request-level extracts were not found, so repeat-location and ZIP-code hotspot signals are not '
                   'available. Monthly signals are complete.')
    chosen = up.render_early_warning(MainAppST(st), store, reviewer)
    if chosen:
        render_signal_links(st, chosen)
    return chosen


def render_signal_links(st, s):
    """Connects a signal to the rest of CitySignal: simulate it, ask the analyst about it, open its decision."""
    covered = s['decision_coverage']
    st.markdown('<div class="ip-links"><div class="ip-links-title">Follow up this signal</div><p class="ip-links-sub">'
                'Test a response in the What-If Simulator, ask the City Analyst, or open the Decision Case that '
                'already covers this scope.</p></div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    service, area = s.get('service'), s.get('area')
    can_simulate = service in cd.SERVICE_LABELS
    if c1.button('Simulate a response in What-If', key=f'ew_sim_{s["signal_id"]}', disabled=not can_simulate):
        state = {'sim_template': 'custom', 'sim_service': service,
                 'sim_areas': [area] if area in cd.AREA_LABELS else []}
        go(st, 'What-If Simulator', state)
    if not can_simulate:
        c1.caption('This signal covers all services; the simulator models one service at a time.')
    question = (f'Why did {cd.service_label(service).lower()} change' if service else 'What are the most concerning '
                'service trends') + (f' in {cd.area_label(area)}?' if area in cd.AREA_LABELS else '?')
    if c2.button('Ask the City Analyst', key=f'ew_ask_{s["signal_id"]}'):
        go(st, 'City Analyst', {'analyst_pending': question})
    if c3.button('Open Decision Case', key=f'ew_case_{s["signal_id"]}', disabled=not covered['covered']):
        key = _decision_key(decision_id=covered.get('decision_id'))
        go(st, 'Decision Case', {'dc_decision_key': key} if key else {})
    if not covered['covered']:
        c3.caption('No Phase 5 decision covers this scope yet.')


def render_simulator(st, store, reviewer=None):
    st.markdown(component_css(), unsafe_allow_html=True)
    hero(st, 'Intelligence · Scenario planning', 'What-If Simulator',
         'Explore hypothetical decisions before making them: change closing capacity, demand or where capacity '
         'works, compare the outcome with the baseline and with saved scenarios, and see the uncertainty range. '
         'Results are simulated estimates under stated assumptions — not forecasts and not decisions.',
         ('Baseline vs scenario', 'Uncertainty band', 'Sensitivity', 'Saved scenarios'))
    return up.render_simulator(MainAppST(st), store, reviewer)


def render_analyst(st, store, reviewer=None):
    st.markdown(component_css(), unsafe_allow_html=True)
    hero(st, 'Intelligence · Questions and answers', 'City Analyst',
         'Ask about CitySignal\'s actual data — service requests, open workload, satisfaction, early-warning signals, '
         'Phase 5 decisions, actions awaiting approval — or ask "what if" to run the simulator. Every answer cites its '
         'figures and sources. The analyst cannot approve, change or execute anything.',
         ('Evidence-based answers', 'Sources cited', 'What-if questions', 'Read-only'))
    report, _ = current_report(st)  # shared with Early Warning, so both pages show the same signals
    return up.render_analyst(MainAppST(st), store, reviewer)
