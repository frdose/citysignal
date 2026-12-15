"""Phase 5b: deterministic Action Agent.

Reads a published Phase 5 decisions.json and turns each decision into specific,
evidence-backed proposed actions for human review. It never re-runs the Decision
Agent, never upgrades a decision, risk level or evidence gate, and never executes
anything: every action is created as PENDING_REVIEW with execution not configured.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import logging
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

# Reused, unmodified, from the completed Decision Agent.
from decision_agent.decision_agent import (
    OUTCOMES,
    ContractError,
    atomic_json,
    read_json,
    unique_index,
    utc_time,
    within,
)

from action_agent import action_detail as ad

try:  # Project-wide scope (agency for each core complaint type).
    from config.project_scope import CORE_SERVICES
except ImportError:  # pragma: no cover - only when run outside CitySignalAA
    CORE_SERVICES = []

LOG = logging.getLogger(__name__)

SCHEMA_VERSION = '1.0'
PHASE = '5b'
NOT_CONFIGURED = {'status': 'not_configured', 'enabled': False, 'action': None}
RISKS = ('HIGH', 'MEDIUM', 'LOW', 'UNASSESSED')
QUALITIES = ('sufficient_for_review', 'historical_only', 'insufficient')
CATEGORIES = ('ESCALATION', 'INVESTIGATION', 'ACCOUNTABILITY', 'MONITORING',
              'DATA_REFRESH', 'DATA_INTEGRITY', 'DECISION_REQUIRED')
OPERATIONAL_CATEGORIES = {'ESCALATION', 'INVESTIGATION', 'ACCOUNTABILITY'}
REVIEW_STATUS_INITIAL = 'PENDING_REVIEW'

METRIC_LABELS = {
    'request_volume': 'request volume',
    'resolution_time': 'resolution time',
    'resolution_satisfaction': 'resolution satisfaction',
    'customer_satisfaction': 'call-center customer satisfaction',
}
QUALITY_LABELS = {
    'sufficient_for_review': 'sufficient for review',
    'historical_only': 'historical only',
    'insufficient': 'insufficient',
}
AGENCY_BY_COMPLAINT = {complaint: agency for agency, complaint in CORE_SERVICES}
COMPLAINT_BY_AGENCY = {agency: complaint for agency, complaint in CORE_SERVICES}


# ======================================================================
# Configuration
# ======================================================================

REQUIRED_TEMPLATES = ('escalation_brief', 'investigate_demand', 'review_workload', 'plan_capacity',
                      'investigate_delay', 'review_dissatisfaction', 'review_call_center', 'assign_owner',
                      'recheck_kpis', 'monitor_watch', 'refresh_metric', 'refresh_rerun',
                      'data_integrity', 'decision_required')


def _finite_number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value >= 0


def load_config(path):
    """Load and validate the action policy. Invalid policy stops the run."""
    config = read_json(path)
    if not isinstance(config, dict) or config.get('version') != '1.0':
        raise ContractError('Unsupported action configuration version')
    approval = config.get('approval')
    if not isinstance(approval, dict) or not isinstance(approval.get('roles'), dict):
        raise ContractError('Action configuration needs approval roles')
    roles = approval['roles']
    if set(roles) != {'viewer', 'operational_manager', 'strategic_manager'} or \
            not roles['viewer'] < roles['operational_manager'] < roles['strategic_manager']:
        raise ContractError('Approval roles must be viewer < operational_manager < strategic_manager')
    for key in ('high_risk_required_role', 'escalation_required_role', 'default_required_role'):
        if approval.get(key) not in ('operational_manager', 'strategic_manager'):
            raise ContractError('Invalid approval role setting ' + key)
    if roles[approval['high_risk_required_role']] < roles['strategic_manager']:
        raise ContractError('HIGH-risk actions must require strategic_manager approval')
    priority = config.get('priority')
    if not isinstance(priority, dict):
        raise ContractError('Missing priority policy')
    expected = {'decision_points': set(OUTCOMES) | {'NONE'}, 'risk_points': set(RISKS),
                'quality_points': set(QUALITIES), 'category_points': set(CATEGORIES)}
    for key, keys in expected.items():
        table = priority.get(key)
        if not isinstance(table, dict) or set(table) != keys or not all(_finite_number(v) for v in table.values()):
            raise ContractError('Invalid priority table ' + key)
    bands = priority.get('bands')
    if not isinstance(bands, dict) or set(bands) != {'P1', 'P2', 'P3', 'P4'} or \
            not bands['P1'] > bands['P2'] > bands['P3'] > bands['P4'] >= 0:
        raise ContractError('Priority bands must be strictly decreasing P1 > P2 > P3 > P4')
    if not _finite_number(priority.get('signal_score_cap')):
        raise ContractError('Invalid signal_score_cap')
    for key, keys in (('due_days', set(bands)), ('review_sla_days', set(bands)),
                      ('recheck_days', set(OUTCOMES) | {'NONE'})):
        table = config.get(key)
        if not isinstance(table, dict) or set(table) != keys or \
                not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in table.values()):
            raise ContractError('Invalid day table ' + key)
    if not isinstance(config.get('decision_age_warning_days'), int) or config['decision_age_warning_days'] <= 0:
        raise ContractError('Invalid decision_age_warning_days')
    if not isinstance(config.get('minimum_survey_responses'), int) or config['minimum_survey_responses'] < 30:
        raise ContractError('minimum_survey_responses cannot be below the project guardrail of 30')
    if not isinstance(config.get('service_checks'), dict) or \
            not all(isinstance(v, str) for v in config['service_checks'].values()):
        raise ContractError('Invalid service_checks')
    templates = config.get('templates')
    if not isinstance(templates, dict) or not set(REQUIRED_TEMPLATES) <= set(templates):
        raise ContractError('Missing action templates')
    for name, template in templates.items():
        if not isinstance(template, dict) or template.get('category') not in CATEGORIES or \
                not all(isinstance(template.get(k), str) and template[k].strip()
                        for k in ('title', 'description', 'addresses', 'success_measure')):
            raise ContractError('Invalid template ' + name)
    return config


# ======================================================================
# Phase 5 input contract
# ======================================================================

def validate_phase5(report, allow_partial=False):
    """Structural check of a published Decision Agent report."""
    if not isinstance(report, dict) or report.get('phase') != 5 or report.get('schema_version') != '1.0':
        raise ContractError('Expected Phase 5 schema 1.0')
    if report.get('status') not in ('completed', 'partial'):
        raise ContractError('Unpublished/failed Phase 5 report')
    if report['status'] != 'completed' and not allow_partial:
        raise ContractError('Partial Phase 5 requires --allow-partial-input')
    if report['status'] == 'completed':
        acceptance = report.get('acceptance')
        if not isinstance(acceptance, dict) or acceptance.get('status') != 'pass':
            raise ContractError('Completed Phase 5 report did not pass its acceptance checks')
    if not isinstance(report.get('run_id'), str) or not report['run_id']:
        raise ContractError('Missing Phase 5 run ID')
    utc_time(report.get('generated_at_utc'))
    if report.get('execution') != NOT_CONFIGURED:
        raise ContractError('Phase 5 report must keep action execution unconfigured')
    snapshot = report.get('input_snapshot')
    if not isinstance(snapshot, dict):
        raise ContractError('Missing Phase 5 input snapshot')
    evidence = unique_index(snapshot.get('evidence'), 'evidence_id')
    problems = unique_index(snapshot.get('problems'), 'problem_id')
    decisions = report.get('decisions')
    if not isinstance(decisions, list):
        raise ContractError('Phase 5 decisions must be a list')
    seen = set()
    for record in decisions:
        if not isinstance(record, dict):
            raise ContractError('Invalid decision record')
        pid = record.get('problem_id')
        if pid not in problems:
            raise ContractError('Decision refers to an unknown problem: ' + str(pid))
        if pid in seen:
            raise ContractError('Duplicate decision for problem ' + pid)
        seen.add(pid)
        if record.get('group_id') != problems[pid].get('group_id') or record.get('scope') != problems[pid].get('scope'):
            raise ContractError('Decision scope disagrees with its problem: ' + pid)
        assessment = record.get('assessment')
        if not isinstance(assessment, dict) or assessment.get('risk_level') not in RISKS or \
                assessment.get('quality') not in QUALITIES:
            raise ContractError('Invalid assessment for ' + pid)
        allowed = assessment.get('allowed_decisions')
        if not isinstance(allowed, list) or not allowed or not set(allowed) <= set(OUTCOMES):
            raise ContractError('Invalid allowed decisions for ' + pid)
        if record.get('execution') != NOT_CONFIGURED:
            raise ContractError('Decision execution must remain unconfigured: ' + pid)
        refs = record.get('evidence_ids')
        if not isinstance(refs, list) or any(e not in evidence for e in refs):
            raise ContractError('Decision cites unknown evidence: ' + pid)
        if 'decision' in record:
            if record['decision'] not in OUTCOMES or record['decision'] not in allowed:
                raise ContractError('Decision is not permitted by its own assessment: ' + pid)
            if record.get('agent_status') != 'completed':
                raise ContractError('A recorded decision must come from a completed agent run: ' + pid)
            if record.get('risk_level') != assessment['risk_level']:
                raise ContractError('Decision risk disagrees with its assessment: ' + pid)
            if not isinstance(record.get('decision_id'), str) or not record['decision_id']:
                raise ContractError('Missing decision_id: ' + pid)
        elif record.get('agent_status') not in ('not_run', 'failed'):
            raise ContractError('Record without a decision must be marked not_run or failed: ' + pid)
    return report


def select_phase5(root, explicit=None, allow_partial=False):
    """Newest structurally valid Phase 5 report (by its own metadata), read once and hashed."""
    warnings = []
    candidates = [Path(explicit)] if explicit else list(Path(root).glob('*/decisions.json'))
    valid = []
    for path in candidates:
        try:
            raw = path.read_bytes()
            report = json.loads(raw.decode('utf-8-sig'),
                                parse_constant=lambda v: (_ for _ in ()).throw(ContractError(v)))
            validate_phase5(report, allow_partial)
            valid.append((utc_time(report['generated_at_utc']), str(path), path.resolve(), report,
                          hashlib.sha256(raw).hexdigest()))
        except (OSError, ValueError, TypeError, KeyError) as error:
            if explicit:
                raise ContractError(f'Invalid explicit Phase 5 input: {error}') from error
            warnings.append(f'Skipped {path}: {error}')
    if not valid:
        raise ContractError('No valid Phase 5 report. Run the Decision Agent first; it will not be run automatically.')
    _, _, path, report, digest = max(valid, key=lambda item: (item[0], item[1]))
    return path, report, digest, warnings


# ======================================================================
# Evidence facts (numbers quoted in action text)
# ======================================================================

def _parse_list(value):
    """Phase 4 stores lists as JSON strings; return finite floats or []."""
    if value in (None, ''):
        return []
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return []
    items = parsed if isinstance(parsed, list) else [parsed]
    out = []
    for item in items:
        try:
            number = float(item)
        except (TypeError, ValueError):
            return []
        if not math.isfinite(number):
            return []
        out.append(number)
    return out


def _number(value):
    values = _parse_list(value)
    return values[0] if len(values) == 1 else None


def _month(value):
    return datetime.strptime(str(value)[:7], '%Y-%m').strftime('%b %Y')


def _months_back(latest, count):
    year, month = int(str(latest)[:4]), int(str(latest)[5:7])
    labels = []
    for offset in range(count - 1, -1, -1):
        y, m = divmod((year * 12 + month - 1) - offset, 12)
        labels.append(date(y, m + 1, 1).strftime('%b %Y'))
    return labels


def _fmt(number, decimals=0):
    if decimals == 0:
        return f'{number:,.0f}'
    return f'{number:,.{decimals}f}'


def _join(items):
    items = [str(i) for i in items]
    if len(items) <= 1:
        return ''.join(items)
    return ', '.join(items[:-1]) + ' and ' + items[-1]


def _range_pct(values):
    low, high = min(values), max(values)
    return f'{low:.1f}%' if low == high else f'{low:.1f}% to {high:.1f}%'


def _deviation_phrase(values):
    if min(values) > 0:
        return f'{_range_pct(values)} above the expected level'
    if max(values) < 0:
        return f'{_range_pct([abs(v) for v in values])} below the expected level'
    return f'{_range_pct(values)} relative to the expected level'


def signal_detail(signal, evidence):
    """Observed numbers for a signal, month by month, from its primary ML evidence."""
    return ' '.join(ad.signal_view(signal, evidence)['observed'])


def _legacy_signal_detail(signal, evidence):
    """Previous one-sentence summary (kept for reference; no longer used)."""
    primary = [evidence[i] for i in signal['evidence_ids']
               if i in evidence and evidence[i]['kind'] in ('ml_trend', 'ml_anomaly', 'derived_forecast_comparison')]
    metric = signal['metric']
    for entry in primary:
        value = entry['value']
        if entry['kind'] == 'derived_forecast_comparison' and isinstance(value, list) and value:
            try:
                periods = [_month(row['period']) for row in value]
                changes = [float(row['predicted_change_pct']) for row in value]
                last_year = [float(row['previous_year_actual']) for row in value]
            except (KeyError, TypeError, ValueError):
                continue
            return (f'The saved forecast puts demand for {periods[0]} to {periods[-1]} about '
                    f'{_range_pct(changes)} above the same months last year '
                    f'({_join(_fmt(x) for x in last_year)} requests last year).')
        if not isinstance(value, dict) or not value.get('latest_month'):
            continue
        latest = value['latest_month']
        if metric == 'request_volume':
            counts = _parse_list(value.get('recent_counts')) or _parse_list(value.get('recent_values'))
            deviations = _parse_list(value.get('recent_deviation_pct'))
            if counts:
                months = _months_back(latest, len(counts))
                text = f'Requests were {_join(_fmt(c) for c in counts)} from {months[0]} to {months[-1]}'
                if deviations:
                    text += ', ' + _deviation_phrase(deviations)
                excess = _number(value.get('excess_vs_expected_last_3_months'))
                if excess is not None:
                    text += f' (about {_fmt(excess)} more requests than expected over the period)'
                return text + '.'
        if metric == 'resolution_time':
            hours = _parse_list(value.get('recent_values'))
            deviations = _parse_list(value.get('recent_deviation_pct'))
            if hours:
                months = _months_back(latest, len(hours))
                text = (f'Average resolution time was {_join(_fmt(h, 1) for h in hours)} hours from '
                        f'{months[0]} to {months[-1]}')
                if deviations:
                    text += ', ' + _deviation_phrase(deviations)
                return text + '.'
        if metric in ('resolution_satisfaction', 'customer_satisfaction'):
            rates = _parse_list(value.get('recent_satisfied_pct'))
            responses = _parse_list(value.get('recent_responses')) or _parse_list(value.get('latest_responses'))
            baseline = _number(value.get('baseline_satisfied_pct'))
            if rates:
                months = _months_back(latest, len(rates))
                text = (f'Satisfied respondents were {_join(f"{r:.1f}%" for r in rates)} from '
                        f'{months[0]} to {months[-1]}')
                if baseline is not None:
                    text += f' against a baseline of {baseline:.1f}%'
                if responses:
                    text += f', from {_join(_fmt(r) for r in responses)} responses'
                return text + '.'
            scores = _parse_list(value.get('recent_scores'))
            if scores:
                return f'Recent satisfaction scores were {_join(_fmt(s, 2) for s in scores)} through {_month(latest)}.'
    label = METRIC_LABELS.get(metric, metric)
    return (f'The {label} signal is classified as {signal["classification"].replace("_", " ")} '
            f'through {_month(signal["period"])}; numeric detail is not available in the evidence snapshot.')


def _summary_rows(entry):
    value = entry.get('value') if isinstance(entry, dict) else None
    rows = value.get('summary') if isinstance(value, dict) else None
    return rows if isinstance(rows, list) else []


def workload_detail(entries):
    """Month-end open requests and whether they are rising."""
    for entry in entries:
        if entry['kind'] != 'open_workload':
            continue
        points = []
        for row in _summary_rows(entry):
            try:
                points.append((_month(row['month']), float(row['open_backlog_month_end'])))
            except (KeyError, TypeError, ValueError):
                continue
        if len(points) >= 2:
            text = 'Month-end open requests were ' + _join(f'{_fmt(v)} ({m})' for m, v in points) + '.'
            return text, points[-1][1] > points[0][1]
    return None, False


def resolution_hours_detail(entries):
    for entry in entries:
        if entry['kind'] != 'operational':
            continue
        points = []
        for row in _summary_rows(entry):
            try:
                points.append((_month(row['month']), float(row['avg_resolution_hours']),
                               float(row['service_requests'])))
            except (KeyError, TypeError, ValueError):
                continue
        if points:
            return ('Current position: ' + '; '.join(f'{m}: {_fmt(r)} requests, {_fmt(h, 1)} average resolution hours'
                                                     for m, h, r in points) + '.')
    return ''


def survey_caution(entries, minimum):
    for entry in entries:
        if entry['kind'] != 'resolution_experience':
            continue
        small = []
        for row in _summary_rows(entry):
            try:
                responses = float(row['survey_responses'])
            except (KeyError, TypeError, ValueError):
                continue
            if responses < minimum:
                small.append(f'{_fmt(responses)} in {_month(row["month"])}')
        if small:
            return (f'Survey responses for this scope were below {minimum} ({_join(small)}); '
                    'satisfaction for those months is not reliable on its own.')
    return None


# ======================================================================
# Scope labels
# ======================================================================

def describe_scope(scope):
    complaint = scope.get('complaint_type')
    borough = scope.get('borough_analysis')
    agency = scope.get('agency') or (AGENCY_BY_COMPLAINT.get(complaint) if complaint else None)
    if complaint:
        label = (agency + ' ' if agency else '') + complaint.title()
        label += ' in ' + borough.title() if borough else ' citywide'
    elif agency:
        label = agency + ' (all core complaint types' + (' in ' + borough.title() if borough else '') + ')'
    elif borough:
        label = 'All core services in ' + borough.title()
    else:
        label = 'Citywide (all core services)'
    service_key = complaint or (COMPLAINT_BY_AGENCY.get(agency) if agency and not complaint else None)
    return {'label': label, 'agency': agency, 'complaint_type': complaint, 'borough': borough,
            'service_key': service_key}


class _Fields(dict):
    def __missing__(self, key):
        raise ContractError('Template placeholder has no value: ' + key)


def _render(template, fields):
    return {k: ' '.join(template[k].format_map(_Fields(fields)).split())
            for k in ('title', 'description', 'addresses', 'success_measure')}


# ======================================================================
# Planning
# ======================================================================

def _iso(day):
    return day.isoformat()


def _rank(roles, role):
    return roles[role]


def required_role(category, risk, decision_role, approval):
    """Never looser than the Decision Agent's review role; HIGH and escalations need strategic approval."""
    roles = approval['roles']
    candidates = [approval['default_required_role']]
    if decision_role in ('operational_manager', 'strategic_manager'):
        candidates.append(decision_role)
    if risk == 'HIGH':
        candidates.append(approval['high_risk_required_role'])
    if category == 'ESCALATION':
        candidates.append(approval['escalation_required_role'])
    return max(candidates, key=lambda r: _rank(roles, r))


