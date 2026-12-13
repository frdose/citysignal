"""CitySignal What-If Scenario Simulator.

A transparent month-by-month model of the open-request queue for one service in one or more areas:

    open[t] = open[t-1] + new requests[t] - closed[t]
    closed[t] = min(closing capacity[t], open[t-1] + new requests[t])

* Starting point: requests still open at the end of the latest complete month (actual).
* Baseline new requests: the same month last year x the year-on-year ratio of the last 6 complete months.
  The method is back-tested on the available history and its error range becomes the uncertainty band.
* Baseline closing capacity: requests closed in the same month last year x the year-on-year ratio of closures
  over the last 6 complete months (closures are seasonal too: heat complaints, for example, are closed in far
  larger numbers in winter). Closures stand in for inspection and crew capacity, which CitySignal does not
  record. Where the open queue is very small, closures are limited by demand and the true capacity cannot be
  observed; results are flagged.

Scenarios change new requests, closing capacity, or move capacity between areas. Results are simulated
estimates under stated assumptions - not forecasts, not validated predictions and not decisions.
The simulator never writes to the data, the decisions or the action tracker.
"""
from __future__ import annotations

import math
from statistics import mean, median

from intelligence import citydata as cd
from intelligence.fmt import f_dec, f_int, f_pct, f_signed, join, pct_change

MAX_HORIZON = 12
GROWTH_WINDOW = 6           # months used for the year-on-year ratio
GROWTH_LIMITS = (0.5, 2.0)  # year-on-year ratios outside this range are capped (and reported)
BAND = (0.1, 0.9)           # back-test error quantiles used for the uncertainty band
OBSERVABLE_QUEUE_MONTHS = 0.5

TEMPLATES = {
    'capacity_up': {'label': 'Closing capacity +20%', 'question': 'What if inspection and closing capacity increases by 20%?',
                    'params': {'capacity_change_pct': 20}},
    'reallocate': {'label': 'Move capacity to the busiest area',
                   'question': 'What if more resources go to the area under most pressure?',
                   'params': {'reallocate': 'auto', 'reallocate_pct': 10}},
    'demand_up': {'label': 'Requests +30%, capacity unchanged',
                  'question': 'What if the number of service requests increases by 30%?',
                  'params': {'demand_change_pct': 30}},
    'demand_growth': {'label': 'Requests grow 3% a month, capacity unchanged',
                      'question': 'What if demand keeps growing while operational capacity stays the same?',
                      'params': {'demand_growth_monthly_pct': 3}},
    'priority_first': {'label': 'Handle high-priority requests first',
                       'question': 'What if high-priority requests are handled first?', 'params': None},
}

UNSUPPORTED = {
    'priority_first': {
        'title': 'Handling high-priority requests first cannot be simulated with CitySignal\'s data',
        'why': ['NYC 311 records have no priority or severity field, so there is no way to tell which requests '
                'would move to the front of the queue.',
                'CitySignal has monthly counts, not the order in which individual requests were handled, so the '
                'effect of a different queue order on waiting times cannot be estimated.'],
        'needed': ['A priority or severity score for each request (for example from the agency\'s triage rules).',
                   'Request-level created, assigned and closed timestamps for at least 12 months.',
                   'Typical handling time by request type, to model how re-ordering changes waits for other requests.',
                   'Then a queue simulation (discrete-event) could compare first-in-first-out with priority order.'],
    },
}


def _months_after(ym, n):
    return [cd.add_months(ym, i) for i in range(1, n + 1)]


