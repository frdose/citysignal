"""CitySignal Early Warning System.

Looks for unusual patterns and potential emerging problems in data that already exists:
* Stage 3 trend and anomaly scans (request volume, resolution time, resolution satisfaction) - reused as-is;
* the monthly request flow (opened, closed, open at month end) - open-workload growth computed here;
* the request-level extracts (a short recent window) - repeat locations and ZIP-code concentrations.

Every signal states what was measured, against which baseline, over which period, how large the change is,
its trajectory, the type of evidence (confirmed observation / statistical pattern / potential emerging
problem), the evidence strength, monitoring steps and limitations. Possible explanations are listed
separately and always marked unverified.

The Early Warning System complements the Decision Agent: it reads the latest published Phase 5 decisions
only to say whether a signal is already covered. It never creates, changes or ranks decisions, and it
assigns attention levels (investigate / monitor / note), not risk levels.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from intelligence import citydata as cd
from intelligence.fmt import f_int, f_dec, f_pct, f_signed, join, pct_change, pct_words, plural

TIERS = {
    'confirmed_observation': 'Confirmed observation',
    'statistical_pattern': 'Unusual statistical pattern',
    'potential_emerging_problem': 'Potential emerging problem',
}
TIER_HELP = {
    'confirmed_observation': 'Counted directly from the data. It shows what happened, not why.',
    'statistical_pattern': 'Outside normal variation by CitySignal\'s Stage 3 method. Unusual, not a confirmed failure.',
    'potential_emerging_problem': 'Two or more independent signals point the same way for the same service and area. '
                                  'Worth investigating; not a confirmed operational failure.',
}
TRAJECTORIES = {'emerging': 'Emerging', 'persistent': 'Persistent', 'worsening': 'Worsening', 'improving': 'Improving',
                'not_established': 'Not established'}
ATTENTION = {'investigate': 'Investigate', 'monitor': 'Monitor', 'note': 'Note'}
ATTENTION_ORDER = {'investigate': 0, 'monitor': 1, 'note': 2}
STRENGTH_ORDER = {'strong': 0, 'moderate': 1, 'limited': 2}
TYPES = {
    'DEMAND_RISE': 'Unusual rise in requests',
    'DEMAND_DRIFT': 'Requests approaching the unusual range',
    'DEMAND_DROP': 'Unusual fall in requests',
    'OPEN_WORKLOAD_GROWTH': 'Growing open workload',
    'OPEN_WORKLOAD_EASING': 'Open workload easing',
    'RESOLUTION_DELAY': 'Longer resolution times',
    'SATISFACTION_DECLINE': 'Declining resolution satisfaction',
    'SATISFACTION_IMPROVEMENT': 'Improving resolution satisfaction',
    'CALL_CENTRE_DECLINE': 'Lower 311 call-centre satisfaction',
    'CALL_CENTRE_IMPROVEMENT': 'Higher 311 call-centre satisfaction',
    'REPEAT_LOCATION': 'Repeated requests at one location',
    'LOCAL_CONCENTRATION': 'ZIP-code concentration',
    'COMBINED': 'Potential emerging problem',
}

Z_ALERT = 2.0              # Stage 3 alert threshold (|z| >= 2 is outside normal variation)
Z_DRIFT = 1.5              # early-watch level used here, below the alert threshold
MIN_RESPONSES = 30         # same survey guard as the Decision and Action agents
WORKLOAD_MIN_OPEN = 100
WORKLOAD_GROWTH_PCT = 15.0
WORKLOAD_MIN_SHARE = 0.05   # the increase must also be at least 5% of a typical month's new requests
REPEAT_MIN = 6             # requests at one location in the window
CONCENTRATION_RATIO = 4.0  # ZIP count against the median ZIP of the same service and borough
CONCENTRATION_MIN = 40


def _json_list(text):
    """A list from a stored scan (JSON text) or from an in-memory Stage 3 row (already a list)."""
    if isinstance(text, (list, tuple)):
        return [float(v) for v in text if v is not None]
    try:
        values = json.loads(text) if text else []
        return [float(v) for v in values]
    except (TypeError, ValueError):
        return []


def _float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _signal_id(*parts):
    return 'w_' + hashlib.sha256('|'.join(str(p) for p in parts).encode()).hexdigest()[:12]


def _months_back(latest_ym, n):
    return [cd.add_months(latest_ym, -i) for i in range(n - 1, -1, -1)]


def _base(signal_type, service, area, period_months, **extra):
    return {
        'signal_id': _signal_id(signal_type, service, area, period_months[-1] if period_months else '',
                                extra.get('local_area', '')),
        'type': signal_type, 'type_label': TYPES[signal_type], 'service': service, 'area': area,
        'scope_label': cd.scope_label(service, area), 'agency': None,
        'period': {'start': period_months[0] if period_months else None,
                   'end': period_months[-1] if period_months else None,
                   'label': (cd.month_label(period_months[0], True) + ' – ' + cd.month_label(period_months[-1], True))
                   if len(period_months) > 1 else (cd.month_label(period_months[0]) if period_months else '')},
        'local_area': None, 'measurements': None, 'chart': None, 'steps': [], 'limitations': [],
        'unverified_explanations': [], 'sources': [], 'components': [], **extra,
    }


# ---------------------------------------------------------------------- Stage 3 patterns (reused, not recomputed)
# Every Stage 3 classification that flags something, with the signal it becomes here. Stage 3's own wording
# of each classification (ml.trend_detection / ml.anomaly_detection meanings) is attached to the signal.
STAGE3_MAP = {
    ('request_volume', 'sustained_increase'): ('DEMAND_RISE', 'persistent'),
    ('request_volume', 'emerging_increase'): ('DEMAND_RISE', 'emerging'),
    ('request_volume', 'one_month_spike'): ('DEMAND_RISE', 'emerging'),
    ('request_volume', 'sustained_decrease'): ('DEMAND_DROP', 'improving'),
    ('request_volume', 'emerging_decrease'): ('DEMAND_DROP', 'improving'),
    ('request_volume', 'one_month_drop'): ('DEMAND_DROP', 'improving'),
    ('resolution_time', 'worsening_delay'): ('RESOLUTION_DELAY', 'persistent'),
    ('resolution_time', 'emerging_delay'): ('RESOLUTION_DELAY', 'emerging'),
    ('resolution_time', 'unusually_long'): ('RESOLUTION_DELAY', 'emerging'),
    ('resolution_satisfaction', 'sustained_decline'): ('SATISFACTION_DECLINE', 'persistent'),
    ('resolution_satisfaction', 'gradual_decline'): ('SATISFACTION_DECLINE', 'persistent'),
    ('resolution_satisfaction', 'unexpected_drop'): ('SATISFACTION_DECLINE', 'emerging'),
    ('resolution_satisfaction', 'sustained_improvement'): ('SATISFACTION_IMPROVEMENT', 'improving'),
    ('customer_satisfaction', 'gradual_deterioration'): ('CALL_CENTRE_DECLINE', 'persistent'),
    ('customer_satisfaction', 'sudden_drop'): ('CALL_CENTRE_DECLINE', 'emerging'),
    ('customer_satisfaction', 'gradual_improvement'): ('CALL_CENTRE_IMPROVEMENT', 'improving'),
    ('customer_satisfaction', 'sudden_rise'): ('CALL_CENTRE_IMPROVEMENT', 'improving'),
}
FLAGGED_NOT = ('normal', 'small_sample', 'insufficient_history')


def stage3_meanings():
    """Stage 3's own description of each classification (empty if Stage 3 cannot be imported)."""
    try:
        from ml import anomaly_detection, trend_detection
    except Exception:
        return {}
    out = {}
    for metric in ('request_volume', 'resolution_time', 'resolution_satisfaction', 'customer_satisfaction'):
        for module in (trend_detection, anomaly_detection):
            try:
                out.update({(metric, k): v for k, v in module.meanings(metric).items()})
            except Exception:
                continue
    return out


