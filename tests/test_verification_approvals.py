"""Audit-trail checks for human and automatic approvals in the Verification Agent."""
import json
import unittest

from action_agent.action_store import ROLES
from verification_agent.verification_agent import audit_approvals


def action(**changes):
    return {'action_id': 'a1', 'review_status': 'APPROVED', 'approval_mode': 'AUTOMATIC', 'risk_level': 'LOW',
            'escalation_required': 0, 'required_role': 'tactical_manager', **changes}


def log(passed=True, **changes):
    return {'action_id': 'a1', 'decision': 'AUTO_APPROVE', 'new_review_status': 'APPROVED',
            'rules_json': json.dumps([{'rule': '1', 'passed': True}, {'rule': '2', 'passed': passed}]), **changes}


def review(role):
    return {'action_id': 'a1', 'resulting_review_status': 'APPROVED', 'reviewer_role': role}


class ApprovalAuditTests(unittest.TestCase):
    def audit(self, act, reviews=(), entries=()):
        return audit_approvals([act], list(reviews), list(entries), ROLES)

    def test_logged_low_risk_automatic_approval_passes(self):
        self.assertEqual(self.audit(action(), entries=[log()]), ([], [], 1))

    def test_automatic_approval_without_log_entry_fails(self):
        self.assertEqual(self.audit(action())[1], ['a1'])
        self.assertEqual(self.audit(action(), entries=[log(action_id='other')])[1], ['a1'])

    def test_automatic_approval_of_higher_risk_or_escalated_action_fails(self):
        for change in ({'risk_level': 'MEDIUM'}, {'risk_level': 'HIGH'}, {'escalation_required': 1}):
            self.assertEqual(len(self.audit(action(**change), entries=[log()])[0]), 1)

    def test_automatic_approval_with_unmet_or_missing_rules_fails(self):
        for entry in (log(passed=False), log(passed=None), log(rules_json=None), log(rules_json='bad')):
            self.assertEqual(len(self.audit(action(), entries=[entry])[0]), 1)

    def test_human_approval_still_needs_a_review_row(self):
        human = action(approval_mode='HUMAN')
        self.assertEqual(self.audit(human, entries=[log()])[1], ['a1'])
        self.assertEqual(self.audit(human, reviews=[review('tactical_manager')]), ([], [], 0))

    def test_human_approval_by_junior_role_fails(self):
        self.assertEqual(len(self.audit(action(approval_mode='HUMAN'), reviews=[review('operational_manager')])[0]), 1)

    def test_pending_action_is_ignored(self):
        self.assertEqual(self.audit(action(review_status='PENDING_REVIEW')), ([], [], 0))


if __name__ == '__main__':
    unittest.main()
