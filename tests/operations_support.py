"""Shared fixtures for the Intelligence Operations tests.

Actions come from the team's real published Phase 5 run (via the real Action Agent). Two things
are test fixtures and are labelled as such:

* TEST configuration values (costs, allocations, effort): the shipped operations_config.json is
  empty on purpose; tests supply values in a temporary file so each path can be exercised;
* a small CitySignal_Data folder with the same columns as the real processed files, so expected
  figures are known exactly. One separate test checks the loader against the real files.

FakeGmail implements the Gmail REST endpoints the channel uses, in memory. Addresses are
placeholders; real manager addresses are only ever set in the user's own gmail.env.
"""
from __future__ import annotations

import base64
import copy
import csv
import json
from email import message_from_bytes
from email.utils import parseaddr
from pathlib import Path

from action_agent import action_agent as aa
from action_agent import feasibility as fz
from action_agent.action_store import ActionStore
from tests.action_test_support import AS_OF, CONFIG, PUBLISHED, published_report, sha256

# Real action ids from the published run 2026-10-27_160256_phase5_a2d05802.
LOW_WATCH = 'a_e8eb18e4e5c17168'            # monitor_watch, LOW, DSNY Missed Collection, Brooklyn
HIGH_REFRESH = 'a_b9e1e40e98a52aa8'         # refresh_metric, HIGH, NYPD Illegal Parking, Bronx
MEDIUM_INVESTIGATE = 'a_4d7d2683713fb906'   # investigate_demand, MEDIUM, DPR Damaged Tree, Queens
MEDIUM_WORKLOAD = 'a_334b3baf87951905'      # review_workload, MEDIUM, DPR Damaged Tree, Queens
MANHATTAN_ONLY = 'a_b9d9fef9e463c433'       # assign_owner, MEDIUM, borough-only scope (no single agency)

MANAGER = 'manager@example.org'            # placeholder, linked to Aya (strategic manager)
OPERATIONAL = 'ops.manager@example.org'    # placeholder, linked to Tala (tactical manager: decides MEDIUM risk)
SYSTEM = 'citysignal.system@example.org'   # placeholder for the connected Gmail account


def built_report():
    report = published_report()
    built = aa.build_report(PUBLISHED, report, sha256(PUBLISHED), aa.load_config(CONFIG), CONFIG, AS_OF, 'ops_run', [])
    built['integrity'] = {'changed_during_run': []}
    built['status'] = 'completed'
    built['acceptance'] = aa.acceptance_checks(built, report)
    return built


def fresh_store(directory):
    store = ActionStore(Path(directory) / 'action_tracking.db')
    store.import_action_report(built_report())
    store.seed_team()
    store.set_reviewer_email('Aya', MANAGER, actor='Aya')
    store.register_reviewer('Tala', 'tactical_manager', actor='Aya')
    store.set_reviewer_email('Tala', OPERATIONAL, actor='Aya')
    return store


# ---------------------------------------------------------------------------------------- data
BUDGET_HEADER = ['publication_date', 'fiscal_year', 'citysignal_agency', 'budget_service_type',
                 'current_modified_budget_amount', 'current_modified_budget_position',
                 'current_modified_budget_number_of_contracts', 'adopted_budget_amount']
# TEST FIXTURE: chosen so the staff-day cost is a round number (PS budget / positions / 250 days).
BUDGET_ROWS = [
    # agency, PS amount, positions, OTPS amount  -> PS per position
    ('DSNY', 1_000_000_000, 10_000, 500_000_000),  # 100,000 per position -> 400 per day
    ('DPR', 500_000_000, 5_000, 100_000_000),      # 100,000 per position -> 400 per day
    ('NYPD', 6_000_000_000, 50_000, 800_000_000),  # 120,000 per position -> 480 per day
    ('HPD', 200_000_000, 2_000, 1_000_000_000),
    ('DOT', 600_000_000, 6_000, 800_000_000),
]
FACILITY_HEADER = ['citysignal_agency', 'borough_analysis', 'facility_count', 'valid_geo_facilities',
                   'usable_capacity_facilities', 'facilities_with_name', 'facilities_with_address',
                   'valid_geo_rate_pct', 'usable_capacity_rate_pct']
FACILITY_ROWS = [('DSNY', 'BROOKLYN', 469), ('DPR', 'QUEENS', 478), ('NYPD', 'BRONX', 39), ('DOT', 'QUEENS', 105)]