def _is_drift(analysis, r, z):
    return (r['metric'] == 'request_volume' and r['classification'] == 'normal' and analysis == 'trend'
            and len(z) == 3 and Z_DRIFT <= z[-1] < Z_ALERT and z[0] < z[1] < z[2])


def _stage3_signals(trend_rows, anomaly_rows, run_name, meanings=None):
    """Signals from Stage 3 scan rows (CSV rows from a stored scan, or in-memory rows from a re-run)."""
    meanings = meanings if meanings is not None else stage3_meanings()
    signals, seen = [], set()
    rows = [('trend', r) for r in trend_rows] + [('anomaly', r) for r in anomaly_rows]
    for analysis, r in rows:
        service, area = cd.parse_group(r['group_id'])
        metric, cls = r['metric'], r['classification']
        months = _months_back(str(r['latest_month'])[:7], 3) if r.get('latest_month') else []
        z = _json_list(r.get('recent_z_scores'))
        source = {'label': f'Stage 3 {analysis} scan', 'path': f'ml/ml_outputs/trends_anomalies/{run_name}/{analysis}_scan.csv'
                  if run_name else f'Stage 3 {analysis} scan re-run in memory', 'locator': r['group_id']}
        mapped = STAGE3_MAP.get((metric, cls))
        if mapped is None and _is_drift(analysis, r, z):
            mapped, cls = ('DEMAND_DRIFT', 'emerging'), 'drift'
        if mapped is None or (metric, service, area, mapped[0]) in seen or not months:
            continue
        seen.add((metric, service, area, mapped[0]))
        if metric == 'request_volume':
            signal = _volume_signal(r, service, area, months, z, cls, source)
        elif metric == 'resolution_time':
            signal = _delay_signal(r, service, area, months, z, cls, source)
        elif metric == 'resolution_satisfaction':
            signal = _satisfaction_signal(r, service, area, months, z, cls, source)
        else:
            signal = _call_centre_signal(r, months, cls, source)
        signal['trajectory'] = signal.get('trajectory') or mapped[1]
        signal['stage3'] = {'metric': metric, 'classification': cls, 'analysis': analysis,
                            'meaning': meanings.get((metric, cls), 'CitySignal early watch: Stage 3 z-scores rising for '
                                                    'three months and between 1.5 and 2.' if cls == 'drift' else '')}
        signals.append(signal)
    return signals


