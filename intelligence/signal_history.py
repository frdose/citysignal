"""Early-warning signal history, reconstructed month by month with the original methods.

For each month M (January 2025 to the latest complete month) the Stage 3 trend and anomaly scans are re-run
in memory with only the data up to M (ml/ code unchanged; the data files are only read), and the open-workload
rule is applied to the flow data up to M. Each signal (type + service + borough) then has a timeline:
flagged, normal, or not assessable (Stage 3: insufficient history or small sample) for every month.

From the timeline:
* episode     = consecutive flagged months;
* new         = flagged now, not flagged in the previous 12 months;
* recurring   = flagged now after an earlier episode had ended;
* persistent  = flagged for 3 or more consecutive months up to now;
* resolved    = flagged last month, normal now;
* strengthening / easing = the latest size of the deviation against the previous month of the same episode.
Timeline months are data cut-offs ("data through M"); Stage 3 resolution-time and satisfaction rows measure
their own latest mature month, which can lag the cut-off.

The history is reconstructed with today's version of the data, so later corrections are included; it is not
a record of what was flagged at the time. Repeat-location and ZIP signals have no history (17 days of data).
The result is saved as a new file per data version and never overwrites an existing one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from intelligence import citydata as cd
from intelligence import early_warning as ew

FIRST_MONTH = '2025-01'
OUT_DIR = cd.PROJECT_ROOT / 'intelligence/early_warning_outputs'
SCHEMA = '1.0'
# Stage 3 metric behind each signal type (used for "not assessable" months)
TYPE_METRIC = {'DEMAND_RISE': 'request_volume', 'DEMAND_DROP': 'request_volume', 'DEMAND_DRIFT': 'request_volume',
               'RESOLUTION_DELAY': 'resolution_time', 'SATISFACTION_DECLINE': 'resolution_satisfaction',
               'SATISFACTION_IMPROVEMENT': 'resolution_satisfaction', 'CALL_CENTRE_DECLINE': 'customer_satisfaction',
               'CALL_CENTRE_IMPROVEMENT': 'customer_satisfaction', 'OPEN_WORKLOAD_GROWTH': 'open_workload',
               'OPEN_WORKLOAD_EASING': 'open_workload'}
NO_HISTORY_TYPES = ('REPEAT_LOCATION', 'LOCAL_CONCENTRATION', 'COMBINED')
STATUS_LABELS = {'new': 'New', 'recurring': 'Recurring', 'persistent': 'Persistent', 'continuing': 'Continuing',
                 'resolved': 'Resolved', 'no_history': 'No history available'}


def signal_key(signal_type, service, area):
    return f'{signal_type}|{service or ""}|{area or ""}'


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def data_version(city):
    """Hash of the monthly data files and the Stage 3 / early-warning code the history depends on."""
    paths = [Path(city.root / city.config['sources'][k]) for k in ('monthly_flow', 'monthly_service',
                                                                   'monthly_satisfaction')]
    paths += [city.root / 'processed/customer_satisfaction/customer_satisfaction_monthly_aggregate.csv']
    paths += [cd.PROJECT_ROOT / f'ml/{m}.py' for m in ('monitoring_metrics', 'trend_detection', 'anomaly_detection')]
    paths += [cd.PROJECT_ROOT / 'intelligence/early_warning.py', Path(__file__)]
    digest = hashlib.sha256()
    for p in paths:
        if p.exists():
            digest.update(p.name.encode() + _sha(p).encode())
    return digest.hexdigest()[:16]


@contextmanager
def stage3_as_of(cutoff_ym):
    """Let the unmodified Stage 3 scans see only months up to cutoff_ym (in memory; files are only read).
    Stage 3's text helper fails on some short histories; its text is not used here, so failures there are
    tolerated. Classification is untouched."""
    import pandas as pd
    from ml import anomaly_detection as ad
    from ml import monitoring_metrics as mm
    from ml import trend_detection as td
    original_load, original_td, original_ad = mm.load_frame, td.describe, ad.describe
    cutoff = pd.Timestamp(cutoff_ym + '-01')

    def load_until(spec):
        frame = original_load(spec)
        return frame.loc[frame['_month'] <= cutoff]

    def safe_describe(spec, row):
        try:
            return original_td(spec, row)
        except (TypeError, ValueError, KeyError):
            return None
    mm.load_frame, td.describe, ad.describe = load_until, safe_describe, safe_describe
    try:
        yield td, ad
    finally:
        mm.load_frame, td.describe, ad.describe = original_load, original_td, original_ad


def _value(signal):
    v = signal['magnitude'].get('value')
    return None if v is None else round(float(v), 2)


def _scan_month(city, month, meanings):
    with stage3_as_of(month) as (td, ad):
        trend_rows, anomaly_rows = td.scan()['rows'], ad.scan()['rows']
    signals = ew._stage3_signals(trend_rows, anomaly_rows, '', meanings) + ew._workload_signals(city, month)
    flagged = {signal_key(s['type'], s['service'], s['area']):
               {'state': 'flagged', 'classification': (s.get('stage3') or {}).get('classification', s['type'].lower()),
                'value': _value(s), 'magnitude': s['magnitude']['text']} for s in signals}
    assessable = {}
    for r in trend_rows + anomaly_rows:
        service, area = cd.parse_group(r['group_id'])
        ok = r['classification'] not in ('insufficient_history', 'small_sample')
        key = (r['metric'], service, area)
        assessable[key] = assessable.get(key, False) or ok
    return flagged, assessable


def build_history(city_id=None, first_month=FIRST_MONTH, now=None):
    city = cd.load_city(city_id)
    meanings = ew.stage3_meanings()
    months = [m for m in city.complete_months if m >= first_month]
    per_month = {}
    for m in months:
        per_month[m] = _scan_month(city, m, meanings)
    keys = set()
    for flagged, _ in per_month.values():
        keys.update(flagged)
    current = ew.build_report(city_id)
    for s in current['signals']:
        if s['type'] not in NO_HISTORY_TYPES:
            keys.add(signal_key(s['type'], s['service'], s['area']))
    series = {}
    first_flow_month = city.complete_months[6] if len(city.complete_months) > 6 else None
    for key in sorted(keys):
        signal_type, service, area = key.split('|')
        service, area = service or None, area or None
        metric = TYPE_METRIC.get(signal_type)
        timeline = []
        for m in months:
            flagged, assessable = per_month[m]
            if key in flagged:
                timeline.append({'month': m, **flagged[key]})
                continue
            if metric == 'open_workload':
                ok = first_flow_month is not None and m >= first_flow_month
            else:
                ok = assessable.get((metric, service, area), False)
            timeline.append({'month': m, 'state': 'normal' if ok else 'not_assessable'})
        series[key] = timeline
    return {
        'schema_version': SCHEMA, 'feature': 'early_warning_history', 'city': city.city_id,
        'generated_at_utc': (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
        'data_version': data_version(city), 'months': months,
        'method': ('Stage 3 trend and anomaly scans (ml/, unchanged) re-run in memory with data up to each month; '
                   'open-workload rule applied to the flow data up to each month.'),
        'caveat': ('Reconstructed with the current version of the data, so later corrections are included. It is not '
                   'a record of what was flagged at the time.'),
        'series': series,
    }


def episodes(timeline):
    out, current = [], None
    for point in timeline:
        if point['state'] == 'flagged':
            if current is None:
                current = {'start': point['month'], 'end': point['month'], 'months': 1, 'peak': point.get('value'),
                           'peak_text': point.get('magnitude'), 'classifications': [point.get('classification')]}
            else:
                current['end'], current['months'] = point['month'], current['months'] + 1
                current['classifications'].append(point.get('classification'))
                v = point.get('value')
                if v is not None and (current['peak'] is None or abs(v) > abs(current['peak'])):
                    current['peak'], current['peak_text'] = v, point.get('magnitude')
        elif current is not None:
            out.append(current)
            current = None
    if current is not None:
        current['ongoing'] = True
        out.append(current)
    return out


def status(timeline):
    """Lifecycle label for the latest month of a timeline."""
    if not timeline:
        return {'status': 'no_history', 'label': STATUS_LABELS['no_history']}
    eps = episodes(timeline)
    last = timeline[-1]
    if last['state'] != 'flagged':
        if len(timeline) > 1 and timeline[-2]['state'] == 'flagged':
            return {'status': 'resolved', 'label': STATUS_LABELS['resolved'], 'episodes': eps}
        return {'status': 'not_flagged', 'label': 'Not flagged now', 'episodes': eps}
    current = eps[-1]
    earlier = eps[:-1]
    if current['months'] >= 3:
        label = 'persistent'
    elif earlier:
        label = 'recurring'
    else:
        label = 'new'
    out = {'status': label, 'label': STATUS_LABELS[label], 'episodes': eps, 'current_episode': current,
           'previous_episodes': earlier, 'has_previous': bool(earlier), 'months_flagged_now': current['months']}
    values = [p.get('value') for p in timeline[-2:] if p['state'] == 'flagged' and p.get('value') is not None]
    if len(values) == 2 and current['months'] >= 2:
        # size of the deviation against the previous month of the same episode (not a judgement of good or bad)
        out['direction'] = ('strengthening' if abs(values[1]) > abs(values[0]) else
                            'easing' if abs(values[1]) < abs(values[0]) else 'unchanged')
    return out


def history_path(version):
    return OUT_DIR / f'history_{version}.json'


def load_or_build(city_id=None, build=False):
    """The saved history for the current data version; built and saved (as a new file) when asked."""
    city = cd.load_city(city_id)
    path = history_path(data_version(city))
    if path.exists():
        with path.open(encoding='utf-8') as stream:
            return json.load(stream), path, False
    if not build:
        return None, path, False
    history = build_history(city_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:          # 'x': never overwrite
        json.dump(history, stream, indent=1)
    return history, path, True


def stale_versions(city_id=None):
    city = cd.load_city(city_id)
    current = history_path(data_version(city)).name
    return sorted(p.name for p in OUT_DIR.glob('history_*.json') if p.name != current) if OUT_DIR.exists() else []


def coverage(service, area):
    """The latest Phase 5 decision for the scope and its actions in the tracker (read-only)."""
    _, report = cd.latest_phase5()
    decision = None
    for d in (report or {}).get('decisions', []):
        scope = d.get('scope') or {}
        if (scope.get('complaint_type') or None) == service and (scope.get('borough_analysis') or None) == area:
            decision = d
    if decision is None:
        return {'decision': None, 'actions': [], 'run_id': (report or {}).get('run_id')}
    actions = cd.tracker_rows('SELECT action_id, final_title, review_status, implementation_status, risk_level, '
                              'priority_band FROM v_action_dashboard WHERE decision_id = ? ORDER BY global_rank',
                              (decision.get('decision_id'),))
    return {'decision': {k: decision.get(k) for k in ('decision_id', 'decision', 'risk_level', 'problem_id',
                                                       'verified_summary')},
            'actions': actions, 'run_id': report.get('run_id')}


def attach(report, history):
    """Add history status to every signal of an Early Warning report (in place) and return it."""
    for s in report['signals']:
        if s['type'] in NO_HISTORY_TYPES:
            s['history'] = {'status': 'no_history', 'label': STATUS_LABELS['no_history'],
                            'reason': ('Based on 17 days of request-level data; there is no earlier request-level data.'
                                       if s['type'] != 'COMBINED' else 'See the component signals.')}
            continue
        timeline = (history or {}).get('series', {}).get(signal_key(s['type'], s['service'], s['area']))
        if not timeline:
            s['history'] = {'status': 'no_history', 'label': 'History not built' if history is None
                            else STATUS_LABELS['no_history']}
            continue
        s['history'] = {**status(timeline), 'timeline': timeline}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description='Build the Early Warning signal history (new file per data version).')
    parser.parse_args(argv)
    history, path, created = load_or_build(build=True)
    flagged = sum(1 for t in history['series'].values() if any(p['state'] == 'flagged' for p in t))
    print(f'{"Built" if created else "Already up to date"}: {path} · {len(history["months"])} months · '
          f'{flagged} signals with at least one flagged month')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
