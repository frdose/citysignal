"""Phase 5b management-ready action detail.

Builds the structured content a manager reviews for each proposed action:
executive summary, detected problem, evidence tables, interpretation, rationale,
operational steps, expected outcome, success measures, limitations and follow-up.

Rules this module follows:
* Every number comes from the Phase 5 evidence snapshot. A value is only derived
  (for example an expected level from a reported deviation) when the inputs are
  present, and the derivation is stated next to it.
* Observations, interpretations, unverified explanations and missing information
  are kept apart. Correlation is never presented as causation.
* Decision Agent reasoning is quoted as unverified model output, never as evidence.
* Nothing here changes a decision, risk level or evidence gate.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import PurePath

AGENCY_NAMES = {
    'DPR': 'NYC Parks (DPR)',
    'NYPD': 'NYPD',
    'HPD': 'Housing Preservation and Development (HPD)',
    'DSNY': 'Department of Sanitation (DSNY)',
    'DOT': 'Department of Transportation (DOT)',
}
SERVICE_NAMES = {
    'DAMAGED TREE': 'Damaged Tree',
    'ILLEGAL PARKING': 'Illegal Parking',
    'HEAT/HOT WATER': 'Heat/Hot Water',
    'MISSED COLLECTION': 'Missed Collection',
    'STREET CONDITION': 'Street Condition',
}
BOROUGH_NAMES = {
    'BRONX': 'the Bronx',
    'BROOKLYN': 'Brooklyn',
    'MANHATTAN': 'Manhattan',
    'QUEENS': 'Queens',
    'STATEN ISLAND': 'Staten Island',
}
METRIC_LABELS = {
    'request_volume': 'request volume',
    'resolution_time': 'resolution time',
    'resolution_satisfaction': 'resolution satisfaction',
    'customer_satisfaction': 'call-center customer satisfaction',
}
CATEGORIES = {
    ('request_volume', 'one_month_spike'): 'Demand spike — one-month anomaly in request volume',
    ('request_volume', 'sustained_increase'): 'Sustained increase in request volume',
    ('request_volume', 'emerging_increase'): 'Emerging increase in request volume',
    ('request_volume', 'forecast_demand_pressure'): 'Forecast demand pressure',
    ('resolution_time', 'worsening_delay'): 'Worsening resolution delay',
    ('resolution_time', 'emerging_delay'): 'Emerging resolution delay',
    ('resolution_time', 'unusually_long'): 'Unusually long resolution time',
    ('resolution_satisfaction', 'sustained_decline'): 'Sustained decline in resolution satisfaction',
    ('resolution_satisfaction', 'gradual_decline'): 'Gradual decline in resolution satisfaction',
    ('resolution_satisfaction', 'unexpected_drop'): 'Unexpected drop in resolution satisfaction',
    ('customer_satisfaction', 'gradual_deterioration'): 'Gradual deterioration in call-center satisfaction',
    ('customer_satisfaction', 'sudden_drop'): 'Sudden drop in call-center satisfaction',
}
DECISION_LABELS = {
    'ESCALATE_FOR_REVIEW': 'Escalate for review', 'INVESTIGATE': 'Investigate', 'MONITOR': 'Monitor',
    'REFRESH_EVIDENCE': 'Refresh evidence', 'REVIEW_EVIDENCE': 'Review evidence', 'NONE': 'No decision recorded',
}
QUALITY_LABELS = {'sufficient_for_review': 'sufficient for review', 'historical_only': 'historical only',
                  'insufficient': 'insufficient'}
ROLE_LABELS = {'operational_manager': 'Operational manager', 'tactical_manager': 'Tactical manager', 'strategic_manager': 'Strategic manager',
               'viewer': 'Viewer'}
SCORE_RULES = {
    'multiple_metric_types': 'corroboration across metrics',
    'acute_anomaly': 'acute one-month anomaly',
    'large_demand_deviation': 'demand deviation of 50% or more',
}
# Presentation conventions, stated wherever they are used.
NORMAL_Z = 2.0
MIN_BASE_FOR_PCT = 50  # percentage changes on smaller bases are omitted (counts are still shown)

SERVICE_STEPS = {
    'DAMAGED TREE': ['Check where the requests sit in DPR\'s inspection and work-order process and compare with '
                     'earlier months, to find any stage where requests are accumulating.',
                     'Check whether storms or other weather events coincide with the change (weather records are '
                     'outside CitySignal).'],
    'ILLEGAL PARKING': ['Compare response and closure patterns by precinct, including how requests were closed '
                        '(for example, condition not found on arrival).'],
    'HEAT/HOT WATER': ['Check for repeat complaints from the same buildings and how many remained open at month end '
                       'during the heating season.'],
    'MISSED COLLECTION': ['Check whether misses repeat on the same routes or sanitation districts, and whether route '
                          'or schedule changes coincide with the change.'],
    'STREET CONDITION': ['Check the inspection and repair work-order queue by location and condition type.'],
}
SERVICE_MISSING = {
    'DAMAGED TREE': 'DPR inspection and work-order stages and weather records',
    'ILLEGAL PARKING': 'precinct-level response and closure details',
    'HEAT/HOT WATER': 'building-level repeat-complaint history',
    'MISSED COLLECTION': 'route and collection-schedule records',
    'STREET CONDITION': 'inspection and repair work-order records',
}


# ---------------------------------------------------------------- number helpers
def num(value):
    if value in (None, ''):
        return None
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def nums(value):
    if value in (None, ''):
        return []
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return []
    items = parsed if isinstance(parsed, list) else [parsed]
    out = [num(x) for x in items]
    return out if out and all(x is not None for x in out) else []


def f_int(x):
    return f'{x:,.0f}'


def f_dec(x, d=1):
    return f'{x:,.{d}f}'


def f_signed(x, d=0, suffix=''):
    sign = '+' if x > 0 else ('−' if x < 0 else '±')
    return f'{sign}{abs(x):,.{d}f}{suffix}'


def f_pct(x, d=1):
    return f_signed(x, d, '%')


def pct_words(x, d=1, against='the expected level'):
    """Prose form: '117.3% above the expected level'."""
    if x > 0:
        return f'{abs(x):,.{d}f}% above {against}'
    if x < 0:
        return f'{abs(x):,.{d}f}% below {against}'
    return f'level with {against}'


def pcts_words(values, against='the expected level'):
    if all(v > 0 for v in values):
        return join(f'{v:,.1f}%' for v in values) + f' above {against}'
    if all(v < 0 for v in values):
        return join(f'{abs(v):,.1f}%' for v in values) + f' below {against}'
    return join(f_pct(v) for v in values) + f' against {against}'


def month_short(value):
    return datetime.strptime(str(value)[:7], '%Y-%m').strftime('%b %Y')


def month_long(value):
    return datetime.strptime(str(value)[:7], '%Y-%m').strftime('%B %Y')


def month_name(value):
    return datetime.strptime(str(value)[:7], '%Y-%m').strftime('%B')


def months_back(latest, count):
    year, month = int(str(latest)[:4]), int(str(latest)[5:7])
    out = []
    for offset in range(count - 1, -1, -1):
        y, m = divmod((year * 12 + month - 1) - offset, 12)
        out.append(f'{y:04d}-{m + 1:02d}')
    return out


def period_label(months):
    months = sorted(set(m[:7] for m in months if m))
    if not months:
        return 'period not recorded'
    if len(months) == 1:
        return month_short(months[0])
    first, last = months[0], months[-1]
    if first[:4] == last[:4]:
        return datetime.strptime(first, '%Y-%m').strftime('%b') + ' – ' + month_short(last)
    return month_short(first) + ' – ' + month_short(last)


def join(items):
    items = [str(i) for i in items if str(i)]
    if len(items) <= 1:
        return ''.join(items)
    return ', '.join(items[:-1]) + ' and ' + items[-1]


def age_limit_text(stale, limits):
    """'125-day', or '125-day and 100-day' when the stale metrics have different freshness limits."""
    if not isinstance(limits, dict):
        return f'{limits}-day'
    days = sorted({limits[s['metric']] for s in stale if s.get('metric') in limits}) or [limits['request_volume']]
    return join([f'{d}-day' for d in days])


def date_label(iso):
    day = date.fromisoformat(iso)
    return f"{day.day} {day.strftime('%b %Y')}"


def z_phrase(z):
    if z is None:
        return ''
    if abs(z) >= 3:
        return 'far outside normal variation'
    if abs(z) >= NORMAL_Z:
        return 'outside normal variation'
    return 'within normal variation'


# ---------------------------------------------------------------- scope
def describe_scope(scope, agency_from_complaint):
    complaint = scope.get('complaint_type')
    borough = scope.get('borough_analysis')
    agency = scope.get('agency') or agency_from_complaint.get(complaint)
    place = ('in ' + BOROUGH_NAMES.get(borough, borough.title())) if borough else 'citywide'
    if complaint:
        service = SERVICE_NAMES.get(complaint, complaint.title())
        subject = f'{service} requests {place}'
    elif agency:
        service = f'{agency} core-service'
        subject = f'{agency} service requests {place}'
    elif borough:
        service = 'core-service'
        subject = f'requests for all core services {place}'
    else:
        service = 'core-service'
        subject = 'requests for all core services citywide'
    return {
        'complaint': complaint, 'borough': borough, 'agency': agency, 'service': service, 'place': place,
        'subject': subject, 'subject_cap': subject[0].upper() + subject[1:],
        'agency_name': AGENCY_NAMES.get(agency, agency) if agency else 'the agencies responsible for these services',
        'borough_name': BOROUGH_NAMES.get(borough, borough.title()) if borough else None,
        'area_unit': 'community district' if borough else 'borough',
    }


def source_label(entry, sources):
    path = (sources.get(entry.get('source_id')) or {}).get('path', '')
    parts = PurePath(path.replace('\\', '/')).parts
    if not parts:
        return 'source not recorded'
    return parts[-1] if len(parts) < 2 else f'{parts[-1]} ({parts[-2]})'


# ---------------------------------------------------------------- signal evidence (primary ML)
def _primary(signal, evidence):
    return [evidence[i] for i in signal['evidence_ids']
            if i in evidence and evidence[i]['kind'] in ('ml_trend', 'ml_anomaly', 'derived_forecast_comparison')]


def signal_view(signal, evidence):
    """Table, observed statements and headline for one signal. Values only from its primary ML evidence."""
    metric, classification = signal['metric'], signal['classification']
    view = {'metric': metric, 'classification': classification, 'evidence_id': None, 'table': None,
            'observed': [], 'headline': None, 'months': [], 'peak_month': None, 'pattern_title': None}
    for entry in _primary(signal, evidence):
        value = entry['value']
        view['evidence_id'] = entry['evidence_id']
        if entry['kind'] == 'derived_forecast_comparison' and isinstance(value, list) and value:
            return _forecast_view(view, entry, value)
        if not isinstance(value, dict):
            continue
        latest = value.get('latest_month') or signal['period']
        if metric == 'request_volume':
            built = _volume_view(view, entry, value, latest, classification)
        elif metric == 'resolution_time':
            built = _delay_view(view, entry, value, latest)
        elif metric in ('resolution_satisfaction', 'customer_satisfaction'):
            built = _satisfaction_view(view, entry, value, latest)
        else:
            built = None
        if built:
            return built
    label = METRIC_LABELS.get(metric, metric)
    view['headline'] = f'{label} signal classified as {classification.replace("_", " ")} through {month_long(signal["period"])}'
    view['observed'] = [f'The {label} signal is classified as {classification.replace("_", " ")} through '
                        f'{month_long(signal["period"])}; detailed values are not in the evidence snapshot.']
    view['months'] = [signal['period'][:7]]
    return view


def _volume_view(view, entry, v, latest, classification):
    counts = nums(v.get('recent_counts')) or nums(v.get('recent_values'))
    if not counts:
        return None
    months = months_back(latest, len(counts))
    dev = nums(v.get('recent_deviation_pct'))
    yoy = nums(v.get('recent_yoy_growth_pct'))
    zs = nums(v.get('recent_z_scores'))
    dev = dev if len(dev) == len(counts) else []
    yoy = yoy if len(yoy) == len(counts) else []
    zs = zs if len(zs) == len(counts) else []
    expected = [round(c / (1 + d / 100)) for c, d in zip(counts, dev)] if dev else []
    columns = ['Month', 'Observed requests']
    if expected:
        columns += ['Expected level', 'Difference', 'Against expected']
    if yoy:
        columns.append('Against same month last year')
    if zs:
        columns.append('z-score')
    rows = []
    for i, month in enumerate(months):
        row = [month_long(month), f_int(counts[i])]
        if expected:
            row += [f_int(expected[i]), f_signed(counts[i] - expected[i]), f_pct(dev[i])]
        if yoy:
            row.append(f_pct(yoy[i]))
        if zs:
            row.append(f_dec(zs[i], 2))
        rows.append(row)
    footer = None
    notes = []
    if expected:
        diff_total = sum(c - e for c, e in zip(counts, expected))
        footer = [f'{len(counts)} months', f_int(sum(counts)), f_int(sum(expected)), f_signed(diff_total), '']
        footer += [''] * (len(columns) - len(footer))
        notes.append('Observed counts, percentages and z-scores are reported by the Stage 3 analysis. The expected '
                     'level is derived here as observed ÷ (1 + reported deviation), rounded to whole requests.')
        reported = num(v.get('excess_vs_expected_last_3_months'))
        if reported is not None:
            if abs(diff_total - reported) <= len(counts):
                notes.append(f'The derived differences sum to {f_int(diff_total)}, matching the reported excess of '
                             f'{f_int(reported)} requests over the period.')
            else:
                notes.append(f'The derived differences sum to {f_int(diff_total)}; the analysis reports an excess of '
                             f'{f_int(reported)}. Treat the derived expected levels with caution.')
    if zs:
        notes.append(f'The z-score shows how far each month is from the expected level in standard deviations. '
                     f'In this report, months with a z-score below {NORMAL_Z:g} are described as within normal '
                     f'variation.')
    baseline_yoy = num(v.get('baseline_yoy_growth_pct'))
    if baseline_yoy is not None:
        notes.append(f'Baseline year-on-year growth for this scope: {f_pct(baseline_yoy)}.')
    peak = max(range(len(counts)), key=lambda i: zs[i]) if zs else len(counts) - 1
    high = [i for i in range(len(counts)) if zs and zs[i] >= NORMAL_Z]
    normal = [i for i in range(len(counts)) if zs and zs[i] < NORMAL_Z]
    view.update(months=months, peak_month=months[peak])
    view['table'] = {'columns': columns, 'rows': rows, 'footer': footer, 'highlight': high, 'notes': notes,
                     'unit': 'service requests per month'}
    if classification == 'one_month_spike':
        view['pattern_title'] = f'the {month_name(months[peak])} spike'
    elif classification == 'sustained_increase':
        view['pattern_title'] = 'the sustained increase'
    elif classification == 'emerging_increase':
        view['pattern_title'] = 'the emerging increase'
    else:
        view['pattern_title'] = 'the increase'
    peak_text = f'{f_int(counts[peak])} requests in {month_long(months[peak])}'
    if expected:
        peak_text += f', {pct_words(dev[peak], against="the expected level of " + f_int(expected[peak]))}'
    if zs:
        peak_text += f' (z-score {f_dec(zs[peak], 2)})'
    view['peak'] = {'count': counts[peak], 'month': months[peak], 'dev': dev[peak] if dev else None,
                    'expected': expected[peak] if expected else None, 'z': zs[peak] if zs else None,
                    'yoy': yoy[peak] if yoy else None}
    span = f'from {month_name(months[0])} to {month_long(months[-1])}'
    if classification == 'one_month_spike' and normal and high == [peak]:
        others = join(f'{month_name(months[i])} ({pct_words(dev[i], against="expected") if dev else f_int(counts[i])}, '
                      f'z-score {f_dec(zs[i], 2)})' for i in normal)
        view['observed'].append(f'In {month_long(months[peak])} there were {f_int(counts[peak])} requests'
                                + (f', {pct_words(dev[peak], against="the expected level of " + f_int(expected[peak]))}'
                                   if dev else '') + f'. {others[0].upper() + others[1:]} were within normal variation.')
        view['headline'] = peak_text
        view['normal_months'] = others
    else:
        series = join(f_int(c) for c in counts)
        text = f'Requests were {series} {span}'
        if dev:
            text += ', ' + pcts_words(dev)
        if zs:
            text += f' (z-scores {join(f_dec(z, 2) for z in zs)})'
        view['observed'].append(text + '.')
        view['headline'] = (f'{series} requests {span}'
                            + (f', {pcts_words([min(dev), max(dev)]).replace(" and ", " to ")}' if dev else ''))
    if yoy:
        view['yoy_peak'] = yoy[peak]
    return view


def _delay_view(view, entry, v, latest):
    hours = nums(v.get('recent_values'))
    if not hours:
        return None
    months = months_back(latest, len(hours))
    dev = nums(v.get('recent_deviation_pct'))
    yoy = nums(v.get('recent_yoy_growth_pct'))
    zs = nums(v.get('recent_z_scores'))
    counts = nums(v.get('recent_counts'))
    dev = dev if len(dev) == len(hours) else []
    yoy = yoy if len(yoy) == len(hours) else []
    zs = zs if len(zs) == len(hours) else []
    counts = counts if len(counts) == len(hours) else []
    expected = [h / (1 + d / 100) for h, d in zip(hours, dev)] if dev else []
    columns = ['Month', 'Average resolution time (hours)']
    if counts:
        columns.append('Requests measured')
    if expected:
        columns += ['Expected (hours)', 'Difference (hours)', 'Against expected']
    if yoy:
        columns.append('Against same month last year')
    if zs:
        columns.append('z-score')
    rows = []
    for i, month in enumerate(months):
        row = [month_long(month), f_dec(hours[i])]
        if counts:
            row.append(f_int(counts[i]))
        if expected:
            row += [f_dec(expected[i]), f_signed(hours[i] - expected[i], 1), f_pct(dev[i])]
        if yoy:
            row.append(f_pct(yoy[i]))
        if zs:
            row.append(f_dec(zs[i], 2))
        rows.append(row)
    notes = ['Average hours from creation to closure for closed requests, as reported by the Stage 3 analysis.']
    if expected:
        notes.append('The expected level is derived here as observed ÷ (1 + reported deviation).')
    if zs:
        notes.append(f'Months with a z-score below {NORMAL_Z:g} are described as within normal variation.')
    view.update(months=months, peak_month=months[-1], pattern_title='longer resolution times')
    view['table'] = {'columns': columns, 'rows': rows, 'footer': None,
                     'highlight': [i for i in range(len(hours)) if zs and zs[i] >= NORMAL_Z], 'notes': notes,
                     'unit': 'average hours to resolution'}
    text = (f'Average resolution time was {join(f_dec(h) for h in hours)} hours from {month_name(months[0])} '
            f'to {month_long(months[-1])}')
    if dev:
        text += ', ' + pcts_words(dev)
    view['observed'].append(text + '.')
    view['headline'] = (f'an average resolution time of {f_dec(hours[-1])} hours in {month_long(months[-1])}'
                        + (f', {pct_words(dev[-1])}' if dev else ''))
    return view


def _satisfaction_view(view, entry, v, latest):
    rates = nums(v.get('recent_satisfied_pct'))
    if not rates:
        return None
    months = months_back(latest, len(rates))
    responses = nums(v.get('recent_responses'))
    change = nums(v.get('recent_change_pp'))
    zs = nums(v.get('recent_z_scores'))
    responses = responses if len(responses) == len(rates) else []
    change = change if len(change) == len(rates) else []
    zs = zs if len(zs) == len(rates) else []
    baseline = num(v.get('baseline_satisfied_pct'))
    baseline_n = num(v.get('baseline_responses'))
    columns = ['Month', 'Satisfied respondents']
    if responses:
        columns.append('Survey responses')
    if change:
        columns.append('Change against baseline (points)')
    if zs:
        columns.append('z-score')
    rows = []
    for i, month in enumerate(months):
        row = [month_long(month), f'{rates[i]:.1f}%']
        if responses:
            row.append(f_int(responses[i]))
        if change:
            row.append(f_signed(change[i], 1))
        if zs:
            row.append(f_dec(zs[i], 2))
        rows.append(row)
    notes = ['Share of survey respondents who reported being satisfied with how their request was resolved. '
             'Survey results represent respondents only, not every requester.']
    if baseline is not None:
        notes.append(f'Baseline: {baseline:.1f}% satisfied' + (f' from {f_int(baseline_n)} responses.' if baseline_n
                                                               else '.'))
    pooled = num(v.get('recent_pooled_change_pp'))
    if pooled is not None:
        notes.append(f'Pooled change over the three months: {f_signed(pooled, 1)} points.')
    year = num(v.get('last_6_vs_year_earlier_pp'))
    if year is not None:
        notes.append(f'Last six months against the same months a year earlier: {f_signed(year, 1)} points.')
    view.update(months=months, peak_month=months[-1], pattern_title='declining satisfaction')
    view['table'] = {'columns': columns, 'rows': rows, 'footer': None,
                     'highlight': [i for i in range(len(rates)) if zs and zs[i] <= -NORMAL_Z], 'notes': notes,
                     'unit': '% of survey respondents satisfied'}
    text = (f'{join(f"{r:.1f}%" for r in rates)} of survey respondents were satisfied from {month_name(months[0])} '
            f'to {month_long(months[-1])}')
    if baseline is not None:
        text += f', against a baseline of {baseline:.1f}%'
    if responses:
        text += f' ({join(f_int(n) for n in responses)} responses)'
    view['observed'].append(text + '.')
    view['headline'] = (f'{rates[-1]:.1f}% of survey respondents satisfied in {month_long(months[-1])}'
                        + (f', against a {baseline:.1f}% baseline' if baseline is not None else ''))
    return view


def _forecast_view(view, entry, rows_in):
    rows, periods, changes = [], [], []
    for row in rows_in:
        prev = num(row.get('previous_year_actual'))
        pct = num(row.get('predicted_change_pct'))
        if row.get('period') is None or prev is None or pct is None:
            continue
        periods.append(row['period'][:7])
        changes.append(pct)
        rows.append([month_long(row['period']), f_int(prev), f_pct(pct), f_int(prev * (1 + pct / 100))])
    if not rows:
        return view
    view.update(months=periods, peak_month=periods[0], pattern_title='forecast demand pressure')
    view['table'] = {'columns': ['Month', 'Same month last year (actual)', 'Forecast against last year',
                                 'Implied forecast'],
                     'rows': rows, 'footer': None, 'highlight': [],
                     'notes': ['The forecast change is reported by the derived forecast comparison. The implied '
                               'forecast is calculated here as last year\'s actual × (1 + forecast change).',
                               'Forecasts are model estimates, not observed demand.'],
                     'unit': 'service requests per month'}
    window = period_label(periods)
    view['window'] = window
    view['observed'].append(f'The saved forecast for {window} is {pcts_words(sorted(set(changes)), against="the same months last year")}.')
    view['headline'] = f'forecast demand for {window} {pct_words(max(changes), against="the same months last year")}'
    return view


# ---------------------------------------------------------------- context evidence
def _summary(entry):
    value = entry.get('value')
    rows = value.get('summary') if isinstance(value, dict) else None
    return rows if isinstance(rows, list) else []


def context_table(entry, scope_group, minimum_responses):
    kind = entry['kind']
    rows_in = _summary(entry)
    if kind == 'operational' and rows_in:
        rows, months = [], []
        for r in rows_in:
            req, closed, hours = num(r.get('service_requests')), num(r.get('closed_status_requests')), \
                num(r.get('avg_resolution_hours'))
            if req is None or not r.get('month'):
                continue
            months.append(r['month'])
            rows.append([month_long(r['month']), f_int(req), f_int(closed) if closed is not None else '—',
                         f_dec(hours) if hours is not None else '—'])
        return {'title': 'Requests, closures and resolution time', 'unit': 'requests; average hours to closure',
                'columns': ['Month', 'Requests', 'Closed so far', 'Average resolution hours (closed only)'],
                'rows': rows, 'footer': None, 'highlight': [], 'months': months,
                'notes': ['Recent months include only the requests closed so far, so their average resolution time '
                          'is lower by construction; a lower recent figure does not show faster service.',
                          'Closure counts alone do not measure service quality.'],
                'relevance': 'Context on volume and closures for the same months; not used as a performance signal.'}
    if kind == 'open_workload' and rows_in:
        rows, months, values = [], [], []
        for r in rows_in:
            open_end = num(r.get('open_backlog_month_end'))
            if open_end is None or not r.get('month'):
                continue
            if not values:
                change = '—'
            elif values[-1] >= MIN_BASE_FOR_PCT:
                change = f'{f_signed(open_end - values[-1])} ({f_pct((open_end / values[-1] - 1) * 100)})'
            else:
                change = f_signed(open_end - values[-1])
            months.append(r['month'])
            values.append(open_end)
            rows.append([month_long(r['month']), f_int(open_end), change])
        footer = None
        if len(values) >= 2:
            footer = [f'{month_short(months[0])} → {month_short(months[-1])}', f_signed(values[-1] - values[0]),
                      f_pct((values[-1] / values[0] - 1) * 100) if values[0] >= MIN_BASE_FOR_PCT else '—']
        rising = len(values) >= 2 and values[-1] > values[0]
        return {'title': 'Requests still open at month end', 'unit': 'requests open at month end',
                'columns': ['Month end', 'Open requests', 'Change from previous month'], 'rows': rows,
                'footer': footer, 'highlight': [len(rows) - 1] if rising else [], 'months': months,
                'values': values, 'rising': rising,
                'notes': ['A derived month-end count of requests not yet closed — not a historical backlog record. '
                          'Changes are calculated here from the reported values; percentages are omitted when the '
                          f'starting count is below {MIN_BASE_FOR_PCT}.'],
                'relevance': ('Shows whether closures kept pace with new requests over the period.' if rising else
                              'Shows that open workload did not rise over the period.')}
    if kind in ('resolution_experience', 'call_center_experience') and rows_in:
        rows, months, small = [], [], []
        for r in rows_in:
            n = num(r.get('survey_responses'))
            if n is None or not r.get('month'):
                continue
            sat, rate = num(r.get('satisfied_responses')), num(r.get('satisfaction_rate_pct'))
            months.append(r['month'])
            if n < minimum_responses:
                small.append(f'{month_long(r["month"])} ({f_int(n)})')
            rows.append([month_long(r['month']), f_int(n), f_int(sat) if sat is not None else '—',
                         f'{rate:.1f}%' if rate is not None else '—'])
        notes = ['Survey respondents only, not every requester.']
        if small:
            notes.append(f'Fewer than {minimum_responses} responses in {join(small)}: satisfaction for those months is '
                         'not reliable on its own.')
        else:
            notes.append(f'Each month has at least {minimum_responses} responses.')
        return {'title': 'Resolution satisfaction (survey respondents)', 'unit': 'responses; % satisfied',
                'columns': ['Month', 'Survey responses', 'Satisfied', 'Satisfaction rate'], 'rows': rows,
                'footer': None, 'highlight': [], 'months': months, 'notes': notes, 'small_sample': small,
                'relevance': 'Context on how survey respondents rated the outcome in the same months.'}
    if kind in ('saved_forecast', 'multilevel_forecast'):
        value = entry.get('value') if isinstance(entry.get('value'), dict) else {}
        source_rows = value.get('rows') or []
        if kind == 'multilevel_forecast':
            source_rows = [r for r in source_rows if r.get('group') in (scope_group, None)] or []
        rows, months = [], []
        for r in source_rows:
            pred, low, high = num(r.get('prediction')), num(r.get('lower_95')), num(r.get('upper_95'))
            if pred is None or not r.get('timestamp'):
                continue
            months.append(r['timestamp'][:7])
            row = [month_long(r['timestamp']), f_int(pred)]
            row.append(f'{f_int(low)} – {f_int(high)}' if low is not None and high is not None else '—')
            if kind == 'multilevel_forecast':
                rec = num(r.get('reconciled_prediction'))
                row.append(f_int(rec) if rec is not None else '—')
                row.append(str(r.get('model') or '—'))
            rows.append(row)
        if not rows:
            return None
        columns = ['Month', 'Forecast', '95% interval']
        if kind == 'multilevel_forecast':
            columns += ['Reconciled forecast', 'Model']
            title = 'Multilevel forecast for the same scope'
        else:
            title = 'Saved forecast' + (f' (model: {value.get("model")})' if value.get('model') else '')
        return {'title': title, 'unit': 'service requests per month', 'columns': columns, 'rows': rows,
                'footer': None, 'highlight': [], 'months': months,
                'first_forecast': num(source_rows[0].get('prediction')) if source_rows else None,
                'notes': ['Model estimates, not observed demand. The 95% interval shows the range the model '
                          'considers plausible.'],
                'relevance': 'Shows the forecast and its uncertainty for the coming months.'}
    return None


# ---------------------------------------------------------------- the detail record
def build_case(record, report, minimum_responses, agency_from_complaint):
    """Facts shared by every action of one decision."""
    snapshot = report['input_snapshot']
    evidence = {e['evidence_id']: e for e in snapshot['evidence']}
    sources = {s['source_id']: s for s in snapshot.get('sources', [])}
    problem = next(p for p in snapshot['problems'] if p['problem_id'] == record['problem_id'])
    signals = record.get('signals') or problem.get('signals') or []
    scope = describe_scope(record['scope'], agency_from_complaint)
    cited = set(record.get('evidence_ids') or [])
    views = [signal_view(s, evidence) for s in signals]
    records = []
    for view in views:
        if view['evidence_id'] and view['table']:
            entry = evidence[view['evidence_id']]
            label = METRIC_LABELS.get(view['metric'], view['metric'])
            records.append({
                'evidence_id': entry['evidence_id'], 'kind': entry['kind'], 'signal_metric': view['metric'],
                'title': ('Forecast against last year' if entry['kind'] == 'derived_forecast_comparison' else
                          f'{label[0].upper() + label[1:]} against the expected level'),
                'source': source_label(entry, sources), 'unit': view['table']['unit'],
                'period': period_label(view['months']), 'cited': entry['evidence_id'] in cited, 'primary': True,
                **{k: view['table'][k] for k in ('columns', 'rows', 'footer', 'highlight', 'notes')},
                'relevance': ('Establishes the size and timing of the change this action addresses.'
                              if entry['kind'] != 'derived_forecast_comparison' else
                              'Establishes the forecast demand pressure this action addresses.'),
            })
    context = {}
    for eid in problem.get('evidence_ids', []):
        entry = evidence.get(eid)
        if not entry or any(r['evidence_id'] == eid for r in records):
            continue
        table = context_table(entry, record['group_id'], minimum_responses)
        if not table:
            continue
        context[entry['kind']] = table
        records.append({'evidence_id': eid, 'kind': entry['kind'], 'signal_metric': None, 'title': table['title'],
                        'source': source_label(entry, sources), 'unit': table['unit'],
                        'period': period_label(table['months']), 'cited': eid in cited, 'primary': False,
                        **{k: table[k] for k in ('columns', 'rows', 'footer', 'highlight', 'notes', 'relevance')}})
    other = [eid for eid in problem.get('evidence_ids', []) if eid in evidence and
             not any(r['evidence_id'] == eid for r in records)]
    periods = {r['evidence_id']: r['period'] for r in records}
    return {'record': record, 'problem': problem, 'signals': signals, 'views': views, 'scope': scope,
            'evidence_records': records, 'context': context, 'other_evidence': other, 'periods': periods,
            'evidence': evidence}


def _forecast_disagreement(case):
    saved = case['context'].get('saved_forecast')
    multi = case['context'].get('multilevel_forecast')
    if not saved or not multi or not saved.get('first_forecast') or not multi.get('first_forecast'):
        return None
    a, b = saved['first_forecast'], multi['first_forecast']
    if abs(a - b) / max(a, b) < 0.15:
        return None
    month = month_long(saved['months'][0])
    return (f'The two forecasts for {month} disagree: the saved forecast predicts {f_int(a)} requests, the multilevel '
            f'forecast {f_int(b)}.')


def interpretation(case, template_id):
    scope, views = case['scope'], case['views']
    observed, interp, unverified, missing = [], [], [], []
    for view in views:
        observed.extend(view['observed'])
    workload = case['context'].get('open_workload')
    if workload and len(workload['values']) >= 2:
        v = workload['values']
        change = f_pct((v[-1] / v[0] - 1) * 100) if v[0] >= MIN_BASE_FOR_PCT else f_signed(v[-1] - v[0])
        observed.append(f'Requests open at month end went from {f_int(v[0])} to {f_int(v[-1])} ({change}) between '
                        f'{month_long(workload["months"][0])} and {month_long(workload["months"][-1])}.')
    disagreement = _forecast_disagreement(case)
    if disagreement:
        observed.append(disagreement)
    primary_periods = {period_label(v['months']) for v in views if v['months']}
    if len(primary_periods) > 1:
        observed.append('The signals cover different periods (' + join(sorted(primary_periods)) +
                        '); they are not measurements of the same months.')
    metrics = {v['metric'] for v in views}
    if 'request_volume' in metrics and any(v['classification'] != 'forecast_demand_pressure' for v in views):
        text = f'The number of {scope["subject"]} rose above the expected level.'
        if workload and workload.get('rising'):
            text += (' Open workload grew over the same period. The two happened together; the data does not show '
                     'that one caused the other.')
        interp.append(text)
        unverified.append('Whether the change reflects new incidents, repeat or duplicate reports, an external event '
                          'such as weather, or a change in how requests are taken or routed.')
        missing.append('Request-level locations and duplicate flags')
    if any(v['classification'] == 'forecast_demand_pressure' for v in views):
        interp.append('The forecast indicates higher demand in the coming months than a year earlier. Forecasts are '
                      'model estimates with wide uncertainty, not observed demand.')
        if disagreement:
            interp.append('Because the two CitySignal forecasts disagree, the size of any increase is uncertain.')
        unverified.append('Whether actual demand in the forecast months will follow the saved forecast.')
        missing.append('The capacity already planned for the forecast months')
    if 'resolution_time' in metrics:
        interp.append(f'{scope["subject_cap"]} are taking longer to resolve than expected. The data shows that the '
                      'delay exists, not where in the process it occurs.')
        unverified.append('Which process stage, location or request type accounts for the delay.')
        missing.append('Request-level timestamps for each process stage')
    if metrics & {'resolution_satisfaction', 'customer_satisfaction'}:
        interp.append('A smaller share of survey respondents report being satisfied with the outcome. This reflects '
                      'respondents only and does not by itself show a change in service quality.')
        unverified.append('The reasons respondents were dissatisfied, and whether they relate to how requests were '
                          'resolved.')
        missing.append('The dissatisfaction reasons for the affected months')
    reasoning = (case['record'].get('agent_reasoning') or {}).get('text')
    if reasoning:
        unverified.append('The Decision Agent\'s explanation of the case (AI-generated, unverified).')
    service_gap = SERVICE_MISSING.get(scope['complaint'] or '')
    if service_gap and metrics - {'resolution_satisfaction', 'customer_satisfaction'}:
        missing.append(service_gap)
    missing = [m[0].upper() + m[1:] + '.' for m in dict.fromkeys(missing)]
    return {'observed': observed, 'interpretation': interp, 'unverified': unverified, 'missing': missing}


def _score_text(assessment):
    parts = []
    for c in assessment.get('score_components', []):
        rule = c['rule']
        label = (METRIC_LABELS.get(rule.split(':', 1)[1], rule) if rule.startswith('metric:') else
                 SCORE_RULES.get(rule, rule.replace('_', ' ')))
        parts.append(f'{label} {c["points"]:g}')
    return join(parts)


def headline_sentence(case):
    scope, views = case['scope'], case['views']
    sentences = []
    for view in views:
        peak = view.get('peak')
        if view['metric'] == 'request_volume' and peak and view['classification'] == 'one_month_spike':
            s = f'{scope["subject_cap"]} reached {f_int(peak["count"])} in {month_long(peak["month"])}'
            if peak['dev'] is not None:
                s += f', {pct_words(peak["dev"], against="the expected level of " + f_int(peak["expected"]))}'
            if peak['yoy'] is not None:
                s += f' and {pct_words(peak["yoy"], against="the same month last year")}'
            sentences.append(s + '.')
            if view.get('normal_months'):
                n = view['normal_months']
                sentences.append(f'{n[0].upper() + n[1:]} were within normal variation.')
        elif view['metric'] == 'request_volume' and view['classification'] != 'forecast_demand_pressure' \
                and view.get('observed'):
            sentences.append(f'For {scope["subject"]}: ' + view['observed'][0][0].lower() + view['observed'][0][1:])
        elif view.get('headline'):
            sentences.append(f'For {scope["subject"]}, CitySignal observed {view["headline"]}.')
    workload = case['context'].get('open_workload')
    if workload and workload.get('rising'):
        v = workload['values']
        sentences.append(f'Requests still open at month end rose from {f_int(v[0])} to {f_int(v[-1])} over the '
                         f'same period.')
    disagreement = _forecast_disagreement(case)
    if disagreement:
        sentences.append(disagreement)
    return ' '.join(sentences)


def build_detail(case, action, template_id, config, decision, risk, quality, assessment, review_role,
                 max_age_days, decision_age_days):
    scope = case['scope']
    record = case['record']
    agency = scope['agency_name'] if scope['agency'] else 'The agencies responsible for these services'
    agency_in = f'in {scope["agency_name"]}' if scope['agency'] else 'for each agency responsible for these services'
    recheck, due, review_due = action['recheck_date'], action['suggested_due_date'], action['review_due_date']
    situation = headline_sentence(case)
    ask = {
        'investigate_demand': f'CitySignal has not established why demand changed. {agency} should confirm what is '
                              f'driving it before any change to staffing or contractor capacity is considered.',
        'review_workload': f'{agency} should confirm whether closures are keeping pace with new requests and which '
                           f'requests have been open longest.',
        'plan_capacity': f'{agency} should check whether the capacity already planned for these months is sufficient, '
                         f'bearing in mind that the forecast is uncertain.',
        'investigate_delay': f'CitySignal has not established where requests are waiting. {agency} should identify the '
                             f'cause before any process or resourcing change is considered.',
        'review_dissatisfaction': f'{agency} should establish the main reasons for dissatisfaction before deciding '
                                  f'whether a service change is needed.',
        'review_call_center': 'The call-center results are citywide and must not be attributed to an agency, service '
                              'or borough.',
        'assign_owner': f'This action names an accountable owner {agency_in} for the follow-up, so the decision is '
                        f'acted on and reviewed by {date_label(recheck)}.',
        'recheck_kpis': f'This action re-checks the signal after the next monthly data refresh, by '
                        f'{date_label(recheck)}, to confirm whether it persists.',
        'monitor_watch': f'The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on '
                         f'the watch list for a re-check on {date_label(recheck)}.',
        'escalation_brief': 'The Decision Agent recorded Escalate for review at HIGH risk with current, sufficient '
                            'evidence. The strategic manager is asked to review the case before any operational '
                            'change.',
    }
    stale = assessment.get('stale_signals', [])
    if template_id in ('refresh_metric', 'refresh_rerun'):
        parts = []
        for s in stale:
            if s.get('metric') == 'forecast':
                parts.append(f'the saved forecast horizon ended in {month_long(s["period"])}')
            else:
                parts.append(f'the {METRIC_LABELS.get(s["metric"], s["metric"])} signal was last observed for '
                             f'{month_long(s["period"])}, {s.get("age_days", "an unknown number of")} days before the '
                             f'decision')
        summary = (f'For {scope["subject"]}, {join(parts) or "the evidence is historical"}, beyond the '
                   f'{age_limit_text(stale, max_age_days)} freshness limit. The Decision Agent therefore recorded Refresh evidence. ')
        if risk == 'HIGH':
            summary += ('The provisional risk is HIGH, but the policy does not allow escalation on historical '
                        'evidence; escalation can only follow a current decision. ')
        summary += 'The CitySignal data team should refresh the evidence so a current decision can be made.'
    elif template_id == 'data_integrity':
        summary = (f'The Decision Agent could not assess risk for {scope["subject"]} because the evidence failed its '
                   f'checks: {"; ".join(assessment.get("blocking_reasons", [])) or "reasons not recorded"}. No '
                   f'operational action is proposed until the evidence is valid.')
    elif template_id == 'decision_required':
        summary = (f'No completed Decision Agent decision exists for {scope["subject"]} (agent status: '
                   f'{record.get("agent_status", "unknown")}). No operational action is proposed until a '
                   f'policy-checked decision is recorded.')
    else:
        summary = (situation + ' ' + ask.get(template_id, '')).strip()

    problem = {
        'category': join([CATEGORIES.get((s['metric'], s['classification']),
                                         f'{s["metric"]}: {s["classification"]}') for s in case['signals']])
        or 'No signal recorded',
        'service': (SERVICE_NAMES.get(scope['complaint'], scope['complaint'].title()) if scope['complaint'] else
                    'All core complaint types') + (f' · {agency}' if scope['agency'] else ''),
        'scope': (scope['borough_name'][0].upper() + scope['borough_name'][1:] + ' (borough)') if scope['borough']
        else 'Citywide',
        'reporting_period': join(sorted({period_label(v['months']) for v in case['views'] if v['months']}))
        or 'not recorded',
        'signal_months': join(month_long(s['period']) for s in case['signals']),
        'observed_change': join(v['headline'] for v in case['views'] if v.get('headline')) or 'not recorded',
        'classification': (f'{DECISION_LABELS[decision]} · {risk} risk · evidence {QUALITY_LABELS[quality]}'
                           + (f' · signal score {assessment.get("signal_score"):g} (provisional screening policy, '
                              f'not a probability)' if isinstance(assessment.get('signal_score'), (int, float))
                              else '')),
        'verified_summary': record.get('verified_summary') or case['problem'].get('verified_explanation') or '',
        'ai_reasoning': (record.get('agent_reasoning') or {}).get('text'),
        'ai_uncertainties': (record.get('agent_reasoning') or {}).get('uncertainties', []),
    }

    allowed = ', '.join(DECISION_LABELS.get(d, d) for d in assessment.get('allowed_decisions', []))
    why = []
    if decision == 'NONE':
        why.append('Operational actions are only proposed from a completed, policy-checked agent decision. This case '
                   'has none, so the only proposal is to complete the decision.')
    else:
        why.append(f'The Decision Agent classified this case {DECISION_LABELS[decision]} at {risk} risk with evidence '
                   f'rated {QUALITY_LABELS[quality]}.'
                   + (f' Under the provisional policy the signals score {assessment.get("signal_score"):g} points '
                      f'({_score_text(assessment)}).' if assessment.get('score_components') else '')
                   + (f' The permitted decision{"s are" if "," in allowed else " is"}: {allowed}.' if allowed else ''))
    purpose = {
        'investigate_demand': 'The cause of the change is unknown, so changing resources now would be premature. A '
                              'short, structured investigation will establish whether it is a one-off event, a '
                              'reporting effect or the start of sustained demand.',
        'review_workload': 'Rising open workload alongside higher demand can delay service; checking closure capacity '
                           'now shows whether it needs attention.',
        'plan_capacity': 'Comparing planned capacity with the forecast range identifies any gap early, without acting '
                         'on an uncertain forecast as if it were observed demand.',
        'investigate_delay': 'Locating where requests wait is the prerequisite for any corrective action.',
        'review_dissatisfaction': 'Understanding the reasons respondents give is needed before deciding whether the '
                                  'service itself should change.',
        'review_call_center': 'The signal concerns the citywide call-center experience, which is reviewed separately '
                              'from agency services.',
        'assign_owner': 'A named owner makes the follow-up accountable and gives the review date someone to answer to.',
        'recheck_kpis': 'Re-running the analysis on newer data confirms whether the signal persists and closes the '
                        'decision loop.',
        'monitor_watch': 'At LOW risk the policy allows monitoring; keeping the scope visible costs little and a later '
                         'MEDIUM or HIGH rating will propose investigation automatically.',
        'refresh_metric': 'A historical signal cannot support a current operational decision; refreshing the data is '
                          'the only step the evidence supports.',
        'refresh_rerun': 'Only a current decision can confirm, clear or escalate the case.',
        'data_integrity': 'Until the evidence passes its checks, any risk assessment would be unreliable.',
        'decision_required': 'A completed decision is needed before any operational action is considered.',
        'escalation_brief': 'At HIGH risk with current evidence the policy permits escalation; senior review comes '
                            'before operational change.',
    }
    why.append(purpose.get(template_id, ''))

    area = scope['area_unit']
    service_steps = SERVICE_STEPS.get(scope['complaint'] or '', [])
    window = next((v.get('window') for v in case['views'] if v.get('window')), 'the forecast months')
    steps = {
        'investigate_demand': [
            f'Extract the individual {scope["subject"]} for {problem["reporting_period"]} and separate '
            f'new incidents from repeat or duplicate reports at the same location.',
            f'Map the requests by {area} to see whether the change is concentrated in particular areas.',
            *service_steps,
            'Record the verified explanation and state whether corrective action or additional capacity is needed, '
            'with reasons.'],
        'review_workload': [
            f'List the oldest open requests for {scope["subject"]} and the stage each is waiting at.',
            'Compare requests opened and closed each month to see where closures fell behind.',
            *service_steps[:1],
            'Record whether closure capacity is sufficient and what, if anything, should change.'],
        'plan_capacity': [
            f'Obtain the capacity already planned for {window}.',
            'Compare it with the forecast and its 95% range, month by month.',
            *(['Note that the two CitySignal forecasts disagree and plan against the range, not a single figure.']
              if _forecast_disagreement(case) else []),
            'Record any capacity gap and whether action is needed now or after the next data refresh.',
            f'At the re-check on {date_label(recheck)}, compare the forecast with actual requests.'],
        'investigate_delay': [
            f'List the slowest-resolved requests for {scope["subject"]} in {problem["reporting_period"]} and the '
            f'stage where each waited longest.',
            f'Compare resolution times by {area} and request type to see whether the delay is concentrated.',
            *service_steps,
            'Check whether any change in how closures are recorded coincides with the delay.',
            'Record where requests are waiting and whether corrective action is needed.'],
        'review_dissatisfaction': [
            f'Review the dissatisfaction reasons given by survey respondents for {scope["subject"]} in '
            f'{problem["reporting_period"]}.',
            'Compare the most common reasons with how the related requests were closed.',
            *([f'Identify which services or {area}s account for most dissatisfied responses.']
              if not scope['complaint'] or not scope['borough'] else []),
            *service_steps[:1],
            'Record the main reasons and whether a service change is needed.'],
        'review_call_center': [
            'Review the citywide call-center satisfaction results for the affected months.',
            'Record the main themes without attributing them to an agency, service or borough.'],
        'assign_owner': [
            f'Name an accountable owner {agency_in} for the follow-up.',
            f'Confirm the review date of {date_label(recheck)}.',
            'Record the owner and date in the Action tracker.'],
        'recheck_kpis': [
            'After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope.',
            f'Compare {join(METRIC_LABELS.get(s["metric"], s["metric"]) for s in case["signals"])} with the values '
            f'in this report.',
            'Record whether the signal persists, has cleared or has changed.'],
        'monitor_watch': [
            f'Keep {scope["subject"]} on the watch list.',
            f'Re-check on {date_label(recheck)} after the next data refresh.',
            'If a later Phase 5 run rates the scope MEDIUM or higher, review the investigation actions it proposes.'],
        'refresh_metric': [
            f'Load the latest available data for {scope["subject"]}.',
            'Re-run the Stage 3 trend and anomaly analysis for this scope.',
            'Re-run Phase 4 problem detection.',
            'Confirm whether the signal persists in current data.'],
        'refresh_rerun': [
            'Once refreshed evidence is published, re-run Phase 5 for this scope.',
            'Review the new decision and the actions it proposes.'],
        'data_integrity': [
            *[f'Resolve: {b}.' for b in assessment.get('blocking_reasons', [])],
            'Re-run Phase 5 once the evidence passes its checks.'],
        'decision_required': [
            'Start the local Decision Agent model (Ollama with qwen3:8b).',
            'Re-run Phase 5 for this problem.',
            'Review the decision and the actions it proposes.'],
        'escalation_brief': [
            'Prepare a brief covering the detected problem, the evidence in this report and its limitations.',
            'Present it to the strategic manager.',
            'Record the strategic manager\'s decision in the Action tracker.'],
    }[template_id]

    outcomes = {
        'investigate_demand': ['A documented explanation of the change.',
                               'The share of requests that were new incidents versus repeat or duplicate reports.',
                               f'The {area}s where any change is concentrated.',
                               'A reasoned recommendation on whether corrective action is required.'],
        'review_workload': ['The oldest open requests and the stage each is waiting at.',
                            'An assessment of whether closure capacity is sufficient.'],
        'plan_capacity': ['A month-by-month comparison of planned capacity with the forecast range.',
                          'Any capacity gap, with a recommendation on timing.'],
        'investigate_delay': ['The process stage, location or request type where requests wait longest.',
                              'A reasoned recommendation on whether corrective action is required.'],
        'review_dissatisfaction': ['The main reasons respondents gave for dissatisfaction.',
                                   'A view on whether they relate to how requests were resolved.'],
        'review_call_center': ['A summary of the main call-center themes.'],
        'assign_owner': ['A named owner and confirmed review date.'],
        'recheck_kpis': ['An updated Phase 5 decision for this scope.'],
        'monitor_watch': ['A completed watch-list review on the re-check date.'],
        'refresh_metric': ['Current data for the stale signal and a re-run Phase 4.'],
        'refresh_rerun': ['A current Phase 5 decision that confirms, clears or escalates the case.'],
        'data_integrity': ['Evidence that passes the Decision Agent\'s checks, and a risk assessment.'],
        'decision_required': ['A completed, policy-checked Phase 5 decision.'],
        'escalation_brief': ['A recorded strategic-manager decision on the case.'],
    }[template_id]

    investigative = template_id in ('investigate_demand', 'review_workload', 'plan_capacity', 'investigate_delay',
                                    'review_dissatisfaction', 'review_call_center')
    success = []
    if investigative:
        success.append({'measure': 'Investigation completeness',
                        'how': 'The owner records findings against each step in the Action tracker',
                        'target': 'Every step answered, or marked "data not available" with the reason',
                        'by': due, 'evidence': 'Findings note recorded when the action is marked Completed'})
        success.append({'measure': 'Signal persistence',
                        'how': 'Re-run Phase 4 and Phase 5 for this scope after the next monthly data refresh',
                        'target': 'An updated Phase 5 decision for this scope', 'by': recheck,
                        'evidence': 'New Phase 5 decision ID linked to this action'})
    elif template_id == 'assign_owner':
        success.append({'measure': 'Accountability', 'how': 'Owner and review date entered in the Action tracker',
                        'target': 'A named owner ' + agency_in, 'by': due,
                        'evidence': 'Owner field completed on this action'})
    elif template_id in ('recheck_kpis', 'monitor_watch', 'refresh_rerun'):
        success.append({'measure': 'Current decision', 'how': 'Re-run Phase 5 for this scope',
                        'target': 'An updated Phase 5 decision', 'by': recheck,
                        'evidence': 'New Phase 5 decision ID linked to this action'})
    elif template_id == 'refresh_metric':
        success.append({'measure': 'Evidence freshness', 'how': 'Re-run Stage 3 and Phase 4 on current data',
                        'target': f'An observation within the {age_limit_text(assessment.get("stale_signals", []), max_age_days)} freshness limit', 'by': due,
                        'evidence': 'New Phase 4 run ID recorded in the completion note'})
    elif template_id in ('data_integrity', 'decision_required'):
        success.append({'measure': 'Decision completed', 'how': 'Re-run Phase 5 after the fix',
                        'target': 'A completed decision with risk assessed', 'by': due,
                        'evidence': 'New Phase 5 decision ID recorded in the completion note'})
    elif template_id == 'escalation_brief':
        success.append({'measure': 'Senior review', 'how': 'Strategic manager reviews the brief',
                        'target': 'A recorded decision on the case', 'by': review_due,
                        'evidence': 'Review entry in the audit trail'})
    success_note = ('This is an investigative action: success is a complete, documented explanation, not a predicted '
                    'improvement.' if investigative else '')

    limitations = list(action['limitations'])
    limitations.append('Risk is a provisional screening classification, not a calibrated probability.')
    if any(r['primary'] and any('derived here' in n for n in r['notes']) for r in case['evidence_records']):
        limitations.append('Expected levels are model estimates; the values shown are derived from the reported '
                           'deviations.')
    if case['context'].get('operational'):
        limitations.append('Resolution times for recent months are incomplete because many requests are still open.')
    if decision_age_days is not None:
        limitations.append(f'The Phase 5 decision was {decision_age_days} day{"s" if decision_age_days != 1 else ""} '
                           f'old when this action was planned.')
    limitations = list(dict.fromkeys(limitations))

    data_led = template_id in ('refresh_metric', 'refresh_rerun', 'data_integrity', 'decision_required',
                               'recheck_kpis')
    responsible = ('CitySignal data team' + (f', with {agency}' if scope['agency'] else '') if data_led else
                   ((scope['agency_name'] if scope['agency'] else 'The responsible agencies')
                    + (f', {scope["borough_name"]}' if scope['borough'] else '') +
                    ' — owning unit to be named by the approver'))
    escalation_text = ('If this action is marked Blocked, an escalation record is created for the '
                       + ('strategic manager.' if risk == 'HIGH' else 'operational manager.'))
    if decision in ('INVESTIGATE', 'MONITOR', 'REFRESH_EVIDENCE'):
        escalation_text = ('If a later Phase 5 decision is Escalate for review, a strategic-manager escalation is '
                           'proposed. ' + escalation_text)
    follow_up = {'responsible': responsible, 'approver_role': ROLE_LABELS.get(action['required_role']),
                 'review_by': review_due, 'due': due, 'recheck': recheck,
                 'documentation': ('Findings note covering each step' if investigative else
                                   'Completion note with the new run or decision ID' if data_led else
                                   'Completion note'),
                 'escalation': escalation_text}

    return {
        'version': 1,
        'executive_summary': summary,
        'problem': problem,
        'evidence': case['evidence_records'],
        'other_evidence_ids': case['other_evidence'],
        'interpretation': interpretation(case, template_id),
        'why_recommended': [p for p in why if p],
        'steps': [s for s in steps if s],
        'expected_outcome': outcomes,
        'success_criteria': success,
        'success_note': success_note,
        'limitations': limitations,
        'follow_up': follow_up,
        'priority_components': action['priority_components'],
    }