def _volume_signal(r, service, area, months, z, cls, source):
    counts = _json_list(r.get('recent_counts') or r.get('recent_values'))
    deviation = _json_list(r.get('recent_deviation_pct'))
    yoy = _json_list(r.get('recent_yoy_growth_pct'))
    expected = [round(c / (1 + d / 100)) if d > -100 else None for c, d in zip(counts, deviation)]
    rising = cls in ('one_month_spike', 'sustained_increase', 'emerging_increase', 'drift')
    one_month = cls in ('one_month_spike', 'one_month_drop')
    signal_type = 'DEMAND_DRIFT' if cls == 'drift' else 'DEMAND_RISE' if rising else 'DEMAND_DROP'
    s = _base(signal_type, service, area, months)
    s['tier'] = 'statistical_pattern'
    latest_dev, latest_z = (deviation[-1] if deviation else None), (z[-1] if z else None)
    if cls == 'one_month_spike':
        trajectory = 'emerging'
        changed = (f'{cd.month_label(months[-1])} had {f_int(counts[-1])} requests, {pct_words(latest_dev)} the expected '
                   f'level of {f_int(expected[-1])} (z-score {f_dec(latest_z, 2)}); the two months before were '
                   f'{"within" if all(abs(v) < Z_ALERT for v in z[:2]) else "also outside"} normal variation.')
    elif cls == 'drift':
        trajectory = 'emerging'
        changed = (f'Requests rose relative to the expected level for three months running (z-scores '
                   f'{join(f_dec(v, 2) for v in z)}). {cd.month_label(months[-1])} is {pct_words(latest_dev)} expected, '
                   f'still below the alert threshold of z = {Z_ALERT:g}.')
    elif rising:
        trajectory = ('emerging' if cls == 'emerging_increase' else
                      'worsening' if len(z) == 3 and z[2] > z[1] > z[0] else 'persistent')
        changed = (f'Requests were {join(f_int(c) for c in counts)} in {cd.month_label(months[0], True)} – '
                   f'{cd.month_label(months[-1], True)}, {join(f_pct(d, 1, False) for d in deviation)} '
                   f'{"above" if all(d > 0 for d in deviation) else "against"} the expected level.')
    else:
        trajectory = 'improving'
        changed = (f'Requests were {join(f_int(c) for c in counts)} in {cd.month_label(months[0], True)} – '
                   f'{cd.month_label(months[-1], True)}, {join(f_pct(abs(d), 1, False) for d in deviation)} below the '
                   f'expected level.')
    excess = _float(r.get('excess_vs_expected_last_3_months'))
    s.update({
        'trajectory': trajectory, 'what_changed': changed,
        'magnitude': {'value': latest_dev, 'text': f'{pct_words(latest_dev)} expected in {cd.month_label(months[-1], True)}'
                      + (f' · {f_signed(excess)} requests over 3 months' if excess is not None else '')},
        'measurements': {
            'columns': ['Month', 'Requests', 'Expected level (derived)', 'Against expected', 'Against same month last year',
                        'z-score'],
            'rows': [[cd.month_label(m), f_int(c), f_int(e), f_pct(d), f_pct(y), f_dec(zz, 2)]
                     for m, c, e, d, y, zz in zip(months, counts, expected, deviation, yoy or [None] * 3, z)],
            'notes': ['Requests, deviations and z-scores come from the Stage 3 scan. The expected level is derived here '
                      'as requests ÷ (1 + deviation).', f'Stage 3 treats |z| ≥ {Z_ALERT:g} as outside normal variation.']},
        'chart': {'kind': 'bars', 'labels': [cd.month_label(m, True) for m in months],
                  'series': [{'name': 'Requests', 'values': counts}, {'name': 'Expected level', 'values': expected}]},
        'sources': [source],
    })
    strong = latest_z is not None and abs(latest_z) >= 3 and not one_month
    s['evidence_strength'] = 'limited' if cls == 'drift' else 'strong' if strong else 'moderate'
    s['strength_reason'] = ('Below the alert threshold; an early watch only.' if cls == 'drift' else
                            f'Latest z-score {f_dec(latest_z, 2)}' + (' over several months.' if not one_month
                                                                       else ' in a single month.'))
    if signal_type == 'DEMAND_RISE':
        s['attention'] = 'investigate' if cls != 'one_month_spike' or (latest_z or 0) >= 3 else 'monitor'
        s['why_it_matters'] = ('More requests than usual can turn into a growing open workload and longer waits if '
                               'closures do not keep pace. It may also reflect duplicate reports or a change in intake.')
        s['steps'] = ['Check whether the extra requests are new incidents, repeat or duplicate reports, or an intake or '
                      'routing change.', 'Watch whether closures keep pace (open workload) over the next month.',
                      'Re-check after the next monthly data refresh.']
    elif signal_type == 'DEMAND_DRIFT':
        s['attention'] = 'monitor'
        s['why_it_matters'] = 'A steady climb that is not yet unusual can become one; watching it gives early notice.'
        s['steps'] = ['Re-check after the next monthly refresh; act only if it crosses the alert threshold or the open '
                      'workload starts to grow.']
    else:
        s['attention'] = 'note'
        s['why_it_matters'] = ('Fewer requests than expected eases pressure, but can also reflect under-reporting, a '
                               'channel outage or a classification change.')
        s['steps'] = ['Confirm the fall is real (no intake or classification change) before relying on it.']
    s['limitations'] = ['Statistical pattern only: it does not establish the cause or a service failure.',
                        'Stage 3 scan through ' + cd.month_label(months[-1]) + '; later months are not included.']
    return s


def _delay_signal(r, service, area, months, z, cls, source):
    hours = _json_list(r.get('recent_values'))
    counts = _json_list(r.get('recent_counts'))
    deviation = _json_list(r.get('recent_deviation_pct'))
    s = _base('RESOLUTION_DELAY', service, area, months)
    if cls == 'unusually_long':
        trajectory, extra = 'emerging', ' Only the latest mature month is unusual.'
    elif cls == 'emerging_delay':
        trajectory, extra = 'emerging', ' The last two mature months were slower than expected.'
    else:
        trajectory, extra = ('worsening' if len(z) == 3 and z[2] > z[1] else 'persistent'), ''
    s.update({
        'tier': 'statistical_pattern', 'trajectory': trajectory,
        'what_changed': (f'Average resolution time was {join(f_dec(h) + " h" for h in hours)} in '
                         f'{cd.month_label(months[0], True)} – {cd.month_label(months[-1], True)}, '
                         f'{join(f_pct(d, 1) for d in deviation)} against the seasonal expectation.' + extra),
        'magnitude': {'value': deviation[-1] if deviation else None,
                      'text': f'{pct_words(deviation[-1] if deviation else None)} expected in {cd.month_label(months[-1], True)}'},
        'measurements': {'columns': ['Month', 'Average resolution hours', 'Requests resolved', 'Against expected', 'z-score'],
                         'rows': [[cd.month_label(m), f_dec(h), f_int(c), f_pct(d), f_dec(zz, 2)]
                                  for m, h, c, d, zz in zip(months, hours, counts, deviation, z)],
                         'notes': ['From the Stage 3 scan, which uses only mature months (the latest two months are '
                                   'excluded because many requests are still open).']},
        'chart': {'kind': 'bars', 'labels': [cd.month_label(m, True) for m in months],
                  'series': [{'name': 'Average resolution hours', 'values': hours}]},
        'evidence_strength': 'strong' if min(counts or [0]) >= 200 and min(z or [0]) >= Z_ALERT else 'moderate'
        if min(counts or [0]) >= 50 else 'limited',
        'strength_reason': f'{plural(int(min(counts or [0])), "resolved request")} in the smallest month; '
                           f'z-scores {join(f_dec(v, 2) for v in z)}.',
        'attention': 'monitor',
        'why_it_matters': 'Longer resolution times mean residents wait longer; if sustained they often precede lower '
                          'satisfaction.',
        'steps': ['Check which stage of handling takes longer (inspection, scheduling, closure).',
                  'Compare with the open workload: rising waits with rising open requests suggest capacity pressure.'],
        'limitations': ['Average of requests closed in the month; very long open cases are not yet included.',
                        'A statistical pattern, not proof of a service failure.'],
        'sources': [source],
    })
    return s


