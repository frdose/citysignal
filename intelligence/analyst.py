"""CitySignal AI City Analyst: answers questions from CitySignal's own data and outputs.

How it answers:
1. The question is routed to one of a fixed set of read-only data tools (monthly data, Stage 3 scans, Phase 4
   problems, Phase 5 decisions, the action tracker, the Early Warning System). Routing is deterministic; when the
   local Qwen model (qwen3:8b via a loopback Ollama endpoint, as used by Phases 4 and 5) is running, it helps
   route questions the rules do not recognise.
2. The tool returns facts with their figures, periods and sources, plus a table or chart.
3. The answer text is written from those facts. If Qwen is available it may rephrase them, but its wording is
   only used when (a) every number it contains appears in the facts, (b) every borough and service it names is in
   the facts, (c) it adds no causal wording that the facts do not contain, and (d) it still carries at least one
   figure; otherwise the deterministic wording is kept. Sources and references always come from the tools.
4. Follow-up questions keep the previous question's context (intent, service, borough, IDs) for whatever the new
   question does not say, and the answer shows how it was interpreted.

The analyst cannot approve, reject, modify or execute anything: it has no write access (the tracker is opened
read-only) and requests to act are answered with where and by whom that can be done.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import scenario as sc
from intelligence.fmt import f_dec, f_int, f_pct, f_signed, join, pct_change

SERVICE_WORDS = {
    'DAMAGED TREE': ('damaged tree', 'damaged-tree', 'tree', 'trees', 'parks', 'dpr'),
    'ILLEGAL PARKING': ('illegal parking', 'parking', 'nypd', 'blocked driveway', 'hydrant'),
    'HEAT/HOT WATER': ('heat/hot water', 'hot water', 'heat', 'heating', 'hpd', 'boiler'),
    'MISSED COLLECTION': ('missed collection', 'garbage', 'trash', 'recycling', 'sanitation', 'dsny', 'collection'),
    'STREET CONDITION': ('street condition', 'pothole', 'potholes', 'road', 'roads', 'street', 'dot'),
}
AREA_WORDS = {'BRONX': ('bronx',), 'BROOKLYN': ('brooklyn',), 'MANHATTAN': ('manhattan',), 'QUEENS': ('queens',),
              'STATEN ISLAND': ('staten island', 'staten')}
ACT_WORDS = re.compile(r'\b(approve|approving|reject|defer|modify|execute|run the action|assign|mark (it|this|the)|'
                       r'update (the )?status|close (the|this) action|send|dispatch|deploy)\b', re.I)
INTENTS = {
    'act_request': 'A request to approve, reject, modify, assign or execute something.',
    'other_city': 'A question about a city other than New York City.',
    'satisfaction': 'Resolution satisfaction and the reasons dissatisfied respondents gave.',
    'pending_approvals': 'Which actions are awaiting approval or review.',
    'decision_evidence': 'The evidence behind a Phase 5 decision or an action.',
    'decisions': 'Which Phase 5 decisions were made, for a service, a borough or citywide.',
    'what_if': 'A hypothetical change (capacity, demand, moving capacity between boroughs) run in the What-if simulator.',
    'why_change': 'Why something increased, decreased or changed.',
    'open_workload': 'Where unresolved (open) requests are highest.',
    'worsened': 'What got worse compared with the previous month or reporting period.',
    'concerning': 'The most concerning trends, signals or emerging problems.',
    'hotspots': 'Local hotspots, ZIP codes or repeated requests at one location.',
    'latest_changes': 'What changed in the latest available data.',
    'trend': 'The trend of requests for a service or area.',
}
SUGGESTED = {
    'Trends': ['Why did damaged-tree requests increase in Queens?', 'What changed in the latest available data?',
               'How many street condition requests in Brooklyn?'],
    'Workload': ['Which areas have the highest unresolved request volumes?',
                 'Which problems have worsened compared with the previous month?'],
    'Decisions and actions': ['What decisions were made for the Bronx?',
                              'What evidence supports the decision for Damaged Tree in Queens?',
                              'Which actions are awaiting approval?'],
    'What-if': ['What if closing capacity for heat/hot water in Brooklyn increases by 20%?',
                'What happens if street condition requests in Queens rise 15% over 6 months?'],
    'Signals': ['What are the most concerning service trends?', 'Where are the illegal parking hotspots?'],
    'Satisfaction': ['Why are residents dissatisfied with illegal parking in Manhattan?'],
}
EXAMPLES = ['Why did damaged-tree requests increase in Queens?', 'Which areas have the highest unresolved request volumes?',
            'What are the most concerning service trends?', 'Which problems have worsened compared with the previous month?',
            'What evidence supports the decision for Damaged Tree in Queens?', 'Which actions are awaiting approval?',
            'What changed in the latest available data?', 'Why are residents dissatisfied with illegal parking in Manhattan?']
OTHER_CITY = re.compile(r'\b(dubai|london|paris|chicago|los angeles|boston|tokyo|singapore|abu dhabi|other cit(y|ies)|'
                        r'another city|second city)\b', re.I)
FOLLOW_UP = re.compile(r'^\s*(and|what about|how about|same for|now for|also|ok,? and|then)\b|\b(there|that one|those|'
                       r'same scope|for it)\b', re.I)
CAUSAL = re.compile(r'\b(because|due to|caused|causing|led to|leads to|result of|as a result|driven by|owing to|'
                    r'thanks to|attributable)\b', re.I)
SCOPED_INTENTS = ('trend', 'why_change', 'worsened', 'concerning', 'hotspots', 'decision_evidence', 'satisfaction',
                  'open_workload', 'decisions', 'what_if')
# Hypothetical questions go to the simulator. Approving, rejecting or executing is still refused, even as a "what if".
WHAT_IF = re.compile(r'\b(what if|what happens if|what would happen|what will happen if|suppose|imagine|simulat\w*|'
                     r'scenarios?|hypothetical\w*|if we (add|increase|reduce|cut|move|shift|hire|lose|double|halve|'
                     r'reallocate|transfer|redeploy))\b', re.I)
STRONG_ACT = re.compile(r'\b(approve|approving|reject|defer|execute)\b', re.I)
DECISIONS = re.compile(r'\b(decisions?|decided|decision agent)\b', re.I)


def parse(question):
    q = ' ' + question.lower().replace('-', ' ') + ' '
    services = [s for s, words in SERVICE_WORDS.items() if any(f' {w.replace("-", " ")} ' in q or f' {w}s ' in q
                                                                for w in words)]
    # 'street' alone is ambiguous next to other services; keep the most specific match
    if len(services) > 1 and 'STREET CONDITION' in services and 'street condition' not in q and 'pothole' not in q:
        services.remove('STREET CONDITION')
    areas = [a for a, words in AREA_WORDS.items() if any(w in q for w in words)]
    ids = re.findall(r'\b([adp]_[0-9a-f]{8,16})\b', question)
    return {'services': services, 'areas': areas, 'ids': ids, 'citywide': 'citywide' in q or 'city wide' in q,
            'other_city': bool(OTHER_CITY.search(question))}


def route(question, entities):
    q = question.lower()
    if WHAT_IF.search(q) and not entities['other_city']:
        return 'act_request' if STRONG_ACT.search(q) else 'what_if'
    if ACT_WORDS.search(q) and not re.search(r'\b(awaiting|pending|which|what|how many|list|show)\b.*\b(approv|review)', q):
        return 'act_request'
    if entities['other_city']:
        return 'other_city'
    if re.search(r'(await|pending|need[s]? (an )?approv|approval queue|to be approved|for approval|review queue)', q):
        return 'pending_approvals'
    if re.search(r'\b(evidence|support|justif|based on|why was .* decided|decision for|decision on)\b', q) or \
            any(i.startswith(('d_', 'p_', 'a_')) for i in entities['ids']):
        return 'decision_evidence'
    if DECISIONS.search(q):
        return 'decisions'
    if re.search(r'\b(satisf\w*|dissatisf\w*|unhappy|survey\w*|complain\w* about)\b', q):
        return 'satisfaction'
    if re.search(r'\b(why|cause|caused|reason|explain|driving|behind)\b', q):
        return 'why_change'
    if re.search(r'\b(unresolved|open requests|backlogs?|still open|outstanding|queues?)\b', q):
        return 'open_workload'
    if re.search(r'\b(worse|worsen|worsened|deteriorat|declin|previous (month|period|reporting)|compared with last month)\b', q):
        return 'worsened'
    if re.search(r'\b(hot ?spots?|zip\w*|repeat\w*|same (place|location|address)|locations?)\b', q):
        return 'hotspots'
    if re.search(r'\b(concern\w*|worr\w*|alarm\w*|risk\w*|emerg\w*|warning\w*|signals?|problems?|issues?)\b', q):
        return 'concerning'
    if re.search(r'\b(latest|most recent|new data|what changed|this month|last month)\b', q):
        return 'latest_changes'
    if re.search(r'\b(trend|how many|volume|requests|demand|increase|decrease|grow|growth)\b', q) or \
            entities['services'] or entities['areas']:
        return 'trend'
    return None


def _answer(intent, text, facts=None, table=None, chart=None, sources=None, uncertainty=None, cannot=False,
            follow_ups=None, references=None, cannot_detail=None):
    return {'intent': intent, 'text': text, 'facts': facts or [], 'table': table, 'chart': chart,
            'sources': sources or [], 'uncertainty': uncertainty or [], 'cannot_answer': cannot,
            'follow_ups': follow_ups or [], 'engine': 'deterministic', 'references': references or [],
            'cannot_detail': cannot_detail}


def _cannot(intent, asked, why, instead, needed=None, text=None):
    """A structured 'cannot answer' reply: what was asked, why not, what CitySignal can answer, what data is needed."""
    detail = {'asked': asked, 'why': why, 'instead': instead, 'needed': needed or []}
    return _answer(intent, text or f'This cannot be answered from CitySignal\'s data: {why}', cannot=True,
                   follow_ups=instead[:3], cannot_detail=detail)


# References the app turns into buttons (open a page or record); they always point at existing records.
def ref_simulator(service, area=None):
    return {'kind': 'simulator', 'label': f'Open in What-if simulator: {cd.scope_label(service, area)}',
            'service': service, 'area': area}


def ref_signal(signal):
    place = f' · {signal["local_area"]}' if signal.get('local_area') else ''
    return {'kind': 'signal', 'label': f'Open signal in Early warning: {signal["type_label"]} · {signal["scope_label"]}{place}',
            'signal_id': signal['signal_id']}


def ref_simulator_scenario(service, areas, horizon, params):
    """Opens the What-if simulator with the settings an analyst answer used."""
    return {'kind': 'simulator', 'label': f'Open this scenario in the What-if simulator: '
                                          f'{cd.scope_label(service, areas[0] if len(areas) == 1 else None)}',
            'service': service, 'area': areas[0] if len(areas) == 1 else None, 'areas': list(areas),
            'horizon': horizon, 'params': dict(params)}


def ref_action(action_id, title):
    return {'kind': 'action', 'label': f'Open action: {title}', 'action_id': action_id}


def ref_decision(decision_id, label):
    return {'kind': 'decision', 'label': f'Open decision case: {label}', 'decision_id': decision_id}


def ref_evidence(eid):
    return {'kind': 'evidence', 'label': f'Show evidence {eid}', 'evidence_id': eid}


def evidence_record(evidence_id):
    """One record of the published Phase 5 evidence snapshot, as label/value rows (None if not found)."""
    path, report = cd.latest_phase5()
    for e in (report or {}).get('input_snapshot', {}).get('evidence', []):
        if e.get('evidence_id') == evidence_id:
            value = e.get('value') or {}
            rows = []
            for k, v in value.items():
                if v in ('', None, [], {}):
                    continue
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    v = f'{len(v)} rows'
                rows.append([k.replace('_', ' '), str(v)[:160]])
            return {'evidence_id': evidence_id, 'kind': e.get('kind'), 'source_id': e.get('source_id'),
                    'locator': e.get('locator'), 'rows': rows[:30], 'path': str(path)}
    return None


def _source(label, path, locator=''):
    return {'label': label, 'path': str(path), 'locator': locator}


def _months_window(city, n):
    latest = city.latest_complete_month
    return [cd.add_months(latest, -i) for i in range(n - 1, -1, -1)]


# ---------------------------------------------------------------------- tools
def tool_trend(city, service=None, area=None, months=12):
    window = _months_window(city, months)
    flow = city.flow_series(service, area, window)
    if not flow:
        return _answer('trend', f'CitySignal has no monthly data for {cd.scope_label(service, area)}.', cannot=True)
    latest = window[-1]
    last_year = cd.add_months(latest, -12)
    ly = city.flow_series(service, area, [last_year]).get(last_year)
    yoy = pct_change(flow[latest]['opened'], ly['opened']) if ly else None
    first = window[0]
    change = pct_change(flow[latest]['opened'], flow[first]['opened'])
    peak = max(flow, key=lambda m: flow[m]['opened'])
    scope = cd.scope_label(service, area)
    facts = [f'{scope}: {f_int(flow[latest]["opened"])} new requests in {cd.month_label(latest)}.',
             (f'Same month last year ({cd.month_label(last_year)}): {f_int(ly["opened"])} ({f_pct(yoy)}).' if ly else
              'No data for the same month last year.'),
             f'Highest month in the last {months}: {cd.month_label(peak)} with {f_int(flow[peak]["opened"])}.',
             f'Open at the end of {cd.month_label(latest)}: {f_int(flow[latest]["open_end"])}.']
    text = (f'{scope} had {f_int(flow[latest]["opened"])} new requests in {cd.month_label(latest)}'
            + (f', {f_pct(yoy)} against {cd.month_label(last_year)}' if yoy is not None else '')
            + f'. Over the last {months} months the busiest month was {cd.month_label(peak)} '
              f'({f_int(flow[peak]["opened"])}); {f_int(flow[latest]["open_end"])} requests were still open at the end '
              f'of {cd.month_label(latest)}.')
    table = {'columns': ['Month', 'New requests', 'Closed', 'Open at month end'],
             'rows': [[cd.month_label(m), f_int(v['opened']), f_int(v['closed']), f_int(v['open_end'])]
                      for m, v in flow.items()]}
    chart = {'kind': 'line', 'labels': [cd.month_label(m, True) for m in flow],
             'series': [{'name': 'New requests', 'values': [v['opened'] for v in flow.values()]},
                        {'name': 'Open at month end', 'values': [v['open_end'] for v in flow.values()]}]}
    unc = [f'{cd.month_label(m)} is excluded because it is incomplete.' for m in city.partial_months]
    if change is not None:
        facts.append(f'{f_pct(change)} between {cd.month_label(first)} and {cd.month_label(latest)}.')
    unc.append('Monthly totals only; the 17-day request-level extracts are a separate dataset and are never added to '
               'these figures.')
    return _answer('trend', text, facts, table, chart,
                   [_source('Monthly request flow', city.sources['monthly_flow'], f'{scope}, {first} to {latest}')], unc,
                   references=[ref_simulator(service, area)] if service else [],
                   follow_ups=[f'Why did {cd.service_label(service) if service else "requests"} change'
                               + (f' in {cd.area_label(area)}' if area else '') + '?'])


def tool_open_workload(city, service=None, top=10):
    latest = city.latest_complete_month
    three = cd.add_months(latest, -3)
    rows = []
    services = [service] if service else city.services()
    for s in services:
        for a in city.areas():
            v = city.flow_series(s, a, [three, latest])
            if latest in v:
                prev = v.get(three, {}).get('open_end')
                rows.append((v[latest]['open_end'], s, a, prev))
    rows.sort(reverse=True)
    if not rows:
        return _answer('open_workload', 'No open-request data is available.', cannot=True)
    top_rows = rows[:top]
    facts = [f'{cd.scope_label(s, a)}: {f_int(n)} open at the end of {cd.month_label(latest)}'
             + (f' ({f_pct(pct_change(n, p))} since {cd.month_label(three)})' if p else '') for n, s, a, p in top_rows[:5]]
    lead = top_rows[0]
    text = (f'At the end of {cd.month_label(latest)}, the largest number of unresolved requests was '
            f'{cd.scope_label(lead[1], lead[2])} with {f_int(lead[0])} still open'
            + (f' ({f_pct(pct_change(lead[0], lead[3]))} in three months)' if lead[3] else '') + '. '
            + 'Next: ' + join(f'{cd.scope_label(s, a)} ({f_int(n)})' for n, s, a, _ in top_rows[1:4]) + '.')
    table = {'columns': ['Service', 'Borough', f'Open at end of {cd.month_label(latest, True)}',
                         f'Open at end of {cd.month_label(three, True)}', 'Change'],
             'rows': [[cd.service_label(s), cd.area_label(a), f_int(n), f_int(p), f_pct(pct_change(n, p))]
                      for n, s, a, p in top_rows]}
    chart = {'kind': 'hbars', 'labels': [f'{cd.service_label(s)} · {cd.area_label(a)}' for _, s, a, _ in top_rows],
             'series': [{'name': 'Open requests', 'values': [n for n, _, _, _ in top_rows]}]}
    unc = ['Open = requests opened since January 2024 that had no closed date by the end of the month.',
           'Services differ in how long a request normally stays open (a tree job takes weeks; a parking complaint '
           'hours), so compare boroughs within a service rather than across services.']
    return _answer('open_workload', text, facts, table, chart,
                   [_source('Monthly request flow', city.sources['monthly_flow'], f'open_backlog_month_end, {latest}')],
                   unc, follow_ups=['Which problems have worsened compared with the previous month?'],
                   references=[ref_simulator(lead[1], lead[2])])


def tool_worsened(city, service=None, area=None):
    latest = city.latest_complete_month
    prev = cd.add_months(latest, -1)
    items = []
    services = [service] if service else city.services()
    areas = [area] if area else city.areas()
    for s in services:
        for a in areas:
            f = city.flow_series(s, a, [prev, latest])
            r = city.resolution_series(s, a, [prev, latest])
            q = city.satisfaction_series(s, a, [prev, latest])
            if prev in f and latest in f:
                ch = f[latest]['open_end'] - f[prev]['open_end']
                pct = pct_change(f[latest]['open_end'], f[prev]['open_end'])
                if ch > 0 and pct is not None and pct >= 5 and ch >= 50:
                    items.append(('Open requests', s, a, f_int(f[prev]['open_end']), f_int(f[latest]['open_end']),
                                  f_pct(pct), pct))
            if prev in q and latest in q and q[prev]['responses'] >= 30 and q[latest]['responses'] >= 30:
                d = q[latest]['rate'] - q[prev]['rate']
                if d <= -5:
                    items.append(('Satisfied respondents', s, a, f_pct(q[prev]['rate'], 1, False),
                                  f_pct(q[latest]['rate'], 1, False), f_signed(d, 1) + ' pp', -d))
    items.sort(key=lambda x: -x[6])
    if not items:
        return _answer('worsened', f'No service and borough got materially worse between {cd.month_label(prev)} and '
                       f'{cd.month_label(latest)} on open requests (≥5% and ≥50 more) or satisfaction (≥5 points down, '
                       f'at least 30 responses each month).',
                       sources=[_source('Monthly request flow', city.sources['monthly_flow'])])
    facts = [f'{m} for {cd.scope_label(s, a)}: {a0} in {cd.month_label(prev, True)} → {a1} in '
             f'{cd.month_label(latest, True)} ({c}).' for m, s, a, a0, a1, c, _ in items[:8]]
    text = (f'Comparing {cd.month_label(latest)} with {cd.month_label(prev)}, {len(items)} measure(s) got worse. '
            f'The largest: {facts[0]}' + (f' Also: {facts[1]}' if len(facts) > 1 else ''))
    table = {'columns': ['Measure', 'Service', 'Borough', cd.month_label(prev, True), cd.month_label(latest, True),
                         'Change'],
             'rows': [[m, cd.service_label(s), cd.area_label(a), a0, a1, c] for m, s, a, a0, a1, c, _ in items]}
    unc = ['Resolution time is not compared month to month here: the latest months include only the requests closed '
           'so far, so they look faster by construction.',
           'A one-month change can be noise; the Early Warning page shows which changes are sustained.']
    return _answer('worsened', text, facts, table, None,
                   [_source('Monthly request flow', city.sources['monthly_flow'], f'{prev} vs {latest}'),
                    _source('Resolution satisfaction', city.sources['monthly_satisfaction'], f'{prev} vs {latest}')], unc)


def tool_concerning(city, service=None, area=None, report=None):
    report = report or ew.build_report(city.city_id)
    signals = [s for s in report['signals'] if (not service or s['service'] == service) and (not area or s['area'] == area)
               and s['type'] not in ('DEMAND_DROP', 'OPEN_WORKLOAD_EASING')]
    if not signals:
        return _answer('concerning', 'The Early Warning System has no signals for this scope.', sources=[])
    top = [s for s in signals if s['attention'] == 'investigate'][:6] or signals[:6]
    facts = [f'{s["type_label"]} — {s["scope_label"]}' + (f' ({s["local_area"]})' if s['local_area'] else '')
             + f': {s["magnitude"]["text"]}; {s["tier_label"].lower()}, {s["trajectory_label"].lower()}, evidence '
             f'{s["evidence_strength"]}.' for s in top]
    text = (f'The Early Warning System lists {len(signals)} signal(s); {sum(1 for s in signals if s["attention"] == "investigate")} '
            f'are marked for investigation. The most concerning: ' + ' '.join(facts[:3]))
    table = {'columns': ['Signal', 'Scope', 'Magnitude', 'Evidence type', 'Trajectory', 'Strength', 'Phase 5 decision'],
             'rows': [[s['type_label'], s['scope_label'] + (f' · {s["local_area"]}' if s['local_area'] else ''),
                       s['magnitude']['text'], s['tier_label'], s['trajectory_label'], s['evidence_strength'],
                       (f'{s["decision_coverage"]["decision"]} ({s["decision_coverage"]["risk_level"]})'
                        if s['decision_coverage']['covered'] else 'Not covered')] for s in top]}
    unc = ['Signals are unusual patterns or counts, not confirmed operational failures.',
           'Risk levels belong to the Decision Agent; the Early Warning System only ranks signals for attention.']
    return _answer('concerning', text, facts, table, None,
                   [_source('Early Warning System', 'intelligence/early_warning.py', 'computed from current data')]
                   + [src for s in top for src in s['sources']][:6], unc,
                   follow_ups=['Which areas have the highest unresolved request volumes?'],
                   references=[ref_signal(s) for s in top[:4]])


def tool_hotspots(city, service=None, area=None, report=None):
    report = report or ew.build_report(city.city_id)
    signals = [s for s in report['signals'] if s['type'] in ('LOCAL_CONCENTRATION', 'REPEAT_LOCATION')
               and (not service or s['service'] == service) and (not area or s['area'] == area)]
    window = report['data']['recent_window']
    if not signals:
        return _answer('hotspots', 'No ZIP-code concentrations or repeat locations met the thresholds for this scope '
                       'in the request-level window.', uncertainty=[ew._window_note(window)] if window else [])
    facts = [s['what_changed'] for s in signals[:5]]
    text = f'In the request-level window ({window["start"]} to {window["end"]}): ' + ' '.join(facts[:3])
    table = {'columns': ['Type', 'Service', 'Borough', 'Place', 'Magnitude', 'Attention'],
             'rows': [[s['type_label'], cd.service_label(s['service']), cd.area_label(s['area']), s['local_area'],
                       s['magnitude']['text'], s['attention_label']] for s in signals]}
    return _answer('hotspots', text, facts, table, None,
                   [_source('Request-level extracts (deduplicated)', 'processed/service_requests_incremental/')],
                   [ew._window_note(window), 'Counts are not adjusted for population, so dense ZIP codes rank higher.',
                    'A short window cannot show whether a hotspot is new or expanding.', ew.REPEAT_CRITERIA,
                    'The request-level window is a separate dataset and is never added to the monthly totals.'],
                   references=[ref_signal(s) for s in signals[:4]])


def _phase5_for(service, area):
    path, report = cd.latest_phase5()
    if not report:
        return None, None, None
    for d in report['decisions']:
        scope = d.get('scope') or {}
        if (scope.get('complaint_type') or None) == service and (scope.get('borough_analysis') or None) == area:
            return path, report, d
    return path, report, None


def tool_decision_evidence(city, service=None, area=None, ids=()):
    path, report, decision = None, None, None
    if ids:
        path, report = cd.latest_phase5()
        for d in (report or {}).get('decisions', []):
            if d.get('decision_id') in ids or d.get('problem_id') in ids:
                decision = d
        if decision is None and any(i.startswith('a_') for i in ids):
            rows = cd.tracker_rows('SELECT problem_id FROM v_action_dashboard WHERE action_id = ?',
                                   ([i for i in ids if i.startswith('a_')][0],))
            if rows:
                decision = next((d for d in report['decisions'] if d['problem_id'] == rows[0]['problem_id']), None)
    elif service or area:
        path, report, decision = _phase5_for(service, area)
    if not report:
        return _answer('decision_evidence', 'No published Phase 5 decisions were found.', cannot=True)
    if decision is None:
        scopes = [cd.scope_label((d.get('scope') or {}).get('complaint_type'), (d.get('scope') or {}).get('borough_analysis'))
                  for d in report['decisions']]
        return _answer('decision_evidence', 'I could not tell which decision you mean. The latest Phase 5 run '
                       f'({report["run_id"]}) has decisions for: {join(scopes)}. Name the service and borough, or give a '
                       'decision ID.', cannot=True, sources=[_source('Phase 5 decisions', path)])
    scope = decision.get('scope') or {}
    label = cd.scope_label(scope.get('complaint_type'), scope.get('borough_analysis'))
    assessment = decision.get('assessment') or {}
    evidence = {e['evidence_id']: e for e in report.get('input_snapshot', {}).get('evidence', [])}
    rows = []
    for eid in decision.get('evidence_ids') or []:
        e = evidence.get(eid, {})
        value = e.get('value') or {}
        rows.append([eid, e.get('kind', '—'), value.get('metric_label') or value.get('metric') or
                     ', '.join(sorted(value)[:3]), e.get('source_id', '—')])
    actions = cd.tracker_rows('SELECT action_id, final_title, review_status, implementation_status FROM v_action_dashboard '
                              'WHERE decision_id = ? ORDER BY global_rank', (decision.get('decision_id'),))
    briefs = cd.tracker_rows('SELECT detail_json FROM actions WHERE action_id = ?', (actions[0]['action_id'],)) \
        if actions else []
    summary = None
    if briefs and briefs[0].get('detail_json'):
        summary = json.loads(briefs[0]['detail_json']).get('executive_summary')
    facts = [f'Decision {decision.get("decision_id")} for {label}: {decision.get("decision")} at '
             f'{decision.get("risk_level")} risk, evidence quality {assessment.get("quality", "—").replace("_", " ")}.',
             f'Verified Phase 4 finding: {decision.get("verified_summary")}.',
             f'Signal score {assessment.get("signal_score")} from rules: '
             + join(f'{c["rule"]} (+{c["points"]})' for c in assessment.get('score_components', [])) + '.',
             f'Cited evidence: {join(decision.get("evidence_ids") or [])}.']
    if summary:
        facts.append('Action brief summary: ' + summary)
    reasoning = (decision.get('agent_reasoning') or {}).get('text')
    text = (f'The Decision Agent classified {label} as {decision.get("decision")} at {decision.get("risk_level")} risk. '
            f'The verified finding is "{decision.get("verified_summary")}", supported by evidence '
            f'{join(decision.get("evidence_ids") or [])}. ' + (summary or ''))
    unc = ['Risk is a provisional screening classification, not a calibrated probability.']
    if reasoning:
        unc.append(f'The Decision Agent\'s own explanation is AI-generated and unverified: "{reasoning}"')
    table = {'columns': ['Evidence ID', 'Kind', 'Measure', 'Source'], 'rows': rows}
    if actions:
        unc.append(f'{len(actions)} proposed action(s) follow from this decision; open them in the Review queue.')
    references = [ref_evidence(eid) for eid in (decision.get('evidence_ids') or [])]
    references += [ref_action(a['action_id'], a['final_title']) for a in actions[:4]]
    return _answer('decision_evidence', text, facts, table, None,
                   [_source('Phase 5 decisions', path, decision.get('decision_id'))], unc, references=references)


def tool_pending(city, reviewer=None):
    rows = cd.tracker_rows("SELECT action_id, final_title, scope_label, risk_level, priority_band, required_role, "
                           "review_status, review_due_date FROM v_action_dashboard WHERE review_status IN "
                           "('PENDING_REVIEW', 'DEFERRED') ORDER BY priority_score DESC, global_rank")
    if not cd.tracker_path().exists():
        return _cannot('pending_approvals', 'Which actions are awaiting approval?',
                       'the action tracker has not been created yet.', ['What are the most concerning service trends?'],
                       ['Run the Action Agent (python run_citysignal_action_agent.py) to create the tracker.'])
    if not rows:
        return _answer('pending_approvals', 'No actions are awaiting review.',
                       sources=[_source('Action tracker', cd.tracker_path(), 'v_action_dashboard')])
    high = [r for r in rows if r['risk_level'] == 'HIGH']
    strategic = [r for r in rows if r['required_role'] == 'strategic_manager']
    facts = [f'{len(rows)} action(s) await review; {len(high)} are HIGH risk; {len(strategic)} need a strategic manager.',
             f'Earliest review deadline: {min(r["review_due_date"] for r in rows)}.']
    text = (f'{len(rows)} action(s) are awaiting review: {len(high)} HIGH risk, '
            f'{sum(1 for r in rows if r["risk_level"] == "MEDIUM")} MEDIUM and '
            f'{sum(1 for r in rows if r["risk_level"] == "LOW")} LOW. {len(strategic)} need a strategic manager. '
            f'The earliest review deadline is {min(r["review_due_date"] for r in rows)}. Decisions are made in the Review '
            f'queue; I can\'t approve or reject them.')
    if reviewer:
        from action_agent.action_store import ActionStore
        mine = [r for r in rows if ActionStore.can_review(reviewer['role'], r['required_role'])]
        facts.append(f'{reviewer["name"]} can decide {len(mine)} of them.')
        text += f' As {reviewer["name"]}, you can decide {len(mine)} of them.'
    table = {'columns': ['Action', 'Scope', 'Risk', 'Priority', 'Approver', 'Review by', 'Status'],
             'rows': [[r['final_title'], r['scope_label'], r['risk_level'], r['priority_band'],
                       r['required_role'].replace('_', ' '), r['review_due_date'],
                       'Deferred' if r['review_status'] == 'DEFERRED' else 'Awaiting review'] for r in rows[:15]]}
    return _answer('pending_approvals', text, facts, table, None,
                   [_source('Action tracker (read-only)', cd.tracker_path(), 'v_action_dashboard')],
                   references=[ref_action(r['action_id'], r['final_title']) for r in rows[:5]])


def tool_latest(city):
    latest = city.latest_complete_month
    prev = cd.add_months(latest, -1)
    total = city.flow_series(None, None, [prev, latest])
    by_service = []
    for s in city.services():
        v = city.flow_series(s, None, [prev, latest])
        if latest in v and prev in v:
            by_service.append((s, v[prev]['opened'], v[latest]['opened'], pct_change(v[latest]['opened'], v[prev]['opened'])))
    _, p5 = cd.latest_phase5()
    run, _, _ = cd.latest_stage3_scans()
    window = city.recent_window()
    facts = [f'Latest complete month: {cd.month_label(latest)}'
             + (f' ({join(cd.month_label(m) for m in city.partial_months)} is incomplete and excluded).'
                if city.partial_months else '.'),
             f'New requests across the core services: {f_int(total[latest]["opened"])} in {cd.month_label(latest)} vs '
             f'{f_int(total[prev]["opened"])} in {cd.month_label(prev)} '
             f'({f_pct(pct_change(total[latest]["opened"], total[prev]["opened"]))}).']
    if run:
        facts.append(f'Latest Stage 3 trend and anomaly scan: {run.name}.')
    if p5:
        facts.append(f'Latest Phase 5 decisions: run {p5["run_id"]} ({len(p5["decisions"])} decisions).')
    if window:
        facts.append(f'Request-level extracts: {window["start"]} to {window["end"]}.')
    biggest = max(by_service, key=lambda x: abs(x[3] or 0)) if by_service else None
    text = (f'The latest complete month is {cd.month_label(latest)}. New requests for the five core services were '
            f'{f_int(total[latest]["opened"])}, {f_pct(pct_change(total[latest]["opened"], total[prev]["opened"]))} '
            f'against {cd.month_label(prev)}.'
            + (f' The largest change was {cd.service_label(biggest[0])} ({f_pct(biggest[3])}).' if biggest else ''))
    table = {'columns': ['Service', cd.month_label(prev, True), cd.month_label(latest, True), 'Change'],
             'rows': [[cd.service_label(s), f_int(a), f_int(b), f_pct(c)] for s, a, b, c in by_service]}
    return _answer('latest_changes', text, facts, table, None,
                   [_source('Monthly request flow', city.sources['monthly_flow'], latest)],
                   ['Month-to-month changes include normal seasonal swings.'])


def tool_why(city, service=None, area=None, report=None):
    if not service and not area:
        return _cannot('why_change', 'a "why" question without a service or borough',
                       'the question does not say which service or borough it is about.',
                       ['Why did damaged-tree requests increase in Queens?'],
                       text='Which service and borough do you mean? For example: "Why did damaged-tree requests '
                            'increase in Queens?"')
    trend = tool_trend(city, service, area, 12)
    report = report or ew.build_report(city.city_id)
    signals = [s for s in report['signals'] if s['service'] == service and s['area'] == area
               and s['type'] not in ('REPEAT_LOCATION', 'LOCAL_CONCENTRATION', 'COMBINED')]
    _, phase4 = cd.latest_phase4()
    ai = []
    for p in (phase4 or {}).get('problems', []):
        scope = p.get('scope') or {}
        if (scope.get('complaint_type') or None) == service and (scope.get('borough_analysis') or None) == area:
            text = (p.get('ai_interpretation') or {}).get('interpretation')
            if text:
                ai.append(text[:400])
    known = [s['what_changed'] for s in signals[:2]]
    scope = cd.scope_label(service, area)
    text = ('CitySignal\'s data shows what changed, but not why: the records count requests and how they were handled, '
            'not what caused them.\n\n'
            f'What the data shows: {trend["text"]}'
            + (f'\n\nCitySignal\'s analysis: {" ".join(known)}' if known else '')
            + '\n\nPossible drivers to check (none confirmed by the data): storms or other weather events, repeat or '
              'duplicate reports, and changes in how requests are taken or routed.')
    unc = ['Cause cannot be established from request counts alone.']
    if ai:
        unc.append('AI-generated interpretation from Phase 4 (unverified): "' + ai[0] + '"')
    steps = []
    for s in signals:
        steps += s['steps']
    facts = trend['facts'] + known
    out = _answer('why_change', text, facts, trend['table'], trend['chart'],
                  trend['sources'] + [src for s in signals for src in s['sources']][:3], unc,
                  follow_ups=[f'What evidence supports the decision for {scope}?'],
                  references=[ref_signal(s) for s in signals[:3]] + ([ref_simulator(service, area)] if service else []))
    out['next_steps'] = list(dict.fromkeys(steps))[:4]
    return out


def tool_other_city(question):
    return _cannot('other_city', question, 'CitySignal holds New York City 311 data only.',
                   ['What changed in the latest available data?', 'Which areas have the highest unresolved request volumes?'],
                   text='CitySignal holds New York City 311 data only, so it cannot answer questions about other cities.')


SATISFACTION_FILE = 'processed/resolution_satisfaction/resolution_satisfaction_2024_2026_processed.csv'
_REASONS = {}


def _reason_rows(city):
    """(service, borough, month, dissatisfied, reason) for every survey response; cached per data file."""
    import csv as _csv
    path = city.root / SATISFACTION_FILE
    if not path.exists():
        return None
    key = (str(path), path.stat().st_mtime)
    if key not in _REASONS:
        rows = []
        with open(path, encoding='utf-8-sig', newline='') as stream:
            for r in _csv.DictReader(stream):
                rows.append((cd.normalise_service(r.get('complaint_type')), cd.normalise_area(r.get('borough')),
                             r.get('year_month', ''), r.get('is_dissatisfied') == '1',
                             (r.get('dissatisfaction_reason') or '').strip()))
        _REASONS.clear()
        _REASONS[key] = rows
    return _REASONS[key]


def tool_satisfaction(city, service=None, area=None):
    window = _months_window(city, 6)
    sat = city.satisfaction_series(service, area, window)
    scope = cd.scope_label(service, area)
    if not sat:
        return _cannot('satisfaction', scope, f'there are no survey responses for {scope}.',
                       ['What are the most concerning service trends?'])
    rows = _reason_rows(city)
    months3 = window[-3:]
    reasons = defaultdict(int)
    dissatisfied = 0
    if rows is not None:
        for svc, ar, m, dis, reason in rows:
            if m in months3 and dis and (service is None or svc == service) and (area is None or ar == area):
                dissatisfied += 1
                reasons[reason or '(no reason given)'] += 1
    unspecific = reasons.get('Other', 0) + reasons.get('(no reason given)', 0)
    specific = sorted(((r, n) for r, n in reasons.items() if r not in ('Other', '(no reason given)')),
                      key=lambda x: -x[1])
    usable = [m for m in window if m in sat and sat[m]['responses'] >= 30]
    latest = usable[-1] if usable else None
    facts = [f'{scope}: {f_pct(sat[m]["rate"], 1, False)} satisfied in {cd.month_label(m)} '
             f'({f_int(sat[m]["responses"])} responses).' for m in usable[-3:]]
    if dissatisfied:
        facts.append(f'{f_int(dissatisfied)} dissatisfied responses in {cd.month_label(months3[0], True)} – '
                     f'{cd.month_label(months3[-1], True)}; {f_int(unspecific)} gave "Other" or no reason.')
        facts += [f'"{r}": {f_int(n)} ({f_pct(n / dissatisfied * 100, 1, False)} of dissatisfied responses).'
                  for r, n in specific[:4]]
    latest_text = (f'{scope}: {f_pct(sat[latest]["rate"], 1, False)} satisfied in {cd.month_label(latest)} '
                   f'({f_int(sat[latest]["responses"])} responses).' if latest else
                   f'{scope}: no month in the last six has 30 or more survey responses, so no rate is given.')
    text = (f'{latest_text} '
            + (f'Among dissatisfied respondents in {cd.month_label(months3[0], True)} – {cd.month_label(months3[-1], True)}, '
               f'the most common specific reason was "{specific[0][0]}" ({f_pct(specific[0][1] / dissatisfied * 100, 1, False)}). '
               if specific and dissatisfied else '')
            + 'These are the reasons respondents chose in the survey, not established causes.')
    table = {'columns': ['Reason given by dissatisfied respondents', 'Responses', 'Share'],
             'rows': [[r, f_int(n), f_pct(n / dissatisfied * 100, 1, False)] for r, n in
                      sorted(reasons.items(), key=lambda x: -x[1])]} if dissatisfied else None
    chart = {'kind': 'bars', 'labels': [cd.month_label(m, True) for m in window if m in sat],
             'series': [{'name': 'Satisfied (%)', 'values': [sat[m]['rate'] for m in window if m in sat]}]}
    unc = ['Survey respondents only, not every requester.',
           f'Months with fewer than 30 responses are left out of the figures above.',
           f'{f_pct(unspecific / dissatisfied * 100, 1, False) if dissatisfied else "—"} of dissatisfied responses gave '
           f'"Other" or no reason, which limits what the reasons can show.']
    if rows is None:
        unc.append('The response-level survey file was not found, so reasons are not shown.')
    return _answer('satisfaction', text, facts, table, chart,
                   [_source('Resolution satisfaction (monthly)', city.sources['monthly_satisfaction'], scope),
                    _source('Survey responses', f'{city.root.name}/{SATISFACTION_FILE}',
                            f'{scope}, {months3[0]} to {months3[-1]}')], unc)


def tool_act_refusal(question, reviewer=None):
    role = reviewer['role'].replace('_', ' ') if reviewer else None
    text = ('I can\'t approve, reject, modify, assign or execute anything. Decisions are recorded in the Review queue by '
            'a registered manager with the required role (strategic managers for HIGH-risk actions), and progress in the '
            'Action tracker. Once approved, the Action Agent can do its own analysis tasks; people do everything else.')
    if role:
        text += f' You are signed in as {"an" if role[0] in "aeiou" else "a"} {role}.'
    return _answer('act_request', text, cannot=True,
                   follow_ups=['Which actions are awaiting approval?'])


# ---------------------------------------------------------------------- optional local model
class LocalModel:
    """Loopback-only Ollama client (same transport rules as the Decision Agent)."""

    def __init__(self, url='http://127.0.0.1:11434', timeout=60):
        from decision_agent.decision_agent import LocalOllama
        self.client = LocalOllama(url, timeout)
        self.probe = LocalOllama(url, 3)   # quick availability check so the page never hangs
        self.available = None

    def ready(self):
        if self.available is None:
            try:
                self.probe.check_ready()
                self.available = True
            except Exception:
                self.available = False
        return self.available

    def chat(self, messages, num_predict=400):
        body = {'model': 'qwen3:8b', 'stream': False, 'think': False, 'messages': messages,
                'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': num_predict}}
        payload = self.client.request('/api/chat', body)
        return (payload.get('message') or {}).get('content', '')


NUMBER = re.compile(r'(?<![\w.])[−+-]?\d[\d,]*(?:\.\d+)?%?')


def _numbers(text):
    return {n.replace(',', '').replace('−', '-').lstrip('+') for n in NUMBER.findall(text)}


def verified_rewrite(model, answer, question):
    """Let the model rephrase; keep it only if every number it uses is in the facts or the deterministic text."""
    grounded = answer['text'] + ' ' + ' '.join(answer['facts'])
    allowed = _numbers(grounded)
    prompt = ('Rewrite the ANSWER for a city manager in at most 4 sentences. Use only the FACTS and the ANSWER. Do not '
              'add numbers, causes, or recommendations that are not there. Keep the uncertainty.\n\n'
              f'QUESTION: {question}\nANSWER: {answer["text"]}\nFACTS:\n- ' + '\n- '.join(answer['facts']))
    try:
        text = model.chat([{'role': 'system', 'content': 'You restate CitySignal data precisely. Never invent figures.'},
                           {'role': 'user', 'content': prompt}]).strip()
    except Exception:
        return answer
    problems = check_rewrite(text, grounded)
    if not problems:
        answer = {**answer, 'text': text, 'engine': 'qwen3:8b (figures, places and wording checked against the data)'}
    else:
        answer = {**answer, 'model_rejected': problems}
    return answer


def _names(text):
    low = ' ' + text.lower() + ' '
    found = {a for a, words in AREA_WORDS.items() if any(w in low for w in words)}
    found |= {s for s, words in SERVICE_WORDS.items() if any(f' {w} ' in low or f' {w}s ' in low or f' {w},' in low
                                                             or f' {w}.' in low for w in words if len(w) > 3)}
    return found


def check_rewrite(text, grounded):
    """Reasons to reject a model rewrite (empty list = accepted)."""
    if not text:
        return ['empty']
    problems = []
    allowed, used = _numbers(grounded), _numbers(text)
    invented = sorted(used - allowed)
    if invented:
        problems.append('numbers not in the data: ' + ', '.join(invented[:5]))
    if allowed and not used:
        problems.append('drops every figure')
    extra_names = sorted(_names(text) - _names(grounded))
    if extra_names:
        problems.append('names not in the data: ' + ', '.join(extra_names))
    causal = {m.group(0).lower() for m in CAUSAL.finditer(text)} - {m.group(0).lower() for m in CAUSAL.finditer(grounded)}
    if causal:
        problems.append('causal wording not in the data: ' + ', '.join(sorted(causal)))
    return problems


def model_route(model, question):
    prompt = ('Classify the question into one intent and extract service and borough. Intents:\n'
              + '\n'.join(f'- {k}: {v}' for k, v in INTENTS.items())
              + '\nServices: ' + ', '.join(cd.SERVICE_LABELS) + '\nBoroughs: ' + ', '.join(AREA_WORDS)
              + '\nReply with JSON only: {"intent": "...", "service": "... or null", "borough": "... or null"}\n'
              f'Question: {question}')
    try:
        raw = model.chat([{'role': 'user', 'content': prompt}], num_predict=120)
        data = json.loads(raw[raw.find('{'): raw.rfind('}') + 1])
    except Exception:
        return None, {}
    intent = data.get('intent') if data.get('intent') in INTENTS else None
    service = (data.get('service') or '').upper() or None
    area = (data.get('borough') or '').upper() or None
    return intent, {'service': service if service in cd.SERVICE_LABELS else None,
                    'area': area if area in AREA_WORDS else None}


# ---------------------------------------------------------------------- decisions and what-if
def _decision_label(code):
    return (code or '—').replace('_', ' ').capitalize()


def tool_decisions(city, service=None, area=None, report=None, risk=None):
    """The decisions in the latest published Phase 5 run for a scope (and risk level), with their tracked actions."""
    path, phase5 = cd.latest_phase5()
    if not phase5:
        return _answer('decisions', 'No published Phase 5 decisions were found, so there are no decisions to list. '
                       'Run the agents (Phase 4 → Phase 5) to publish decisions.', cannot=True)
    decisions = phase5.get('decisions') or []
    matched = [d for d in decisions if (not service or (d.get('scope') or {}).get('complaint_type') == service)
               and (not area or (d.get('scope') or {}).get('borough_analysis') == area)
               and (not risk or d.get('risk_level') == risk)]
    scope = cd.scope_label(service, area) + (f' at {risk} risk' if risk else '')
    if service and area and len(matched) == 1 and not risk:
        return tool_decision_evidence(city, ids=(matched[0]['decision_id'],))
    if not matched:
        scopes = [cd.scope_label((d.get('scope') or {}).get('complaint_type'), (d.get('scope') or {}).get('borough_analysis'))
                  for d in decisions]
        return _answer('decisions', f'The latest Phase 5 run ({phase5.get("run_id")}) made no decision for {scope}. '
                       f'It has {len(decisions)} decision(s), for: {join(scopes)}.',
                       facts=[f'Phase 5 run {phase5.get("run_id")}: {len(decisions)} decision(s).'],
                       sources=[_source('Phase 5 decisions', path)],
                       uncertainty=['No decision means the Decision Agent did not assess this scope in its latest run, '
                                    'not that the scope has no problems; see Early warning for signals.'],
                       follow_ups=['What are the most concerning service trends?'])
    counts = {r['decision_id']: r for r in cd.tracker_rows(
        "SELECT d.decision_id, COUNT(a.action_id) AS actions, "
        "COALESCE(SUM(a.review_status IN ('PENDING_REVIEW', 'DEFERRED')), 0) AS awaiting, "
        "COALESCE(SUM(a.review_status IN ('APPROVED', 'APPROVED_MODIFIED')), 0) AS approved "
        "FROM decisions d LEFT JOIN actions a ON a.decision_key = d.decision_key "
        "WHERE d.phase5_run_id = ? GROUP BY d.decision_id", (phase5.get('run_id'),))}
    rows, facts = [], []
    for d in matched:
        sc_ = d.get('scope') or {}
        label = cd.scope_label(sc_.get('complaint_type'), sc_.get('borough_analysis'))
        quality = ((d.get('assessment') or {}).get('quality') or '—').replace('_', ' ')
        c = counts.get(d.get('decision_id'))
        tracked = (f'{c["actions"]} action(s), {c["awaiting"]} awaiting review, {c["approved"]} approved'
                   if c else 'not in the action tracker yet')
        rows.append([d.get('decision_id'), label, _decision_label(d.get('decision')), d.get('risk_level'), quality,
                     tracked])
        facts.append(f'{label}: {_decision_label(d.get("decision"))} at {d.get("risk_level")} risk '
                     f'(decision {d.get("decision_id")}, evidence quality {quality}); {tracked}.')
    by_risk = defaultdict(int)
    for d in matched:
        by_risk[d.get('risk_level')] += 1
    mix = join(f'{n} {risk}' for risk, n in sorted(by_risk.items(), key=lambda x: ('HIGH', 'MEDIUM', 'LOW').index(x[0])
                                                               if x[0] in ('HIGH', 'MEDIUM', 'LOW') else 9))
    text = (f'The latest Phase 5 run ({phase5.get("run_id")}) made {len(matched)} decision(s) for {scope} '
            f'({mix} risk). ' + ' '.join(facts[:4]))
    unc = ['Risk is a provisional screening classification by the Decision Agent, not a calibrated probability.',
           'Decisions come from the latest published Phase 5 run; newer data is only reflected after the next run.']
    if report:
        uncovered = [s for s in report['signals'] if not s['decision_coverage']['covered']
                     and (not service or s['service'] == service) and (not area or s['area'] == area)
                     and s['attention'] == 'investigate']
        if uncovered:
            facts.append(f'{len(uncovered)} early-warning signal(s) to investigate in {scope} are not covered by any '
                         'of these decisions.')
            unc.append(f'{len(uncovered)} early-warning signal(s) marked for investigation in this scope are not '
                       'covered by a Phase 5 decision; open Early warning to review them.')
    return _answer('decisions', text, facts,
                   {'columns': ['Decision', 'Scope', 'Decision type', 'Risk', 'Evidence quality', 'Action tracker'],
                    'rows': rows},
                   None,                    [_source('Phase 5 decisions', path, phase5.get('run_id')),
                   _source('Shared database action tracker', cd.tracker_path(),
                           'decisions · actions (read-only)')],
                   unc, follow_ups=[f'What evidence supports the decision for {rows[0][1]}?',
                                    'Which actions are awaiting approval?'],
                   references=[ref_decision(d.get('decision_id'), r[1]) for d, r in zip(matched[:6], rows)])


PERCENT = re.compile(r'([+-]?\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)', re.I)
CAPACITY_WORDS = re.compile(r'\b(capacit\w*|crews?|staff\w*|inspectors?|workers?|teams?|closures?|closing|inspections?|'
                            r'resources?|headcount|officers?|personnel)\b', re.I)
DEMAND_WORDS = re.compile(r'\b(requests?|demand|complaints?|calls?|volumes?|cases)\b', re.I)
DOWN_WORDS = re.compile(r'\b(cut\w*|reduc\w*|fewer|less|lose|losing|lost|drop\w*|decreas\w*|fall\w*|lower\w*|shrink\w*|'
                        r'halve\w*|down)\b', re.I)
MOVE_WORDS = re.compile(r'\b(move|moving|moved|shift\w*|realloc\w*|transfer\w*|redeploy\w*)\b', re.I)
UNSUPPORTED_WHAT_IF = re.compile(r'\b(priorit\w*|severity|first[- ]in|budget|cost\w*|spend\w*|money|dollars?|overtime)\b',
                                 re.I)


def parse_what_if(question, areas=()):
    """Read simulator settings from a question. Returns (params, horizon, notes); params is empty when no change
    the simulator can model was found. Only the numbers in the question are used; anything assumed is noted."""
    params, notes = {}, []
    horizon = 6
    m = re.search(r'\b(\d{1,2})\s*(?:-\s*)?months?\b(?!\s*(?:of|in the queue))', question, re.I)
    if m and not re.search(r'\b(per|a|each|every)\s+month\b', question[m.start():m.end() + 12], re.I):
        horizon = max(3, min(int(m.group(1)), 12))
        if horizon != int(m.group(1)):
            notes.append(f'The simulator covers 3 to 12 months; {horizon} months were used.')
    else:
        notes.append('No period was given; 6 months ahead were used.')
    clauses = [c for c in re.split(r'\band\b|,|;|\bwhile\b', question, flags=re.I) if c.strip()]
    for clause in clauses:
        pct_match = PERCENT.search(clause)
        pct = float(pct_match.group(1)) if pct_match else None
        if pct is None and re.search(r'\bdoubl\w*\b', clause, re.I):
            pct = 100.0
        if pct is None and re.search(r'\bhalv\w*\b', clause, re.I):
            pct = -50.0
        down = bool(DOWN_WORDS.search(clause))
        if MOVE_WORDS.search(clause) and (CAPACITY_WORDS.search(clause) or len(areas) >= 2):
            ends = re.search(r'\bfrom\s+(?:the\s+)?([a-z ]+?)\s+to\s+(?:the\s+)?([a-z ]+?)\b(?:$|[^a-z])', clause, re.I)
            pair = None
            if ends:
                src = [a for a, words in AREA_WORDS.items() if any(w in ends.group(1).lower() for w in words)]
                dst = [a for a, words in AREA_WORDS.items() if any(w in ends.group(2).lower() for w in words)]
                if src and dst and src[0] != dst[0]:
                    pair = (src[0], dst[0])
            params['reallocate'] = pair or 'auto'
            if pair is None:
                notes.append('No "from … to …" boroughs were recognised; capacity is moved automatically from the '
                             'borough with the shortest queue to the one with the longest.')
            share = abs(pct) if pct is not None else 10.0
            params['reallocate_pct'] = max(5.0, min(share, 50.0))
            if pct is None:
                notes.append('No share was given; 10% of the source borough\'s closing capacity is moved.')
            continue
        if pct is None:
            continue
        value = -abs(pct) if down else pct
        if re.search(r'\b(per|a|each|every)\s+month\b|\bmonthly\b', clause, re.I) and DEMAND_WORDS.search(clause) \
                and not CAPACITY_WORDS.search(clause):
            params['demand_growth_monthly_pct'] = max(0.0, min(value, 10.0))
        elif CAPACITY_WORDS.search(clause):
            params['capacity_change_pct'] = max(-50.0, min(value, 100.0))
        elif DEMAND_WORDS.search(clause) or re.search(r'\b(ris\w*|grow\w*|increas\w*|surg\w*|spik\w*)\b', clause, re.I):
            params['demand_change_pct'] = max(-50.0, min(value, 100.0))
    for key, low, high in (('capacity_change_pct', -50, 100), ('demand_change_pct', -50, 100),
                           ('demand_growth_monthly_pct', 0, 10)):
        if key in params and params[key] in (low, high):
            notes.append(f'{key.replace("_", " ").replace(" pct", "")} is limited to {low}% … {high}% in the simulator.')
    return params, horizon, notes


def _settings_text(params, horizon):
    parts = []
    if 'capacity_change_pct' in params:
        parts.append(f'closing capacity {f_signed(params["capacity_change_pct"])}%')
    if 'demand_change_pct' in params:
        parts.append(f'new requests {f_signed(params["demand_change_pct"])}%')
    if 'demand_growth_monthly_pct' in params:
        parts.append(f'new requests growing {f_dec(params["demand_growth_monthly_pct"])}% a month')
    if params.get('reallocate'):
        where = ('automatically chosen boroughs' if params['reallocate'] == 'auto' else
                 f'{cd.area_label(params["reallocate"][0])} to {cd.area_label(params["reallocate"][1])}')
        parts.append(f'{f_int(params.get("reallocate_pct", 10))}% of closing capacity moved from {where}')
    return join(parts) + f', {horizon} months ahead'


def tool_what_if(city, question, service=None, areas=(), context_params=None):
    """Runs the What-if simulator for a scenario described in the question. Results are simulated estimates."""
    levers = ('closing capacity (crews, inspectors, staff)', 'new requests (a one-off % change or monthly growth)',
              'moving closing capacity between boroughs')
    examples = ['What if closing capacity for heat/hot water in Brooklyn increases by 20%?',
                'What happens if street condition requests in Queens rise 15% over 6 months?',
                'What if we move 10% of damaged tree capacity from Manhattan to Queens?']
    if UNSUPPORTED_WHAT_IF.search(question):
        info = sc.UNSUPPORTED['priority_first'] if re.search(r'priorit|severity|first[- ]in', question, re.I) else None
        why = (info['why'][0] if info else 'CitySignal holds no cost or budget figures per request or per crew, so '
               'a change in money cannot be turned into a change in closing capacity.')
        return _cannot('what_if', question, why, examples,
                       info['needed'] if info else ['Cost per closed request or per crew-month for each service.'],
                       text=f'This scenario cannot be simulated from CitySignal\'s data: {why} The simulator can change '
                            f'{join(levers)}.')
    params, horizon, notes = parse_what_if(question, areas)
    if not params and context_params:
        params, notes = dict(context_params.get('params') or {}), notes + ['Scenario settings kept from the previous question.']
        if 'months' not in question.lower():
            horizon = context_params.get('horizon', horizon)
    if service is None:
        return _answer('what_if', 'Which service should be simulated? The What-if simulator models one service at a time '
                       f'({join(cd.service_label(s) for s in city.services())}). Name the service and, optionally, '
                       'the boroughs.', cannot=True, follow_ups=examples)
    if not params:
        return _answer('what_if', f'I could not find a change to simulate for {cd.scope_label(service, areas[0] if len(areas) == 1 else None)}. '
                       f'The simulator can change {join(levers)}; give a percentage, for example "increases by 20%".',
                       cannot=True, follow_ups=examples,
                       references=[ref_simulator_scenario(service, list(areas), horizon, {})])
    if params.get('reallocate') and params['reallocate'] != 'auto':
        areas = list(dict.fromkeys(list(areas) + list(params['reallocate'])))
    if params.get('reallocate') and len(areas or city.areas()) < 2:
        areas = []  # moving capacity needs at least two boroughs: use all five
        notes.append('Moving capacity needs two or more boroughs; all five were used.')
    params['start_month'] = 1
    try:
        r = sc.simulate(city, service, list(areas) or None, horizon, params, name='City analyst scenario')
    except ValueError as error:
        return _answer('what_if', f'The simulation could not run: {error}', cannot=True, follow_ups=examples)
    total = r['total']
    b, s = total['baseline_summary'], total['scenario_summary']
    end = cd.month_label(r['months'][-1])
    lo, hi = total['band']['low'][-1], total['band']['high'][-1]
    settings = _settings_text(params, horizon)
    facts = [f'Scenario settings read from the question: {settings}.',
             f'Baseline (if nothing changes): about {f_int(b["open_end"])} requests still open at the end of {end}.',
             f'Scenario: about {f_int(s["open_end"])} open at the end of {end}, uncertainty band {f_int(lo)} to {f_int(hi)}.',
             f'Difference from baseline: {f_signed(s["open_end"] - b["open_end"])}'
             + (f' ({f_pct(pct_change(s["open_end"], b["open_end"]))})' if b['open_end'] else '') + '.',
             f'Requests closed vs new: {f_pct(s["clearance_pct"], 0, False)} in the scenario, '
             f'{f_pct(b["clearance_pct"], 0, False)} in the baseline.',
             f'Starting point: actual open requests at the end of {cd.month_label(r["start_from"])}.',
             f'Confidence in this estimate: {r["confidence"]}.']
    rows = []
    for area, a in r['per_area'].items():
        bs, ss = a['baseline_summary'], a['scenario_summary']
        rows.append([cd.area_label(area), f_int(a['base']['open_start']), f_int(bs['open_end']), f_int(ss['open_end']),
                     f_signed(ss['open_end'] - bs['open_end']),
                     f'{f_int(a["band"]["low"][-1])} – {f_int(a["band"]["high"][-1])}'])
    text = (f'SIMULATED — not a forecast or a decision. With {settings}: ' + sc.headline(r)
            + f' Confidence: {r["confidence"]}.')
    unc = ['Simulated estimate under stated assumptions; nothing is executed and no decision is changed.'] + notes
    unc += r['limitations'][:3]
    if r['capacity_not_observable']:
        unc.append('Capacity cannot be observed in ' + join(cd.area_label(a) for a in r['capacity_not_observable'])
                   + ': results there are illustrative only.')
    answer = _answer('what_if', text, facts,
                     {'columns': ['Borough', f'Open now ({cd.month_label(r["start_from"], True)}, actual)',
                                  f'Baseline {end}', f'Scenario {end}', 'Difference', 'Scenario range'], 'rows': rows},
                     None, [_source('Monthly request flow', city.sources['monthly_flow'], 'opened, closed, open at month end'),
                            _source('What-if simulator', 'intelligence/scenario.py', r['label'])], unc,
                     follow_ups=examples[:2],
                     references=[ref_simulator_scenario(service, list(r['areas']) if list(areas) else [], horizon,
                                                        {k: v for k, v in params.items() if k != 'start_month'})])
    answer['what_if'] = {'params': {k: v for k, v in params.items() if k != 'start_month'}, 'horizon': horizon}
    return answer


# ---------------------------------------------------------------------- entry point
def ask(question, city_id=None, reviewer=None, model=None, report=None, context=None):
    """Answer one question. `model` is an optional LocalModel; `report` an optional Early Warning report;
    `context` the previous answer's context, used for follow-up questions."""
    question = (question or '').strip()
    if not question:
        return _answer(None, 'Ask a question about CitySignal\'s data.', follow_ups=EXAMPLES[:4], cannot=True)
    entities = parse(question)
    intent = route(question, entities)
    if intent == 'act_request':
        return tool_act_refusal(question, reviewer)
    if intent == 'other_city':
        return tool_other_city(question)
    city = cd.load_city(city_id)
    service = entities['services'][0] if entities['services'] else None
    area = None if entities['citywide'] else entities['areas'][0] if entities['areas'] else None
    ids = list(entities['ids'])
    inherited = []
    if intent == 'what_if' and len(entities['areas']) > 1:
        area = None  # several boroughs: the scenario covers them together
    if context and FOLLOW_UP.search(question) and intent in (None, 'trend') \
            and context.get('intent') in ('what_if', 'decisions'):
        intent = context['intent']  # "and in Queens?" after a what-if or decisions question
        inherited.append('question type')
    follow_up = bool(context) and (bool(FOLLOW_UP.search(question)) or intent is None
                                   or (not entities['services'] and not entities['areas'] and not ids))
    if follow_up and context:
        if intent is None and (entities['services'] or entities['areas'] or FOLLOW_UP.search(question)):
            intent = context.get('intent')
            inherited.append('question type')
        if intent in SCOPED_INTENTS and (intent != 'decisions' or FOLLOW_UP.search(question)):
            if service is None and context.get('service') and not entities['citywide']:
                service = context['service']
                inherited.append('service')
            if area is None and context.get('area') and not entities['citywide'] and not entities['areas']:
                area = context['area']
                inherited.append('borough')
            if not ids and context.get('ids') and intent == 'decision_evidence':
                ids = context['ids']
                inherited.append('decision')
    if intent is None and model is not None and model.ready():
        intent, guess = model_route(model, question)
        service, area = service or guess.get('service'), area or guess.get('area')
        if intent == 'act_request':
            return tool_act_refusal(question, reviewer)
        if intent == 'other_city':
            return tool_other_city(question)
    if intent is None:
        return _cannot(None, question, 'the question does not match any of the data CitySignal holds (NYC 311 requests '
                       'and open workload for five services, resolution satisfaction, early-warning signals, Phase 5 '
                       'decisions and the action tracker).', EXAMPLES[:4],
                       ['Data on the topic asked about, processed into CitySignal.'])
    if intent == 'trend':
        answer = tool_trend(city, service, area)
    elif intent == 'open_workload':
        answer = tool_open_workload(city, service)
    elif intent == 'worsened':
        answer = tool_worsened(city, service, area)
    elif intent == 'concerning':
        answer = tool_concerning(city, service, area, report)
    elif intent == 'hotspots':
        answer = tool_hotspots(city, service, area, report)
    elif intent == 'decision_evidence':
        answer = tool_decision_evidence(city, service, area, ids)
    elif intent == 'decisions':
        level = re.search(r'\b(high|medium|low)\b(?=[\s-]*risk)', question, re.I)
        answer = tool_decisions(city, service, area, report, level.group(1).upper() if level else None)
    elif intent == 'what_if':
        answer = tool_what_if(city, question, service, entities['areas'] or ([area] if area else []),
                              (context or {}).get('what_if') if follow_up else None)
    elif intent == 'pending_approvals':
        answer = tool_pending(city, reviewer)
    elif intent == 'latest_changes':
        answer = tool_latest(city)
    elif intent == 'satisfaction':
        answer = tool_satisfaction(city, service, area)
    elif intent == 'why_change':
        answer = tool_why(city, service, area, report)
    else:
        answer = tool_other_city(question)
    answer['question'] = question
    answer['entities'] = {'service': service, 'area': area}
    answer['context'] = {'intent': intent, 'service': service, 'area': area, 'ids': ids}
    if answer.get('what_if'):
        answer['context']['what_if'] = answer['what_if']
    parts = [INTENTS.get(intent, intent)]
    if intent in SCOPED_INTENTS:
        parts.append(cd.scope_label(service, area))
    answer['interpreted_as'] = ' · '.join(parts) + (f' (kept from the previous question: {join(inherited)})'
                                                   if inherited else '')
    if model is not None and not answer['cannot_answer'] and model.ready():
        answer = verified_rewrite(model, answer, question)
    return answer