def priority_for(category, decision, risk, quality, signal_score, config):
    policy = config['priority']
    components = [
        {'rule': 'decision:' + decision, 'points': policy['decision_points'][decision]},
        {'rule': 'risk:' + risk, 'points': policy['risk_points'][risk]},
        {'rule': 'quality:' + quality, 'points': policy['quality_points'][quality]},
        {'rule': 'category:' + category, 'points': policy['category_points'][category]},
    ]
    if isinstance(signal_score, (int, float)) and not isinstance(signal_score, bool) and signal_score > 0:
        components.append({'rule': 'signal_score', 'points': min(float(signal_score), policy['signal_score_cap'])})
    score = round(sum(c['points'] for c in components), 2)
    band = next(name for name in ('P1', 'P2', 'P3', 'P4') if score >= policy['bands'][name])
    return score, band, components


def _decision_key(phase5_run_id, problem_id):
    return 'dk_' + hashlib.sha256((phase5_run_id + '|' + problem_id).encode()).hexdigest()[:16]


def _action_id(decision_key, action_key):
    return 'a_' + hashlib.sha256((decision_key + '|' + action_key).encode()).hexdigest()[:16]


def plan_decision(record, report, config, as_of):
    """Proposed actions for one decision record. Never upgrades the decision or its gates."""
    snapshot = report['input_snapshot']
    evidence = {e['evidence_id']: e for e in snapshot['evidence']}
    problem = next(p for p in snapshot['problems'] if p['problem_id'] == record['problem_id'])
    case_entries = [evidence[i] for i in problem.get('evidence_ids', []) if i in evidence]
    assessment = record['assessment']
    decision = record.get('decision') or 'NONE'
    risk = assessment['risk_level']
    quality = assessment['quality']
    scope = describe_scope(record['scope'])
    case = ad.build_case(record, report, config['minimum_survey_responses'], AGENCY_BY_COMPLAINT)
    signals = record.get('signals') or problem.get('signals') or []
    views = case['views']
    policy = report.get('policy', {}).get('configuration', {})
    max_age = {m: policy.get('max_observation_age_days_by_metric', {}).get(m, policy.get('max_observation_age_days', 90))
               for m in METRIC_LABELS}
    metric_names = list(dict.fromkeys(METRIC_LABELS.get(s['metric'], s['metric']) for s in signals))
    today = as_of.date()
    recheck = today + timedelta(days=config['recheck_days'][decision])
    cited = list(record.get('evidence_ids') or [])
    signal_list = _join(f'{METRIC_LABELS.get(s["metric"], s["metric"])} ({s["classification"].replace("_", " ")} '
                        f'through {_month(s["period"])})' for s in signals) or 'the detected signals'

    limitations = list(assessment.get('limitations', []))
    caution = survey_caution(case_entries, config['minimum_survey_responses'])
    if caution:
        limitations.append(caution)
    decision_age = (today - utc_time(report['generated_at_utc']).date()).days
    if decision_age > config['decision_age_warning_days']:
        limitations.append(f'The Phase 5 decision was {decision_age} days old when these actions were planned; '
                           'confirm it is still current before approval.')
    if record.get('agent_reasoning'):
        limitations.append('Decision Agent reasoning is unverified model output; rely on the cited evidence.')
    limitations = list(dict.fromkeys(limitations))

    workload_text, workload_rising = workload_detail(case_entries)
    base_fields = {
        'scope_label': scope['label'], 'signal_list': signal_list,
        'metric_list': _join(metric_names) or 'the affected KPIs',
        'cited_refs': ', '.join(cited) or 'none recorded',
        'recheck_date': _iso(recheck),
        'agency_phrase': (' in ' + scope['agency']) if scope['agency'] else '',
        'baseline_detail': resolution_hours_detail(case_entries),
        'service_check': config['service_checks'].get(scope['service_key'] or '', ''),
        'agent_status': record.get('agent_status', 'unknown'),
        'workload_detail': workload_text or '',
        'subject': case['scope']['subject'], 'subject_cap': case['scope']['subject_cap'],
        'recheck_label': ad.date_label(_iso(recheck)),
        'forecast_window': next((v.get('window') for v in views if v.get('window')), 'the forecast months'),
        'pattern_title': 'the change',
    }

    plans = []  # (template_id, action_key, signal or None, extra fields, evidence ids)

    def add(template_id, key, signal=None, extra=None, refs=None):
        plans.append((template_id, key, signal, extra or {}, refs if refs is not None else cited))

    def signal_fields(signal):
        view = views[signals.index(signal)]
        return {'signal_detail': ' '.join(view['observed']), 'pattern_title': view['pattern_title'] or 'the change',
                'classification_label': signal['classification'].replace('_', ' '),
                'period': _month(signal['period']),
                'metric_label': METRIC_LABELS.get(signal['metric'], signal['metric'])}

    def investigation_for(signal):
        metric, classification = signal['metric'], signal['classification']
        refs = list(dict.fromkeys(signal['evidence_ids']))
        if metric == 'request_volume' and classification == 'forecast_demand_pressure':
            add('plan_capacity', 'signal:' + metric + ':' + classification, signal, signal_fields(signal), refs)
        elif metric == 'request_volume':
            add('investigate_demand', 'signal:' + metric + ':' + classification, signal, signal_fields(signal), refs)
            if workload_text and workload_rising:
                workload_refs = [e['evidence_id'] for e in case_entries if e['kind'] == 'open_workload']
                add('review_workload', 'workload', signal, signal_fields(signal), workload_refs)
        elif metric == 'resolution_time':
            add('investigate_delay', 'signal:' + metric + ':' + classification, signal, signal_fields(signal), refs)
        elif metric == 'resolution_satisfaction':
            add('review_dissatisfaction', 'signal:' + metric + ':' + classification, signal,
                signal_fields(signal), refs)
        elif metric == 'customer_satisfaction' and not record['scope']:
            add('review_call_center', 'signal:' + metric + ':' + classification, signal, signal_fields(signal), refs)

    if decision == 'ESCALATE_FOR_REVIEW':
        add('escalation_brief', 'escalation')
        for signal in signals:
            investigation_for(signal)
        add('assign_owner', 'owner')
        add('recheck_kpis', 'recheck')
    elif decision == 'INVESTIGATE':
        for signal in signals:
            investigation_for(signal)
        add('assign_owner', 'owner')
        add('recheck_kpis', 'recheck')
    elif decision == 'MONITOR':
        first = signals[0] if signals else None
        details = ' '.join(signal_detail(s, evidence) for s in signals)
        fields = {'signal_detail': details}
        if first:
            fields.update({k: v for k, v in signal_fields(first).items() if k != 'signal_detail'})
        add('monitor_watch', 'watch', first, fields)
    elif decision == 'REFRESH_EVIDENCE':
        for stale in assessment.get('stale_signals', []):
            if stale.get('metric') == 'forecast':
                stale_text = (f'The saved forecast horizon ended in {_month(stale["period"])} '
                              f'({stale.get("reason", "expired")}).')
                label = 'forecast'
            else:
                label = METRIC_LABELS.get(stale['metric'], stale['metric'])
                stale_text = (f'The {label} signal was last observed for {_month(stale["period"])}, '
                              f'{stale.get("age_days", "unknown")} days before the decision, beyond the '
                              f'{max_age.get(stale["metric"], 90)}-day freshness limit.')
            refs = [i for s in signals if s['metric'] == stale.get('metric') for i in s['evidence_ids']]
            add('refresh_metric', 'refresh:' + str(stale.get('metric')) + ':' + str(stale.get('period')), None,
                {'stale_detail': stale_text, 'metric_label': label}, list(dict.fromkeys(refs)) or cited)
        note = ''
        if risk == 'HIGH':
            note = ('The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on '
                    'historical evidence; escalation can only follow a current decision.')
        add('refresh_rerun', 'rerun', None, {'high_risk_note': note})
    elif decision == 'REVIEW_EVIDENCE':
        add('data_integrity', 'integrity', None,
            {'blocking_list': '; '.join(assessment.get('blocking_reasons', [])) or 'reasons not recorded'})
    else:  # No completed agent decision: never propose operational actions.
        reasons = assessment.get('blocking_reasons', [])
        add('decision_required', 'decision_required', None,
            {'blocking_note': ('The assessment also reports: ' + '; '.join(reasons) + '. ') if reasons else ''},
            list(record.get('evidence_ids') or []))

    decision_key = _decision_key(report['run_id'], record['problem_id'])
    actions = []
    for sequence, (template_id, key, signal, extra, refs) in enumerate(plans, 1):
        template = config['templates'][template_id]
        category = template['category']
        score, band, components = priority_for(category, decision, risk, quality,
                                               assessment.get('signal_score'), config)
        due = today + timedelta(days=config['due_days'][band])
        review_due = today + timedelta(days=config['review_sla_days'][band])
        fields = {**base_fields, 'classification_label': '', 'period': '', 'metric_label': '',
                  'signal_detail': '', 'stale_detail': '', 'high_risk_note': '', 'blocking_list': '',
                  'blocking_note': '', **extra, 'due_date': _iso(due), 'review_due_date': _iso(review_due)}
        text = _render(template, fields)
        role = required_role(category, risk, record.get('review_role') or assessment.get('default_review_role'),
                             config['approval'])
        rationale = (f'The Decision Agent recorded {decision if decision != "NONE" else "no decision"} for '
                     f'{scope["label"]} at {risk} risk (evidence rated {QUALITY_LABELS[quality]}). '
                     f'{text["addresses"]}')
        facts = []
        if signal is not None:
            facts.append(signal_detail(signal, evidence))
        elif decision == 'MONITOR':
            facts.extend(signal_detail(s, evidence) for s in signals)
        if template_id == 'review_workload' and workload_text:
            facts.append(workload_text)
        if not facts:
            # Case-level actions (owner, re-check, refresh, escalation) rest on the same observed figures as the
            # decision itself; show them instead of recording no evidence.
            facts.extend(signal_detail(s, evidence) for s in signals)
            if workload_text and decision in ('INVESTIGATE', 'ESCALATE_FOR_REVIEW'):
                facts.append(workload_text)
        actions.append({
            'action_id': _action_id(decision_key, key), 'action_key': key, 'template_id': template_id,
            'phase5_run_id': report['run_id'], 'decision_key': decision_key,
            'decision_id': record.get('decision_id'), 'problem_id': record['problem_id'],
            'group_id': record['group_id'], 'scope': record['scope'], 'scope_label': scope['label'],
            'agency': scope['agency'], 'complaint_type': scope['complaint_type'], 'borough': scope['borough'],
            'decision': decision, 'risk_level': risk, 'quality': quality,
            'decision_review_role': record.get('review_role'), 'agent_status': record.get('agent_status'),
            'review_priority_rank': record.get('review_priority_rank'),
            'category': category, 'sequence': sequence, **text, 'rationale': rationale,
            'signal_metric': signal['metric'] if signal else None,
            'evidence_ids': list(dict.fromkeys(refs)), 'cited_evidence_ids': cited, 'evidence_facts': facts,
            'limitations': limitations,
            'priority_score': score, 'priority_band': band, 'priority_components': components,
            'required_role': role,
            'escalation': {'required': category == 'ESCALATION',
                           'to_role': config['approval']['escalation_required_role'] if category == 'ESCALATION' else None,
                           'reason': text['addresses'] if category == 'ESCALATION' else None},
            'suggested_due_date': _iso(due), 'review_due_date': _iso(review_due), 'recheck_date': _iso(recheck),
            'approval_required': True, 'review_status': REVIEW_STATUS_INITIAL, 'status': None,
            'execution': copy.deepcopy(NOT_CONFIGURED),
        })
        actions[-1]['detail'] = ad.build_detail(case, actions[-1], template_id, config, decision, risk, quality,
                                                assessment, role, max_age, max(decision_age, 0))
    summary = {
        'decision_key': decision_key, 'decision_id': record.get('decision_id'), 'problem_id': record['problem_id'],
        'group_id': record['group_id'], 'scope': record['scope'], 'scope_label': scope['label'],
        'agency': scope['agency'], 'complaint_type': scope['complaint_type'], 'borough': scope['borough'],
        'decision': decision, 'risk_level': risk, 'quality': quality,
        'review_role': record.get('review_role') or assessment.get('default_review_role'),
        'agent_status': record.get('agent_status'), 'signal_score': assessment.get('signal_score'),
        'review_priority_rank': record.get('review_priority_rank'),
        'verified_summary': record.get('verified_summary') or problem.get('verified_explanation', ''),
        'agent_reasoning': (record.get('agent_reasoning') or {}).get('text'),
        'agent_uncertainties': (record.get('agent_reasoning') or {}).get('uncertainties', []),
        'score_components': assessment.get('score_components', []), 'signals': signals,
        'limitations': limitations, 'blocking_reasons': assessment.get('blocking_reasons', []),
        'stale_signals': assessment.get('stale_signals', []),
        'evidence_facts': [signal_detail(s, evidence) for s in signals] + ([workload_text] if workload_text else []),
        'cited_evidence_ids': cited, 'decision_generated_at_utc': report['generated_at_utc'],
        'action_ids': [a['action_id'] for a in actions],
    }
    return summary, actions


