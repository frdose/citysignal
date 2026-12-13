"""Good Morning, New York! - the data edition.

Every statistic in the newsletter is computed here from the CitySignal data layer (intelligence.citydata), so the
newsletter follows the same rules as the CitySignal application (see DATA_PROVENANCE.md):

* Monthly figures use complete months only; partial trailing months (e.g. October 2026) are never compared.
* Request-level records are a separate short window. They are never added to monthly totals.
* Missing and partial days are reported as such, never read as a drop in demand.
* Counts are not per resident (no population data), so "most affected" means "most requests".
* The satisfaction figures are the NYC 311 *resolution satisfaction survey* (people rating how their request was
  handled) and the 311 *call-centre survey*. Neither is a general survey of residents' satisfaction with the city.

Nothing here writes to the data folder. The only output is the edition JSON written by build_edition.py.
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median

from intelligence import citydata as cd

SCOPE_NOTE = ('CitySignal tracks five core 311 services: Illegal Parking, Street Condition, Damaged Tree, '
              'Heat/Hot Water and Missed Collection. Other 311 categories (for example noise) are not in this '
              'dataset, so rankings are among these five.')
NOT_PER_RESIDENT = 'Counts are requests, not requests per resident: CitySignal has no population data.'
SATISFACTION_LABEL = ('NYC 311 resolution satisfaction survey: people who filed a request rate how it was '
                      'handled. It is not a general survey of how satisfied residents are with the city.')
CALL_CENTRE_LABEL = ('NYC 311 call-centre customer survey: callers rate their experience with the 311 agent '
                     '(scores 1-5).')
SERVICE_COLORS = {'ILLEGAL PARKING': 1, 'STREET CONDITION': 2, 'DAMAGED TREE': 3, 'HEAT/HOT WATER': 4,
                  'MISSED COLLECTION': 5}  # categorical slot, fixed per service (colour follows the entity)
BOROUGHS = ('BRONX', 'BROOKLYN', 'MANHATTAN', 'QUEENS', 'STATEN ISLAND')
MIN_MOVER_BASE = 200      # a service x borough needs this many requests a year earlier to count as a mover
MIN_SAT_RESPONSES = 100   # pooled responses needed before a satisfaction rate is quoted
RESOLUTION_IMMATURE = 2   # DATA_PROVENANCE: the latest 2 months of resolution hours are not mature
STAGE3_PLAIN = {  # (metric, classification) -> sentence; {who} is the scope in plain words
    'sustained_increase': '{metric} {who} has been rising for several months',
    'sustained_decrease': '{metric} {who} has been falling for several months',
    'emerging_increase': '{metric} {who} has started to rise',
    'emerging_decrease': '{metric} {who} has started to fall',
    'one_month_spike': '{metric} {who} jumped well above its usual level in one month',
    'one_month_drop': '{metric} {who} dropped well below its usual level in one month',
    'worsening_delay': '{metric} {who} is getting longer',
    'improving_delay': '{metric} {who} is getting shorter',
    'sustained_decline': '{metric} {who} has been falling for several months',
    'sustained_improvement': '{metric} {who} has been rising for several months',
}
STAGE3_METRIC = {'request_volume': 'The number of', 'resolution_time': 'The time taken to resolve',
                 'resolution_satisfaction': 'Satisfaction with'}
STAGE3_SKIP = {'normal', 'small_sample', 'insufficient_history', ''}


def pct(new, old):
    return None if not old else round((new - old) / old * 100, 1)


def label(service):
    return cd.service_label(service)


def area(code):
    return cd.area_label(code)


def the_area(code):
    return 'the Bronx' if code == 'BRONX' else area(code)


def fmt_int(n):
    return f'{int(round(n)):,}'


def signed(p):
    return 'n/a' if p is None else f'{p:+.1f}%'


def month_name(ym):
    return cd.month_label(ym)


# ---------------------------------------------------------------------------------------------------- headlines
def headlines(city):
    L = city.latest_complete_month
    P, Y = cd.add_months(L, -1), cd.add_months(L, -12)
    total = city.flow_series(None, None, [L, P, Y])
    categories = []
    for s in city.services():
        f = city.flow_series(s, None, [L, P, Y])
        n = f[L]['opened']
        categories.append({'service': s, 'label': label(s), 'agency': cd.AGENCY_LABELS.get(city.agency_of.get(s), ''),
                           'slot': SERVICE_COLORS.get(s, 8), 'requests': n,
                           'share_pct': round(n / total[L]['opened'] * 100, 1),
                           'previous_month': f.get(P, {}).get('opened'), 'year_earlier': f.get(Y, {}).get('opened'),
                           'change_vs_previous_month_pct': pct(n, f.get(P, {}).get('opened')),
                           'change_vs_year_earlier_pct': pct(n, f.get(Y, {}).get('opened'))})
    categories.sort(key=lambda c: -c['requests'])
    boroughs = []
    for a in BOROUGHS:
        f = city.flow_series(None, a, [L, P, Y])
        if L not in f:
            continue
        top = max(city.services(), key=lambda s: city.flow_series(s, a, [L]).get(L, {}).get('opened', 0))
        boroughs.append({'area': a, 'label': area(a), 'requests': f[L]['opened'],
                         'share_pct': round(f[L]['opened'] / total[L]['opened'] * 100, 1),
                         'change_vs_year_earlier_pct': pct(f[L]['opened'], f.get(Y, {}).get('opened')),
                         'change_vs_previous_month_pct': pct(f[L]['opened'], f.get(P, {}).get('opened')),
                         'top_service': label(top)})
    boroughs.sort(key=lambda b: -b['requests'])
    movers = []
    for s in city.services():
        for a in BOROUGHS:
            f = city.flow_series(s, a, [L, Y])
            if L in f and Y in f and f[Y]['opened'] >= MIN_MOVER_BASE:
                movers.append({'service': s, 'label': label(s), 'area': a, 'area_label': area(a),
                               'requests': f[L]['opened'], 'year_earlier': f[Y]['opened'],
                               'change': f[L]['opened'] - f[Y]['opened'],
                               'change_pct': pct(f[L]['opened'], f[Y]['opened'])})
    rising = sorted(movers, key=lambda m: -m['change_pct'])[:3]
    falling = sorted(movers, key=lambda m: m['change_pct'])[:3]
    return {'period': L, 'period_label': month_name(L), 'previous_month': P, 'year_earlier': Y,
            'period_note': (f'Requests opened in {month_name(L)} (latest complete month), compared with '
                            f'{month_name(P)} and {month_name(Y)}.'),
            'total': total[L]['opened'], 'total_previous_month': total.get(P, {}).get('opened'),
            'total_year_earlier': total.get(Y, {}).get('opened'),
            'total_change_vs_year_earlier_pct': pct(total[L]['opened'], total.get(Y, {}).get('opened')),
            'categories': categories, 'boroughs': boroughs, 'rising': rising, 'falling': falling,
            'mover_rule': (f'Service and borough pairs with at least {MIN_MOVER_BASE} requests in {month_name(Y)}, '
                           f'ranked by % change from {month_name(Y)} to {month_name(L)}.'),
            'scope_note': SCOPE_NOTE, 'per_resident_note': NOT_PER_RESIDENT}


# ---------------------------------------------------------------------------------------------------- stage 3
def _group_text(group_id):
    service, a = cd.parse_group(group_id)
    if a in ('UNSPECIFIED', 'UNKNOWN'):
        return None
    if service and a:
        return f'{label(service)} requests in {the_area(a)}'
    if service:
        return f'{label(service)} requests citywide'
    if a:
        return f'requests in {the_area(a)}'
    return 'requests citywide'


def unusual_findings(limit=6):
    run, trends, anomalies = cd.latest_stage3_scans()
    if not run:
        return {'available': False, 'items': [], 'note': 'No Stage 3 trend/anomaly scan found.'}
    items, seen = [], set()
    for row in anomalies + trends:
        cls = row.get('classification', '')
        if cls in STAGE3_SKIP or cls not in STAGE3_PLAIN:
            continue
        who = _group_text(row['group_id'])
        if not who or (row['metric'], row['group_id']) in seen:
            continue
        seen.add((row['metric'], row['group_id']))
        month = (row.get('latest_month') or '')[:7]
        metric = STAGE3_METRIC.get(row['metric'], row.get('metric_label', ''))
        text = STAGE3_PLAIN[cls].format(metric=metric, who=who)
        if row['metric'] == 'resolution_time':
            text = text.replace(' requests', '')
        items.append({'text': text + '.', 'data_to': month_name(month) if month else '', 'metric': row['metric'], 'classification': cls,
                      'group_id': row['group_id'], 'latest_month': month, 'scan': row['analysis'],
                      'recent_values': row.get('recent_values')})
    order = {'one_month_spike': 0, 'sustained_increase': 1, 'sustained_decline': 2, 'worsening_delay': 3}
    items.sort(key=lambda i: order.get(i['classification'], 9))
    return {'available': True, 'run': run.name, 'items': items[:limit], 'total_flagged': len(items),
            'note': ('Flags come from the published CitySignal Stage 3 scans (trend_scan.csv and anomaly_scan.csv), '
                     'reused as-is. Small-sample and insufficient-history groups are left out.')}


# ---------------------------------------------------------------------------------------------------- request window
def recent_activity(city):
    window = city.recent_window()
    if not window:
        return {'available': False}
    rows = city.recent_requests()
    daily = city.daily_counts()
    by_service = Counter(r['service'] for r in rows)
    by_area = Counter(r['area'] for r in rows if r['area'] != cd.UNSPECIFIED)
    descriptors = Counter((r['service'], r['descriptor']) for r in rows if r['descriptor'])
    hours = Counter(int(r['created'][11:13]) for r in rows if len(r['created']) >= 13)
    full_days = [d for d in daily if d['coverage'] == 'full']
    busiest = max(full_days, key=lambda d: d['requests']) if full_days else None
    quietest = min(full_days, key=lambda d: d['requests']) if full_days else None
    return {'available': True, 'start': window['start'], 'end': window['end'], 'requests': window['requests'],
            'files': window['files'], 'gap_days': window['gap_days'], 'partial_days': window['partial_days'],
            'daily': daily,
            'by_service': [{'service': s, 'label': label(s), 'slot': SERVICE_COLORS.get(s, 8), 'requests': n}
                           for s, n in by_service.most_common()],
            'by_area': [{'area': a, 'label': area(a), 'requests': n} for a, n in by_area.most_common()],
            'top_descriptors': [{'service': label(s), 'descriptor': d, 'requests': n}
                                for (s, d), n in descriptors.most_common(6)],
            'busiest_hour': hours.most_common(1)[0][0] if hours else None,
            'busiest_full_day': busiest, 'quietest_full_day': quietest,
            'note': (f'Request-level snapshot {window["start"]} to {window["end"]} ({len(window["files"])} extract '
                     f'files, deduplicated). It is a separate short window and is never added to monthly totals. '
                     + (f'No records for {", ".join(window["gap_days"])}; ' if window['gap_days'] else '')
                     + (f'partial days: {", ".join(window["partial_days"])}.' if window['partial_days'] else ''))}


# ---------------------------------------------------------------------------------------------------- mood
def city_mood(city, months_back=24):
    L = city.latest_complete_month
    months = city.complete_months[-months_back:]
    total = city.flow_series(None, None, months)
    series = {s: {m: v['opened'] for m, v in city.flow_series(s, None, months).items()} for s in city.services()}
    matrix = []
    for a in BOROUGHS:
        row = {'area': a, 'label': area(a), 'values': {}}
        for s in city.services():
            row['values'][s] = city.flow_series(s, a, [L]).get(L, {}).get('opened', 0)
        matrix.append(row)
    Y = cd.add_months(L, -12)
    yoy = pct(total[L]['opened'], city.flow_series(None, None, [Y]).get(Y, {}).get('opened'))
    # Seasonal context: how this month ranks among the same calendar month in earlier years.
    same_month = {m: v['opened'] for m, v in city.flow_series().items() if m[5:] == L[5:]}
    busiest_month = max(total, key=lambda m: total[m]['opened'])
    quietest_month = min(total, key=lambda m: total[m]['opened'])
    if yoy is None:
        mood, emoji = 'Steady', 'calm'
    elif yoy >= 15:
        mood, emoji = 'Busy and vocal', 'busy'
    elif yoy >= 4:
        mood, emoji = 'A little busier than last year', 'up'
    elif yoy > -4:
        mood, emoji = 'Steady', 'calm'
    else:
        mood, emoji = 'Calmer than last year', 'down'
    resolution_month = city.complete_months[-1 - RESOLUTION_IMMATURE] if len(city.complete_months) > 3 else None
    resolution = []
    if resolution_month:
        ry = cd.add_months(resolution_month, -12)
        for s in city.services():
            r = city.resolution_series(s, None, [resolution_month, ry])
            if resolution_month in r:
                resolution.append({'service': s, 'label': label(s), 'avg_hours': round(r[resolution_month]['avg_hours'], 1),
                                   'year_earlier_hours': round(r[ry]['avg_hours'], 1) if ry in r else None})
    return {'period': L, 'period_label': month_name(L), 'months': months,
            'total_series': {m: v['opened'] for m, v in total.items()}, 'service_series': series,
            'matrix': matrix, 'mood': mood, 'mood_key': emoji, 'change_vs_year_earlier_pct': yoy,
            'same_month_history': same_month, 'busiest_month': busiest_month, 'quietest_month': quietest_month,
            'resolution': resolution, 'resolution_period': resolution_month,
            'resolution_note': (f'Average hours from opening to closing for requests opened in '
                                f'{month_name(resolution_month)}. The latest {RESOLUTION_IMMATURE} months are not '
                                'shown because many of their requests are still open.') if resolution_month else '',
            'mood_rule': ('The mood compares all requests in the latest complete month with the same month a year '
                          'earlier: 15% or more up = busy, 4-15% up = a little busier, within 4% = steady, '
                          'more than 4% down = calmer.')}


# ---------------------------------------------------------------------------------------------------- satisfaction
def _sat_complete_months(city):
    """Trailing satisfaction months with under half the usual responses are immature (same rule as citydata)."""
    series = city.satisfaction_series()
    months = sorted(series)
    complete, partial = list(months), []
    while len(complete) > 3:
        last = complete[-1]
        usual = median(series[m]['responses'] for m in complete[-4:-1])
        if series[last]['responses'] < cd.PARTIAL_MONTH_SHARE * usual:
            partial.insert(0, last)
            complete.pop()
        else:
            break
    return complete, partial


def _pooled(city, months, service=None, a=None):
    s = city.satisfaction_series(service, a, months)
    responses = sum(v['responses'] for v in s.values())
    satisfied = sum(v['satisfied'] for v in s.values())
    return {'responses': responses, 'satisfied': satisfied,
            'rate': round(satisfied / responses * 100, 1) if responses else None}


def call_centre(root):
    path = Path(root) / 'processed/customer_satisfaction/customer_satisfaction_monthly_aggregate.csv'
    if not path.exists():
        return {'available': False}
    rows = cd._read(path)
    years = defaultdict(lambda: {'responses': 0, 'score_sum': 0.0, 'promoters': 0, 'detractors': 0, 'nps_n': 0,
                                 'wait_sum': 0.0, 'agent_sum': 0.0})
    for r in rows:
        n = cd._int(r['survey_responses']) or 0
        y = years[r['year_month'][:4]]
        y['responses'] += n
        y['score_sum'] += (cd._float(r['avg_overall_satisfaction']) or 0) * n
        y['wait_sum'] += (cd._float(r['avg_wait_time_rating']) or 0) * n
        y['agent_sum'] += (cd._float(r['avg_agent_customer_service']) or 0) * n
        y['promoters'] += cd._int(r['promoters']) or 0
        y['detractors'] += cd._int(r['detractors']) or 0
        y['nps_n'] += cd._int(r['valid_nps_responses']) or 0
    out = []
    for year in sorted(years):
        y = years[year]
        if not y['responses']:
            continue
        out.append({'year': year, 'responses': y['responses'], 'avg_overall': round(y['score_sum'] / y['responses'], 2),
                    'avg_wait_rating': round(y['wait_sum'] / y['responses'], 2),
                    'avg_agent_service': round(y['agent_sum'] / y['responses'], 2),
                    'nps': round((y['promoters'] - y['detractors']) / y['nps_n'] * 100, 1) if y['nps_n'] else None})
    months = sorted(r['year_month'] for r in rows)
    return {'available': True, 'label': CALL_CENTRE_LABEL, 'first_month': months[0], 'last_month': months[-1],
            'years': out, 'note': ('Response counts vary a lot from month to month, so figures are pooled by calendar '
                                   'year (response-weighted). Net Promoter Score = % promoters minus % detractors.')}


def satisfaction(city, root):
    complete, partial = _sat_complete_months(city)
    latest = complete[-1]
    last3 = complete[-3:]
    prior3 = [cd.add_months(m, -12) for m in last3]
    now, before = _pooled(city, last3), _pooled(city, prior3)
    by_service, by_area = [], []
    for s in city.services():
        a, b = _pooled(city, last3, s), _pooled(city, prior3, s)
        if a['responses'] >= MIN_SAT_RESPONSES:
            by_service.append({'service': s, 'label': label(s), 'slot': SERVICE_COLORS.get(s, 8), **a,
                               'year_earlier_rate': b['rate'] if b['responses'] >= MIN_SAT_RESPONSES else None})
    for ar in BOROUGHS:
        a, b = _pooled(city, last3, None, ar), _pooled(city, prior3, None, ar)
        if a['responses'] >= MIN_SAT_RESPONSES:
            by_area.append({'area': ar, 'label': area(ar), **a,
                            'year_earlier_rate': b['rate'] if b['responses'] >= MIN_SAT_RESPONSES else None})
    by_service.sort(key=lambda x: -x['rate'])
    by_area.sort(key=lambda x: -x['rate'])
    yearly = []
    for year in sorted({m[:4] for m in complete}):
        ms = [m for m in complete if m.startswith(year)]
        p = _pooled(city, ms)
        yearly.append({'year': year, 'months': len(ms), 'first': ms[0], 'last': ms[-1], **p})
    monthly = {m: round(v['rate'], 1) for m, v in city.satisfaction_series(None, None, complete).items()}
    change = None if now['rate'] is None or before['rate'] is None else round(now['rate'] - before['rate'], 1)
    best, worst = by_service[0], by_service[-1]
    findings = [
        f'Across {month_name(last3[0])} to {month_name(last3[-1])}, {now["rate"]}% of {fmt_int(now["responses"])} '
        f'survey responses said they were satisfied with how their request was handled'
        + (f', {"up" if change > 0 else "down"} {abs(change)} points on the same three months a year earlier '
           f'({before["rate"]}%).' if change is not None else '.'),
        f'{best["label"]} gets the warmest reviews ({best["rate"]}% satisfied), while {worst["label"]} gets the '
        f'coolest ({worst["rate"]}%).',
    ]
    if by_area:
        findings.append(f'By borough, {by_area[0]["label"]} is happiest ({by_area[0]["rate"]}%) and '
                        f'{by_area[-1]["label"]} least happy ({by_area[-1]["rate"]}%).')
    _, trends, _ = cd.latest_stage3_scans()
    declines = [_group_text(r['group_id']) for r in trends
                if r['metric'] == 'resolution_satisfaction' and r['classification'] == 'sustained_decline']
    declines = [d for d in declines if d]
    if declines:
        findings.append('CitySignal\'s early-warning scan flags a sustained fall in satisfaction for '
                        + ', '.join(declines) + '.')
    return {'label': SATISFACTION_LABEL, 'latest_month': latest, 'latest_month_label': month_name(latest),
            'excluded_months': partial,
            'excluded_note': (f'{", ".join(month_name(m) for m in partial)} left out: fewer than half the usual '
                              'responses so far (survey replies arrive after requests close).') if partial else '',
            'window': last3, 'window_label': f'{month_name(last3[0])} - {month_name(last3[-1])}',
            'comparison_window': prior3, 'comparison_label': f'{month_name(prior3[0])} - {month_name(prior3[-1])}',
            'current': now, 'year_earlier': before, 'change_points': change, 'by_service': by_service,
            'by_area': by_area, 'yearly': yearly, 'monthly': monthly, 'findings': findings,
            'min_responses_rule': f'Groups with fewer than {MIN_SAT_RESPONSES} pooled responses are not shown.',
            'call_centre': call_centre(root)}


# ---------------------------------------------------------------------------------------------------- games from data
def mysteries(city):
    """311 Mystery of the Day: questions answered by the latest complete month."""
    L = city.latest_complete_month
    Y = cd.add_months(L, -12)
    out = []
    for s in city.services():
        counts = {a: city.flow_series(s, a, [L]).get(L, {}).get('opened', 0) for a in BOROUGHS}
        winner = max(counts, key=counts.get)
        total = sum(counts.values())
        out.append({'id': f'most-{s}', 'kind': 'borough',
                    'question': f'Which borough filed the most {label(s)} requests in {month_name(L)}?',
                    'options': [area(a) for a in BOROUGHS], 'answer': area(winner),
                    'bars': [{'label': area(a), 'value': counts[a]} for a in BOROUGHS],
                    'explanation': (f'{area(winner)} filed {fmt_int(counts[winner])} of the city\'s {fmt_int(total)} '
                                    f'{label(s)} requests ({counts[winner] / total * 100:.0f}%). Remember these are '
                                    'counts, not per resident.'),
                    'period': L})
    for a in BOROUGHS:
        counts = {s: city.flow_series(s, a, [L]).get(L, {}).get('opened', 0) for s in city.services()}
        ranked = sorted(counts, key=counts.get, reverse=True)
        second = ranked[1]
        out.append({'id': f'second-{a}', 'kind': 'service',
                    'question': f'In {the_area(a)}, which service was the SECOND most requested in {month_name(L)}?',
                    'options': [label(s) for s in city.services()], 'answer': label(second),
                    'bars': [{'label': label(s), 'value': counts[s]} for s in ranked],
                    'explanation': (f'{label(ranked[0])} led with {fmt_int(counts[ranked[0]])} requests; '
                                    f'{label(second)} came second with {fmt_int(counts[second])}.'),
                    'period': L})
    changes = {}
    for s in city.services():
        f = city.flow_series(s, None, [L, Y])
        changes[s] = pct(f[L]['opened'], f[Y]['opened'])
    up = max(changes, key=lambda s: changes[s])
    out.append({'id': 'fastest-growing', 'kind': 'service',
                'question': f'Which service grew the most between {month_name(Y)} and {month_name(L)}?',
                'options': [label(s) for s in city.services()], 'answer': label(up),
                'bars': [{'label': label(s), 'value': changes[s], 'unit': '%'} for s in city.services()],
                'explanation': f'{label(up)} requests changed by {signed(changes[up])} year on year.', 'period': L})
    return out


def borough_clues(city, sat):
    L = city.latest_complete_month
    Y = cd.add_months(L, -12)
    total = city.flow_series(None, None, [L])[L]['opened']
    out = {}
    sat_by_area = {x['area']: x for x in sat['by_area']}
    for a in BOROUGHS:
        f = city.flow_series(None, a, [L, Y])
        services = {s: city.flow_series(s, a, [L]).get(L, {}).get('opened', 0) for s in city.services()}
        top = max(services, key=services.get)
        clues = [f'In {month_name(L)} I filed {f[L]["opened"] / total * 100:.0f}% of the city\'s requests for the five '
                 'core services.',
                 f'My most common request was {label(top)} ({services[top] / f[L]["opened"] * 100:.0f}% of mine).',
                 f'My request count changed by {signed(pct(f[L]["opened"], f[Y]["opened"]))} compared with '
                 f'{month_name(Y)}.']
        if a in sat_by_area:
            clues.append(f'{sat_by_area[a]["rate"]}% of my survey responders were satisfied in '
                         f'{sat["window_label"]}.')
        out[a] = {'label': area(a), 'data_clues': clues, 'period': L}
    return out


# ---------------------------------------------------------------------------------------------------- neighborhoods
def neighborhood_stats(city, neighborhoods):
    rows = city.recent_requests()
    window = city.recent_window()
    repeats = city.possible_repeat_groups()
    out = {}
    for n in neighborhoods:
        zips = set(n['zips'])
        sub = [r for r in rows if r['zip'] in zips]
        if not sub:
            out[n['id']] = {'requests': 0}
            continue
        by_service = Counter(r['service'] for r in sub)
        descriptors = Counter(r['descriptor'] for r in sub if r['descriptor'])
        geo = [r for r in sub if r['lat'] is not None]
        borough_total = sum(1 for r in rows if r['area'] == n['borough'])
        closed = sum(1 for r in sub if (r['status'] or '').lower() == 'closed')
        out[n['id']] = {
            'requests': len(sub), 'share_of_borough_pct': round(len(sub) / borough_total * 100, 1) if borough_total else None,
            'by_service': [{'service': s, 'label': label(s), 'slot': SERVICE_COLORS.get(s, 8), 'requests': c}
                           for s, c in by_service.most_common()],
            'top_descriptors': [{'descriptor': d, 'requests': c} for d, c in descriptors.most_common(4)],
            'closed_pct': round(closed / len(sub) * 100, 1),
            'center': ({'lat': round(sum(r['lat'] for r in geo) / len(geo), 5),
                        'lon': round(sum(r['lon'] for r in geo) / len(geo), 5)} if geo else None),
            'center_note': 'Map centre = average location of the requests in these ZIP codes (approximate).',
            'possible_repeat_locations': sum(1 for g in repeats.values() if any(r['zip'] in zips for r in g)),
            'window': f'{window["start"]} to {window["end"]}'}
    return out


# ---------------------------------------------------------------------------------------------------- narrative
def narrative(head, mood, sat, activity, unusual):
    """The short explanation at the top. Written by rules from the figures above (no AI service is called)."""
    c = head['categories']
    lines = [
        f'In {head["period_label"]}, New Yorkers filed {fmt_int(head["total"])} requests for the five services '
        f'CitySignal tracks, {signed(head["total_change_vs_year_earlier_pct"])} on {month_name(head["year_earlier"])}. '
        f'The city\'s mood: {mood["mood"].lower()}.',
        f'{c[0]["label"]} is still the city\'s biggest topic by far: {c[0]["share_pct"]}% of all requests, mostly '
        f'handled by {c[0]["agency"] or "the responsible agency"}.',
    ]
    if head['rising']:
        r = head['rising'][0]
        lines.append(f'The biggest jump was {r["label"]} in {the_area(r["area"])}: {fmt_int(r["requests"])} requests '
                     f'against {fmt_int(r["year_earlier"])} a year earlier ({signed(r["change_pct"])}).')
    b = head['boroughs'][0]
    lines.append(f'{b["label"]} filed the most requests ({b["share_pct"]}% of the city), led by {b["top_service"]}.')
    if activity.get('available'):
        top = activity['by_service'][0]
        heat = next((x for x in activity['by_service'] if x['service'] == 'HEAT/HOT WATER'), None)
        msg = (f'In the latest request-level snapshot ({activity["start"]} to {activity["end"]}), {top["label"]} led')
        if heat:
            msg += f', and heating season showed up early with {fmt_int(heat["requests"])} Heat/Hot Water requests'
        lines.append(msg + '.')
    if sat.get('change_points') is not None:
        lines.append(f'Satisfaction with how requests were handled was {sat["current"]["rate"]}% in '
                     f'{sat["window_label"]} ({sat["change_points"]:+.1f} points on a year earlier).')
    return {'lines': lines, 'method': 'Written automatically from the figures on this page by fixed rules. '
                                      'No AI service or paid API is used.'}


# ---------------------------------------------------------------------------------------------------- weekly
def weekly_wrap(edition, archive_dir):
    """Compare with the edition published about a week ago. The data itself is monthly, so the wrap-up says
    whether new data arrived this week rather than inventing weekly figures."""
    today = date.fromisoformat(edition['meta']['edition_date'])
    previous = None
    if archive_dir.exists():
        for path in sorted(archive_dir.glob('edition_*.json')):
            try:
                d = date.fromisoformat(path.stem.split('_', 1)[1])
            except ValueError:
                continue
            if 6 <= (today - d).days <= 13:
                previous = path
    head, sat, act = edition['headlines'], edition['satisfaction'], edition['recent_activity']
    new_data = None
    if previous:
        with previous.open(encoding='utf-8') as stream:
            old = json.load(stream)
        new_data = old['meta']['data_through'] != edition['meta']['data_through']
    surprising = None
    if head['rising']:
        r = head['rising'][0]
        surprising = (f'{r["label"]} requests in {the_area(r["area"])} went from {fmt_int(r["year_earlier"])} to '
                      f'{fmt_int(r["requests"])} ({signed(r["change_pct"])}) year on year.')
    return {'week_ending': edition['meta']['edition_date'],
            'data_status': ('New monthly data arrived since last week\'s edition.' if new_data else
                            'No new monthly data since last week\'s edition; the figures below are the latest '
                            'available.' if new_data is False else
                            'First wrap-up on record: no edition from a week ago to compare with.'),
            'trends': [f'{c["label"]}: {fmt_int(c["requests"])} requests in {head["period_label"]} '
                       f'({signed(c["change_vs_year_earlier_pct"])} vs a year earlier)' for c in head['categories'][:3]],
            'changes': [f'{m["label"]} in {the_area(m["area"])}: {signed(m["change_pct"])}'
                        for m in head['rising'][:2] + head['falling'][:2]],
            'satisfaction': sat['findings'][0],
            'neighborhood': (f'{act["by_area"][0]["label"]} was the busiest borough in the latest request-level '
                             f'snapshot ({act["start"]} to {act["end"]}).') if act.get('available') else None,
            'surprising': surprising,
            'note': 'CitySignal data is monthly; this wrap-up summarises the latest figures each week.'}


# ---------------------------------------------------------------------------------------------------- assemble
def build(content_dir, archive_dir=None, root=None, today=None):
    city = cd.load_city(root=root)
    root = city.root
    content_dir = Path(content_dir)
    with (content_dir / 'neighborhoods.json').open(encoding='utf-8') as stream:
        hoods = json.load(stream)['neighborhoods']
    today = today or datetime.now(cd_zone()).date()
    head = headlines(city)
    mood = city_mood(city)
    sat = satisfaction(city, root)
    act = recent_activity(city)
    unusual = unusual_findings()
    edition = {
        'meta': {'edition_date': today.isoformat(), 'generated_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                 'city': city.name, 'data_through': city.latest_complete_month,
                 'data_through_label': month_name(city.latest_complete_month),
                 'partial_months': city.partial_months, 'sources': city.sources,
                 'source_label': city.config.get('source_label'),
                 'freshness': (f'Monthly figures run to {month_name(city.latest_complete_month)} (latest complete '
                               f'month). '
                               + (f'{", ".join(month_name(m) for m in city.partial_months)} is partial and left out. '
                                  if city.partial_months else '')
                               + (f'The request-level snapshot covers {act["start"]} to {act["end"]}. '
                                  if act.get('available') else '')
                               + 'These are the latest figures in the CitySignal data folder, not live data.'),
                 'scope_note': SCOPE_NOTE},
        'headlines': head, 'unusual': unusual, 'recent_activity': act, 'mood': mood, 'satisfaction': sat,
        'mysteries': mysteries(city), 'borough_clues': borough_clues(city, sat),
        'neighborhood_stats': neighborhood_stats(city, hoods),
    }
    edition['narrative'] = narrative(head, mood, sat, act, unusual)
    edition['weekly'] = weekly_wrap(edition, Path(archive_dir) if archive_dir else Path('/nonexistent'))
    edition['data_facts'] = data_facts(edition)
    return edition


def data_facts(e):
    """Short real findings the 'Thought for the City' can quote."""
    h, s, a = e['headlines'], e['satisfaction'], e['recent_activity']
    facts = [f'{h["categories"][0]["label"]} made up {h["categories"][0]["share_pct"]}% of requests in {h["period_label"]}.',
             f'{s["by_service"][0]["label"]} had the most satisfied survey responders ({s["by_service"][0]["rate"]}%) '
             f'in {s["window_label"]}.']
    if a.get('available') and a.get('busiest_hour') is not None:
        hr = a['busiest_hour']
        facts.append(f'In the latest snapshot, the busiest hour for new requests was {hr:02d}:00-{hr:02d}:59.')
    if e['mood']['resolution']:
        fastest = min(e['mood']['resolution'], key=lambda r: r['avg_hours'])
        facts.append(f'{fastest["label"]} requests opened in {month_name(e["mood"]["resolution_period"])} were '
                     f'resolved in {fastest["avg_hours"]} hours on average.')
    return facts


def cd_zone():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo('America/New_York')
    except Exception:  # pragma: no cover - zoneinfo missing tz data
        return timezone.utc
