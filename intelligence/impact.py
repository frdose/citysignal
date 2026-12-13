"""CitySignal Impact Tracking: what happened to the indicator an approved action addresses.

For each approved action the tracker (read-only) gives its template, scope (service + borough), approval and
status events. Only actions whose template targets a measurable indicator are compared:

    investigate_demand, monitor_watch, plan_capacity -> new requests per month
    review_workload                                   -> requests open at month end
    investigate_delay                                 -> average resolution hours (mature months only)
    review_dissatisfaction                            -> share of satisfied survey respondents (>= 30 responses)

Process actions (assign an owner, re-check, refresh data, re-run a decision, escalate) have no indicator link;
their outcome is the completion evidence recorded in the tracker.

Periods: start = first move to In progress, else the approval date. Before = the 3 complete months before the
start month. After = complete months after the start month (2 to 6; incomplete months are never used).
Expected = the seasonal method used by the What-if simulator (same month last year x the year-on-year ratio of
the 6 months before the start), fitted only on data before the start. The change is rated outside normal
variation only when actual / expected falls outside the 10th-90th percentile of that method's own past errors
for the same scope, again using only data before the start. A placebo test on real data reports how often
this happens with no action at all.

A change after an action is not evidence that the action caused it. Nothing is written anywhere.
"""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import mean

from intelligence import citydata as cd
from intelligence import scenario as sc
from intelligence.fmt import f_dec, f_int, f_pct, join, pct_change

APPROVED = ('APPROVED', 'APPROVED_MODIFIED')
LINKS = {'investigate_demand': 'requests', 'monitor_watch': 'requests', 'plan_capacity': 'requests',
         'review_workload': 'open', 'investigate_delay': 'resolution', 'review_dissatisfaction': 'satisfaction'}
INDICATORS = {
    'requests': {'label': 'New requests per month', 'unit': 'requests', 'better': None},
    'open': {'label': 'Requests open at month end', 'unit': 'requests', 'better': 'lower'},
    'resolution': {'label': 'Average resolution hours (requests closed in the month)', 'unit': 'hours', 'better': 'lower'},
    'satisfaction': {'label': 'Satisfied survey respondents', 'unit': '%', 'better': 'higher'},
}
BEFORE_MONTHS = 3
MIN_AFTER, MAX_AFTER = 2, 6
RESOLUTION_MATURITY = 2      # same as Stage 3: the latest two months are not mature
MIN_RESPONSES = 30
MIN_BACKTEST = 8
TARGET_FALSE_ALARM = 0.20     # with no action, about 1 in 5 past periods may be rated outside normal variation
PLACEBO_FIRST_START = '2025-06'
STATEMENT = 'A change after an action is not evidence that the action caused it.'
STATES = {
    'not_started': 'Not started', 'cancelled': 'Cancelled', 'waiting_for_data': 'Waiting for data',
    'insufficient_evidence': 'Insufficient evidence', 'process_action': 'Process action (no indicator link)',
    'lower': 'Lower than expected', 'higher': 'Higher than expected', 'within': 'Within normal variation',
}


def _month(timestamp):
    return str(timestamp)[:7] if timestamp else None


def series(city, indicator, service, area):
    """Monthly values of an indicator for a scope, complete months only. Satisfaction carries its counts."""
    months = city.complete_months
    if indicator == 'requests':
        return {m: v['opened'] for m, v in city.flow_series(service, area, months).items()}, {}
    if indicator == 'open':
        return {m: v['open_end'] for m, v in city.flow_series(service, area, months).items()}, {}
    if indicator == 'resolution':
        mature = months[:-RESOLUTION_MATURITY] if len(months) > RESOLUTION_MATURITY else []
        return {m: v['avg_hours'] for m, v in city.resolution_series(service, area, mature).items()}, {}
    data = city.satisfaction_series(service, area, months)
    return {m: v['rate'] for m, v in data.items()}, {m: (v['satisfied'], v['responses']) for m, v in data.items()}


