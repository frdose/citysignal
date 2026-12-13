"""Intelligence Operations workflow: assess -> route -> notify -> receive decisions.

Shared by the command line (run_citysignal_operations.py), the agent chain and the
CitySignal app, so all of them use the same rules and the same action records.
"""
from __future__ import annotations

import logging

from action_agent import feasibility as fz
from action_agent.action_store import APPROVED, REVIEWABLE
from action_agent.operations_data import OperationalData

LOG = logging.getLogger(__name__)


def assess_all(store, data=None, config=None, now=None):
    """Assess every open or approved action; approve automatically only when the policy allows it.

    Actions are processed in review-priority order and budget/staff commitments are recomputed after
    each automatic approval, so two actions can never both spend the same remaining budget."""
    data = data or OperationalData()
    config = config or fz.load_config()
    actions = [store.get_action(a['action_id']) for a in store.list_actions(include_superseded=True)]
    actions.sort(key=lambda a: (a['review_status'] not in APPROVED, a['global_rank']))
    current = {a['action_id']: a for a in actions}
    latest = store.latest_assessments()
    summary = {'assessed': 0, 'auto_approved': 0, 'routed': 0, 'unchanged': 0, 'recorded': 0, 'case_refs': {}}
    for action in actions:
        if action['review_status'] not in REVIEWABLE + APPROVED:
            continue  # rejected actions keep their last assessment
        if action['review_status'] in APPROVED and action['action_id'] in latest:
            continue  # approved actions keep the assessment they were approved with
        commitments = fz.commitments_from([(a, latest.get(i)) for i, a in current.items()
                                           if a['review_status'] in APPROVED and i != action['action_id']])
        assessment = fz.assess_action(action, data, config, commitments,
                                      has_human_history=bool(action.get('reviews')), now=now)
        outcome = store.record_assessment(action['action_id'], assessment, now=now)
        latest[action['action_id']] = assessment
        if outcome['result'] == 'auto_approved':
            current[action['action_id']] = store.get_action(action['action_id'])
        summary['assessed'] += 1
        summary[outcome['result']] += 1
        summary['case_refs'][action['action_id']] = outcome['case_ref']
        if outcome['result'] == 'auto_approved':
            LOG.info('%s auto-approved: %s', outcome['case_ref'], action['final_title'])
    return summary


STATUS_LABELS = {
    'PENDING_REVIEW': 'Pending Approval', 'DEFERRED': 'Deferred', 'REJECTED': 'Rejected',
    'APPROVED_MODIFIED': 'Modified', 'IN_PROGRESS': 'In Progress', 'COMPLETED': 'Completed',
    'BLOCKED': 'Blocked', 'CANCELLED': 'Cancelled',
}


def display_status(action):
    """One status for managers: Pending Approval, Automatically Approved, Human Approved, Rejected, Modified,
    Deferred, In Progress, Completed (plus Blocked and Cancelled from the existing tracker)."""
    status, review = action.get('status') or action.get('implementation_status'), action['review_status']
    if status in ('IN_PROGRESS', 'COMPLETED', 'BLOCKED', 'CANCELLED'):
        return STATUS_LABELS[status]
    if review == 'APPROVED':
        return 'Automatically Approved' if action.get('approval_mode') == 'AUTOMATIC' else 'Human Approved'
    return STATUS_LABELS.get(review, review.replace('_', ' ').title())