def _satisfaction_signal(r, service, area, months, z, cls, source):
    rates = _json_list(r.get('recent_satisfied_pct'))
    responses = _json_list(r.get('recent_responses'))
    change = _json_list(r.get('recent_change_pp'))
    baseline = _float(r.get('baseline_satisfied_pct'))
    improving = cls == 'sustained_improvement'
    s = _base('SATISFACTION_IMPROVEMENT' if improving else 'SATISFACTION_DECLINE', service, area, months)
    small = [m for m, n in zip(months, responses) if n < MIN_RESPONSES]
    if cls == 'gradual_decline':
        pp = _float(r.get('last_6_vs_year_earlier_pp'))
        magnitude = {'value': pp, 'text': f'{f_signed(pp, 1)} points, last 6 months vs a year earlier'}
    else:
        pp = _float(r.get('recent_pooled_change_pp'))
        magnitude = {'value': pp, 'text': f'{f_signed(pp, 1)} percentage points over 3 months'}
    s.update({
        'tier': 'statistical_pattern',
        'trajectory': 'improving' if improving else 'emerging' if cls == 'unexpected_drop' else 'persistent',
        'what_changed': (f'The share of satisfied survey respondents was {join(f_pct(x, 1, False) for x in rates)} in '
                         f'{cd.month_label(months[0], True)} – {cd.month_label(months[-1], True)}, against a baseline of '
                         f'{f_pct(baseline, 1, False)}.'),
        'magnitude': magnitude,
        'measurements': {'columns': ['Month', 'Survey responses', 'Satisfied', 'Change from baseline', 'z-score'],
                         'rows': [[cd.month_label(m), f_int(n), f_pct(x, 1, False), f_signed(c, 1) + ' pp', f_dec(zz, 2)]
                                  for m, n, x, c, zz in zip(months, responses, rates, change, z)],
                         'notes': [f'Baseline: {f_pct(baseline, 1, False)} satisfied from '
                                   f'{f_int(_float(r.get("baseline_responses")))} earlier responses (Stage 3).']},
        'chart': {'kind': 'bars', 'labels': [cd.month_label(m, True) for m in months],
                  'series': [{'name': 'Satisfied (%)', 'values': rates}]},
        'evidence_strength': 'limited' if small else 'strong' if min(responses or [0]) >= 300 else 'moderate',
        'strength_reason': (f'Fewer than {MIN_RESPONSES} responses in {join(cd.month_label(m, True) for m in small)}.'
                            if small else f'At least {f_int(min(responses or [0]))} responses each month.'),
        'attention': 'note' if improving else 'monitor' if small else 'investigate',
        'why_it_matters': ('Satisfaction among residents whose requests were resolved is above its baseline.'
                           if improving else 'Falling satisfaction among residents whose requests were resolved points '
                           'to the quality or communication of the resolution, not just its speed.'),
        'steps': (['Keep watching; note what changed in these months.'] if improving else
                  ['Review the dissatisfaction reasons recorded in the survey for these months.',
                   'Check whether resolution descriptions or closure practices changed.']),
        'limitations': ['Survey respondents only, not every requester.',
                        'A statistical pattern, not proof of a service change.'],
        'sources': [source],
    })
    return s


def _call_centre_signal(r, months, cls, source):
    improving = cls in ('gradual_improvement', 'sudden_rise')
    s = _base('CALL_CENTRE_IMPROVEMENT' if improving else 'CALL_CENTRE_DECLINE', None, None, months)
    latest, base = _float(r.get('latest_score')), _float(r.get('baseline_score'))
    s.update({
        'tier': 'statistical_pattern', 'trajectory': 'improving' if improving else 'emerging' if cls == 'sudden_drop'
        else 'persistent',
        'what_changed': (f'The citywide 311 call-centre survey averaged {f_dec(latest, 2)} on a 1–5 scale in '
                         f'{cd.month_label(months[-1])}, against a baseline of {f_dec(base, 2)}.'),
        'magnitude': {'value': _float(r.get('latest_change_points')),
                      'text': f'{f_signed(_float(r.get("latest_change_points")), 2)} points vs baseline'},
        'measurements': None, 'chart': None,
        'evidence_strength': 'moderate', 'strength_reason': f'{f_int(_float(r.get("latest_responses")))} responses in the '
                                                           f'latest month.',
        'attention': 'note' if improving else 'monitor',
        'why_it_matters': 'The call-centre survey measures the 311 contact experience, not agency field work.',
        'steps': ['Compare with call-centre operations for the same months.'],
        'limitations': ['Citywide only: no agency or borough breakdown.', 'Survey data ends in December 2025.'],
        'sources': [source],
    })
    return s