def expected_after(values, origin, after):
    """Seasonal expectation for `after` months fitted on data up to `origin` only, plus its back-test band."""
    history = {m: v for m, v in values.items() if m <= origin}
    horizon = len(cd_months_between(origin, after[-1])) if after else 0
    if horizon == 0:
        return None, None, None, 'no after months'
    forecast, method, _, notes = sc.demand_forecast(history, origin, horizon)
    if method != 'seasonal_yoy':
        return None, None, None, 'not enough history before the start for the seasonal method'
    by_month = dict(zip(cd_months_between(origin, after[-1]), forecast))
    ratios = sc.backtest(history, origin)
    if len(ratios) < MIN_BACKTEST:
        return [by_month[m] for m in after], None, None, 'too little history before the start to measure normal variation'
    return [by_month[m] for m in after], sc._quantile(ratios, sc.BAND[0]), sc._quantile(ratios, sc.BAND[1]), None


def cd_months_between(origin, last):
    out, m = [], cd.add_months(origin, 1)
    while m <= last:
        out.append(m)
        m = cd.add_months(m, 1)
    return out


def _log_band(low, high):
    low, high = max(low, 1e-6), max(high, 1e-6)
    return (math.log(low) + math.log(high)) / 2, (math.log(high) - math.log(low)) / 2


def _widen(low, high, factor):
    mid, half = _log_band(low, high)
    return math.exp(mid - half * factor), math.exp(mid + half * factor)


_CALIBRATION = {}


def calibration(city, indicator):
    """Band-widening factor for an indicator, calibrated on the real data with no action (placebo):
    the factor at which only TARGET_FALSE_ALARM of past start months for every service and borough fall
    outside the band. The method's raw 10th-90th percentile band flags about 40% of such periods, because the
    history before each start is short and demand levels shift between years."""
    key = (city.city_id, city.latest_complete_month, indicator)
    if key in _CALIBRATION:
        return _CALIBRATION[key]
    needed = []
    for service, area, start in _placebo_points(city):
        r = compare(city, indicator, service, area, start, factor=None)
        if indicator == 'satisfaction':
            if r.get('z') is not None:
                needed.append(abs(r['z']) / 2.0)        # factor applied to the |z| >= 2 threshold
            continue
        if r.get('ratio') and r.get('raw_band'):
            mid, half = _log_band(*r['raw_band'])
            needed.append(abs(math.log(max(r['ratio'], 1e-6)) - mid) / half if half else 1.0)
    factor = max(1.0, sc._quantile(needed, 1 - TARGET_FALSE_ALARM)) if len(needed) >= 20 else None
    _CALIBRATION[key] = {'factor': factor, 'tests': len(needed)}
    return _CALIBRATION[key]


def _placebo_points(city):
    last_start = cd.add_months(city.latest_complete_month, -MIN_AFTER - 1)
    for service in city.services():
        for area in city.areas():
            m = PLACEBO_FIRST_START
            while m <= last_start:
                yield service, area, m
                m = cd.add_months(m, 1)


