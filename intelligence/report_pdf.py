"""CitySignal Executive Intelligence Report (PDF).

The main report uses actual NYC data only, each figure with its period and source:

    1  Data coverage and periods          6  Phase 5 decisions
    2  Key early-warning signals          7  Actions awaiting approval
    3  Service performance changes        8  Approved and ongoing actions
    4  Borough findings                   9  Impact results
    5  Recent request-level activity     10 Data limitations and sources

Appendix A (optional, off by default) contains only What-if scenarios the reviewer explicitly saved. They are
re-simulated from the current data, every appendix page carries a SIMULATED band, and nothing from the appendix
is used in the main report. No scenario is ever generated automatically.

Request-level rules: the 17-day request-level window is reported as a separate dataset and never added to monthly
totals; the partial October 2026 monthly records are shown only as partial and never compared; missing and
partial days are marked; agency-marked duplicates stay in the totals; repeat matches are "possible repeat reports".

Everything is read-only: CSV files, the published Phase 5 run and the tracker (SQLite read-only mode).

    python -m intelligence.report_pdf --out citysignal_report.pdf [--appendix --owner Aya]
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from action_agent import timefmt
from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import impact as im
from intelligence import saved_scenarios as ss
from intelligence import scenario as sc
from intelligence import signal_history as sh
from intelligence.fmt import f_dec, f_int, f_pct, f_signed, join, pct_change

NAVY = '#13294B'
YELLOW = '#F2B705'
INK = '#1B1F27'
MUTED = '#525D6F'
RULE = '#D8DEE8'
RESOLUTION_MATURITY = im.RESOLUTION_MATURITY
TITLE = 'CitySignal Executive Intelligence Report'
SIM_BAND = 'SIMULATED — hypothetical scenario, not actual data and not a forecast'
RECENT_SOURCE = 'CitySignal_Data/processed/service_requests_incremental/*_processed.csv'
_SAFE = {'≥': '>=', '≤': '<=', '→': '->', '−': '-', '≈': '~', '✓': 'yes', '✗': 'no', ' ': ' ', ' ': ' '}


# ====================================================================== data collection (no rendering)
def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _rel(path):
    """Paths are shown relative to the CitySignal folder (no machine-specific prefixes)."""
    path = Path(str(path))
    for root in (cd.PROJECT_ROOT, cd.PROJECT_ROOT.parent):
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
    return path.name


def _src(label, path, locator=None):
    return {'label': label, 'path': _rel(path), 'locator': locator}


def coverage(city):
    months = city.complete_months
    res = city.resolution_series()
    mature = months[-1 - RESOLUTION_MATURITY] if len(months) > RESOLUTION_MATURITY else None
    sat = city.satisfaction_series()
    window = city.recent_window()
    partial = city.partial_month_totals()
    rows = [
        ['Monthly service requests (opened, closed, open at month end)', f'{cd.month_label(months[0])} – '
         f'{cd.month_label(months[-1])}', 'Complete months only', city.sources['monthly_flow']],
        ['Resolution time (requests closed in the month)', f'{cd.month_label(min(res))} – {cd.month_label(mature)}',
         f'Latest {RESOLUTION_MATURITY} months not mature, not used', city.sources['monthly_service']],
        ['Resolution satisfaction survey', f'{cd.month_label(min(sat))} – {cd.month_label(max(sat))}',
         f'Months with fewer than {im.MIN_RESPONSES} responses are not rated', city.sources['monthly_satisfaction']],
        ['Request-level records (separate dataset)', f'{window["start"]} – {window["end"]}',
         f'{window["calendar_days"]} calendar days, {len(window["gap_days"])} without data, '
         f'{len(window["partial_days"])} partial; never added to monthly totals', RECENT_SOURCE],
    ]
    for ym, p in sorted(partial.items()):
        rows.append([f'{cd.month_label(ym)} monthly records (PARTIAL)', cd.month_label(ym),
                     f'{f_int(p["opened"])} new requests recorded so far (partial); excluded from every comparison',
                     city.sources['monthly_flow']])
    return {'rows': rows, 'latest': months[-1], 'mature_resolution': mature, 'partial_months': sorted(partial),
            'window': window}


def _yoy(ym):
    return cd.add_months(ym, -12)


def service_performance(city):
    latest = city.latest_complete_month
    prev, year = cd.add_months(latest, -1), _yoy(latest)
    three = cd.add_months(latest, -3)
    mature = city.complete_months[-1 - RESOLUTION_MATURITY]
    rows = []
    for service in city.services():
        flow = city.flow_series(service)
        res = city.resolution_series(service)
        sat = city.satisfaction_series(service)
        new, new_prev, new_year = (flow.get(m, {}).get('opened') for m in (latest, prev, year))
        open_now, open_then = flow.get(latest, {}).get('open_end'), flow.get(three, {}).get('open_end')
        r_now, r_year = (res.get(m, {}).get('avg_hours') for m in (mature, _yoy(mature)))
        s_now = sat.get(latest)
        s_year = sat.get(year)
        rows.append({
            'service': service, 'label': cd.service_label(service), 'new': new, 'new_prev': new_prev, 'new_year': new_year,
            'new_vs_prev_pct': pct_change(new, new_prev), 'new_vs_year_pct': pct_change(new, new_year),
            'open_end': open_now, 'open_3m_ago': open_then, 'open_change_pct': pct_change(open_now, open_then),
            'resolution_hours': r_now, 'resolution_hours_year': r_year,
            'satisfaction_pct': s_now['rate'] if s_now and s_now['responses'] >= im.MIN_RESPONSES else None,
            'satisfaction_responses': s_now['responses'] if s_now else 0,
            'satisfaction_year_pct': s_year['rate'] if s_year and s_year['responses'] >= im.MIN_RESPONSES else None})
    return {'rows': rows, 'latest': latest, 'previous': prev, 'year_earlier': year, 'three_months_earlier': three,
            'mature_resolution': mature,
            'sources': [_src('Monthly request flow', city.sources['monthly_flow']),
                        _src('Monthly resolution time', city.sources['monthly_service']),
                        _src('Resolution satisfaction', city.sources['monthly_satisfaction'])]}


def borough_findings(city, signals):
    latest = city.latest_complete_month
    year, three = _yoy(latest), cd.add_months(latest, -3)
    rows = []
    for area in city.areas():
        flow = city.flow_series(None, area)
        mine = [s for s in signals if s['area'] == area]
        top = next((s for s in mine if s['attention'] == 'investigate'), mine[0] if mine else None)
        rows.append({'area': area, 'label': cd.area_label(area), 'new': flow.get(latest, {}).get('opened'),
                     'new_year': flow.get(year, {}).get('opened'),
                     'new_vs_year_pct': pct_change(flow.get(latest, {}).get('opened'), flow.get(year, {}).get('opened')),
                     'open_end': flow.get(latest, {}).get('open_end'), 'open_3m_ago': flow.get(three, {}).get('open_end'),
                     'open_change_pct': pct_change(flow.get(latest, {}).get('open_end'),
                                                   flow.get(three, {}).get('open_end')),
                     'signals': len(mine), 'investigate': sum(1 for s in mine if s['attention'] == 'investigate'),
                     'top_signal': (f'{top["type_label"]} · {top["scope_label"]}' if top else None)})
    return {'rows': rows, 'latest': latest, 'year_earlier': year, 'three_months_earlier': three,
            'note': 'Signals counted here are those whose scope is the borough (citywide signals are not included).'}


def recent_activity(city):
    q = city.recent_quality()
    window = city.recent_window()
    by_service = {}
    for r in city.recent_requests():
        row = by_service.setdefault(r['service'], {'requests': 0, 'with_coordinates': 0, 'agency_duplicates': 0})
        row['requests'] += 1
        row['with_coordinates'] += r['lat'] is not None
        row['agency_duplicates'] += r['agency_duplicate']
    return {'quality': q, 'window': window, 'by_service': by_service, 'daily': city.daily_counts(),
            'repeat_criteria': ew.REPEAT_CRITERIA}


def phase5(city):
    path, report = cd.latest_phase5()
    if not report:
        return {'available': False}
    decisions = report.get('decisions', [])
    counts, risks = {}, {}
    for d in decisions:
        counts[d.get('decision')] = counts.get(d.get('decision'), 0) + 1
        risks[d.get('risk_level')] = risks.get(d.get('risk_level'), 0) + 1
    rows = []
    for d in sorted(decisions, key=lambda d: d.get('review_priority_rank') or 999):
        scope = d.get('scope') or {}
        rows.append({'decision_id': d.get('decision_id'), 'decision': d.get('decision'), 'risk': d.get('risk_level'),
                     'scope': cd.scope_label(scope.get('complaint_type'), scope.get('borough_analysis')),
                     'finding': d.get('verified_summary') or '—', 'evidence': join(d.get('evidence_ids') or []) or '—'})
    return {'available': True, 'run_id': report.get('run_id'), 'generated_at_utc': report.get('generated_at_utc'),
            'counts': counts, 'risks': risks, 'rows': rows, 'source': _src('Phase 5 decisions', path)}


ACTION_COLUMNS = ('action_id, final_title, review_status, implementation_status, risk_level, priority_band, '
                  'required_role, owner, due_date, last_reviewed_by, last_reviewed_at_utc, complaint_type, borough, '
                  'decision_id')


def actions():
    if not cd.tracker_path().exists():
        return {'available': False, 'path': str(cd.tracker_path())}
    pending = cd.tracker_rows(f'SELECT {ACTION_COLUMNS} FROM v_action_dashboard WHERE review_status IN '
                              "('PENDING_REVIEW', 'DEFERRED') ORDER BY global_rank")
    approved = cd.tracker_rows(f'SELECT {ACTION_COLUMNS} FROM v_action_dashboard WHERE review_status IN '
                               "('APPROVED', 'APPROVED_MODIFIED') ORDER BY global_rank")
    return {'available': True, 'pending': pending, 'approved': approved, 'path': str(cd.tracker_path()),
            'source': _src('Action tracker (read-only)', cd.tracker_path(), 'v_action_dashboard')}


def collect(city_id=None, now=None, ews_report=None, include_appendix=False, owner=None):
    """Everything the report shows, as plain data (tests compare it with the source files)."""
    city = cd.load_city(city_id)
    report = ews_report or ew.build_report(city.city_id)
    history, history_path, _ = sh.load_or_build(city.city_id, build=False)
    sh.attach(report, history)
    data = {
        'generated_at_utc': now or _now(), 'city': city.name, 'coverage': coverage(city),
        'signals': {'counts': report['counts'], 'top': report['signals'][:12], 'total': len(report['signals']),
                    'stage3_run': report['data']['stage3_run'], 'history_built': history is not None,
                    'history_file': history_path.name if history else None},
        'services': service_performance(city), 'boroughs': borough_findings(city, report['signals']),
        'recent': recent_activity(city), 'phase5': phase5(city), 'actions': actions(),
        'impact': {'results': im.assess_all(city), 'statement': im.STATEMENT,
                   'calibration': {k: im.calibration(city, k) for k in im.INDICATORS}},
        'appendix': None,
    }
    if include_appendix:
        saved = ss.list_saved(owner)
        data['appendix'] = {'owner': owner, 'scenarios': [ss.rerun(city, record) for record in saved]}
    return data


# ====================================================================== rendering
def _clean(text):
    text = '' if text is None else str(text)
    for a, b in _SAFE.items():
        text = text.replace(a, b)
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _styles():
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    base = getSampleStyleSheet()
    ink, navy, muted = colors.HexColor(INK), colors.HexColor(NAVY), colors.HexColor(MUTED)
    return {
        'title': ParagraphStyle('t', parent=base['Title'], fontName='Helvetica-Bold', fontSize=22, leading=27,
                                textColor=navy, alignment=0, spaceAfter=6),
        'h1': ParagraphStyle('h1', parent=base['Heading1'], fontName='Helvetica-Bold', fontSize=15, leading=19,
                             textColor=navy, spaceBefore=4, spaceAfter=6),
        'h2': ParagraphStyle('h2', parent=base['Heading2'], fontName='Helvetica-Bold', fontSize=11.5, leading=15,
                             textColor=navy, spaceBefore=8, spaceAfter=4),
        'body': ParagraphStyle('b', parent=base['BodyText'], fontName='Helvetica', fontSize=9.5, leading=13,
                               textColor=ink, spaceAfter=5),
        'note': ParagraphStyle('n', parent=base['BodyText'], fontName='Helvetica-Oblique', fontSize=8.3, leading=11,
                               textColor=muted, spaceAfter=4),
        'cell': ParagraphStyle('c', parent=base['BodyText'], fontName='Helvetica', fontSize=8, leading=10, textColor=ink),
        'head': ParagraphStyle('hd', parent=base['BodyText'], fontName='Helvetica-Bold', fontSize=8, leading=10,
                               textColor=colors.white),
        'sim': ParagraphStyle('s', parent=base['BodyText'], fontName='Helvetica-Bold', fontSize=10, leading=13,
                              textColor=navy, backColor=colors.HexColor(YELLOW), borderPadding=(5, 6, 5, 6),
                              spaceBefore=4, spaceAfter=10),
    }


def _p(text, style):
    from reportlab.platypus import Paragraph
    return Paragraph(_clean(text), style)


def _table(columns, rows, widths, st):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle
    data = [[_p(c, st['head']) for c in columns]] + [[_p(v, st['cell']) for v in r] for r in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(NAVY)),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LINEBELOW', (0, 1), (-1, -1), 0.4, colors.HexColor(RULE)),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F7F9FD')]),
        ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4)]))
    return table


def _sources(items, st):
    return _p('Sources: ' + '; '.join(f'{s["label"]} ({s["path"]}' + (f', {s["locator"]}' if s.get('locator') else '')
                                      + ')' for s in items), st['note'])


def _daily_chart(days, width):
    """Bars per day; missing days drawn as hatched 'no data' slots, partial days lighter. Values from daily_counts()."""
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    height, left, bottom, top = 150, 34, 30, 14
    drawing = Drawing(width, height)
    values = [d['requests'] for d in days if d['requests'] is not None]
    peak = max(values) if values else 1
    slot = (width - left - 6) / max(len(days), 1)
    plot_h = height - bottom - top
    for k in (0, 0.5, 1):
        y = bottom + plot_h * k
        drawing.add(Line(left, y, width - 4, y, strokeColor=colors.HexColor(RULE), strokeWidth=0.5))
        drawing.add(String(left - 4, y - 3, f_int(peak * k), fontName='Helvetica', fontSize=6.5, textAnchor='end',
                           fillColor=colors.HexColor(MUTED)))
    for i, d in enumerate(days):
        x = left + i * slot + slot * 0.15
        w = slot * 0.7
        if d['requests'] is None:
            drawing.add(Rect(x, bottom, w, plot_h * 0.25, fillColor=colors.white, strokeColor=colors.HexColor(MUTED),
                             strokeWidth=0.6, strokeDashArray=[2, 2]))
            drawing.add(String(x + w / 2, bottom + plot_h * 0.25 + 3, 'no data', fontName='Helvetica', fontSize=5.5,
                               textAnchor='middle', fillColor=colors.HexColor(MUTED)))
        else:
            h = plot_h * d['requests'] / peak
            fill = colors.HexColor('#B9C4D8') if d['coverage'] == 'partial' else colors.HexColor(NAVY)
            drawing.add(Rect(x, bottom, w, h, fillColor=fill, strokeColor=None))
        drawing.add(String(x + w / 2, bottom - 10, d['day'][8:10], fontName='Helvetica', fontSize=6.5,
                           textAnchor='middle', fillColor=colors.HexColor(MUTED)))
    drawing.add(String(left, 6, 'Day of month (30 Sep – 16 Oct 2026). Navy: full day · light: partial day · dashed: '
                       'no data (a gap in the extracts, not a fall in requests).', fontName='Helvetica', fontSize=6.5,
                       fillColor=colors.HexColor(MUTED)))
    return drawing


def _word(code):
    return str(code or '').replace('_', ' ').capitalize()


def _pct(v):
    return f_pct(v) if v is not None else '—'


def _story(data, st, width):
    from reportlab.platypus import CondPageBreak, NextPageTemplate, PageBreak, Spacer
    story = []
    add = story.append
    gen = timefmt.timestamp(data['generated_at_utc'])
    cov = data['coverage']
    # ---------------------------------------------------------------- cover / summary
    add(_p(TITLE, st['title']))
    add(_p(f'{data["city"]} · generated {gen}', st['body']))
    add(_p(f'Monthly data complete through {cd.month_label(cov["latest"])}. '
           + (f'{join(cd.month_label(m) for m in cov["partial_months"])} is incomplete: shown only as partial and '
              'excluded from every comparison. ' if cov['partial_months'] else '')
           + 'Every figure in sections 1–10 comes from actual NYC records, with its period and source. '
           + ('Appendix A contains saved What-if scenarios: simulations, clearly separated and labelled.'
              if data['appendix'] is not None else 'No simulations are included in this report.'), st['body']))
    c = data['signals']['counts']
    pending = len(data['actions'].get('pending', [])) if data['actions']['available'] else None
    approved = len(data['actions'].get('approved', [])) if data['actions']['available'] else None
    summary = [['Early-warning signals', f'{data["signals"]["total"]} ({c["investigate"]} to investigate, '
                f'{c["not_covered"]} not in a Phase 5 decision)'],
               ['Phase 5 decisions (latest run)', f'{sum(data["phase5"]["counts"].values())} · run '
                f'{data["phase5"]["run_id"]}' if data['phase5']['available'] else 'No published run found'],
               ['Actions awaiting approval', f_int(pending) if pending is not None else 'Tracker not found'],
               ['Approved actions', f_int(approved) if approved is not None else 'Tracker not found'],
               ['Impact assessments with a result', str(sum(1 for r in data['impact']['results']
                                                            if r['state'] in ('higher', 'lower', 'within')))]]
    add(_table(['At a glance', ''], summary, [width * 0.38, width * 0.62], st))
    add(Spacer(1, 8))
    # ---------------------------------------------------------------- 1 coverage
    add(_p('1. Data coverage and periods', st['h1']))
    add(_table(['Dataset', 'Period', 'Notes', 'Source'], cov['rows'],
               [width * 0.27, width * 0.18, width * 0.33, width * 0.22], st))
    add(_p('The request-level records are a separate dataset (17 calendar days): they are never added to monthly '
           'totals and never used to fill a monthly figure. The partial October 2026 monthly records are never '
           'combined with the request-level records or compared with full months.', st['note']))
    # ---------------------------------------------------------------- 2 signals
    add(CondPageBreak(160))
    add(_p('2. Key early-warning signals', st['h1']))
    add(_p(f'{data["signals"]["total"]} signals from Stage 3 scan {data["signals"]["stage3_run"]}, the monthly flow and '
           f'the request-level window: {c["confirmed_observation"]} confirmed observations, {c["statistical_pattern"]} '
           f'unusual statistical patterns, {c["potential_emerging_problem"]} potential emerging problems. Attention levels '
           'rank follow-up; they are not the Decision Agent\'s risk levels.', st['body']))
    rows = []
    for s in data['signals']['top']:
        h = s.get('history') or {}
        cover = s['decision_coverage']
        rows.append([s['attention_label'], f'{s["type_label"]} · {s["scope_label"]}'
                     + (f' · {s["local_area"]}' if s.get('local_area') else ''), s['magnitude']['text'],
                     s['period']['label'], s['tier_label'], h.get('label', 'History not built'),
                     f'{_word(cover["decision"])} ({cover["risk_level"].lower()} risk)' if cover['covered']
                     else 'Not covered'])
    add(_table(['Attention', 'Signal', 'Magnitude', 'Period', 'Evidence type', 'History', 'Phase 5'], rows,
               [width * x for x in (0.11, 0.24, 0.2, 0.11, 0.11, 0.1, 0.13)], st))
    add(_p('History status compares the signal with its own reconstructed monthly record (Stage 3 re-run month by '
           'month from January 2025 with the same method)' + (f', file {data["signals"]["history_file"]}.'
                                                             if data['signals']['history_built'] else
                                                             '; the history file has not been built for this data '
                                                             '(python -m intelligence.early_warning --history).'),
           st['note']))
    # ---------------------------------------------------------------- 3 services
    sp = data['services']
    add(CondPageBreak(160))
    add(_p('3. Service performance changes (citywide)', st['h1']))
    rows = [[r['label'], f_int(r['new']), _pct(r['new_vs_prev_pct']), _pct(r['new_vs_year_pct']), f_int(r['open_end']),
             _pct(r['open_change_pct']),
             f'{f_dec(r["resolution_hours"])} h (a year earlier {f_dec(r["resolution_hours_year"])} h)'
             if r['resolution_hours'] is not None else '—',
             (f'{f_pct(r["satisfaction_pct"], 1, False)} ({f_int(r["satisfaction_responses"])} responses)'
              if r['satisfaction_pct'] is not None else f'Not rated ({f_int(r["satisfaction_responses"])} responses)')]
            for r in sp['rows']]
    L, P, Y = (cd.month_label(sp[k], True) for k in ('latest', 'previous', 'year_earlier'))
    add(_table([f'Service', f'New requests {L}', f'vs {P}', f'vs {Y}', f'Open at end of {L}',
                f'Open vs {cd.month_label(sp["three_months_earlier"], True)}',
                f'Avg resolution {cd.month_label(sp["mature_resolution"], True)}', f'Satisfied {L}'], rows,
               [width * x for x in (0.13, 0.1, 0.09, 0.09, 0.1, 0.11, 0.2, 0.18)], st))
    add(_p(f'Resolution time uses {cd.month_label(sp["mature_resolution"])}, the latest mature month (the latest '
           f'{RESOLUTION_MATURITY} months still contain requests that are not yet closed). Satisfaction is rated only with '
           f'at least {im.MIN_RESPONSES} responses.', st['note']))
    add(_sources(sp['sources'], st))
    # ---------------------------------------------------------------- 4 boroughs
    b = data['boroughs']
    add(CondPageBreak(150))
    add(_p('4. Borough findings (all five services)', st['h1']))
    rows = [[r['label'], f_int(r['new']), _pct(r['new_vs_year_pct']), f_int(r['open_end']), _pct(r['open_change_pct']),
             f'{r["signals"]} ({r["investigate"]} to investigate)', r['top_signal'] or '—'] for r in b['rows']]
    add(_table(['Borough', f'New requests {cd.month_label(b["latest"], True)}',
                f'vs {cd.month_label(b["year_earlier"], True)}', f'Open at end of {cd.month_label(b["latest"], True)}',
                f'Open vs {cd.month_label(b["three_months_earlier"], True)}', 'Signals', 'Leading signal'], rows,
               [width * x for x in (0.12, 0.11, 0.09, 0.11, 0.11, 0.14, 0.32)], st))
    add(_p(b['note'] + ' Requests without a borough (UNSPECIFIED) are in citywide totals but not in this table.',
           st['note']))
    # ---------------------------------------------------------------- 5 recent activity
    r = data['recent']
    q, w = r['quality'], r['window']
    add(CondPageBreak(260))
    add(_p('5. Recent request-level activity (separate 17-day dataset)', st['h1']))
    add(_p(f'{f_int(q["distinct_requests"])} distinct requests created {w["start"]} – {w["end"]} '
           f'({f_int(q["rows_read"])} rows read from {len(w.get("files", []))} overlapping extracts; '
           f'{f_int(q["extra_copies_removed"])} extra copies of the same request removed). Coverage: '
           f'{w["full_days"]} full days, partial days {join(w["partial_days"]) or "none"}, no data for '
           f'{join(w["gap_days"]) or "none"}. These counts are not monthly totals.', st['body']))
    add(_daily_chart(r['daily'], width))
    rows = [[cd.service_label(k), f_int(v['requests']), f_int(v['with_coordinates']), f_int(v['agency_duplicates'])]
            for k, v in sorted(r['by_service'].items())]
    rows.append(['All services', f_int(q['distinct_requests']), f_int(q['valid_coordinates']),
                 f_int(q['agency_duplicates'])])
    add(_table(['Service', 'Requests (all kept in totals)', 'With valid NYC coordinates', 'Agency-marked duplicates'],
               rows, [width * 0.3, width * 0.23, width * 0.24, width * 0.23], st))
    add(_p(f'{f_int(q["missing_coordinates"])} requests have no coordinates: they stay in service and borough totals '
           f'and are left out of map and location analysis only. {f_int(q["agency_duplicates"])} requests are marked by '
           'the agency as duplicates: they stay in the dataset and the totals and are left out of repeat-location '
           f'counts. {f_int(q["possible_repeat_groups"])} locations have possible repeat reports '
           f'({f_int(q["possible_repeat_requests"])} requests). ' + r['repeat_criteria'], st['note']))
    # ---------------------------------------------------------------- 6 phase 5
    p5 = data['phase5']
    add(CondPageBreak(150))
    add(_p('6. Phase 5 decisions', st['h1']))
    if p5['available']:
        add(_p(f'Run {p5["run_id"]}, published {timefmt.timestamp(p5["generated_at_utc"])}: '
               + join(f'{v} {k}' for k, v in sorted(p5['counts'].items())) + '; risk '
               + join(f'{v} {k}' for k, v in sorted(p5['risks'].items())) + '. Decisions and risk levels are shown as '
               'published by the Decision Agent; this report does not change them.', st['body']))
        add(_table(['Decision', 'Risk', 'Scope', 'Verified finding', 'Evidence'],
                   [[_word(x['decision']), x['risk'], x['scope'], x['finding'], x['evidence']] for x in p5['rows']],
                   [width * x for x in (0.15, 0.09, 0.27, 0.35, 0.14)], st))
        add(_sources([p5['source']], st))
    else:
        add(_p('No completed Phase 5 run was found, so there are no decisions to report.', st['body']))
    # ---------------------------------------------------------------- 7, 8 actions
    a = data['actions']
    add(CondPageBreak(150))
    add(_p('7. Actions awaiting approval', st['h1']))
    if not a['available']:
        add(_p(f'The action tracker was not found ({a["path"]}), so no actions can be reported. Run the Action Agent '
               'first (python run_citysignal_action_agent.py).', st['body']))
    else:
        add(_p(f'{len(a["pending"])} actions awaiting a decision (pending review or deferred), highest priority first. '
               'Once approved, the agent can do its own analysis tasks; people do everything else.', st['body']))
        if a['pending']:
            shown = a['pending'][:15]
            add(_table(['Priority', 'Risk', 'Action', 'Status', 'Decided by role'],
                       [[x['priority_band'], x['risk_level'], x['final_title'], x['review_status'].replace('_', ' ').title(),
                         x['required_role'].replace('_', ' ')] for x in shown],
                       [width * x for x in (0.08, 0.09, 0.53, 0.14, 0.16)], st))
            if len(a['pending']) > len(shown):
                add(_p(f'{len(a["pending"]) - len(shown)} further actions are listed in the Review queue.', st['note']))
        add(CondPageBreak(120))
        add(_p('8. Approved and ongoing actions', st['h1']))
        if a['approved']:
            add(_table(['Action', 'Progress', 'Owner', 'Approved by', 'Due'],
                       [[x['final_title'], (x['implementation_status'] or '').replace('_', ' ').title(),
                         x['owner'] or 'Not assigned', f'{x["last_reviewed_by"]} · '
                         f'{timefmt.timestamp(x["last_reviewed_at_utc"])}',
                         timefmt.day_label(x['due_date']) if x.get('due_date') else '—'] for x in a['approved']],
                       [width * x for x in (0.38, 0.1, 0.12, 0.28, 0.12)], st))
        else:
            add(_p('No action has been approved yet.', st['body']))
        add(_sources([a['source']], st))
    if not a['available']:
        add(_p('8. Approved and ongoing actions', st['h1']))
        add(_p('Not available: the action tracker was not found.', st['body']))
    # ---------------------------------------------------------------- 9 impact
    imp = data['impact']
    add(CondPageBreak(150))
    add(_p('9. Impact results', st['h1']))
    add(_p(imp['statement'] + ' For each approved action that targets a measured indicator, the months after the '
           'action started are compared with the seasonal expectation fitted on the months before it (and with the '
           'citywide figure for context). Ratings are "higher", "lower" or "within normal variation"; insufficient '
           'or missing data is stated as such.', st['body']))
    if imp['results']:
        add(_table(['Action', 'Indicator', 'Periods', 'Result'],
                   [[x['title'], im.INDICATORS.get(x.get('indicator'), {}).get('label', '—'),
                     (f'before {join(cd.month_label(m, True) for m in x["before_months"])}; after '
                      f'{join(cd.month_label(m, True) for m in x.get("after_months", [])) or "none yet"}'
                      if x.get('before_months') else '—'),
                     f'{x["state_label"]}. {im.describe(x)}'] for x in imp['results']],
                   [width * x for x in (0.3, 0.17, 0.2, 0.33)], st))
    else:
        add(_p('No approved actions to assess.' if a['available'] else 'Not available: the action tracker was not found.',
               st['body']))
    cal = [f'{im.INDICATORS[k]["label"]}: band ×{f_dec(v["factor"], 2)} ({v["tests"]} past periods)'
           for k, v in imp['calibration'].items() if v.get('factor')]
    add(_p('Normal variation is calibrated on past periods with no action so that about 20% of them are rated outside '
           'it (in-sample calibration): ' + '; '.join(cal) + '.', st['note']))
    # ---------------------------------------------------------------- 10 limitations
    add(CondPageBreak(160))
    add(_p('10. Data limitations and sources', st['h1']))
    for item in LIMITATIONS:
        add(_p('– ' + item, st['body']))
    add(_p('Full provenance: DATA_PROVENANCE.md in the CitySignal project.', st['note']))
    # ---------------------------------------------------------------- appendix
    if data['appendix'] is not None:
        story.extend(_appendix(data['appendix'], st, width))
    return story


LIMITATIONS = [
    'Monthly figures are complete through the latest complete month only; the incomplete current month is excluded '
    'from every comparison, trend and rating.',
    'The request-level window covers 17 calendar days with 4 days missing and 3 partial: it cannot show whether '
    'local patterns are new, growing or seasonal, and missing days are gaps in the extracts, not falls in demand.',
    'Possible repeat reports are matched by location, service and time only; NYC 311 has no confirmed-duplicate field.',
    'ZIP-code counts are not adjusted for population.',
    'Resolution satisfaction comes from a voluntary survey; months with fewer than 30 responses are not rated.',
    'Signals, decisions and impact results describe what the data shows. They do not establish causes, and a change '
    'after an action is not evidence that the action caused it.',
    'Impact ratings need at least 2 complete months after an action starts; recently approved actions are waiting '
    'for data.',
]


def _appendix(appendix, st, width):
    from reportlab.platypus import CondPageBreak, NextPageTemplate, PageBreak, Spacer
    out = [NextPageTemplate('appendix'), PageBreak()]
    add = out.append
    add(_p('Appendix A. Saved What-if scenarios (SIMULATED)', st['title']))
    add(_p(SIM_BAND, st['sim']))
    add(_p('This appendix is separate from the report above and contains only scenarios that '
           f'{appendix["owner"] or "the reviewer"} explicitly saved in the What-if simulator. Each is re-simulated from '
           'the current data when the report is generated. These are hypothetical "what if" calculations under stated '
           'assumptions: they are not observations, forecasts, predictions or decisions, and none of them is used in '
           'sections 1–10.', st['body']))
    if not appendix['scenarios']:
        add(_p('No saved scenarios. Nothing else is added: scenarios are never generated automatically.', st['body']))
        return out
    for i, r in enumerate(appendix['scenarios'], 1):
        saved = r.get('saved') or {}
        total = r['total']
        b, s = total['baseline_summary'], total['scenario_summary']
        end = cd.month_label(r['months'][-1])
        add(CondPageBreak(320))
        add(_p(f'A.{i} {r["name"]}', st['h1']))
        add(_p(SIM_BAND, st['sim']))
        params = [['Service', r['service_label']], ['Boroughs', 'All five' if len(r['areas']) >= 5 else
                   join(cd.area_label(x) for x in r['areas'])],
                  ['Horizon', f'{r["horizon"]} months after {cd.month_label(r["start_from"])} '
                              f'({cd.month_label(r["months"][0])} – {end})'],
                  ['Parameters', sc.describe(r['params']) + (f'; change starts in month {r["params"].get("start_month")}'
                                                             if r['params'].get('start_month') else '')],
                  ['Created', timefmt.timestamp(saved.get('created_at_utc'))],
                  ['Last modified', timefmt.timestamp(saved.get('modified_at_utc'))],
                  ['Data at save / now', f'{cd.month_label(saved.get("data_through_at_save"))} / '
                                         f'{cd.month_label(r["start_from"])}'
                   + (' — the data has changed since the scenario was saved, so results differ from what was seen then.'
                      if saved.get('data_changed') else '')]]
        add(_table(['Scenario', ''], params, [width * 0.25, width * 0.75], st))
        add(Spacer(1, 6))
        add(_table(['Simulated result at end of ' + end, 'Baseline (no change)', 'Scenario'],
                   [['Requests open', f_int(b['open_end']), f_int(s['open_end'])],
                    ['Difference from baseline', '', f'{f_signed(s["open_end"] - b["open_end"])} '
                     f'({_pct(pct_change(s["open_end"], b["open_end"]))})'],
                    ['Uncertainty range (back-test 10th–90th percentile)', '',
                     f'{f_int(total["band"]["low"][-1])} – {f_int(total["band"]["high"][-1])}'],
                    ['Requests closed vs new', f_pct(b['clearance_pct'], 0, False), f_pct(s['clearance_pct'], 0, False)],
                    ['Confidence', '', r['confidence'].capitalize()]],
                   [width * 0.46, width * 0.24, width * 0.3], st))
        add(_p(sc.headline(r), st['body']))
        if r['capacity_not_observable']:
            add(_p('Low confidence: in ' + join(cd.area_label(x) for x in r['capacity_not_observable']) + ' almost every '
                   'request is closed within the month, so closures show demand rather than maximum capacity. Holding '
                   'capacity fixed while demand changes makes the simulated queue grow or shrink far more than it '
                   'would in practice; treat these figures as illustrative only.', st['sim']))
        add(_p('Assumptions', st['h2']))
        for item in r['assumptions']:
            add(_p('– ' + item, st['body']))
        add(_p('Limitations and uncertainty', st['h2']))
        for item in r['limitations']:
            add(_p('– ' + item, st['body']))
    return out


def _page(kind):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4

    def draw(canvas, doc):
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(NAVY))
        canvas.rect(0, h - 26, w, 26, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor(YELLOW))
        canvas.rect(18 * 2.8346, h - 21, 16, 16, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor(NAVY))
        canvas.setFont('Helvetica-Bold', 9)
        canvas.drawCentredString(18 * 2.8346 + 8, h - 16.5, 'CS')
        canvas.setFillColor(colors.white)
        canvas.drawString(18 * 2.8346 + 24, h - 16.5, 'CitySignal · New York City')
        if kind == 'appendix':
            canvas.setFillColor(colors.HexColor(YELLOW))
            canvas.rect(0, h - 44, w, 18, fill=1, stroke=0)
            canvas.setFillColor(colors.HexColor(NAVY))
            canvas.setFont('Helvetica-Bold', 9)
            canvas.drawCentredString(w / 2, h - 38, _SAFE_TEXT(SIM_BAND))
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.setFont('Helvetica', 7.5)
        footer = ('Appendix A — simulated scenarios, not actual data' if kind == 'appendix'
                  else 'Actual NYC data · figures with periods and sources')
        canvas.drawString(18 * 2.8346, 14, footer)
        canvas.drawRightString(w - 18 * 2.8346, 14, f'Page {doc.page}')
        canvas.restoreState()
    return draw


def _SAFE_TEXT(text):
    for a, b in _SAFE.items():
        text = text.replace(a, b)
    return text


def render(data, path):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                          bottomMargin=14 * mm, title=TITLE, author='CitySignal',
                          subject=f'{data["city"]} · data through {data["coverage"]["latest"]}')
    width = A4[0] - 36 * mm
    main = Frame(18 * mm, 14 * mm, width, A4[1] - 30 * mm, id='main')
    appendix = Frame(18 * mm, 14 * mm, width, A4[1] - 36 * mm, id='appendix')
    doc.addPageTemplates([PageTemplate('main', [main], onPage=_page('main')),
                          PageTemplate('appendix', [appendix], onPage=_page('appendix'))])
    doc.build(_story(data, _styles(), width))
    return path


def build(path, city_id=None, include_appendix=False, owner=None, now=None, ews_report=None):
    """Collect and render; returns (path, data)."""
    data = collect(city_id, now=now, ews_report=ews_report, include_appendix=include_appendix, owner=owner)
    return render(data, path), data


def main(argv=None):
    parser = argparse.ArgumentParser(description='Write the CitySignal Executive Intelligence Report (PDF).')
    parser.add_argument('--out', default='citysignal_executive_report.pdf')
    parser.add_argument('--appendix', action='store_true', help='Add Appendix A: the owner\'s saved What-if scenarios')
    parser.add_argument('--owner', default=None, help='Whose saved scenarios to include (with --appendix)')
    args = parser.parse_args(argv)
    path, data = build(args.out, include_appendix=args.appendix, owner=args.owner)
    extra = (f' · Appendix A with {len(data["appendix"]["scenarios"])} saved scenario(s)' if data['appendix'] is not None
             else '')
    print(f'Written: {path}{extra}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
