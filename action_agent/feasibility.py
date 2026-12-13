"""Feasibility verification and risk-based approval routing for proposed actions.

For each action proposed by the Action Agent this module answers, from data only:

* Budget     - estimated cost, available budget, remaining budget, shortfall;
* Facilities - required vs available facilities in the action's scope;
* Resources  - required vs available staff time;
* Feasibility- Feasible / Feasible with conditions / Not currently feasible / Insufficient information;
* Alternative- when the budget is insufficient, a cheaper option that addresses the same problem;
* Approval   - automatic approval (strict rules), human approval, or further assessment.

Every value carries a provenance label (see PROVENANCE). Nothing is estimated by this module:
costs are configured effort x a staff-day cost calculated from the budget dataset; when an input
is missing, the result says what is missing and the action is never approved automatically.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

try:
    from config.project_scope import CORE_SERVICES
except ImportError:  # pragma: no cover - only when run outside CitySignalAA
    CORE_SERVICES = []

DEFAULT_CONFIG = Path(__file__).resolve().parent / 'operations_config.json'
ASSESSMENT_VERSION = 1

VERIFIED, CALCULATED, ESTIMATED, CONFIGURED, AI_GENERATED, MISSING, RULES = (
    'verified', 'calculated', 'estimated', 'configured', 'ai_generated', 'missing', 'rules')
PROVENANCE = {
    VERIFIED: 'Verified - read from a CitySignal dataset or published agent output',
    CALCULATED: 'Calculated - arithmetic on verified values',
    ESTIMATED: 'Estimated - manager-configured effort applied to a calculated rate',
    CONFIGURED: 'Configured - entered by a manager in operations_config.json',
    AI_GENERATED: 'AI-generated - model reasoning, not independently verified',
    MISSING: 'Missing - not available in the data or configuration',
    RULES: 'Rule-based - produced by CitySignal agent rules from verified inputs',
}

FEASIBLE, CONDITIONAL, NOT_FEASIBLE, INSUFFICIENT = (
    'FEASIBLE', 'FEASIBLE_WITH_CONDITIONS', 'NOT_CURRENTLY_FEASIBLE', 'INSUFFICIENT_INFORMATION')
FEASIBILITY_LABELS = {FEASIBLE: 'Feasible', CONDITIONAL: 'Feasible with conditions',
                      NOT_FEASIBLE: 'Not currently feasible', INSUFFICIENT: 'Insufficient information'}
AUTO, HUMAN, ASSESS = 'AUTO_APPROVE', 'HUMAN_APPROVAL', 'FURTHER_ASSESSMENT'
ROUTE_LABELS = {AUTO: 'Automatic approval', HUMAN: 'Human approval required',
                ASSESS: 'Human review required - manager input missing'}
RISK_PRIORITY = {'HIGH': 1, 'MEDIUM': 2, 'LOW': 3}  # lower = managers see it first
ALL_TEMPLATES = '*'  # approval_policy.low_risk.eligible_templates: ["*"] = every template that is not never-automatic

# Which signal each template addresses (mirrors investigation_for() in action_agent.py). '*' = the whole case.
TEMPLATE_ADDRESSES = {
    'investigate_demand': ('request_volume',), 'review_workload': ('request_volume',),
    'plan_capacity': ('request_volume',), 'investigate_delay': ('resolution_time',),
    'review_dissatisfaction': ('resolution_satisfaction',), 'review_call_center': ('customer_satisfaction',),
    'escalation_brief': ('*',), 'assign_owner': ('*',), 'recheck_kpis': ('*',), 'monitor_watch': ('*',),
    'refresh_metric': ('*',), 'refresh_rerun': ('*',), 'data_integrity': ('*',), 'decision_required': ('*',),
}
AGENCY_BY_COMPLAINT = {complaint: agency for agency, complaint in CORE_SERVICES}
FACILITY_REQUIREMENT_TYPES = ('agency_facility_in_scope', 'facility_type')


class ConfigError(ValueError):
    """operations_config.json is invalid."""


# ======================================================================
# Configuration
# ======================================================================

def _nonneg(value, field, allow_none=True):
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ConfigError(f'{field} must be a non-negative number or null')
    return float(value)


def _requirements(value, field):
    if value is None:
        return None
    if not isinstance(value, list):
        raise ConfigError(f'{field} must be null or a list')
    cleaned = []
    for item in value:
        if not isinstance(item, dict) or item.get('type') not in FACILITY_REQUIREMENT_TYPES:
            raise ConfigError(f'{field}: each requirement needs type {" or ".join(FACILITY_REQUIREMENT_TYPES)}')
        if item['type'] == 'facility_type' and not str(item.get('value') or '').strip():
            raise ConfigError(f'{field}: facility_type requirements need a value')
        cleaned.append({'type': item['type'], 'value': str(item.get('value') or '').strip() or None,
                        'min_count': int(_nonneg(item.get('min_count', 1), field + '.min_count', False))})
    return cleaned


def _option(entry, field, template_id):
    return {
        'effort_person_days': _nonneg(entry.get('effort_person_days'), field + '.effort_person_days'),
        'other_costs_usd': _nonneg(entry.get('other_costs_usd'), field + '.other_costs_usd'),
        'required_facilities': _requirements(entry.get('required_facilities'), field + '.required_facilities'),
        'expected_outcome': entry.get('expected_outcome') or None,
        'basis': (entry.get('basis') or '').strip() or None,
        'template_id': template_id,
    }


def load_config(path=None):
    """Read and validate operations_config.json. Unknown or malformed values stop the assessment."""
    path = Path(path or DEFAULT_CONFIG)
    raw = path.read_bytes()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ConfigError(f'{path.name} is not valid JSON: {error}') from error
    days = _nonneg((data.get('cost_basis') or {}).get('working_days_per_year'), 'cost_basis.working_days_per_year')
    if days == 0:
        raise ConfigError('cost_basis.working_days_per_year cannot be 0')
    allocations = {}
    for agency, entry in (data.get('allocations') or {}).items():
        if agency.startswith('_'):
            continue
        allocations[agency.upper()] = {
            'intervention_budget_usd': _nonneg(entry.get('intervention_budget_usd'), agency + '.intervention_budget_usd'),
            'staff_days_available': _nonneg(entry.get('staff_days_available'), agency + '.staff_days_available'),
            'period_label': entry.get('period_label'), 'source': entry.get('source')}
    interventions = {}
    for template_id, entry in (data.get('interventions') or {}).items():
        if template_id.startswith('_'):
            continue
        if template_id not in TEMPLATE_ADDRESSES:
            raise ConfigError(f'interventions.{template_id} is not an Action Agent template')
        option = _option(entry, 'interventions.' + template_id, template_id)
        option['safety_critical'] = bool(entry.get('safety_critical', False))
        option['variants'] = []
        for index, variant in enumerate(entry.get('variants') or []):
            name = f'interventions.{template_id}.variants[{index}]'
            if not str(variant.get('variant_id') or '').strip() or not str(variant.get('title') or '').strip():
                raise ConfigError(name + ' needs a variant_id and a title')
            parsed = _option(variant, name, template_id)
            parsed.update({'variant_id': str(variant['variant_id']).strip(), 'title': variant['title'].strip(),
                           'description': (variant.get('description') or '').strip(),
                           'effectiveness_note': (variant.get('effectiveness_note') or '').strip() or None,
                           'limitations': [str(x) for x in variant.get('limitations') or []],
                           'meets_safety_requirements': bool(variant.get('meets_safety_requirements', False))})
            option['variants'].append(parsed)
        option['substitute_templates'] = [str(t) for t in entry.get('substitute_templates') or []]
        for substitute in option['substitute_templates']:
            if substitute not in TEMPLATE_ADDRESSES or substitute == template_id:
                raise ConfigError(f'interventions.{template_id}.substitute_templates: unknown template {substitute}')
        interventions[template_id] = option
    policy = data.get('approval_policy') or {}
    low = policy.get('low_risk') or {}
    if (policy.get('medium_risk') or {}).get('rules'):
        raise ConfigError('approval_policy.medium_risk.rules: MEDIUM-risk actions always require human approval '
                          '(in the app and by Gmail); automatic rules for them are not allowed')
    for template in low.get('eligible_templates') or []:
        if template != ALL_TEMPLATES and template not in TEMPLATE_ADDRESSES:
            raise ConfigError(f'approval_policy.low_risk.eligible_templates: unknown template {template}')
    return {
        'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest(), 'version': data.get('version'),
        'working_days_per_year': days, 'allocations': allocations, 'interventions': interventions,
        'policy': {
            'enabled': bool(policy.get('automatic_approval_enabled', False)),
            'low_eligible': list(low.get('eligible_templates') or []),
            'low_max_cost': _nonneg(low.get('max_cost_usd'), 'low_risk.max_cost_usd'),
            'never_automatic_categories': list(policy.get('never_automatic_categories') or []),
            'required_quality': policy.get('required_evidence_quality') or 'sufficient_for_review',
        },
    }


def _needs_money(option):
    """True unless the manager has configured the intervention as costing nothing (0 effort, 0 other costs)."""
    return option['effort_person_days'] != 0 or option['other_costs_usd'] != 0


def configuration_gaps(config):
    """Plain-language list of values still missing (for the CLI and the UI).

    A value is only a gap when something depends on it: interventions configured as zero-cost need no
    allocation, no staff-day cost and no working-days figure."""
    gaps = []
    paying = [t for t, e in sorted(config['interventions'].items()) if _needs_money(e)]
    if paying and config['working_days_per_year'] is None and any(
            config['interventions'][t]['effort_person_days'] != 0 for t in paying):
        gaps.append('cost_basis.working_days_per_year (needed to turn budgeted salaries into a staff-day cost)')
    if paying:
        for agency, entry in sorted(config['allocations'].items()):
            for key in ('intervention_budget_usd', 'staff_days_available'):
                if entry[key] is None:
                    gaps.append(f'allocations.{agency}.{key}')
    for template_id, entry in sorted(config['interventions'].items()):
        missing = [k for k in ('effort_person_days', 'other_costs_usd', 'required_facilities') if entry[k] is None]
        if missing:
            gaps.append(f'interventions.{template_id}: ' + ', '.join(missing))
    return gaps


# ======================================================================
# Helpers
# ======================================================================

def _fact(value, provenance, label=None, basis=None):
    return {'value': value, 'provenance': provenance, 'label': label, 'basis': basis}


def money(value):
    return '—' if value is None else f'${value:,.0f}'


def scope_agency(action):
    agency = (action.get('agency') or '').upper()
    if agency:
        return agency
    return AGENCY_BY_COMPLAINT.get((action.get('complaint_type') or '').upper())


def _metric_ok(original_template, candidate_template, signal_metric):
    """A substitute must address the same signal as the original (case-level templates only replace each other)."""
    original = TEMPLATE_ADDRESSES.get(original_template, ())
    candidate = TEMPLATE_ADDRESSES.get(candidate_template, ())
    if '*' in original:
        return '*' in candidate
    return bool(signal_metric) and signal_metric in candidate and signal_metric in original


# ======================================================================
# Individual checks
# ======================================================================

def _staff_day_cost(budget, config):
    """Calculated staff-day cost, or why it cannot be calculated."""
    if not budget.get('available'):
        return None, budget.get('reason')
    per_position = budget.get('personal_service_cost_per_position')
    if per_position is None:
        return None, 'The budget data has no budgeted positions for this agency'
    if config['working_days_per_year'] is None:
        return None, 'cost_basis.working_days_per_year is not configured'
    return per_position / config['working_days_per_year'], None


def check_budget(option, agency, budget, allocation, committed, config):
    """Budget check. An intervention configured as costing nothing (0 effort, 0 other costs) needs no
    agency allocation, staff-day cost or working-days figure: nothing is spent. Anything else needs every
    input, and a missing input is reported, never guessed."""
    effort, other_cost = option['effort_person_days'], option['other_costs_usd']
    zero_cost = effort == 0 and other_cost == 0
    missing = []
    day_cost, reason = (None, None)
    if not zero_cost and effort != 0:
        day_cost, reason = _staff_day_cost(budget, config) if agency else (None, None)
        if not agency:
            missing.append('The action scope has no single responsible agency, so no agency budget applies')
        elif day_cost is None:
            missing.append('Staff-day cost: ' + reason)
    if effort is None:
        missing.append(f'Effort for {option["template_id"]} is not configured (interventions.'
                       f'{option["template_id"]}.effort_person_days)')
    if other_cost is None:
        # Unknown other costs are never treated as zero; a manager enters 0 when there are none.
        missing.append(f'Other costs for {option["template_id"]} are not configured (enter 0 if there are none)')
    other = other_cost or 0.0
    other_note = f'plus other costs {money(other)}' if other else 'no other costs'
    cost = None
    if zero_cost:
        cost = 0.0
    elif effort == 0 and other_cost is not None:
        cost = other
    elif day_cost is not None and effort is not None and other_cost is not None:
        cost = effort * day_cost + other
    available = (allocation or {}).get('intervention_budget_usd') if agency else None
    if not zero_cost and agency and available is None:
        missing.append(f'Intervention budget for {agency} is not configured (allocations.{agency}.intervention_budget_usd)')
    known_commitments = committed.get('cost', 0.0)
    unknown_commitments = 0 if zero_cost else committed.get('unknown_cost', 0)
    remaining_before = None if available is None else available - known_commitments
    remaining_after = None if remaining_before is None or cost is None else remaining_before - cost
    if zero_cost:
        status = 'SUFFICIENT'
    elif cost is None or remaining_before is None:
        status = 'UNKNOWN'
    else:
        status = 'SUFFICIENT' if remaining_after >= 0 else 'INSUFFICIENT'
    shortfall = max(0.0, -remaining_after) if remaining_after is not None else None
    if zero_cost:
        cost_fact = _fact(0.0, CONFIGURED, basis='configured as zero cost'
                          + (f': {option["basis"]}' if option.get('basis') else ''))
    elif cost is not None:
        basis = (f'{effort:g} person-days x {money(day_cost)} per staff day ({other_note})' if day_cost is not None
                 else f'no staff time; other costs {money(other)}')
        cost_fact = _fact(cost, ESTIMATED, basis=basis)
    else:
        cost_fact = _fact(None, MISSING)
    return {
        'status': status,
        'zero_cost': zero_cost,
        'estimated_cost': cost_fact,
        'staff_day_cost': _fact(day_cost, CALCULATED if day_cost is not None else MISSING,
                                basis=(f'{money(budget.get("personal_service_cost_per_position"))} personal-service budget '
                                       f'per budgeted position (FY{budget.get("fiscal_year")}) / '
                                       f'{config["working_days_per_year"]:g} working days') if day_cost else None),
        'available_budget': _fact(available, CONFIGURED if available is not None else MISSING,
                                  basis=(allocation or {}).get('source')),
        'committed': _fact(known_commitments, CALCULATED,
                           basis=f'{committed.get("count", 0)} approved action(s) in {agency}'
                                 + (f'; {unknown_commitments} approved action(s) have no cost estimate'
                                    if unknown_commitments else '')) if agency else None,
        'remaining_before': remaining_before, 'remaining_after': remaining_after,
        'shortfall': shortfall, 'additional_funding_required': bool(shortfall),
        'unknown_commitments': unknown_commitments,
        'agency_context': budget if agency else None,
        'missing': missing,
    }


def check_facilities(option, agency, borough, data):
    requirements = option['required_facilities']
    if requirements is None:
        return {'status': 'UNKNOWN', 'required': None, 'available': [], 'missing': [],
                'missing_information': [f'Required facilities for {option["template_id"]} are not specified '
                                        f'(interventions.{option["template_id"]}.required_facilities)']}
    if not requirements:
        return {'status': 'NOT_REQUIRED', 'required': [], 'available': [], 'missing': [], 'missing_information': []}
    available, missing, unknown = [], [], []
    for item in requirements:
        if not agency:
            unknown.append('Facility requirement cannot be checked: the scope has no single responsible agency')
            continue
        if item['type'] == 'agency_facility_in_scope':
            context = data.facilities_in(agency, borough)
            label = f'{agency} facility in {borough.title() if borough else "any borough"} (at least {item["min_count"]})'
            if not context['available']:
                unknown.append(f'{label}: {context["reason"]}')
            elif context['facility_count'] >= item['min_count']:
                available.append({'requirement': label, 'found': context['facility_count'], 'provenance': VERIFIED,
                                  'source': context['source']})
            else:
                missing.append({'requirement': label, 'found': context['facility_count'], 'provenance': VERIFIED,
                                'source': context['source']})
        else:
            count, problem = data.facility_type_count(agency, borough, item['value'])
            label = (f'{item["value"].title()} ({agency}, {borough.title() if borough else "any borough"}; '
                     f'at least {item["min_count"]})')
            if count is None:
                unknown.append(f'{label}: facility types cannot be checked ({problem})')
            elif count >= item['min_count']:
                available.append({'requirement': label, 'found': count, 'provenance': VERIFIED})
            else:
                missing.append({'requirement': label, 'found': count, 'provenance': VERIFIED})
    status = 'MISSING' if missing else ('UNKNOWN' if unknown else 'AVAILABLE')
    return {'status': status, 'required': requirements, 'available': available, 'missing': missing,
            'missing_information': unknown}


def check_resources(option, agency, budget, allocation, committed):
    """Staff-time check. An intervention that needs no staff time (0 person-days) needs no availability figure."""
    missing = []
    required = option['effort_person_days']
    none_needed = required == 0
    if required is None:
        missing.append(f'Staff time for {option["template_id"]} is not configured')
    available = (allocation or {}).get('staff_days_available') if agency else None
    if not none_needed:
        if not agency:
            missing.append('Staff availability cannot be checked: the scope has no single responsible agency')
        elif available is None:
            missing.append(f'Staff days available for {agency} are not configured (allocations.{agency}.staff_days_available)')
    committed_days = committed.get('staff_days', 0.0)
    remaining = None if available is None else available - committed_days
    if none_needed:
        status = 'AVAILABLE'
    elif required is None or remaining is None:
        status = 'UNKNOWN'
    else:
        status = 'AVAILABLE' if remaining - required >= 0 else 'SHORTAGE'
    shortage = max(0.0, required - remaining) if status in ('AVAILABLE', 'SHORTAGE') and not none_needed else (
        0.0 if none_needed else None)
    return {
        'status': status,
        'no_staff_time_needed': none_needed,
        'required_staff_days': _fact(required, CONFIGURED if required is not None else MISSING),
        'available_staff_days': _fact(available, CONFIGURED if available is not None else MISSING,
                                      basis=(allocation or {}).get('source')),
        'committed_staff_days': committed_days, 'remaining_staff_days': remaining,
        'shortage_staff_days': shortage,
        'budgeted_positions': _fact(budget.get('budgeted_positions') if agency and budget.get('available') else None,
                                    VERIFIED if agency and budget.get('available') else MISSING,
                                    basis='Budgeted positions are headcount, not spare capacity'),
        'missing': missing,
    }


def evaluate_option(option, action, data, config, commitments):
    """Budget, facilities, resources and feasibility for one intervention option."""
    agency = scope_agency(action)
    borough = (action.get('borough') or '').upper() or None
    budget_context = data.budget_context(agency) if agency else {'available': False}
    allocation = config['allocations'].get(agency) if agency else None
    committed = commitments.get(agency, {}) if agency else {}
    budget = check_budget(option, agency, budget_context, allocation, committed, config)
    facilities = check_facilities(option, agency, borough, data)
    resources = check_resources(option, agency, budget_context, allocation, committed)
    effort_missing = option['effort_person_days'] is None
    missing = (budget['missing'] + facilities['missing_information']
               + [m for m in resources['missing'] if not (effort_missing and m.startswith('Staff time for '))])
    blockers, conditions = [], []
    if budget['status'] == 'INSUFFICIENT':
        blockers.append(f'Budget shortfall of {money(budget["shortfall"])}')
    if facilities['status'] == 'MISSING':
        blockers.append('Missing facilities: ' + '; '.join(m['requirement'] for m in facilities['missing']))
    if resources['status'] == 'SHORTAGE':
        blockers.append(f'Staff shortage of {resources["shortage_staff_days"]:g} person-days')
    if budget['unknown_commitments']:
        conditions.append(f'{budget["unknown_commitments"]} approved action(s) in {agency} have no cost estimate, '
                          'so the remaining budget may be overstated')
    if action.get('superseded_by_phase5_run'):
        conditions.append('A newer decision run exists for this scope; confirm the action is still relevant')
    if blockers:
        status = NOT_FEASIBLE
    elif missing:
        status = INSUFFICIENT
    elif conditions:
        status = CONDITIONAL
    else:
        status = FEASIBLE
    return {'agency': agency, 'borough': borough, 'budget': budget, 'facilities': facilities,
            'resources': resources,
            'feasibility': {'status': status, 'label': FEASIBILITY_LABELS[status], 'blockers': blockers,
                            'conditions': conditions},
            'missing_information': list(dict.fromkeys(missing))}


# ======================================================================
# Alternatives
# ======================================================================

def find_alternative(action, original, original_result, data, config, commitments):
    """Search for a cheaper option that addresses the same problem. Configured options only; never invented."""
    template_id = action['template_id']
    entry = config['interventions'].get(template_id)
    base = {'searched': True, 'original_cost': original_result['budget']['estimated_cost']['value'],
            'shortfall': original_result['budget']['shortfall'],
            'available_budget': original_result['budget']['available_budget']['value']}
    candidates, rejected = [], []
    for variant in (entry or {}).get('variants', []):
        if entry.get('safety_critical') and not variant['meets_safety_requirements']:
            rejected.append(f'{variant["title"]}: does not meet the safety requirements of the original')
            continue
        candidates.append(('variant', variant['title'], variant['description'], variant))
    for substitute in (entry or {}).get('substitute_templates', []):
        sub_entry = config['interventions'].get(substitute)
        if not sub_entry:
            rejected.append(f'{substitute}: not configured')
        elif not _metric_ok(template_id, substitute, action.get('signal_metric')):
            rejected.append(f'{substitute}: does not address the same signal as {template_id}')
        elif entry.get('safety_critical') and not sub_entry.get('safety_critical'):
            rejected.append(f'{substitute}: would drop a safety-critical requirement')
        else:
            candidates.append(('template', substitute.replace('_', ' ').capitalize(), '', sub_entry))
    evaluated = []
    for kind, title, description, option in candidates:
        result = evaluate_option(option, action, data, config, commitments)
        cost = result['budget']['estimated_cost']['value']
        if cost is None:
            rejected.append(f'{title}: cost cannot be estimated ({"; ".join(result["missing_information"])})')
            continue
        if original['cost'] is not None and cost >= original['cost']:
            rejected.append(f'{title}: not cheaper than the original ({money(cost)})')
            continue
        evaluated.append((cost, kind, title, description, option, result))
    feasible = [e for e in evaluated if e[5]['feasibility']['status'] in (FEASIBLE, CONDITIONAL)]
    if not feasible:
        reasons = rejected + [f'{e[2]}: {e[5]["feasibility"]["label"].lower()} '
                              f'({"; ".join(e[5]["feasibility"]["blockers"] or e[5]["missing_information"])})'
                              for e in evaluated]
        if not candidates:
            reasons.insert(0, f'No cheaper variant or substitute is configured for {template_id} '
                              f'(interventions.{template_id}.variants / substitute_templates)')
        return {**base, 'status': 'NONE', 'reasons': reasons}
    cost, kind, title, description, option, result = sorted(feasible, key=lambda e: e[0])[0]
    return {**base, 'status': 'FOUND', 'kind': kind, 'title': title, 'description': description,
            'template_id': option['template_id'], 'variant_id': option.get('variant_id'),
            'estimated_cost': result['budget']['estimated_cost'],
            'saving': (original['cost'] - cost) if original['cost'] is not None else None,
            'expected_outcome': option.get('expected_outcome'),
            'effectiveness_note': option.get('effectiveness_note'),
            'limitations': option.get('limitations', []),
            'evaluation': result, 'other_rejected': rejected,
            'provenance': CONFIGURED}


# ======================================================================
# Approval policy
# ======================================================================

def approval_rules(action, result, config, has_human_history):
    """The seven automatic-approval conditions, each recorded with its evidence."""
    policy = config['policy']
    risk, template, category = action['risk_level'], action['template_id'], action['category']
    option = config['interventions'].get(template) or {}
    cost = result['budget']['estimated_cost']['value']
    if risk == 'LOW':
        listed = ALL_TEMPLATES in policy['low_eligible'] or template in policy['low_eligible']
        eligible = listed and category not in policy['never_automatic_categories']
        cap = policy['low_max_cost']
        tier = (f'LOW risk; {template} is {"" if eligible else "not "}eligible for automatic approval'
                + ('' if category not in policy['never_automatic_categories']
                   else f' ({category} actions are never automatic)'))
    elif risk == 'MEDIUM':
        eligible, cap, tier = False, None, 'MEDIUM risk always requires human approval (in the app and by Gmail)'
    else:
        eligible, cap, tier = False, None, f'{risk} risk is never approved automatically'
    within_cap = cap is None or (cost is not None and cost <= cap)
    budget = result['budget']
    safety = []
    if action.get('escalation_required') or action['decision'] == 'ESCALATE_FOR_REVIEW':
        safety.append('escalation requested by the Decision Agent')
    if action.get('blocking_reasons'):
        safety.append('blocking evidence reasons recorded')
    if action.get('quality') != policy['required_quality']:
        safety.append(f'evidence quality is {action.get("quality")}, not {policy["required_quality"]}')
    if option.get('safety_critical'):
        safety.append('intervention is marked safety-critical')
    if action.get('superseded_by_phase5_run'):
        safety.append('decision superseded by a newer run')
    if has_human_history:
        safety.append('a manager has already reviewed this action')
    return [
        {'rule': '1. Meets the low-risk (or configured medium-risk) criteria', 'passed': eligible and within_cap,
         'evidence': tier + ('' if within_cap else f'; estimated cost {money(cost)} exceeds the cap {money(cap)}')},
        {'rule': '2. Estimated cost is known and the budget is sufficient',
         'passed': None if budget['status'] == 'UNKNOWN' else budget['status'] == 'SUFFICIENT',
         'evidence': (f'cost {money(cost)}, remaining {money(budget["remaining_before"])}'
                      if budget['status'] != 'UNKNOWN' else '; '.join(budget['missing']) or 'budget unknown')},
        {'rule': '3. Required facilities are available',
         'passed': None if result['facilities']['status'] == 'UNKNOWN' else result['facilities']['status'] in
         ('AVAILABLE', 'NOT_REQUIRED'), 'evidence': result['facilities']['status'].replace('_', ' ').lower()},
        {'rule': '4. Required resources are available',
         'passed': None if result['resources']['status'] == 'UNKNOWN' else result['resources']['status'] == 'AVAILABLE',
         'evidence': result['resources']['status'].lower()},
        {'rule': '5. The intervention is operationally feasible',
         'passed': None if result['feasibility']['status'] == INSUFFICIENT else result['feasibility']['status'] == FEASIBLE,
         'evidence': result['feasibility']['label']},
        {'rule': '6. No safety, policy or escalation condition is triggered', 'passed': not safety,
         'evidence': '; '.join(safety) or 'none triggered'},
        {'rule': '7. Enough information to decide confidently', 'passed': not result['missing_information'],
         'evidence': f'{len(result["missing_information"])} item(s) missing' if result['missing_information']
         else 'no missing information'},
    ]


def route(action, rules, result, config, alternative):
    """LOW risk: automatic only when every essential check passes. MEDIUM: always human (app + Gmail).
    HIGH: always human, shown first to managers. Missing information never approves anything: it is flagged."""
    risk = action['risk_level']
    missing = result['missing_information']
    flag = (f'{len(missing)} input(s) need a manager; see Missing information' if missing else None)
    if risk == 'HIGH':
        reasons = ['HIGH-risk actions always require human approval and are shown to managers first']
        return HUMAN, reasons + ([flag] if flag else [])
    if risk == 'MEDIUM':
        reasons = ['MEDIUM-risk actions always require human approval in the app and by Gmail']
        return (ASSESS if missing else HUMAN), reasons + ([flag] if flag else [])
    if not config['policy']['enabled']:
        return (ASSESS if missing else HUMAN), ['Automatic approval is disabled in the policy']
    if all(r['passed'] is True for r in rules):
        return AUTO, ['LOW risk and every essential check was verified (cost, budget, facilities, staff, '
                      'feasibility, safety, information)']
    failed = [r['rule'] for r in rules if r['passed'] is False]
    unknown = [r['rule'] for r in rules if r['passed'] is None]
    reasons = ['LOW risk, but a human decision is needed because an essential check did not pass']
    if failed:
        reasons.append('Not met: ' + '; '.join(failed))
    if unknown:
        reasons.append('Could not be verified: ' + '; '.join(unknown))
    if alternative and alternative.get('status') == 'FOUND':
        reasons.append('A cheaper alternative was found; changing the intervention needs a manager decision')
    return (ASSESS if missing else HUMAN), reasons


def recommendation(route_name, result, alternative):
    status = result['feasibility']['status']
    if route_name == AUTO:
        return 'Approved automatically: every condition of the approval policy was verified.'
    if status == FEASIBLE:
        return 'Recommend approval. The checks passed; a manager decision is required by the approval policy.'
    if status == CONDITIONAL:
        return ('Recommend approval with conditions: ' + '; '.join(result['feasibility']['conditions']) + '.')
    if status == NOT_FEASIBLE and alternative and alternative.get('status') == 'FOUND':
        return (f'Do not approve as proposed ({"; ".join(result["feasibility"]["blockers"])}). Consider the '
                f'alternative "{alternative["title"]}" ({money(alternative["estimated_cost"]["value"])}) - approve it '
                'with Modify.')
    if status == NOT_FEASIBLE:
        return ('Do not approve as proposed: ' + '; '.join(result['feasibility']['blockers'])
                + '. No suitable alternative was found - defer or reject, or provide more resources.')
    return ('Complete the missing information before approving (' + str(len(result['missing_information']))
            + ' item(s)); a manager may still decide now on the evidence shown.')


# ======================================================================
# Full assessment of one action
# ======================================================================

def assess_action(action, data, config, commitments, has_human_history=False, now=None):
    """Complete assessment record for one proposed action (stored as JSON by ActionStore)."""
    template_id = action['template_id']
    entry = config['interventions'].get(template_id) or _option({}, 'interventions.' + template_id, template_id)
    result = evaluate_option(entry, action, data, config, commitments)
    original = {'cost': result['budget']['estimated_cost']['value']}
    alternative = None
    if result['budget']['status'] == 'INSUFFICIENT':
        alternative = find_alternative(action, original, result, data, config, commitments)
    else:
        alternative = {'searched': False, 'status': 'NOT_NEEDED',
                       'reasons': ['Not searched: no budget shortage could be confirmed because the cost or the '
                                   'available budget is missing' if result['budget']['status'] == 'UNKNOWN'
                                   else 'Not needed: the budget is sufficient for the original intervention']}
    rules = approval_rules(action, result, config, has_human_history)
    route_name, reasons = route(action, rules, result, config, alternative)
    assessment = {
        'version': ASSESSMENT_VERSION,
        'assessed_at_utc': now or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        'action_id': action['action_id'], 'template_id': template_id, 'risk_level': action['risk_level'],
        'config_sha256': config['sha256'],
        **result,
        'alternative': alternative,
        'approval': {'route': route_name, 'label': ROUTE_LABELS[route_name], 'rules': rules, 'reasons': reasons,
                     'manager_priority': RISK_PRIORITY.get(action['risk_level'], 9),
                     'recommendation': recommendation(route_name, result, alternative)},
        'expected_outcome': entry.get('expected_outcome'),
    }
    assessment['explanation'] = build_explanation(action, assessment)
    return assessment


def _detail(action):
    return action.get('detail') or {}


def build_explanation(action, a):
    """The 18-point explanation shown to managers and sent by email, each point with its provenance."""
    detail = _detail(action)
    problem = detail.get('problem') or {}
    budget, facilities, resources = a['budget'], a['facilities'], a['resources']
    evidence = action.get('evidence_facts') or action.get('decision_evidence_facts') or []
    reasoning = action.get('agent_reasoning')
    alt = a['alternative']
    context = budget.get('agency_context') or {}

    def item(number, title, text, provenance):
        return {'n': number, 'title': title, 'text': text, 'provenance': provenance}

    facilities_required = ('Not specified in the configuration' if facilities['required'] is None else
                           'None required' if not facilities['required'] else
                           '; '.join(f'{r["type"].replace("_", " ")}'
                                     + (f' ({r["value"]})' if r.get('value') else '') + f' x{r["min_count"]}'
                                     for r in facilities['required']))
    facilities_available = ('; '.join(f'{f["requirement"]}: {f["found"]} found' for f in facilities['available'])
                            or ('; '.join(f'{f["requirement"]}: {f["found"]} found (missing)' for f in facilities['missing']))
                            or ('; '.join(facilities['missing_information']) or 'Not checked (none required)'))
    agency_note = (f'{context["agency"]} FY{context["fiscal_year"]} current modified budget '
                   f'{money(context["current_modified_budget"])}, {context["budgeted_positions"]:,.0f} budgeted positions '
                   '(context only, not funds available for this action)') if context.get('available') else None
    items = [
        item(1, 'Original problem', problem.get('observed_change') and
             f'{action.get("scope_label")}: {problem.get("category", "")} - {problem["observed_change"]}'
             or action.get('verified_summary') or action.get('scope_label'), VERIFIED),
        item(2, 'Supporting evidence', ' '.join(evidence) or 'No evidence facts recorded', VERIFIED),
        item(3, 'Risk classification', f'{action["risk_level"]} risk - Decision Agent decision {action["decision"]}, '
             f'evidence {str(action.get("quality", "")).replace("_", " ")}', VERIFIED),
        item(4, 'Recommended intervention', f'{action["final_title"]}. {action["final_description"]}', RULES),
        item(5, 'Reason for recommendation', action.get('rationale', '')
             + (f' Decision Agent reasoning (unverified): {reasoning}' if reasoning else ''),
             AI_GENERATED if reasoning else RULES),
        item(6, 'Implementation steps', ' | '.join(detail.get('steps') or []) or action['final_description'], RULES),
        item(7, 'Estimated budget', (f'{money(budget["estimated_cost"]["value"])} ({budget["estimated_cost"]["basis"]})'
                                     if budget['estimated_cost']['value'] is not None else
                                     'Cannot be estimated: ' + '; '.join(m for m in budget['missing']
                                                                         if 'budget for' not in m)),
             budget['estimated_cost']['provenance']),
        item(8, 'Available budget', (f'{money(budget["remaining_before"])} remaining of '
                                     f'{money(budget["available_budget"]["value"])} configured'
                                     + (f' (source: {budget["available_budget"]["basis"]})'
                                        if budget['available_budget']['basis'] else '')
                                     if budget['available_budget']['value'] is not None else
                                     'Not needed: the action spends nothing' if budget.get('zero_cost') else
                                     'Not configured') + (f'. {agency_note}' if agency_note else ''),
             budget['available_budget']['provenance']),
        item(9, 'Budget sufficiency', {'SUFFICIENT': ('Sufficient; the action spends nothing' if budget.get('zero_cost')
                                                      or budget['remaining_after'] is None else
                                                      f'Sufficient; expected remaining {money(budget["remaining_after"])}'),
                                       'INSUFFICIENT': f'Insufficient; shortfall {money(budget["shortfall"])}, '
                                                       'additional funding required',
                                       'UNKNOWN': 'Unknown - cost or available budget is missing'}[budget['status']],
             CALCULATED if budget['status'] != 'UNKNOWN' else MISSING),
        item(10, 'Required facilities', facilities_required, CONFIGURED if facilities['required'] is not None else MISSING),
        item(11, 'Available facilities', facilities_available,
             VERIFIED if facilities['available'] or facilities['missing'] else
             (MISSING if facilities['missing_information'] else RULES)),
        item(12, 'Required resources', (f'{resources["required_staff_days"]["value"]:g} person-days of staff time'
                                        if resources['required_staff_days']['value'] is not None else 'Not configured'),
             resources['required_staff_days']['provenance']),
        item(13, 'Available resources', (f'{resources["remaining_staff_days"]:g} staff days remaining of '
                                         f'{resources["available_staff_days"]["value"]:g} configured'
                                         if resources['remaining_staff_days'] is not None else
                                         'Not needed: no staff time is required' if resources.get('no_staff_time_needed')
                                         else 'Not configured')
             + (f'; {resources["budgeted_positions"]["value"]:,.0f} budgeted positions (headcount, not spare capacity)'
                if resources['budgeted_positions']['value'] else ''),
             RULES if resources.get('no_staff_time_needed') else resources['available_staff_days']['provenance']),
        item(14, 'Overall feasibility', a['feasibility']['label']
             + (': ' + '; '.join(a['feasibility']['blockers'] + a['feasibility']['conditions'])
                if a['feasibility']['blockers'] or a['feasibility']['conditions'] else ''),
             CALCULATED),
        item(15, 'Potential limitations', (' | '.join(action.get('limitations') or []) or 'None recorded')
             + (f' | {len(a["missing_information"])} input(s) missing - see Missing information'
                if a['missing_information'] else ''), VERIFIED),
        item(16, 'Expected outcome', ' | '.join(detail.get('expected_outcome') or [action.get('success_measure', '')])
             + (f' | Manager expectation: {a["expected_outcome"]}' if a.get('expected_outcome') else ''), RULES),
        item(17, 'Alternative intervention', (f'{alt["title"]}: {money(alt["estimated_cost"]["value"])} '
                                              f'(saves {money(alt["saving"])})' if alt['status'] == 'FOUND' else
                                              '; '.join(alt.get('reasons', []))
                                              if alt['status'] == 'NOT_NEEDED' else
                                              'None suitable - ' + '; '.join(alt.get('reasons', []))),
             CONFIGURED if alt['status'] == 'FOUND' else RULES),
        item(18, 'Final approval recommendation', f'{a["approval"]["label"]}. {a["approval"]["recommendation"]}', RULES),
    ]
    return items


def commitments_from(actions_with_assessments):
    """Money and staff time already committed per agency by approved, not cancelled actions."""
    totals = {}
    for action, assessment in actions_with_assessments:
        if action['review_status'] not in ('APPROVED', 'APPROVED_MODIFIED') or action.get('status') == 'CANCELLED':
            continue
        agency = scope_agency(action)
        if not agency:
            continue
        entry = totals.setdefault(agency, {'cost': 0.0, 'staff_days': 0.0, 'count': 0, 'unknown_cost': 0})
        entry['count'] += 1
        cost = ((assessment or {}).get('budget') or {}).get('estimated_cost', {}).get('value')
        days = ((assessment or {}).get('resources') or {}).get('required_staff_days', {}).get('value')
        if cost is None:
            entry['unknown_cost'] += 1
        else:
            entry['cost'] += cost
        entry['staff_days'] += days or 0.0
    return totals


def copy_assessment(assessment):
    return copy.deepcopy(assessment)