def compare(city, indicator, service, area, start_month, factor='calibrated'):
    """Before/after comparison of one indicator for one scope around start_month."""
    values, counts = series(city, indicator, service, area)
    before = [cd.add_months(start_month, -i) for i in range(BEFORE_MONTHS, 0, -1)]
    latest = max(values) if values else None
    candidates = [m for m in sorted(values) if m > start_month][:MAX_AFTER]
    excluded = []
    if indicator == 'satisfaction':
        kept = []
        for m in candidates:
            (kept if counts[m][1] >= MIN_RESPONSES else excluded).append(m)
        after = kept
    else:
        after = candidates
    out = {'indicator': indicator, 'indicator_label': INDICATORS[indicator]['label'], 'unit': INDICATORS[indicator]['unit'],
           'scope_label': cd.scope_label(service, area), 'start_month': start_month, 'before_months': before,
           'after_months': after, 'excluded_months': excluded, 'latest_available': latest}
    missing_before = [m for m in before if m not in values]
    if missing_before and latest and all(m > latest for m in missing_before):
        needed = cd.add_months(start_month, MIN_AFTER)
        out.update(state='waiting_for_data',
                   reason=(f'Data is complete through {cd.month_label(latest)}; the before period '
                           f'({join(cd.month_label(m) for m in before)}) and at least {MIN_AFTER} complete months after '
                           f'the start month ({cd.month_label(start_month)}) are needed. The first assessment is possible '
                           f'once data through {cd.month_label(needed)} is loaded.'))
        return out
    if missing_before:
        out.update(state='insufficient_evidence', reason=f'No data for the before months {join(missing_before)}.')
        return out
    out['before'] = [{'month': m, 'actual': values[m]} for m in before]
    if len(after) < MIN_AFTER:
        if len(candidates) < MIN_AFTER:
            needed = cd.add_months(start_month, MIN_AFTER)
            reason = (f'Needs at least {MIN_AFTER} complete months after the start month '
                      f'({cd.month_label(start_month)}); data is complete through '
                      f'{cd.month_label(latest) if latest else "—"}. The first assessment is possible once data through '
                      f'{cd.month_label(needed)} is loaded.')
            if indicator == 'resolution':
                reason += ' Resolution time also needs two further months to mature.'
            out.update(state='waiting_for_data', reason=reason)
        else:
            out.update(state='insufficient_evidence',
                       reason=f'Months after the start with fewer than {MIN_RESPONSES} survey responses are not used '
                              f'({join(cd.month_label(m) for m in excluded)}); fewer than {MIN_AFTER} months remain.')
        return out
    origin = before[-1]
    if indicator == 'satisfaction':
        b_sat = sum(counts[m][0] for m in before)
        b_n = sum(counts[m][1] for m in before)
        a_sat = sum(counts[m][0] for m in after)
        a_n = sum(counts[m][1] for m in after)
        if b_n < MIN_RESPONSES:
            out.update(state='insufficient_evidence', reason='Fewer than 30 survey responses in the before months.')
            return out
        p1, p2 = b_sat / b_n, a_sat / a_n
        pooled = (b_sat + a_sat) / (b_n + a_n)
        se = math.sqrt(pooled * (1 - pooled) * (1 / b_n + 1 / a_n)) if 0 < pooled < 1 else 0
        z = (p2 - p1) / se if se else 0.0
        out['after'] = [{'month': m, 'actual': values[m], 'responses': counts[m][1]} for m in after]
        out.update(before_value=p1 * 100, after_value=p2 * 100, change=(p2 - p1) * 100, z=z)
        if factor is None:
            out['state'] = 'higher' if z >= 2 else 'lower' if z <= -2 else 'within'
            return out
        cal = calibration(city, indicator)
        if cal['factor'] is None:
            out.update(state='insufficient_evidence', reason='Too few past periods to calibrate normal variation.')
            return out
        threshold = 2.0 * cal['factor']
        out.update(threshold=threshold, calibration_factor=cal['factor'], calibration_tests=cal['tests'],
                   test=(f'two-proportion z-test, before vs after, with the threshold raised from |z| ≥ 2 to |z| ≥ '
                         f'{threshold:.2f} so that, with no action, about {TARGET_FALSE_ALARM:.0%} of past periods '
                         f'exceed it (survey months are not independent samples)'),
                   state='higher' if z >= threshold else 'lower' if z <= -threshold else 'within')
        return out
    expected, low, high, problem = expected_after(values, origin, after)
    out['after'] = [{'month': m, 'actual': values[m], 'expected': e} for m, e in zip(after, expected or [None] * len(after))]
    out['before_value'] = mean(values[m] for m in before)
    out['after_value'] = mean(values[m] for m in after)
    out['change_vs_before_pct'] = pct_change(out['after_value'], out['before_value'])
    if expected is None or low is None:
        out.update(state='insufficient_evidence', reason=problem)
        return out
    ratio = sum(values[m] for m in after) / sum(expected) if sum(expected) else None
    out.update(ratio=ratio, raw_band=[low, high])
    if factor is None:                      # calibration run: raw band only
        out['state'] = 'higher' if ratio > high else 'lower' if ratio < low else 'within'
        return out
    cal = calibration(city, indicator)
    if cal['factor'] is None:
        out.update(state='insufficient_evidence', reason='Too few past periods to calibrate normal variation.')
        return out
    low, high = _widen(low, high, cal['factor'])
    out.update(band=[low, high], calibration_factor=cal['factor'], calibration_tests=cal['tests'],
               test=(f'actual ÷ seasonal expectation, against the method\'s past-error range (10th–90th percentile, '
                     f'fitted on data before the start only) widened ×{cal["factor"]:.2f} so that, with no action, about '
                     f'{TARGET_FALSE_ALARM:.0%} of past periods fall outside it'),
               state='higher' if ratio > high else 'lower' if ratio < low else 'within')
    return out