# ---------------------------------------------------------------------- open workload (computed from the flow data)
def _workload_signals(city, latest=None):
    """Open-workload signals as of `latest` (default: the latest complete month)."""
    signals = []
    latest = latest or city.latest_complete_month
    if not latest:
        return signals
    window = _months_back(latest, 7)
    scopes = [(s, a) for s in city.services() for a in city.areas()] + [(s, None) for s in city.services()]
    for service, area in scopes:
        series = city.flow_series(service, area, window)
        if len(series) < 7:
            continue
        opens = [series[m]['open_end'] for m in window]
        o_latest, o3, o6 = opens[-1], opens[-4], opens[0]
        g3, g6 = pct_change(o_latest, o3), pct_change(o3, o6)
        last3 = window[-3:]
        opened3 = sum(series[m]['opened'] for m in last3)
        closed3 = sum(series[m]['closed'] for m in last3)
        steps_up = sum(1 for a, b in zip(opens, opens[1:]) if b > a)
        material = max(WORKLOAD_MIN_OPEN, WORKLOAD_MIN_SHARE * opened3 / 3)
        growing = (o_latest >= WORKLOAD_MIN_OPEN and g3 is not None and g3 >= WORKLOAD_GROWTH_PCT
                   and o_latest - o3 >= material)
        easing = (o3 >= WORKLOAD_MIN_OPEN and g6 is not None and g6 >= WORKLOAD_GROWTH_PCT and g3 is not None
                  and g3 <= -WORKLOAD_GROWTH_PCT and o3 - o_latest >= material)
        if not (growing or easing):
            continue
        kind = 'OPEN_WORKLOAD_GROWTH' if growing else 'OPEN_WORKLOAD_EASING'
        s = _base(kind, service, area, window[-4:])
        s['agency'] = city.agency_of.get(service) if service else None
        monotonic = all(b > a for a, b in zip(opens[-4:], opens[-3:]))
        if growing:
            trajectory = 'worsening' if monotonic and g6 is not None and g6 > 0 else 'emerging' if (g6 or 0) < 5 \
                else 'persistent'
        else:
            trajectory = 'improving'
        ratio = closed3 / opened3 * 100 if opened3 else None
        s.update({
            'tier': 'confirmed_observation', 'trajectory': trajectory,
            'what_changed': (f'Requests still open at month end went from {f_int(o3)} at the end of '
                             f'{cd.month_label(window[-4])} to {f_int(o_latest)} at the end of {cd.month_label(latest)} '
                             f'({f_pct(g3)}). Over {cd.month_label(last3[0], True)} – {cd.month_label(last3[-1], True)}, '
                             f'{f_int(closed3)} requests were closed for every {f_int(opened3)} opened '
                             f'({f_pct(ratio, 0, False)}).'),
            'magnitude': {'value': g3, 'text': f'{f_signed(o_latest - o3)} open requests ({f_pct(g3)}) in 3 months'},
            'measurements': {
                'columns': ['Month', 'Opened', 'Closed', 'Open at month end', 'Change in open'],
                'rows': [[cd.month_label(m), f_int(series[m]['opened']), f_int(series[m]['closed']),
                          f_int(series[m]['open_end']),
                          '—' if i == 0 else f_signed(series[m]['open_end'] - series[window[i - 1]]['open_end'])]
                         for i, m in enumerate(window)],
                'notes': ['Counted directly from the monthly request flow: open at month end = open at the previous '
                          'month end + opened − closed (checked to hold for every month).',
                          'Includes only requests opened since January 2024.']},
            'chart': {'kind': 'line', 'labels': [cd.month_label(m, True) for m in window],
                      'series': [{'name': 'Open at month end', 'values': opens}]},
            'evidence_strength': 'strong' if growing and monotonic and (g3 or 0) >= 30 else 'moderate'
            if o_latest >= 300 else 'limited',
            'strength_reason': (f'Open requests rose in {steps_up} of the last 6 months; ' if growing else '')
            + f'{f_int(o_latest)} open at the end of {cd.month_label(latest, True)}.',
            'attention': ('investigate' if growing and (ratio or 100) < 90 and (g3 or 0) >= 25 else 'monitor')
            if growing else 'note',
            'why_it_matters': ('When fewer requests are closed than opened, the queue grows and residents wait longer. '
                               'This is a count, not an estimate.' if growing else
                               'The open workload is falling after a period of growth: closures are catching up.'),
            'steps': (['Check whether closures fell or new requests rose (compare the Opened and Closed columns).',
                       'Look at the age of open requests to see whether old cases are accumulating.',
                       'Use the What-If simulator to see how much extra closing capacity would stabilise the queue.']
                      if growing else ['Keep watching to confirm the decline continues.']),
            'limitations': ['A requests-still-open count is not a measure of effort or staffing.',
                            'Requests opened before January 2024 are not counted.'],
            'sources': [{'label': 'Monthly request flow', 'path': city.sources['monthly_flow'],
                         'locator': f'{service or "all services"} · {area or "citywide"} · {window[0]} to {latest}'}],
        })
        signals.append(s)
    return signals


# ---------------------------------------------------------------------- request-level window: repeats and concentrations
def _window_note(window):
    gaps = f'; no records for {join(window["gap_days"])}' if window['gap_days'] else ''
    partial = f'; partial days {join(window["partial_days"])}' if window['partial_days'] else ''
    return (f'Request-level extracts cover {window["start"]} to {window["end"]} ({window["full_days"]} full days{gaps}'
            f'{partial}). Missing and partial days are coverage gaps, not drops in demand.')


REPEAT_CRITERIA = ('Location = coordinates rounded to 4 decimal places (about 10 m). Possible repeat reports = requests '
                   'with the same service, descriptor, location and created date. Requests the agency marked as '
                   'duplicates and requests without valid coordinates are left out of this count; they stay in all '
                   'totals. NYC 311 has no confirmed-duplicate field, so these are possible repeats, not confirmed '
                   'duplicates.')


def _daily_chart(city, service=None, area=None, keep=None):
    days = city.daily_counts(service, area) if keep is None else keep
    return {'kind': 'daily', 'days': days}