def plan_actions(report, config, as_of):
    """Plan every decision; one failing record is reported, not fatal."""
    summaries, actions, errors = [], [], []
    for record in report['decisions']:
        try:
            summary, planned = plan_decision(record, report, config, as_of)
            summaries.append(summary)
            actions.extend(planned)
        except (ContractError, KeyError, TypeError, ValueError) as error:
            LOG.exception('Action planning failed for %s', record.get('problem_id'))
            errors.append({'problem_id': record.get('problem_id'), 'error': str(error)})
    ordered = sorted(actions, key=lambda a: (-a['priority_score'], a['review_priority_rank'] or 10 ** 6,
                                             a['problem_id'], a['sequence']))
    for rank, action in enumerate(ordered, 1):
        action['global_rank'] = rank
    return summaries, ordered, errors


# ======================================================================
# Publishing (files compatible with Power BI: flat CSV with stable columns)
# ======================================================================

ACTION_CSV_FIELDS = [
    'global_rank', 'priority_band', 'priority_score', 'action_id', 'phase5_run_id', 'decision_id', 'problem_id',
    'group_id', 'scope_label', 'agency', 'complaint_type', 'borough', 'decision', 'risk_level', 'quality',
    'category', 'title', 'description', 'rationale', 'success_measure', 'signal_metric', 'evidence_ids',
    'required_role', 'escalation_required', 'escalated_to_role', 'suggested_due_date', 'review_due_date',
    'recheck_date', 'review_status', 'execution_status', 'executive_summary',
]