def interpretation(result):
    better = INDICATORS[result['indicator']]['better']
    state = result['state']
    if state not in ('higher', 'lower', 'within'):
        return None
    if state == 'within':
        return 'Little change: within normal variation for this service and borough.'
    if better is None:
        return f'{STATES[state]}. Fewer or more requests is not in itself better or worse.'
    good = (state == 'lower') == (better == 'lower')
    return f'{STATES[state]}: the indicator {"improved" if good else "deteriorated"} after the start.'


def approved_actions():
    return cd.tracker_rows(
        "SELECT v.action_id, v.final_title, v.review_status, v.implementation_status, v.owner, v.last_reviewed_at_utc, "
        "v.last_reviewed_by, v.complaint_type, v.borough, v.decision_id, v.problem_id, v.scope_label, v.risk_level, "
        "a.template_id FROM v_action_dashboard v JOIN actions a ON a.action_id = v.action_id "
        "WHERE v.review_status IN ('APPROVED', 'APPROVED_MODIFIED') ORDER BY v.global_rank")


def status_events(action_id):
    return cd.tracker_rows('SELECT to_status, note, actor_name, occurred_at_utc FROM action_status_events '
                           'WHERE action_id = ? ORDER BY event_id', (action_id,))


def assess(city, action, events=None):
    """Impact state for one approved action (a tracker row from approved_actions())."""
    events = status_events(action['action_id']) if events is None else events
    started = next((e for e in events if e['to_status'] == 'IN_PROGRESS'), None)
    completed = next((e for e in events if e['to_status'] == 'COMPLETED'), None)
    status = action.get('implementation_status')
    base = {'action_id': action['action_id'], 'title': action['final_title'], 'template_id': action['template_id'],
            'scope_label': cd.scope_label(action['complaint_type'], action['borough']),
            'tracker_scope_label': action['scope_label'], 'status': status, 'approved_at_utc': action['last_reviewed_at_utc'],
            'started_at_utc': started['occurred_at_utc'] if started else None,
            'completion_evidence': completed['note'] if completed else None, 'statement': STATEMENT,
            'sources': [{'label': 'Action tracker (read-only)', 'path': str(cd.tracker_path()), 'locator': action['action_id']}]}
    indicator = LINKS.get(action['template_id'])
    if indicator is None:
        _, report = cd.latest_phase5()
        return {**base, 'state': 'process_action', 'state_label': STATES['process_action'],
                'reason': ('This action does not aim to move a measured indicator. Its outcome is the completion evidence'
                           + (f': "{completed["note"]}".' if completed else ' (not completed yet).')),
                'latest_phase5_run': (report or {}).get('run_id')}
    if status == 'CANCELLED':
        return {**base, 'state': 'cancelled', 'state_label': STATES['cancelled'], 'reason': 'The action was cancelled.'}
    start_ts = started['occurred_at_utc'] if started else action['last_reviewed_at_utc'] if status != 'PENDING' else None
    if start_ts is None:
        return {**base, 'state': 'not_started', 'state_label': STATES['not_started'],
                'reason': 'Not yet in progress; the comparison starts when the action starts.'}
    service, area = action['complaint_type'], action['borough']
    result = compare(city, indicator, service, area, _month(start_ts))
    context = None
    if result['state'] in ('higher', 'lower', 'within') and area:
        city_result = compare(city, indicator, service, None, _month(start_ts))
        if city_result['state'] in ('higher', 'lower', 'within'):
            context = {'scope_label': city_result['scope_label'], 'state': city_result['state'],
                       'ratio': city_result.get('ratio'), 'change': city_result.get('change'),
                       'after_value': city_result.get('after_value'), 'before_value': city_result.get('before_value')}
    return {**base, **result, 'state_label': STATES[result['state']], 'interpretation': interpretation(result),
            'start_basis': 'first move to In progress' if started else 'approval date',
            'citywide_context': context,
            'sources': base['sources'] + [{'label': 'Monthly data', 'path': city.sources['monthly_flow'] if indicator in
                                           ('requests', 'open') else city.sources['monthly_service'] if indicator ==
                                           'resolution' else city.sources['monthly_satisfaction'],
                                           'locator': f'{cd.scope_label(service, area)}'}]}