def write_data_root(directory, facility_types=None):
    root = Path(directory) / 'CitySignal_Data'
    (root / 'processed/budget').mkdir(parents=True)
    (root / 'processed/facilities').mkdir(parents=True)
    with (root / 'processed/budget/expense_budget_core_2024_2026_processed.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(BUDGET_HEADER)
        for agency, ps, positions, otps in BUDGET_ROWS:
            writer.writerow([20250630, 2026, agency, 'Personal Service', ps, positions, 0, ps])
            writer.writerow([20250630, 2026, agency, 'Other Than Personal Service', otps, 0, 10, otps])
            writer.writerow([20240630, 2025, agency, 'Personal Service', ps // 2, positions, 0, ps // 2])
    with (root / 'processed/facilities/facilities_core_agency_borough_context.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(FACILITY_HEADER)
        for agency, borough, count in FACILITY_ROWS:
            writer.writerow([agency, borough, count, count, 0, count, count, 100.0, 0.0])
    if facility_types is not None:
        with (root / 'processed/facilities/facilities_processed.csv').open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['uid', 'citysignal_agency', 'borough_analysis', 'facgroup', 'facsubgrp', 'factype'])
            for index, (agency, borough, group, subgroup, kind) in enumerate(facility_types):
                writer.writerow([index, agency, borough, group, subgroup, kind])
    return root


# ---------------------------------------------------------------------------------------- configuration
def ops_test_config(**changes):
    """TEST VALUES ONLY - never used as project information. Starts from the shipped file."""
    data = json.loads(fz.DEFAULT_CONFIG.read_text())
    data['cost_basis']['working_days_per_year'] = 250
    for agency in ('DSNY', 'DPR', 'NYPD', 'HPD', 'DOT'):
        data['allocations'][agency] = {'intervention_budget_usd': 100_000, 'staff_days_available': 100,
                                       'period_label': 'TEST', 'source': 'TEST FIXTURE'}
    for template_id, entry in data['interventions'].items():
        if not template_id.startswith('_'):
            entry.update({'effort_person_days': 2, 'other_costs_usd': 0, 'required_facilities': []})
    data['interventions']['monitor_watch']['required_facilities'] = [{'type': 'agency_facility_in_scope',
                                                                      'min_count': 1}]
    for path, value in changes.items():
        target = data
        keys = path.split('__')
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
    return data


def write_config(directory, data, name='operations_config.test.json'):
    path = Path(directory) / name
    path.write_text(json.dumps(data))
    return path


# ---------------------------------------------------------------------------------------- Gmail
def _b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode()


class FakeGmail:
    """In-memory Gmail: the connected account, an inbox of replies, and everything sent."""

    def __init__(self, address=SYSTEM):
        self.address = address
        self.messages = {}
        self.sent = []
        self.counter = 0

    def _id(self):
        self.counter += 1
        return f'm{self.counter:04d}'

    def add_reply(self, sender, subject, text, authenticated=True, own=False, rfc_id=None):
        message_id = self._id()
        domain = parseaddr(sender)[1].rpartition('@')[2]
        headers = [{'name': 'From', 'value': sender}, {'name': 'Subject', 'value': subject},
                   {'name': 'Message-ID', 'value': rfc_id or f'<{message_id}@mail.test>'}]
        if authenticated and not own:
            headers.append({'name': 'Authentication-Results',
                            'value': f'mx.google.com; dkim=pass header.i=@{domain}; spf=pass; '
                                     f'dmarc=pass (p=NONE) header.from={domain}'})
        self.messages[message_id] = {'id': message_id, 'threadId': 't' + message_id,
                                     'labelIds': ['SENT'] if own else ['INBOX'], 'internalDate': '1795257600000',
                                     'payload': {'mimeType': 'text/plain', 'headers': headers,
                                                 'body': {'data': _b64(text)}}}
        return message_id

    def request(self, method, path, params=None, body=None):
        if path == '/profile':
            return {'emailAddress': self.address}
        if path == '/messages/send':
            message = message_from_bytes(base64.urlsafe_b64decode(body['raw']))
            message_id = self._id()
            record = {'id': message_id, 'threadId': body.get('threadId') or 't' + message_id,
                      'to': message['To'], 'subject': message['Subject'],
                      'text': message.get_payload(decode=True).decode(), 'in_reply_to': message['In-Reply-To']}
            self.sent.append(record)
            self.messages[message_id] = {'id': message_id, 'threadId': record['threadId'], 'labelIds': ['SENT'],
                                         'internalDate': '1795257600000',
                                         'payload': {'mimeType': 'text/plain', 'headers': [
                                             {'name': 'From', 'value': f'CitySignal <{self.address}>'},
                                             {'name': 'Subject', 'value': record['subject']}],
                                             'body': {'data': _b64(record['text'])}}}
            return {'id': message_id, 'threadId': record['threadId']}
        if path == '/messages':
            return {'messages': [{'id': i} for i in self.messages]}
        if path.startswith('/messages/'):
            return copy.deepcopy(self.messages[path.rsplit('/', 1)[1]])
        raise AssertionError(f'unexpected Gmail call {method} {path}')


def gmail_settings(directory, managers=(MANAGER, OPERATIONAL)):
    from action_agent.gmail_channel import GmailSettings
    secret = Path(directory) / 'client.json'
    secret.write_text(json.dumps({'installed': {'client_id': 'test'}}))
    token = Path(directory) / 'token.json'
    token.write_text(json.dumps({'refresh_token': 'test'}))
    return GmailSettings.load(env={'CITYSIGNAL_MANAGER_EMAILS': ','.join(managers),
                                   'CITYSIGNAL_GMAIL_CLIENT_SECRET': str(secret),
                                   'CITYSIGNAL_GMAIL_TOKEN': str(token),
                                   'CITYSIGNAL_APP_URL': 'http://localhost:8501'},
                              env_file=Path(directory) / 'none.env')