def flat_action(action):
    return {
        **{k: action.get(k) for k in ACTION_CSV_FIELDS if k in action},
        'evidence_ids': ';'.join(action['evidence_ids']),
        'escalation_required': int(action['escalation']['required']),
        'escalated_to_role': action['escalation']['to_role'] or '',
        'execution_status': action['execution']['status'],
        'executive_summary': (action.get('detail') or {}).get('executive_summary', ''),
    }


def acceptance_checks(report, input_report):
    decisions = {d['problem_id']: d for d in input_report['decisions']}
    actions = report['actions']
    checks = [
        {'requirement': 'Every Phase 5 decision record was planned',
         'pass': len(report['decision_summaries']) == len(decisions) and not report['errors']},
        {'requirement': 'Every action links to a decision in the input report',
         'pass': all(a['problem_id'] in decisions and a['decision_id'] == decisions[a['problem_id']].get('decision_id')
                     for a in actions)},
        {'requirement': 'Decisions, risk levels and evidence gates were preserved',
         'pass': all(a['decision'] == decisions[a['problem_id']].get('decision', 'NONE') and
                     a['risk_level'] == decisions[a['problem_id']]['assessment']['risk_level'] and
                     a['quality'] == decisions[a['problem_id']]['assessment']['quality'] for a in actions)},
        {'requirement': 'Escalation actions only come from ESCALATE_FOR_REVIEW decisions',
         'pass': all(a['decision'] == 'ESCALATE_FOR_REVIEW' for a in actions if a['category'] == 'ESCALATION')},
        {'requirement': 'Operational actions only come from current, sufficient evidence',
         'pass': all(a['quality'] == 'sufficient_for_review' and a['decision'] in ('INVESTIGATE', 'ESCALATE_FOR_REVIEW')
                     for a in actions if a['category'] in OPERATIONAL_CATEGORIES)},
        {'requirement': 'HIGH-risk and escalation actions require strategic_manager approval',
         'pass': all(a['required_role'] == 'strategic_manager'
                     for a in actions if a['risk_level'] == 'HIGH' or a['category'] == 'ESCALATION')},
        {'requirement': 'Every action awaits human review',
         'pass': all(a['review_status'] == REVIEW_STATUS_INITIAL and a['approval_required'] and a['status'] is None
                     for a in actions)},
        {'requirement': 'Action execution remains unconfigured',
         'pass': report['execution'] == NOT_CONFIGURED and all(a['execution'] == NOT_CONFIGURED for a in actions)},
        {'requirement': 'Phase 5 input unchanged during the run',
         'pass': not report['integrity']['changed_during_run']},
    ]
    return {'status': 'pass' if all(c['pass'] for c in checks) else 'pending_or_failed', 'checks': checks,
            'scope': 'Engineering integration checks, not validation of action wording, priorities or outcomes.'}