def _local_signals(city):
    window = city.recent_window()
    if not window:
        return []
    rows = city.recent_requests()
    months = [window['start'][:7], window['end'][:7]] if window['start'][:7] != window['end'][:7] else [window['start'][:7]]
    period = {'start': window['start'], 'end': window['end'],
              'label': f'{window["start"]} to {window["end"]} ({window["full_days"]} full days)'}
    signals = []
    # Possible repeat reports at one location (rules 3-5)
    by_location, agency_dups = defaultdict(list), defaultdict(int)
    for r in rows:
        if r['lat'] is None or r['service'] not in cd.SERVICE_LABELS:
            continue
        key = (r['service'], round(r['lat'], cd.REPEAT_DECIMALS), round(r['lon'], cd.REPEAT_DECIMALS))
        if r['agency_duplicate']:
            agency_dups[key] += 1
        else:
            by_location[key].append(r)
    per_service = defaultdict(list)
    for key, items in by_location.items():
        if len(items) >= REPEAT_MIN:
            per_service[key[0]].append((len(items), key, items))
    for service, found in per_service.items():
        for count, key, items in sorted(found, key=lambda x: -x[0])[:3]:
            _, lat, lon = key
            area = max({r['area'] for r in items}, key=lambda a: sum(1 for r in items if r['area'] == a))
            still_open = sum(1 for r in items if r['status'] != 'Closed')
            zips = sorted({r['zip'] for r in items if r['zip']})
            same_day = defaultdict(int)
            for r in items:
                same_day[(r['descriptor'], r['created'][:10])] += 1
            matched = sum(n for n in same_day.values() if n > 1)
            descriptors = defaultdict(int)
            for r in items:
                descriptors[r['descriptor'] or 'not recorded'] += 1
            per_day = defaultdict(int)
            for r in items:
                per_day[r['created'][:10]] += 1
            days = [{'day': d['day'], 'coverage': d['coverage'],
                     'requests': None if d['coverage'] == 'missing' else per_day.get(d['day'], 0)}
                    for d in city.daily_counts()]
            s = _base('REPEAT_LOCATION', service, area if area in cd.AREA_LABELS else None, months,
                      local_area=f'{lat:.4f}, {lon:.4f}' + (f' (ZIP {join(zips)})' if zips else ''))
            s['type_label'] = 'Possible repeat reports at one location'
            s['period'] = period
            s['agency'] = city.agency_of.get(service)
            dup_here = agency_dups.get(key, 0)
            s.update({
                'tier': 'confirmed_observation', 'trajectory': 'not_established',
                'what_changed': (f'{plural(count, "request")} for {cd.service_label(service)} at the same location '
                                 f'({lat:.4f}, {lon:.4f}) on {plural(len(per_day), "day")} between {window["start"]} and '
                                 f'{window["end"]}; {f_int(matched)} of them are possible repeat reports (same descriptor '
                                 f'and day); {f_int(still_open)} were not closed in the extract.'
                                 + (f' {plural(dup_here, "further request")} here the agency marked as duplicates '
                                    f'(left out of this count, kept in totals).' if dup_here else '')),
                'magnitude': {'value': count, 'text': f'{plural(count, "request")} at one location'},
                'measurements': {'columns': ['Descriptor', 'Requests'],
                                 'rows': [[d, f_int(n)] for d, n in sorted(descriptors.items(), key=lambda x: -x[1])],
                                 'notes': [REPEAT_CRITERIA, f'Request IDs: {", ".join(r["id"] for r in items[:8])}'
                                           + (' …' if len(items) > 8 else '') + '.']},
                'chart': {'kind': 'daily', 'days': days},
                'repeat': {'requests': count, 'possible_repeat_reports': matched, 'agency_duplicates_excluded': dup_here,
                           'criteria': REPEAT_CRITERIA},
                'evidence_strength': 'moderate' if count >= 2 * REPEAT_MIN else 'limited',
                'strength_reason': f'{plural(count, "request")} in a {window["full_days"]}-full-day window.',
                'attention': 'investigate' if still_open >= max(3, count // 2) else 'monitor',
                'why_it_matters': ('Many requests at one place can mean a condition that keeps recurring or was not '
                                   'resolved the first time. For a building (e.g. heat complaints) several tenants '
                                   'reporting the same problem is expected.'),
                'steps': ['Check whether the requests refer to the same condition and whether it was resolved.',
                          'Check the location in the next extract to see whether requests continue.'],
                'limitations': [_window_note(window), 'Too short a window to say whether this is new or long-standing.',
                                'Several addresses can share one coordinate when 311 locates a request at an '
                                'intersection or a building point; check the addresses in the source records.'
                                + (' Requests here span more than one ZIP code, which suggests a shared reference '
                                   'point.' if len(zips) > 1 else '')],
                'sources': [{'label': 'Request-level extracts (deduplicated)', 'path': 'processed/service_requests_incremental/',
                             'locator': f'{service} at {lat:.4f}, {lon:.4f}'}],
            })
            signals.append(s)
    # ZIP-code concentrations (all requests count, including agency-marked duplicates and those without coordinates)
    by_zip = defaultdict(lambda: defaultdict(int))
    open_by_zip = defaultdict(int)
    for r in rows:
        if r['zip'] and r['area'] in cd.AREA_LABELS and r['area'] != cd.UNSPECIFIED and r['service'] in cd.SERVICE_LABELS:
            by_zip[(r['service'], r['area'])][r['zip']] += 1
            if r['status'] != 'Closed':
                open_by_zip[(r['service'], r['area'], r['zip'])] += 1
    for (service, area), counts in by_zip.items():
        if len(counts) < 5:
            continue
        typical = median(counts.values())
        hot = sorted(((n, z) for z, n in counts.items() if n >= CONCENTRATION_MIN and typical
                      and n >= CONCENTRATION_RATIO * typical), reverse=True)[:1]
        for n, zip_code in hot:
            share = n / sum(counts.values()) * 100
            s = _base('LOCAL_CONCENTRATION', service, area, months, local_area=f'ZIP {zip_code}')
            s['period'] = period
            s['agency'] = city.agency_of.get(service)
            ranked = sorted(counts.items(), key=lambda x: -x[1])[:6]
            per_day = defaultdict(int)
            for r in rows:
                if r['service'] == service and r['zip'] == zip_code:
                    per_day[r['created'][:10]] += 1
            days = [{'day': d['day'], 'coverage': d['coverage'],
                     'requests': None if d['coverage'] == 'missing' else per_day.get(d['day'], 0)}
                    for d in city.daily_counts()]
            s.update({
                'tier': 'confirmed_observation', 'trajectory': 'not_established',
                'what_changed': (f'ZIP {zip_code} had {f_int(n)} {cd.service_label(service)} requests between '
                                 f'{window["start"]} and {window["end"]}: {f_dec(n / typical)} times the typical ZIP code '
                                 f'in {cd.area_label(area)} ({f_dec(typical, 0)}) and {f_pct(share, 1, False)} of the '
                                 f'borough\'s requests for this service.'),
                'magnitude': {'value': n / typical, 'text': f'{f_dec(n / typical)}× the typical ZIP code in the borough'},
                'measurements': {'columns': ['ZIP code', 'Requests', 'Not closed in extract'],
                                 'rows': [[z, f_int(c), f_int(open_by_zip[(service, area, z)])] for z, c in ranked],
                                 'notes': [f'Typical = median of {len(counts)} ZIP codes in {cd.area_label(area)} with at '
                                           f'least one request for this service. ZIP codes are normalised to 5 digits; '
                                           f'all requests count, including agency-marked duplicates.']},
                'chart': {'kind': 'daily', 'days': days},
                'evidence_strength': 'moderate' if n >= 3 * CONCENTRATION_MIN else 'limited',
                'strength_reason': f'{f_int(n)} requests in {window["full_days"]} full days; counts are not adjusted for '
                                   'population or area.',
                'attention': 'monitor',
                'why_it_matters': 'A concentration shows where demand is focused within the borough, which helps target '
                                  'inspection and crews.',
                'steps': ['Compare with the same ZIP code in the next extract to see whether the concentration persists.',
                          'Check whether a few locations or a broad area account for the requests.'],
                'limitations': [_window_note(window),
                                'ZIP codes differ in population and size; these are counts, not per-resident rates '
                                '(population data is not in CitySignal).',
                                'Too short a window to say whether the concentration is new or expanding.'],
                'sources': [{'label': 'Request-level extracts (deduplicated)', 'path': 'processed/service_requests_incremental/',
                             'locator': f'{service} · {area} · ZIP {zip_code}'}],
            })
            signals.append(s)
    return signals


# ---------------------------------------------------------------------- combinations, coverage and explanations
COMBINATIONS = (
    ({'DEMAND_RISE', 'DEMAND_DRIFT'}, {'OPEN_WORKLOAD_GROWTH'},
     'Requests are rising and closures are not keeping pace',
     'Higher demand together with a growing open workload is how service backlogs build up.'),
    ({'RESOLUTION_DELAY'}, {'SATISFACTION_DECLINE'},
     'Resolution is slower and satisfaction is falling',
     'Slower resolution together with lower satisfaction suggests residents are noticing a change in service.'),
    ({'OPEN_WORKLOAD_GROWTH'}, {'RESOLUTION_DELAY', 'SATISFACTION_DECLINE'},
     'Open workload is growing and service experience is weakening',
     'A growing queue together with weaker resolution measures may indicate capacity pressure.'),
)


def _combined(signals):
    out = []
    by_scope = defaultdict(list)
    for s in signals:
        if s['type'] not in ('REPEAT_LOCATION', 'LOCAL_CONCENTRATION'):
            by_scope[(s['service'], s['area'])].append(s)
    for (service, area), items in by_scope.items():
        types = {s['type'] for s in items}
        for first, second, title, why in COMBINATIONS:
            if types & first and types & second:
                parts = [s for s in items if s['type'] in first | second]
                months = sorted({p['period']['end'] for p in parts if p['period']['end']})
                s = _base('COMBINED', service, area, months or [''])
                worst = max(parts, key=lambda p: STRENGTH_ORDER[p['evidence_strength']])
                s.update({
                    'type_label': title, 'tier': 'potential_emerging_problem',
                    'trajectory': 'worsening' if any(p['trajectory'] == 'worsening' for p in parts) else 'persistent',
                    'what_changed': (f'{len(parts)} independent signals for {cd.scope_label(service, area)}: '
                                     + join(f'{p["type_label"].lower()} ({p["magnitude"]["text"]})' for p in parts)
                                     + '. Details of each are listed below.'),
                    'magnitude': {'value': None, 'text': '; '.join(p['magnitude']['text'] for p in parts)},
                    'evidence_strength': worst['evidence_strength'],
                    'strength_reason': 'As strong as its weakest component signal.',
                    'attention': 'investigate', 'why_it_matters': why + ' It is not a confirmed operational failure.',
                    'steps': ['Investigate the component signals together rather than separately.',
                              'Check whether the latest Phase 5 decision already covers this scope.'],
                    'limitations': ['Signals can coincide without one causing the other.',
                                    'Component signals may cover slightly different months.'],
                    'components': [p['signal_id'] for p in parts],
                    'sources': [src for p in parts for src in p['sources']],
                })
                s['signal_id'] = _signal_id('COMBINED', title, service, area)
                out.append(s)
    return out


def _decision_index(report):
    index = {}
    if not report:
        return index
    for d in report.get('decisions', []):
        scope = d.get('scope') or {}
        service = (scope.get('complaint_type') or '').upper() or None
        area = (scope.get('borough_analysis') or '').upper() or None
        index[(service, area)] = {
            'decision_id': d.get('decision_id'), 'decision': d.get('decision'), 'risk_level': d.get('risk_level'),
            'problem_id': d.get('problem_id'), 'run_id': report.get('run_id')}
    return index


def _explanations(phase4):
    out = defaultdict(list)
    if not phase4:
        return out
    for p in phase4.get('problems', []):
        ai = p.get('ai_interpretation') or {}
        text = ai.get('interpretation')
        if text:
            scope = p.get('scope') or {}
            key = ((scope.get('complaint_type') or '').upper() or None, (scope.get('borough_analysis') or '').upper() or None)
            out[key].append({'text': text if len(text) < 600 else text[:597] + '…',
                             'source': f'Phase 4 problem {p.get("problem_id")} · {ai.get("model", "AI model")}',
                             'verified': False})
    return out


STAGE3_IN_MEMORY = 'computed in memory (no saved Stage 3 scan files)'


def _stage3_in_memory(city):
    """Trend and anomaly scan rows from the unmodified Stage 3 code, without writing anything. The scans see the
    months up to the city's latest complete month only (request-level rule 7: a partial month is never compared),
    exactly as the signal history re-runs them. Returns ([], []) when the Stage 3 inputs cannot be read, so the
    other signal families still work."""
    try:
        from intelligence.signal_history import stage3_as_of
        with stage3_as_of(city.latest_complete_month) as (td, ad):
            return td.scan()['rows'], ad.scan()['rows']
    except Exception:  # missing or unreadable Stage 3 inputs: report without Stage 3 signals
        return [], []


def build_report(city_id=None, now=None):
    """All current early-warning signals for a city, ranked for attention."""
    city = cd.load_city(city_id)
    run, trend_rows, anomaly_rows = cd.latest_stage3_scans()
    stage3_label = run.name if run else None
    if run is None:
        # No saved Stage 3 run with scan files: run the same Stage 3 scans in memory (read-only, same thresholds).
        trend_rows, anomaly_rows = _stage3_in_memory(city)
        stage3_label = STAGE3_IN_MEMORY if trend_rows or anomaly_rows else None
    signals = _stage3_signals(trend_rows, anomaly_rows, run.name if run else '') if stage3_label else []
    signals += _workload_signals(city)
    signals += _local_signals(city)
    signals += _combined(signals)
    p5_path, phase5 = cd.latest_phase5()
    _, phase4 = cd.latest_phase4()
    decisions = _decision_index(phase5)
    explanations = _explanations(phase4)
    for s in signals:
        s['city'] = city.city_id
        s['agency'] = s['agency'] or (city.agency_of.get(s['service']) if s['service'] else None)
        s['tier_label'], s['tier_help'] = TIERS[s['tier']], TIER_HELP[s['tier']]
        s['trajectory_label'] = TRAJECTORIES[s['trajectory']]
        s['attention_label'] = ATTENTION[s['attention']]
        covered = decisions.get((s['service'], s['area']))
        s['decision_coverage'] = ({'covered': True, **covered} if covered else
                                  {'covered': False, 'run_id': phase5.get('run_id') if phase5 else None})
        s['unverified_explanations'] = explanations.get((s['service'], s['area']), [])[:2]
    signals.sort(key=lambda s: (ATTENTION_ORDER[s['attention']], s['tier'] != 'potential_emerging_problem',
                                STRENGTH_ORDER[s['evidence_strength']], -abs(s['magnitude']['value'] or 0)))
    counts = defaultdict(int)
    for s in signals:
        counts[s['tier']] += 1
    return {
        'schema_version': '1.0', 'feature': 'early_warning', 'city': city.city_id, 'city_name': city.name,
        'generated_at_utc': (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
        'data': {'latest_complete_month': city.latest_complete_month, 'partial_months': city.partial_months,
                 'stage3_run': stage3_label, 'phase5_run': phase5.get('run_id') if phase5 else None,
                 'phase5_path': str(p5_path) if p5_path else None, 'recent_window': city.recent_window()},
        'counts': {'total': len(signals), **{k: counts[k] for k in TIERS},
                   'investigate': sum(1 for s in signals if s['attention'] == 'investigate'),
                   'not_covered': sum(1 for s in signals if not s['decision_coverage']['covered'])},
        'thresholds': {'z_alert': Z_ALERT, 'z_drift': Z_DRIFT, 'min_survey_responses': MIN_RESPONSES,
                       'workload_growth_pct': WORKLOAD_GROWTH_PCT, 'workload_min_open': WORKLOAD_MIN_OPEN,
                       'workload_min_share_of_monthly_requests': WORKLOAD_MIN_SHARE,
                       'repeat_min_requests': REPEAT_MIN, 'concentration_ratio': CONCENTRATION_RATIO,
                       'concentration_min_requests': CONCENTRATION_MIN},
        'signals': signals,
        'statement': 'Signals are for monitoring and investigation. They do not change Phase 5 decisions, risk levels '
                     'or approvals, and no action is taken automatically.',
    }


CSV_FIELDS = ['signal_id', 'city', 'type', 'type_label', 'tier', 'attention', 'trajectory', 'evidence_strength',
              'service', 'area', 'local_area', 'agency', 'period_start', 'period_end', 'magnitude', 'what_changed',
              'decision_covered', 'decision_id', 'decision', 'risk_level']


def publish(report, out_dir):
    """Write signals.json, signals.csv and report.md into a new run folder (never overwrites)."""
    stamp = report['generated_at_utc'].replace(':', '').replace('-', '')[:15]
    destination = Path(out_dir) / f'{stamp}_early_warning_{report["city"]}'
    destination.mkdir(parents=True, exist_ok=False)
    with (destination / 'signals.json').open('w', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    with (destination / 'signals.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for s in report['signals']:
            c = s['decision_coverage']
            writer.writerow({**{k: s.get(k) for k in CSV_FIELDS if k in s}, 'period_start': s['period']['start'],
                             'period_end': s['period']['end'], 'magnitude': s['magnitude']['text'],
                             'decision_covered': int(c['covered']), 'decision_id': c.get('decision_id'),
                             'decision': c.get('decision'), 'risk_level': c.get('risk_level')})
    lines = [f'# CitySignal Early Warning — {report["city_name"]}', '',
             f'Generated {report["generated_at_utc"]} · data through {report["data"]["latest_complete_month"]} · '
             f'{report["counts"]["total"]} signals', '', report['statement'], '']
    for s in report['signals']:
        lines += [f'## {s["attention_label"]} · {s["type_label"]} · {s["scope_label"]}'
                  + (f' · {s["local_area"]}' if s['local_area'] else ''), '',
                  f'*{s["tier_label"]}* · trajectory {s["trajectory_label"]} · evidence {s["evidence_strength"]} · '
                  f'{s["period"]["label"]}', '', s['what_changed'], '', f'**Why it matters:** {s["why_it_matters"]}', '']
        lines += ['- ' + x for x in s['steps']] + ['']
    (destination / 'report.md').write_text('\n'.join(lines), encoding='utf-8')
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description='CitySignal Early Warning System (read-only; writes a new output folder).')
    parser.add_argument('--city', default=None)
    parser.add_argument('--output-dir', type=Path, default=cd.PROJECT_ROOT / 'intelligence/early_warning_outputs')
    parser.add_argument('--history', action='store_true',
                        help='Build the month-by-month signal history (about 30 s; saved as a new file per data version)')
    args = parser.parse_args(argv)
    if args.history:
        from intelligence import signal_history
        return signal_history.main([])
    try:
        report = build_report(args.city)
    except cd.CityNotAvailable as error:
        print(f'{error.config["name"]}: not available. {error}')
        for item in error.config.get('required_data', []):
            print(' -', item)
        return 2
    destination = publish(report, args.output_dir)
    print(f'{report["counts"]["total"]} signals ({report["counts"]["investigate"]} to investigate) → {destination}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