def assess_all(city):
    return [assess(city, a) for a in approved_actions()]


def placebo(city, indicators=('requests', 'open', 'resolution', 'satisfaction')):
    """How often each rating is 'outside normal variation' when no action took place: the method is applied at
    every past start month (from June 2025) for every service and borough on the real data, with the raw and the
    calibrated band."""
    out = {}
    for indicator in indicators:
        raw = [0, 0]
        cal = [0, 0]
        for service, area, start in _placebo_points(city):
            r0 = compare(city, indicator, service, area, start, factor=None)
            if r0['state'] in ('higher', 'lower', 'within'):
                raw[1] += 1
                raw[0] += r0['state'] != 'within'
            r1 = compare(city, indicator, service, area, start)
            if r1['state'] in ('higher', 'lower', 'within'):
                cal[1] += 1
                cal[0] += r1['state'] != 'within'
        out[indicator] = {'tests': cal[1], 'flagged': cal[0], 'rate_pct': cal[0] / cal[1] * 100 if cal[1] else None,
                          'raw_rate_pct': raw[0] / raw[1] * 100 if raw[1] else None,
                          'factor': calibration(city, indicator)['factor']}
    return out


def describe(result):
    """One plain line for tables and the PDF."""
    if result['state'] in ('higher', 'lower', 'within'):
        if result['indicator'] == 'satisfaction':
            return (f'{f_pct(result["before_value"], 1, False)} satisfied before vs {f_pct(result["after_value"], 1, False)} '
                    f'after (z = {f_dec(result["z"], 2)}; threshold ±{f_dec(result["threshold"], 2)}) — '
                    f'{result["interpretation"]}')
        agg, word = (sum, 'total') if result['indicator'] == 'requests' else (mean, 'monthly average')
        fmt = f_dec if result['indicator'] == 'resolution' else f_int
        return (f'Actual {fmt(agg(a["actual"] for a in result["after"]))} vs expected '
                f'{fmt(agg(a["expected"] for a in result["after"]))} ({word}, {len(result["after"])} months; '
                f'ratio {f_dec(result["ratio"], 2)}; normal range {f_dec(result["band"][0], 2)}–{f_dec(result["band"][1], 2)}) '
                f'— {result["interpretation"]}')
    return result.get('reason', '')