def publish(report, input_report, destination):
    report['acceptance'] = acceptance_checks(report, input_report)
    atomic_json(destination / 'actions.json', report)
    atomic_json(destination / 'acceptance.json', report['acceptance'])
    with (destination / 'actions.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=ACTION_CSV_FIELDS)
        writer.writeheader()
        for action in report['actions']:
            writer.writerow(flat_action(action))
    queue_fields = ['global_rank', 'priority_band', 'action_id', 'scope_label', 'title', 'decision', 'risk_level',
                    'required_role', 'review_due_date', 'review_status']
    with (destination / 'review_queue.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=queue_fields)
        writer.writeheader()
        for action in report['actions']:
            writer.writerow({k: action[k] for k in queue_fields})
    lines = ['# Phase 5b Action Agent - Proposed Actions', '', f"Run: `{report['run_id']}`", '',
             f"Status: **{report['status']}** | Decisions: **{report['coverage']['decisions']}** | "
             f"Actions: **{report['coverage']['actions']}** | Acceptance: **{report['acceptance']['status']}**", '',
             '**All actions are proposals awaiting manager review, and this report carries out none of them: '
             'no action is executed automatically by the planning step. Once approved, analysis tasks (refresh '
             'evidence, re-run, re-check, watch) can be carried out by the agent; people do everything else.**', '',
             '## Review queue', '', '| Rank | Priority | Scope | Action | Risk | Decision | Approver |',
             '| --- | --- | --- | --- | --- | --- | --- |']
    for a in report['actions']:
        lines.append(f"| {a['global_rank']} | {a['priority_band']} | {a['scope_label']} | {a['title']} | "
                     f"{a['risk_level']} | {a['decision']} | {a['required_role']} |")
    for s in report['decision_summaries']:
        lines += ['', '## ' + s['scope_label'], '',
                  f"Decision: **{s['decision']}** | Risk: **{s['risk_level']}** | "
                  f"Evidence: **{QUALITY_LABELS[s['quality']]}** | Problem: `{s['problem_id']}`", '']
        lines += ['- ' + f for f in s['evidence_facts']]
        for action in (a for a in report['actions'] if a['decision_key'] == s['decision_key']):
            summary = (action.get('detail') or {}).get('executive_summary')
            lines += ['', f"### {action['priority_band']} - {action['title']}", '']
            lines += ([f"**Summary:** {summary}", ''] if summary else [])
            lines += [action['description'], '',
                      f"*Why:* {action['rationale']}", '', f"*Success measure:* {action['success_measure']}", '',
                      f"*Approver:* {action['required_role']} | *Review by:* {action['review_due_date']} | "
                      f"*Evidence:* {', '.join(action['evidence_ids']) or 'none'}"]
        if s['limitations']:
            lines += ['', '**Limitations**', ''] + ['- ' + x for x in s['limitations']]
    if report['errors']:
        lines += ['', '## Planning errors', ''] + ['- ' + json.dumps(e) for e in report['errors']]
    lines += ['', '## Provenance', '', f"Phase 5 input: `{report['input']['path']}`", '',
              f"Phase 5 SHA-256: `{report['input']['sha256']}`", '', f"Config SHA-256: `{report['config']['sha256']}`"]
    (destination / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return report['acceptance']


def build_report(input_path, input_report, digest, config, config_path, as_of, run_id, warnings):
    summaries, actions, errors = plan_actions(input_report, config, as_of)
    config_bytes = Path(config_path).read_bytes()
    return {
        'schema_version': SCHEMA_VERSION, 'phase': PHASE, 'run_id': run_id,
        'generated_at_utc': datetime.now(timezone.utc).isoformat(), 'as_of_utc': as_of.isoformat(),
        'input': {'path': str(input_path), 'sha256': digest, 'phase5_run_id': input_report['run_id'],
                  'phase5_status': input_report['status'], 'phase5_generated_at_utc': input_report['generated_at_utc'],
                  'phase4_run_id': input_report.get('input', {}).get('phase4_run_id')},
        'config': {'path': str(Path(config_path).resolve()), 'sha256': hashlib.sha256(config_bytes).hexdigest()},
        'coverage': {'decisions': len(input_report['decisions']), 'planned_decisions': len(summaries),
                     'actions': len(actions)},
        'warnings': warnings, 'errors': errors, 'decision_summaries': summaries, 'actions': actions,
        'execution': copy.deepcopy(NOT_CONFIGURED),
    }


# ======================================================================
# Command line
# ======================================================================

def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase5-file', type=Path, help='Explicit Phase 5 decisions.json; otherwise newest valid run')
    parser.add_argument('--phase5-dir', type=Path, default=root / 'decision_agent/decision_outputs')
    parser.add_argument('--output-dir', type=Path, default=root / 'action_agent/action_outputs')
    parser.add_argument('--config', type=Path, default=root / 'action_agent/action_config.json')
    from database.importer import default_db_path
    parser.add_argument('--db', type=Path, default=default_db_path(),
                        help='Action tracking SQLite database (created if missing)')
    parser.add_argument('--no-db', action='store_true', help='Write output files only; do not import into the tracker')
    parser.add_argument('--allow-partial-input', action='store_true')
    parser.add_argument('--as-of', help='Planning date (ISO, with timezone) for reproducible due dates; default now')
    args = parser.parse_args(argv)
    output = args.output_dir.resolve()
    protected = [(root / 'ml').resolve(), (root / 'problem_detection').resolve(), args.phase5_dir.resolve(),
                 (root / 'decision_agent').resolve(), (root.parent / 'CitySignal_Data').resolve()]
    if args.phase5_file:
        protected.append(args.phase5_file.resolve().parent)
    if within(output, protected):
        parser.error('Output directory cannot be inside upstream code, reports or data')
    run_id = datetime.now(timezone.utc).strftime('%Y-%m-%d_%H%M%S') + '_phase5b_' + uuid4().hex[:8]
    destination = output / run_id
    destination.mkdir(parents=True)
    handler = logging.FileHandler(destination / 'agent.log')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[handler, logging.StreamHandler()], force=True)
    try:
        as_of = utc_time(args.as_of) if args.as_of else datetime.now(timezone.utc)
        config = load_config(args.config)
        input_path, input_report, digest, warnings = select_phase5(args.phase5_dir, args.phase5_file,
                                                                   args.allow_partial_input)
        for warning in warnings:
            LOG.warning(warning)
        LOG.info('Phase 5b planning actions from %s (%s decisions). Nothing will be executed.',
                 input_path, len(input_report['decisions']))
        report = build_report(input_path, input_report, digest, config, args.config, as_of, run_id, warnings)
        changed = [] if hashlib.sha256(input_path.read_bytes()).hexdigest() == digest else ['phase5_input']
        report['integrity'] = {'changed_during_run': changed}
        full = not report['errors'] and not changed and input_report['status'] == 'completed'
        report['status'] = 'completed' if full else 'partial'
        acceptance = publish(report, input_report, destination)
        if not args.no_db:
            from action_agent.action_store import ActionStore
            imported = ActionStore(args.db).import_action_report(report, destination / 'actions.json')
            LOG.info('Tracking database %s: %s', args.db, imported)
        print('\nPHASE 5b ACTION AGENT')
        print('Status:', report['status'], '| Decisions:', report['coverage']['decisions'],
              '| Actions:', report['coverage']['actions'])
        for action in report['actions']:
            print(f"{action['global_rank']:>3} {action['priority_band']} {action['risk_level']:<10} "
                  f"{action['scope_label']} => {action['title']} [{action['required_role']}]")
        print('Readable report:', destination / 'report.md')
        print('Structured actions:', destination / 'actions.json')
        print('Power BI table:', destination / 'actions.csv')
        if not args.no_db:
            print('Tracking database:', args.db.resolve())
        print('Acceptance:', acceptance['status'], '| Action execution: not configured | Approval: required')
        return 0 if report['status'] == 'completed' and acceptance['status'] == 'pass' else 2
    except Exception:
        logging.exception('Phase 5b run failed')
        atomic_json(destination / 'failure.json', {'run_id': run_id, 'status': 'failed'})
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