def _quantile(values, q):
    values = sorted(values)
    if not values:
        return None
    pos = (len(values) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def demand_forecast(opened, origin, horizon):
    """Baseline new requests after `origin` from monthly history {ym: opened}. Returns (values, method, notes)."""
    recent = [cd.add_months(origin, -i) for i in range(GROWTH_WINDOW - 1, -1, -1)]
    earlier = [cd.add_months(m, -12) for m in recent]
    notes = []
    if all(m in opened for m in recent + earlier) and sum(opened[m] for m in earlier) > 0:
        ratio = sum(opened[m] for m in recent) / sum(opened[m] for m in earlier)
        capped = min(max(ratio, GROWTH_LIMITS[0]), GROWTH_LIMITS[1])
        if capped != ratio:
            notes.append(f'Year-on-year ratio {f_dec(ratio, 2)} capped at {f_dec(capped, 2)}.')
        values = []
        for m in _months_after(origin, horizon):
            last_year = cd.add_months(m, -12)
            if last_year in opened:
                values.append(opened[last_year] * capped)
            else:   # beyond 12 months ahead: repeat the seasonal pattern two years back
                values.append(opened.get(cd.add_months(m, -24), mean(opened[x] for x in recent)) * capped * capped)
        return values, 'seasonal_yoy', ratio, notes
    level = mean(opened[m] for m in recent if m in opened) if any(m in opened for m in recent) else 0
    notes.append('Not enough history for the seasonal method; the average of the last 6 months is used.')
    return [level] * horizon, 'recent_average', None, notes


def backtest(opened, latest, horizon=3):
    """Actual ÷ baseline for every origin with enough history (ratios > 1 mean the baseline was too low)."""
    ratios = []
    months = sorted(opened)
    for origin in months:
        if origin >= latest:
            break
        values, method, _, _ = demand_forecast(opened, origin, horizon)
        if method != 'seasonal_yoy':
            continue
        for m, v in zip(_months_after(origin, horizon), values):
            if m in opened and m <= latest and v > 0:
                ratios.append(opened[m] / v)
    return ratios


def area_baseline(city, service, area, horizon):
    """Everything the model needs for one service in one area, from complete months only."""
    flow = city.flow_series(service, area)
    if not flow:
        return None
    latest = city.latest_complete_month
    opened = {m: v['opened'] for m, v in flow.items()}
    closed = {m: v['closed'] for m, v in flow.items()}
    demand, method, ratio, notes = demand_forecast(opened, latest, horizon)
    ratios = backtest(opened, latest)
    low, high = (_quantile(ratios, BAND[0]), _quantile(ratios, BAND[1])) if len(ratios) >= 8 else (None, None)
    mape = mean(abs(r - 1) for r in ratios) * 100 if ratios else None
    capacity, cap_method, cap_ratio, cap_notes = demand_forecast(closed, latest, horizon)
    cap_ratios = backtest(closed, latest)
    cap_low, cap_high = (_quantile(cap_ratios, BAND[0]), _quantile(cap_ratios, BAND[1])) if len(cap_ratios) >= 8 \
        else (None, None)
    notes += [n.replace('Year-on-year ratio', 'Closures year-on-year ratio') for n in cap_notes]
    recent_closed = mean(closed[cd.add_months(latest, -i)] for i in range(3) if cd.add_months(latest, -i) in closed)
    open_now = flow[latest]['open_end']
    observable = recent_closed > 0 and open_now >= OBSERVABLE_QUEUE_MONTHS * recent_closed
    history = [cd.add_months(latest, -i) for i in range(11, -1, -1)]
    return {
        'area': area, 'latest': latest, 'open_start': open_now, 'demand': demand, 'method': method,
        'yoy_ratio': ratio, 'notes': notes, 'backtest': {'n': len(ratios), 'mape_pct': mape, 'low': low, 'high': high},
        'capacity': capacity, 'capacity_method': cap_method, 'capacity_yoy_ratio': cap_ratio,
        'recent_closed': recent_closed, 'capacity_observable': observable,
        'capacity_backtest': {'n': len(cap_ratios), 'low': cap_low, 'high': cap_high},
        'history': [{'month': m, 'opened': opened.get(m), 'closed': closed.get(m), 'open_end': flow[m]['open_end']}
                    for m in history if m in flow],
    }


def run_queue(open_start, demand, capacity):
    rows, current = [], open_start
    for d, c in zip(demand, capacity):
        closed = min(max(c, 0.0), current + d)
        current = current + d - closed
        rows.append({'demand': d, 'capacity': c, 'closed': closed, 'open_end': current})
    return rows


def _scenario_inputs(base, params, horizon, shift):
    dchg = (params.get('demand_change_pct') or 0) / 100
    growth = (params.get('demand_growth_monthly_pct') or 0) / 100
    cchg = (params.get('capacity_change_pct') or 0) / 100
    start = max(1, int(params.get('start_month') or 1))
    # Sensitivity analysis only: scale the baseline inputs themselves (all months), never shown as a scenario lever.
    dfac, cfac = float(params.get('_demand_factor') or 1.0), float(params.get('_capacity_factor') or 1.0)
    demand, capacity = [], []
    for k in range(horizon):
        active = k + 1 >= start
        steps = k + 2 - start if active else 0
        demand.append(base['demand'][k] * dfac * ((1 + dchg) if active else 1)
                      * ((1 + growth) ** steps if active else 1))
        capacity.append(base['capacity'][k] * cfac * ((1 + cchg) if active else 1) + (shift[k] if active else 0))
    return demand, capacity


def _summary(rows, base, horizon_months):
    end_open = rows[-1]['open_end']
    last_cap = rows[-1]['capacity']
    total_demand = sum(r['demand'] for r in rows)
    total_closed = sum(r['closed'] for r in rows)
    gap = last_cap - rows[-1]['demand']
    return {
        'open_end': end_open, 'open_change': end_open - base['open_start'],
        'total_new': total_demand, 'total_closed': total_closed,
        'clearance_pct': total_closed / total_demand * 100 if total_demand else None,
        'queue_months': end_open / last_cap if last_cap > 0 else None,
        'months_to_clear': (end_open / gap) if gap > 0 and end_open > 0 else (0 if end_open <= 0 else None),
        'end_month': horizon_months[-1],
    }


def simulate(city, service, areas=None, horizon=6, params=None, name=None):
    """Baseline and scenario results for one service. `params` keys: demand_change_pct, demand_growth_monthly_pct,
    capacity_change_pct, reallocate ('auto' or (from_area, to_area)), reallocate_pct, start_month."""
    params = dict(params or {})
    horizon = max(1, min(int(horizon), MAX_HORIZON))
    areas = list(areas or city.areas())
    bases = {a: area_baseline(city, service, a, horizon) for a in areas}
    bases = {a: b for a, b in bases.items() if b}
    if not bases:
        raise ValueError(f'No data for {cd.service_label(service)} in the selected areas.')
    months = _months_after(city.latest_complete_month, horizon)
    shifts = {a: [0.0] * horizon for a in bases}
    realloc = None
    if params.get('reallocate') and len(bases) >= 2:
        pressure = {a: (b['open_start'] / b['recent_closed'] if b['recent_closed'] else 0) for a, b in bases.items()}
        if params['reallocate'] == 'auto':
            source, target = min(pressure, key=pressure.get), max(pressure, key=pressure.get)
        else:
            source, target = params['reallocate']
        if source in bases and target in bases and source != target:
            share = (params.get('reallocate_pct') or 10) / 100
            amounts = [c * share for c in bases[source]['capacity']]
            shifts[source], shifts[target] = [-x for x in amounts], amounts
            realloc = {'from': source, 'to': target, 'per_month': mean(amounts), 'pct': params.get('reallocate_pct') or 10,
                       'pressure_from': pressure[source], 'pressure_to': pressure[target]}
    per_area = {}
    for area, base in bases.items():
        baseline_rows = run_queue(base['open_start'], base['demand'], base['capacity'])
        demand, capacity = _scenario_inputs(base, params, horizon, shifts[area])
        scenario_rows = run_queue(base['open_start'], demand, capacity)
        bt = base['backtest']
        lo_d, hi_d = (bt['low'], bt['high']) if bt['low'] else (0.85, 1.15)
        optimistic = run_queue(base['open_start'], [d * lo_d for d in demand], capacity)
        pessimistic = run_queue(base['open_start'], [d * hi_d for d in demand], capacity)
        per_area[area] = {'base': base, 'baseline': baseline_rows, 'scenario': scenario_rows,
                          'band': {'low': [r['open_end'] for r in optimistic], 'high': [r['open_end'] for r in pessimistic]},
                          'band_assumed': bt['low'] is None,
                          'baseline_summary': _summary(baseline_rows, base, months),
                          'scenario_summary': _summary(scenario_rows, base, months)}
    total = {}
    for key in ('baseline', 'scenario'):
        rows = []
        for k in range(horizon):
            rows.append({f: sum(per_area[a][key][k][f] for a in per_area) for f in ('demand', 'capacity', 'closed', 'open_end')})
        total[key] = rows
    total['band'] = {'low': [sum(per_area[a]['band']['low'][k] for a in per_area) for k in range(horizon)],
                     'high': [sum(per_area[a]['band']['high'][k] for a in per_area) for k in range(horizon)]}
    combined_base = {'open_start': sum(b['open_start'] for b in bases.values())}
    total['baseline_summary'] = _summary(total['baseline'], combined_base, months)
    total['scenario_summary'] = _summary(total['scenario'], combined_base, months)
    history = {}
    for b in bases.values():
        for h in b['history']:
            row = history.setdefault(h['month'], {'month': h['month'], 'opened': 0, 'closed': 0, 'open_end': 0})
            for f in ('opened', 'closed', 'open_end'):
                row[f] += h[f] or 0
    not_observable = [a for a, b in bases.items() if not b['capacity_observable']]
    return {
        'name': name or describe(params), 'params': params, 'city': city.city_id, 'service': service,
        'service_label': cd.service_label(service), 'agency': city.agency_of.get(service), 'areas': list(bases),
        'horizon': horizon, 'months': months, 'start_from': city.latest_complete_month, 'per_area': per_area,
        'total': total, 'history': [history[m] for m in sorted(history)], 'reallocation': realloc,
        'capacity_not_observable': not_observable,
        'confidence': 'low' if not_observable or any(per_area[a]['band_assumed'] for a in per_area)
        else 'moderate' if horizon <= 6 else 'low',
        'assumptions': assumptions(bases, params, realloc, horizon),
        'method': METHOD,
        'limitations': limitations(not_observable, per_area),
        'label': 'Simulated estimate — not a forecast or a validated prediction',
    }


def describe(params):
    parts = []
    if params.get('demand_change_pct'):
        parts.append(f'requests {f_signed(params["demand_change_pct"])}%')
    if params.get('demand_growth_monthly_pct'):
        parts.append(f'requests growing {f_signed(params["demand_growth_monthly_pct"], 1)}% a month')
    if params.get('capacity_change_pct'):
        parts.append(f'closing capacity {f_signed(params["capacity_change_pct"])}%')
    if params.get('reallocate'):
        parts.append(f'move {params.get("reallocate_pct") or 10}% of capacity between areas')
    if not parts:
        return 'Baseline (no change)'
    text = join(parts)
    return text[0].upper() + text[1:]


METHOD = [
    'Open requests each month = open at the end of the previous month + new requests − requests closed.',
    'Requests closed = the closing capacity, or every open request if there are fewer.',
    'Starting point: requests still open at the end of the latest complete month (actual count).',
    'Baseline new requests = the same month last year × the ratio of the last 6 complete months to the same '
    '6 months a year earlier.',
    'Baseline closing capacity = requests closed in the same month last year × the ratio of closures in the last '
    '6 complete months to the same 6 months a year earlier (closures are seasonal, like requests).',
    'Uncertainty band: the baseline method for new requests was re-run from every earlier month with enough history '
    'and compared with what actually happened (back-test). Its 10th and 90th percentile errors give the lower and '
    'upper paths. Capacity is held at the scenario value inside the band.',
    'Approximate waiting time (months of work in the queue) = open requests ÷ monthly closing capacity, assuming '
    'requests are handled roughly in order of arrival.',
]


def assumptions(bases, params, realloc, horizon):
    items = [f'Horizon: {horizon} months after the latest complete month.',
             'Closures stand in for inspection and crew capacity; staffing, budget and contractor levels are not '
             'modelled.', 'Baseline capacity follows last year\'s seasonal pattern of closures, scaled by recent '
             'year-on-year change.', 'A change in capacity takes full effect in its first month and lasts for the whole horizon.']
    if params.get('demand_change_pct'):
        items.append(f'New requests are {f_signed(params["demand_change_pct"])}% against the baseline in every month.')
    if params.get('demand_growth_monthly_pct'):
        items.append(f'New requests grow by {f_signed(params["demand_growth_monthly_pct"], 1)}% each month, compounding.')
    if params.get('capacity_change_pct'):
        items.append(f'Closing capacity is {f_signed(params["capacity_change_pct"])}% against recent closures.')
    if realloc:
        items.append(f'{f_int(realloc["per_month"])} closures a month ({realloc["pct"]}% of {cd.area_label(realloc["from"])}\'s '
                     f'capacity) move to {cd.area_label(realloc["to"])}, assuming crews can work equally well there.')
    if params.get('start_month', 1) and int(params.get('start_month') or 1) > 1:
        items.append(f'Changes start in month {int(params["start_month"])} of the horizon.')
    for area, b in bases.items():
        if b['notes']:
            items.append(f'{cd.area_label(area)}: ' + ' '.join(b['notes']))
    return items


def limitations(not_observable, per_area):
    items = ['This is a simple queue model of monthly totals. It does not know about individual requests, their '
             'complexity, location within the borough or how work is scheduled.',
             'Results are estimates under the stated assumptions, not predictions; real outcomes depend on '
             'operational decisions and events the data does not contain.',
             'Only requests opened since January 2024 are in the open count.']
    if not_observable:
        items.insert(0, f'In {join(cd.area_label(a) for a in not_observable)} almost every request is closed within the '
                        'month, so closures show demand, not the maximum capacity. Scenarios that raise demand will '
                        'overstate queue growth there.')
    assumed = [a for a in per_area if per_area[a]['band_assumed']]
    if assumed:
        items.append(f'Not enough history to back-test {join(cd.area_label(a) for a in assumed)}; a ±15% demand band is '
                     'assumed there.')
    return items


def compare(results):
    """Rows for comparing saved scenarios (all must be for the same service and horizon)."""
    rows = []
    for r in results:
        b, s = r['total']['baseline_summary'], r['total']['scenario_summary']
        rows.append({'name': r['name'], 'service': r['service_label'], 'areas': r['areas'], 'horizon': r['horizon'],
                     'open_end_baseline': b['open_end'], 'open_end': s['open_end'],
                     'difference': s['open_end'] - b['open_end'],
                     'difference_pct': pct_change(s['open_end'], b['open_end']),
                     'band_low': r['total']['band']['low'][-1], 'band_high': r['total']['band']['high'][-1],
                     'clearance_pct': s['clearance_pct'], 'queue_months': s['queue_months'],
                     'confidence': r['confidence']})
    return rows


def headline(result):
    """One plain sentence comparing the scenario with the baseline at the end of the horizon."""
    b, s = result['total']['baseline_summary'], result['total']['scenario_summary']
    end = cd.month_label(result['months'][-1])
    where = 'citywide' if len(result['areas']) > 1 else f'in {cd.area_label(result["areas"][0])}'
    diff = s['open_end'] - b['open_end']
    lo, hi = result['total']['band']['low'][-1], result['total']['band']['high'][-1]
    trend = 'stays about the same as' if abs(diff) < max(1, 0.02 * max(b['open_end'], 1)) else (
        'is lower than' if diff < 0 else 'is higher than')
    return (f'Simulated: by the end of {end}, open {result["service_label"]} requests {where} would be about '
            f'{f_int(s["open_end"])} under this scenario ({f_int(lo)} to {f_int(hi)} with the uncertainty band), which '
            f'{trend} the baseline of {f_int(b["open_end"])} ({f_signed(diff)}).')


SENSITIVITY_NOTE = ('One input is changed at a time and the scenario is re-simulated; the bars show how far the number of '
                    'open requests at the end of the horizon moves. This shows how sensitive the result is to each '
                    'input, not how likely each value is.')


def _end_open(result):
    return result['total']['scenario_summary']['open_end']


def sensitivity(city, service, areas=None, horizon=6, params=None):
    """Which assumptions move the result most: one-at-a-time re-simulation, ranked by swing."""
    params = dict(params or {})
    base = simulate(city, service, areas, horizon, params)
    centre = _end_open(base)
    rows = []

    def run(**changes):
        return _end_open(simulate(city, service, areas, horizon, {**params, **changes}))

    # 1. Baseline demand: back-test 10th-90th percentile errors (the uncertainty band itself)
    lo, hi = base['total']['band']['low'][-1], base['total']['band']['high'][-1]
    rows.append({'input': 'Baseline new requests (back-test 10th–90th percentile)', 'low': lo, 'high': hi,
                 'low_label': 'demand at 10th percentile', 'high_label': 'demand at 90th percentile',
                 'explanation': 'How far the open count moves if new requests come in as low or as high as the baseline '
                                'method has missed by in the past.'})
    # 2. Baseline capacity: back-test spread of the closures method (pooled across the selected boroughs)
    lows = [a['base']['capacity_backtest']['low'] for a in base['per_area'].values()
            if a['base']['capacity_backtest']['low']]
    highs = [a['base']['capacity_backtest']['high'] for a in base['per_area'].values()
             if a['base']['capacity_backtest']['high']]
    if lows and highs:
        c_lo, c_hi = median(lows), median(highs)
        rows.append({'input': f'Baseline closing capacity (×{c_lo:.2f} to ×{c_hi:.2f}, median back-test spread of closures '
                              f'across the selected boroughs)',
                     'low': run(_capacity_factor=c_hi), 'high': run(_capacity_factor=c_lo),
                     'low_label': f'capacity ×{c_hi:.2f}', 'high_label': f'capacity ×{c_lo:.2f}',
                     'explanation': 'How far the open count moves if closures run as high or as low as the seasonal '
                                    'method has missed by in the past.'})
    # 3. The scenario's own levers at half and one-and-a-half times their setting
    for key, label in (('demand_change_pct', 'Change in new requests'), ('demand_growth_monthly_pct', 'Monthly growth'),
                       ('capacity_change_pct', 'Change in closing capacity'), ('reallocate_pct', 'Share of capacity moved')):
        value = params.get(key)
        if value and (key != 'reallocate_pct' or params.get('reallocate')):
            a, b = run(**{key: value * 0.5}), run(**{key: value * 1.5})
            rows.append({'input': f'{label} ({value:g} → {value * 0.5:g} / {value * 1.5:g})', 'low': min(a, b),
                         'high': max(a, b), 'low_label': f'{value * 0.5:g}', 'high_label': f'{value * 1.5:g}',
                         'explanation': 'The size of the scenario lever itself, halved and increased by half.'})
    # 4. Start month one earlier / later
    start = int(params.get('start_month') or 1)
    if any(params.get(k) for k in ('demand_change_pct', 'demand_growth_monthly_pct', 'capacity_change_pct',
                                   'reallocate')) and horizon > 1:
        values = [run(start_month=m) for m in (max(1, start - 1), min(horizon, start + 1))]
        rows.append({'input': f'Start month ({max(1, start - 1)} or {min(horizon, start + 1)} instead of {start})',
                     'low': min(values), 'high': max(values), 'low_label': 'earlier/later', 'high_label': 'earlier/later',
                     'explanation': 'When the change takes effect.'})
    for r in rows:
        r['swing'] = abs(r['high'] - r['low'])
    rows.sort(key=lambda r: -r['swing'])
    return {'centre': centre, 'rows': rows, 'note': SENSITIVITY_NOTE,
            'label': 'Simulated estimate — not a forecast or a validated prediction'}


def summary_csv(results):
    """Month-by-month baseline and scenario paths; every row is marked simulated."""
    import csv
    import io
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(['scenario', 'service', 'boroughs', 'month', 'kind', 'new_requests', 'closing_capacity', 'closed',
                     'open_at_month_end', 'band_low', 'band_high'])
    for r in results:
        areas = ';'.join(r['areas'])
        for k, m in enumerate(r['months']):
            b, s = r['total']['baseline'][k], r['total']['scenario'][k]
            writer.writerow([r['name'], r['service'], areas, m, 'simulated baseline', round(b['demand']),
                             round(b['capacity']), round(b['closed']), round(b['open_end']), '', ''])
            writer.writerow([r['name'], r['service'], areas, m, 'simulated scenario', round(s['demand']),
                             round(s['capacity']), round(s['closed']), round(s['open_end']),
                             round(r['total']['band']['low'][k]), round(r['total']['band']['high'][k])])
    return buffer.getvalue()


def summary_json(results):
    out = []
    for r in results:
        out.append({'name': r['name'], 'label': r['label'], 'service': r['service'], 'boroughs': r['areas'],
                    'horizon_months': r['horizon'], 'starts_after': r['start_from'], 'parameters': r['params'],
                    'saved': r.get('saved'), 'baseline': r['total']['baseline_summary'],
                    'scenario': r['total']['scenario_summary'],
                    'uncertainty_range_at_end': [r['total']['band']['low'][-1], r['total']['band']['high'][-1]],
                    'confidence': r['confidence'], 'assumptions': r['assumptions'], 'limitations': r['limitations'],
                    'method': r['method']})
    return out
