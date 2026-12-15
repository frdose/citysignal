"""Phase 5b action tracking store and Human-in-the-Loop review service.

All approval logic lives here, independent of any user interface, so the Streamlit
approval app, the command-line tool and a future Stage 6 dashboard share one set of
rules. Guarantees enforced by the database itself, not only by this code:

* real-world execution can never be enabled (CHECK constraints): no city service, budget or staff is changed;
* reviews, status events and escalations are append-only (triggers block UPDATE/DELETE);
* an action has an implementation status only once it has been approved.

Approving an action records a management decision. Four analysis tasks (AGENT_TEMPLATES: refresh evidence,
re-run the decision, re-check KPIs, watch a signal) can then be carried out by the Action Agent itself.
start_agent_execution() is the only way in: it needs a recorded manager approval, or the LOW-risk automatic
approval, and logs every attempt in the append-only agent_executions table. Nothing here contacts an external
system, sends a message or changes any agency data.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

SCHEMA_VERSION = '2'
THEMES = ('light', 'dark')
TEXT_SIZES = ('standard', 'large')
# Pastel identity colours. Reviewer colours are never used for risk or status.
PALETTE = ('#F8C8DC', '#D9C7F2', '#BFE0F7', '#C6EBC9', '#FFD9BE', '#BEEDE2', '#CCD5F8', '#F6E7A8',
           '#F4C6C1', '#D6E8B8', '#C9E4F0', '#E8CFF0')
PRESET_COLORS = {'aya': '#F8C8DC', 'asiya': '#D9C7F2', 'rana': '#BFE0F7', 'frdose': '#C6EBC9'}
# Initial CitySignal team (seed-team): name, role, administrator, sign-in email. Administrator flags are a setup
# default and can be changed by an administrator. Real addresses are never kept in the code: the first
# administrator's sign-in email is read from CITYSIGNAL_ADMIN_EMAIL when the team is added (see SEED_EMAIL_ENV).
TEAM = (('Aya', 'strategic_manager', True, None), ('Rana', 'strategic_manager', True, None),
        ('Asiya', 'operational_manager', False, None),
        ('Frdose', 'strategic_manager', True, None))
# Seed reviewers whose sign-in email comes from an environment variable, so a fresh install has someone who can
# sign in. Without it, link an email with: python run_citysignal_action_review.py set-email <name> --email ...
SEED_EMAIL_ENV = {'Frdose': 'CITYSIGNAL_ADMIN_EMAIL'}
# Management levels. Strategic managers decide HIGH-risk and escalation actions (and everything below); tactical
# managers decide MEDIUM-risk actions; operational managers decide LOW-risk actions and update progress. Viewers
# read only.
ROLES = {'viewer': 0, 'operational_manager': 1, 'tactical_manager': 2, 'strategic_manager': 3}
MANAGER_ROLES = ('operational_manager', 'tactical_manager', 'strategic_manager')
ROLE_LABELS = {'viewer': 'Viewer (read only)', 'operational_manager': 'Operational manager',
               'tactical_manager': 'Tactical manager', 'strategic_manager': 'Strategic manager'}
# Sign-in: PBKDF2-SHA256 password hashes; the password itself is never stored.
PASSWORD_ITERATIONS = 240_000
MIN_PASSWORD = 8
SIGN_IN_FAILED = 'Email or password is incorrect'
# Manager responses to early-warning signals. Signals never change decisions; a response records what managers do.
SIGNAL_RESPONSES = {'INVESTIGATE': 'Investigate', 'MONITOR': 'Monitor', 'ESCALATE': 'Escalate',
                    'DISMISS': 'Dismiss'}
REVIEW_DECISIONS = {'APPROVE': 'APPROVED', 'MODIFY': 'APPROVED_MODIFIED', 'REJECT': 'REJECTED', 'DEFER': 'DEFERRED'}
REVIEW_STATUSES = ('PENDING_REVIEW', 'APPROVED', 'APPROVED_MODIFIED', 'REJECTED', 'DEFERRED')
REVIEWABLE = ('PENDING_REVIEW', 'DEFERRED')
APPROVED = ('APPROVED', 'APPROVED_MODIFIED')
STATUSES = ('PENDING', 'IN_PROGRESS', 'COMPLETED', 'BLOCKED', 'CANCELLED')
TRANSITIONS = {
    'PENDING': ('IN_PROGRESS', 'COMPLETED', 'BLOCKED', 'CANCELLED'),
    'IN_PROGRESS': ('COMPLETED', 'BLOCKED', 'CANCELLED'),
    'BLOCKED': ('IN_PROGRESS', 'CANCELLED'),
    'COMPLETED': (),
    'CANCELLED': (),
}
NOTE_REQUIRED = ('COMPLETED', 'BLOCKED', 'CANCELLED')
MAX_COMMENT = 2000


class ReviewError(ValueError):
    """A review or status change that breaks the approval rules."""


class PermissionDenied(ReviewError):
    """The reviewer's role is not allowed to perform this action."""


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _role_list(names):
    return ', '.join("'" + n + "'" for n in names)


_ROLES_SQL = _role_list(ROLES)
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS schema_info (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS action_runs (
    run_id TEXT PRIMARY KEY,
    phase5_run_id TEXT NOT NULL,
    phase5_path TEXT,
    phase5_sha256 TEXT NOT NULL,
    phase4_run_id TEXT,
    run_status TEXT NOT NULL,
    acceptance_status TEXT NOT NULL,
    action_count INTEGER NOT NULL,
    config_sha256 TEXT,
    actions_path TEXT,
    generated_at_utc TEXT NOT NULL,
    imported_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_key TEXT PRIMARY KEY,
    phase5_run_id TEXT NOT NULL,
    action_run_id TEXT NOT NULL REFERENCES action_runs(run_id),
    decision_id TEXT,
    problem_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    scope_label TEXT NOT NULL,
    agency TEXT, complaint_type TEXT, borough TEXT,
    decision TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    quality TEXT NOT NULL,
    review_role TEXT,
    agent_status TEXT,
    signal_score REAL,
    review_priority_rank INTEGER,
    verified_summary TEXT,
    agent_reasoning TEXT,
    agent_uncertainties_json TEXT NOT NULL,
    score_components_json TEXT NOT NULL,
    signals_json TEXT NOT NULL,
    limitations_json TEXT NOT NULL,
    blocking_reasons_json TEXT NOT NULL,
    stale_signals_json TEXT NOT NULL,
    evidence_facts_json TEXT NOT NULL,
    cited_evidence_ids_json TEXT NOT NULL,
    decision_generated_at_utc TEXT NOT NULL,
    superseded_by_phase5_run TEXT
);

CREATE TABLE IF NOT EXISTS actions (
    action_id TEXT PRIMARY KEY,
    action_run_id TEXT NOT NULL REFERENCES action_runs(run_id),
    decision_key TEXT NOT NULL REFERENCES decisions(decision_key),
    phase5_run_id TEXT NOT NULL,
    decision_id TEXT,
    problem_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    scope_label TEXT NOT NULL,
    decision TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    quality TEXT NOT NULL,
    category TEXT NOT NULL,
    template_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    rationale TEXT NOT NULL,
    addresses TEXT NOT NULL,
    success_measure TEXT NOT NULL,
    signal_metric TEXT,
    evidence_ids_json TEXT NOT NULL,
    evidence_facts_json TEXT NOT NULL,
    limitations_json TEXT NOT NULL,
    priority_score REAL NOT NULL,
    priority_band TEXT NOT NULL CHECK (priority_band IN ('P1', 'P2', 'P3', 'P4')),
    priority_components_json TEXT NOT NULL,
    global_rank INTEGER NOT NULL,
    required_role TEXT NOT NULL CHECK (required_role IN ('operational_manager', 'strategic_manager')),
    escalation_required INTEGER NOT NULL CHECK (escalation_required IN (0, 1)),
    escalated_to_role TEXT,
    escalation_reason TEXT,
    suggested_due_date TEXT,
    review_due_date TEXT,
    recheck_date TEXT,
    review_status TEXT NOT NULL CHECK (review_status IN ({_role_list(REVIEW_STATUSES)})),
    final_title TEXT NOT NULL,
    final_description TEXT NOT NULL,
    status TEXT CHECK (status IS NULL OR status IN ({_role_list(STATUSES)})),
    owner TEXT,
    due_date TEXT,
    deferred_until TEXT,
    last_reviewed_by TEXT,
    last_reviewed_role TEXT,
    last_reviewed_at_utc TEXT,
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    execution_status TEXT NOT NULL DEFAULT 'not_configured' CHECK (execution_status = 'not_configured'),
    execution_enabled INTEGER NOT NULL DEFAULT 0 CHECK (execution_enabled = 0),
    CHECK ((status IS NOT NULL) = (review_status IN ('APPROVED', 'APPROVED_MODIFIED')))
);
CREATE INDEX IF NOT EXISTS ix_actions_review ON actions(review_status, priority_score DESC);
CREATE INDEX IF NOT EXISTS ix_actions_status ON actions(status);

CREATE TABLE IF NOT EXISTS reviewers (
    reviewer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    role TEXT NOT NULL CHECK (role IN ({_ROLES_SQL})),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_by TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash TEXT PRIMARY KEY,
    reviewer_id INTEGER NOT NULL REFERENCES reviewers(reviewer_id) ON DELETE CASCADE,
    expires_at_utc TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_expiry ON auth_sessions(expires_at_utc);

CREATE TABLE IF NOT EXISTS action_reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL REFERENCES actions(action_id),
    review_decision TEXT NOT NULL CHECK (review_decision IN ('APPROVE', 'MODIFY', 'REJECT', 'DEFER')),
    resulting_review_status TEXT NOT NULL,
    previous_review_status TEXT NOT NULL,
    reviewer_name TEXT NOT NULL,
    reviewer_role TEXT NOT NULL CHECK (reviewer_role IN ({_role_list(MANAGER_ROLES)})),
    required_role TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    comment TEXT NOT NULL CHECK (length(trim(comment)) > 0),
    original_title TEXT NOT NULL,
    original_description TEXT NOT NULL,
    modified_title TEXT,
    modified_description TEXT,
    deferred_until TEXT,
    owner TEXT,
    due_date TEXT,
    reviewed_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_status_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL REFERENCES actions(action_id),
    from_status TEXT,
    to_status TEXT NOT NULL CHECK (to_status IN ({_role_list(STATUSES)})),
    actor_name TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    note TEXT,
    owner TEXT,
    due_date TEXT,
    occurred_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ui_preferences (
    reviewer_name TEXT PRIMARY KEY,
    theme TEXT NOT NULL DEFAULT 'light' CHECK (theme IN ('light', 'dark')),
    text_size TEXT NOT NULL DEFAULT 'standard' CHECK (text_size IN ('standard', 'large')),
    updated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviewer_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    reviewer_name TEXT NOT NULL,
    event TEXT NOT NULL CHECK (event IN ('REGISTERED', 'ROLE_CHANGED', 'COLOR_CHANGED', 'ACTIVATED',
                                         'DEACTIVATED', 'ADMIN_GRANTED', 'ADMIN_REVOKED')),
    old_value TEXT,
    new_value TEXT,
    actor_name TEXT NOT NULL,
    occurred_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS escalations (
    escalation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL REFERENCES actions(action_id),
    reason_code TEXT NOT NULL CHECK (reason_code IN ('DECISION_ESCALATION', 'REVIEW_OVERDUE', 'ACTION_BLOCKED')),
    reason TEXT NOT NULL,
    to_role TEXT NOT NULL CHECK (to_role IN ('operational_manager', 'strategic_manager')),
    created_at_utc TEXT NOT NULL,
    notification_sent INTEGER NOT NULL DEFAULT 0 CHECK (notification_sent = 0),
    UNIQUE (action_id, reason_code)
);
"""

# Intelligence Operations (feasibility verification, risk-based approval, Gmail channel). Additive tables only.
OPERATIONS_VERSION = '1'
DECISION_TYPES = ('AUTOMATIC', 'HUMAN')
CHANNELS = ('system', 'app', 'cli', 'gmail')
NOTIFICATION_KINDS = ('APPROVAL_REQUEST', 'CONFIRMATION', 'CLARIFICATION', 'SECURITY_ALERT', 'ACTION_UPDATE',
                      'HIGH_RISK_ALERT')
# Addresses on these reserved example domains are placeholders: update emails are never queued for them.
PLACEHOLDER_DOMAINS = ('example.com', 'example.net', 'example.org')
UPDATE_REVIEW_LABELS = {'PENDING_REVIEW': 'Awaiting review', 'APPROVED': 'Approved',
                        'APPROVED_MODIFIED': 'Approved with changes', 'REJECTED': 'Rejected', 'DEFERRED': 'Deferred'}
UPDATE_STATUS_LABELS = {'PENDING': 'Not started', 'IN_PROGRESS': 'In progress', 'COMPLETED': 'Completed',
                        'BLOCKED': 'Blocked', 'CANCELLED': 'Cancelled'}
INBOUND_OUTCOMES = ('APPLIED', 'UNAUTHORIZED', 'INVALID', 'UNKNOWN_CASE', 'NOT_REVIEWABLE', 'REJECTED_BY_RULES',
                    'IGNORED')
AUTO_ACTOR = 'CitySignal approval policy'
AGENT_ACTOR = 'CitySignal Action Agent'
# The only proposed actions the agent may carry out itself: analysis inside CitySignal. Everything else is a
# manager's job. Configuration can shorten this list, never extend it.
AGENT_TEMPLATES = ('refresh_metric', 'refresh_rerun', 'recheck_kpis', 'monitor_watch')
AGENT_EVENTS = ('STARTED', 'COMPLETED', 'RETRY', 'BLOCKED')
AGENT_MAX_ATTEMPTS = 5        # hard ceiling; execution_config.json normally sets a lower one
AGENT_LEASE_HOURS = 12        # a run that never reported back may be started again after this long
OPERATIONS_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS case_refs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL UNIQUE REFERENCES actions(action_id),
    case_ref TEXT UNIQUE,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_assessments (
    assessment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL REFERENCES actions(action_id),
    route TEXT NOT NULL CHECK (route IN ('AUTO_APPROVE', 'HUMAN_APPROVAL', 'FURTHER_ASSESSMENT')),
    feasibility TEXT NOT NULL CHECK (feasibility IN ('FEASIBLE', 'FEASIBLE_WITH_CONDITIONS',
                                                     'NOT_CURRENTLY_FEASIBLE', 'INSUFFICIENT_INFORMATION')),
    budget_status TEXT NOT NULL,
    estimated_cost REAL,
    alternative_status TEXT,
    missing_count INTEGER NOT NULL,
    config_sha256 TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    assessment_json TEXT NOT NULL,
    assessed_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_assessments_action ON action_assessments(action_id, assessment_id);

CREATE TABLE IF NOT EXISTS decision_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_ref TEXT,
    action_id TEXT NOT NULL REFERENCES actions(action_id),
    decision_key TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('APPROVE', 'MODIFY', 'REJECT', 'DEFER', 'AUTO_APPROVE',
                                               'ROUTE_TO_HUMAN', 'FLAG_FOR_ASSESSMENT')),
    decision_type TEXT NOT NULL CHECK (decision_type IN ({_role_list(DECISION_TYPES)})),
    channel TEXT NOT NULL CHECK (channel IN ({_role_list(CHANNELS)})),
    decision_maker TEXT NOT NULL,
    maker_role TEXT NOT NULL,
    previous_review_status TEXT NOT NULL,
    new_review_status TEXT NOT NULL,
    previous_status TEXT,
    new_status TEXT,
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    changes_json TEXT,
    rules_json TEXT,
    source_message_id TEXT,
    occurred_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_decision_log_action ON decision_log(action_id, log_id);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT REFERENCES actions(action_id),
    case_ref TEXT,
    kind TEXT NOT NULL CHECK (kind IN ({_role_list(NOTIFICATION_KINDS)})),
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('QUEUED', 'SENT', 'FAILED')),
    gmail_message_id TEXT,
    gmail_thread_id TEXT,
    related_message_id TEXT,
    body TEXT,
    error TEXT,
    created_at_utc TEXT NOT NULL,
    sent_at_utc TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_approval_request
    ON notifications(action_id, recipient) WHERE kind = 'APPROVAL_REQUEST';
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_reply_per_message
    ON notifications(related_message_id, kind) WHERE related_message_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS inbound_emails (
    gmail_message_id TEXT PRIMARY KEY,
    rfc_message_id TEXT,
    thread_id TEXT,
    sender TEXT,
    subject TEXT,
    received_at_utc TEXT,
    command TEXT,
    case_ref TEXT,
    action_id TEXT,
    outcome TEXT NOT NULL CHECK (outcome IN ({_role_list(INBOUND_OUTCOMES)})),
    detail TEXT,
    processed_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviewer_contact_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    reviewer_name TEXT NOT NULL,
    old_email TEXT,
    new_email TEXT,
    actor_name TEXT NOT NULL,
    occurred_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sign_in_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    reviewer_name TEXT,
    email TEXT NOT NULL,
    event TEXT NOT NULL CHECK (event IN ('SIGNED_IN', 'FAILED', 'PASSWORD_SET', 'PASSWORD_CHANGED',
                                         'PASSWORD_RESET')),
    actor_name TEXT,
    occurred_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signal_responses (
    response_id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id TEXT NOT NULL,
    signal_type TEXT,
    scope_label TEXT,
    attention TEXT,
    period_label TEXT,
    response TEXT NOT NULL CHECK (response IN ('INVESTIGATE', 'MONITOR', 'ESCALATE', 'DISMISS')),
    comment TEXT NOT NULL CHECK (length(trim(comment)) > 0),
    owner TEXT,
    due_date TEXT,
    recheck_date TEXT,
    escalated_to_role TEXT,
    problem_case_id INTEGER,
    reviewer_name TEXT NOT NULL,
    reviewer_role TEXT NOT NULL,
    responded_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_signal_responses ON signal_responses(signal_id, response_id);

CREATE TABLE IF NOT EXISTS agent_executions (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id TEXT NOT NULL REFERENCES actions(action_id),
    template_id TEXT NOT NULL CHECK (template_id IN ({_role_list(AGENT_TEMPLATES)})),
    attempt INTEGER NOT NULL CHECK (attempt BETWEEN 1 AND {AGENT_MAX_ATTEMPTS}),
    event TEXT NOT NULL CHECK (event IN ({_role_list(AGENT_EVENTS)})),
    execution_run TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    approval_mode TEXT NOT NULL CHECK (approval_mode IN ('HUMAN', 'AUTOMATIC')),
    approved_by TEXT NOT NULL,
    approved_role TEXT NOT NULL,
    approved_at_utc TEXT NOT NULL,
    note TEXT NOT NULL,
    outputs_json TEXT,
    occurred_at_utc TEXT NOT NULL,
    CHECK (approval_mode = 'HUMAN' OR risk_level = 'LOW')
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_agent_attempt_start ON agent_executions(action_id, attempt)
    WHERE event = 'STARTED';
CREATE UNIQUE INDEX IF NOT EXISTS ux_agent_attempt_end ON agent_executions(action_id, attempt)
    WHERE event <> 'STARTED';
"""

APPEND_ONLY = ('action_reviews', 'action_status_events', 'escalations', 'reviewer_events',
               'action_assessments', 'decision_log', 'inbound_emails', 'reviewer_contact_events', 'sign_in_events',
               'signal_responses', 'agent_executions')
TRIGGERS = ''.join(f"""
CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table}
BEGIN SELECT RAISE(ABORT, '{table} is an append-only audit table'); END;
CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
BEGIN SELECT RAISE(ABORT, '{table} is an append-only audit table'); END;
""" for table in APPEND_ONLY)

VIEWS = """
DROP VIEW IF EXISTS v_action_dashboard;
CREATE VIEW v_action_dashboard AS
SELECT a.action_id, a.global_rank, a.priority_band, a.priority_score, a.category, a.title AS proposed_title,
       a.final_title, a.final_description, a.rationale, a.success_measure,
       a.review_status, a.status AS implementation_status,
       CASE WHEN a.required_role = 'strategic_manager' THEN a.required_role
            WHEN a.risk_level = 'MEDIUM' THEN 'tactical_manager' ELSE a.required_role END AS required_role,
       a.escalation_required, a.escalated_to_role, a.owner, a.due_date, a.suggested_due_date,
       a.review_due_date, a.recheck_date, a.last_reviewed_by, a.last_reviewed_role, a.last_reviewed_at_utc,
       a.execution_status, a.created_at_utc, a.updated_at_utc,
       d.decision_id, d.problem_id, d.group_id, d.scope_label, d.agency, d.complaint_type, d.borough,
       d.decision, d.risk_level, d.quality, d.review_priority_rank, d.signal_score,
       d.phase5_run_id, a.action_run_id, d.superseded_by_phase5_run,
       (SELECT COUNT(*) FROM escalations e WHERE e.action_id = a.action_id) AS escalation_count,
       a.approval_mode
FROM actions a JOIN decisions d ON d.decision_key = a.decision_key;

DROP VIEW IF EXISTS v_decision_history;
CREATE VIEW v_decision_history AS
SELECT l.log_id AS event_id, 'DECISION' AS event_type, l.action_id, l.decision_key, l.case_ref, l.decision AS event,
       l.decision_type, l.channel, l.decision_maker AS actor_name, l.maker_role AS actor_role,
       l.previous_review_status, l.new_review_status, l.previous_status, l.new_status, l.reason,
       l.changes_json, l.source_message_id, l.occurred_at_utc
FROM decision_log l
UNION ALL
SELECT s.event_id, 'STATUS', s.action_id, a.decision_key, c.case_ref, 'STATUS_CHANGE',
       CASE WHEN s.actor_role = 'system' THEN 'AUTOMATIC' ELSE 'HUMAN' END, 'app', s.actor_name, s.actor_role,
       a.review_status, a.review_status, s.from_status, s.to_status, COALESCE(s.note, ''), NULL, NULL,
       s.occurred_at_utc
FROM action_status_events s JOIN actions a ON a.action_id = s.action_id
LEFT JOIN case_refs c ON c.action_id = s.action_id;

DROP VIEW IF EXISTS v_action_audit;
CREATE VIEW v_action_audit AS
SELECT 'REVIEW' AS event_type, r.review_id AS event_id, r.action_id, r.review_decision AS event,
       r.previous_review_status AS from_state, r.resulting_review_status AS to_state,
       r.reviewer_name AS actor_name, r.reviewer_role AS actor_role, r.comment AS comment,
       r.reviewed_at_utc AS occurred_at_utc
FROM action_reviews r
UNION ALL
SELECT 'STATUS', s.event_id, s.action_id, 'STATUS_CHANGE', s.from_status, s.to_status,
       s.actor_name, s.actor_role, s.note, s.occurred_at_utc
FROM action_status_events s
UNION ALL
SELECT 'ESCALATION', e.escalation_id, e.action_id, e.reason_code, NULL, e.to_role,
       'system', NULL, e.reason, e.created_at_utc
FROM escalations e;
"""

POWERBI_EXPORTS = {
    'fact_actions.csv': 'SELECT * FROM v_action_dashboard ORDER BY global_rank, action_id',
    'dim_decisions.csv': ('SELECT decision_key, phase5_run_id, decision_id, problem_id, group_id, scope_label, agency, '
                          'complaint_type, borough, decision, risk_level, quality, review_role, agent_status, '
                          'signal_score, review_priority_rank, verified_summary, decision_generated_at_utc, '
                          'superseded_by_phase5_run FROM decisions ORDER BY review_priority_rank'),
    'fact_action_reviews.csv': 'SELECT * FROM action_reviews ORDER BY review_id',
    'fact_status_events.csv': 'SELECT * FROM action_status_events ORDER BY event_id',
    'fact_escalations.csv': 'SELECT * FROM escalations ORDER BY escalation_id',
    'fact_audit_trail.csv': 'SELECT * FROM v_action_audit ORDER BY occurred_at_utc, event_type, event_id',
    'dim_action_runs.csv': 'SELECT * FROM action_runs ORDER BY generated_at_utc',
    'dim_reviewers.csv': 'SELECT name, role, color, is_admin, active, created_at_utc FROM reviewers ORDER BY name',
    'fact_reviewer_events.csv': 'SELECT * FROM reviewer_events ORDER BY event_id',
    'fact_decision_log.csv': 'SELECT * FROM decision_log ORDER BY log_id',
    'fact_action_assessments.csv': ('SELECT assessment_id, action_id, route, feasibility, budget_status, estimated_cost,'
                                    ' alternative_status, missing_count, config_sha256, assessed_at_utc'
                                    ' FROM action_assessments ORDER BY assessment_id'),
    'fact_agent_executions.csv': 'SELECT * FROM agent_executions ORDER BY event_id',
}


def _clean(text, field, required=True, limit=MAX_COMMENT):
    if text is None:
        text = ''
    if not isinstance(text, str):
        raise ReviewError(field + ' must be text')
    text = text.strip()
    if required and not text:
        raise ReviewError(field + ' is required')
    if len(text) > limit:
        raise ReviewError(f'{field} must be at most {limit} characters')
    return text or None


def _date(value, field):
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError as error:
        raise ReviewError(field + ' must be an ISO date (YYYY-MM-DD)') from error


def _color(value):
    text = str(value or '').strip().upper()
    if len(text) != 7 or text[0] != '#' or any(c not in '0123456789ABCDEF' for c in text[1:]):
        raise ReviewError('Colour must be a hex value such as #F8C8DC')
    return text


def effective_required_role(required_role, risk_level):
    """The approver an action needs now. The Action Agent stores operational or strategic; MEDIUM-risk actions
    that do not need a strategic manager are decided by a tactical manager."""
    if required_role != 'strategic_manager' and risk_level == 'MEDIUM':
        return 'tactical_manager'
    return required_role


def hash_password(password, salt=None, iterations=PASSWORD_ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), iterations).hex()
    return f'pbkdf2_sha256${iterations}${salt}${digest}'


def verify_password(password, stored):
    try:
        scheme, iterations, salt, digest = str(stored or '').split('$')
        if scheme != 'pbkdf2_sha256':
            return False
        return hmac.compare_digest(hash_password(password or '', salt, int(iterations)).split('$')[3], digest)
    except ValueError:
        return False


def _public(row):
    """A reviewer record without its password hash."""
    if row is None:
        return None
    row = dict(row)
    row['has_password'] = bool(row.pop('password_hash', None))
    return row


def _pastel(hue):
    """Light pastel for a hue (HSL 70% saturation, 87% lightness) as #RRGGBB; charcoal text stays readable."""
    s, l = 0.70, 0.87
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs((hue / 60) % 2 - 1))
    m = l - c / 2
    r, g, b = [(c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x)][int(hue // 60) % 6]
    return '#' + ''.join(f'{round((v + m) * 255):02X}' for v in (r, g, b))


class ActionStore:
    """SQLite-backed tracker. Each method is one short transaction."""

    def __init__(self, path, message_board=None):
        self.path = Path(path)
        # Optional agent message board: review outcomes are broadcast to the other agents.
        self.message_board = message_board
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_path = None
        if self.path.exists() and self.path.stat().st_size > 0:
            if self._needs_migration():
                self.backup_path = self._backup()
            elif self._needs_operations_migration():
                self.backup_path = self._backup(label='operations-v' + OPERATIONS_VERSION)
            elif self._needs_auth_migration():
                self.backup_path = self._backup(label='sign-in-and-tactical-role')
            elif self._needs_widening():
                self.backup_path = self._backup(label='action-update-emails')
        with self._connect() as con:
            con.executescript(SCHEMA + OPERATIONS_SCHEMA)
            self._migrate(con)
            con.executescript(OPERATIONS_SCHEMA)   # indexes of a table rebuilt by the migration
            con.executescript(TRIGGERS)
            con.executescript(VIEWS)
            for key, value in (('schema_version', SCHEMA_VERSION), ('operations_version', OPERATIONS_VERSION)):
                con.execute('INSERT INTO schema_info VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value',
                            (key, value))
        from database.consolidation import migrate_legacy_action_database
        from database.importer import default_db_path
        shared_path = default_db_path()
        if self.path.resolve() == shared_path.resolve():
            legacy_path = Path(__file__).resolve().parent / 'action_tracking.db'
            migrate_legacy_action_database(self.path, legacy_path)

    # ------------------------------------------------------------------ migration (additive only)
    def _columns(self, con, table):
        return {r[1] for r in con.execute(f'PRAGMA table_info({table})').fetchall()}

    def _needs_migration(self):
        con = sqlite3.connect(self.path)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if 'actions' not in tables:
                return False
            return ('detail_json' not in self._columns(con, 'actions')
                    or not {'color', 'is_admin'} <= self._columns(con, 'reviewers')
                    or not {'ui_preferences', 'reviewer_events'} <= tables)
        finally:
            con.close()

    def _needs_operations_migration(self):
        con = sqlite3.connect(self.path)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if 'actions' not in tables:
                return False
            return ('decision_log' not in tables or 'approval_mode' not in self._columns(con, 'actions')
                    or 'email' not in self._columns(con, 'reviewers'))
        finally:
            con.close()

    def _needs_auth_migration(self):
        con = sqlite3.connect(self.path)
        try:
            sql = dict(con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'"
                                   " AND name IN ('reviewers', 'action_reviews')").fetchall())
            if 'reviewers' not in sql:
                return False
            return ('password_hash' not in self._columns(con, 'reviewers')
                    or any('tactical_manager' not in (text or '') for text in sql.values()))
        finally:
            con.close()

    # CHECK constraints widened in existing databases: table -> (marker present once widened, old text, new text).
    WIDENINGS = {
        'reviewers': ('tactical_manager', "role IN ('viewer', 'operational_manager', 'strategic_manager')",
                      'role IN (' + _ROLES_SQL + ')'),
        'action_reviews': ('tactical_manager', "reviewer_role IN ('operational_manager', 'strategic_manager')",
                           'reviewer_role IN (' + _role_list(MANAGER_ROLES) + ')'),
        'notifications': ('HIGH_RISK_ALERT',
                          ("kind IN ('APPROVAL_REQUEST', 'CONFIRMATION', 'CLARIFICATION', 'SECURITY_ALERT')",
                           "kind IN ('APPROVAL_REQUEST', 'CONFIRMATION', 'CLARIFICATION', 'SECURITY_ALERT',"
                           " 'ACTION_UPDATE')"),
                          'kind IN (' + _role_list(NOTIFICATION_KINDS) + ')'),
    }

    def _needs_widening(self):
        con = sqlite3.connect(self.path)
        try:
            sql = dict(con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'").fetchall())
            return any(table in sql and marker not in sql[table] for table, (marker, _, _) in self.WIDENINGS.items())
        finally:
            con.close()

    def _widen_role_checks(self, con):
        """Widen CHECK constraints of an existing database (the tactical_manager role, update emails). SQLite cannot
        alter a CHECK, so the table is copied unchanged into one with the wider constraint (rows, ids and order are
        kept). Views, triggers and indexes are dropped with it and recreated by the constructor straight after."""
        pending = {}
        for table, (marker, old_text, new_text) in self.WIDENINGS.items():
            row = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
            if row is None or marker in row[0]:
                continue
            sql = row[0]
            old_text = next((t for t in ((old_text,) if isinstance(old_text, str) else old_text) if t in sql), None)
            if old_text is None:
                raise RuntimeError(f'Unexpected {table} schema; cannot widen its CHECK constraint safely')
            pending[table] = sql.replace(old_text, new_text).replace(
                f'CREATE TABLE {table}', f'CREATE TABLE {table}__widened', 1)
        if not pending:
            return
        con.execute('BEGIN IMMEDIATE')
        try:
            for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'view'").fetchall():
                con.execute(f'DROP VIEW IF EXISTS {name}')
            for table, sql in pending.items():
                for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = ?",
                                           (table,)).fetchall():
                    con.execute(f'DROP TRIGGER IF EXISTS {name}')
                before = con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                con.execute(sql)
                con.execute(f'INSERT INTO {table}__widened SELECT * FROM {table}')
                if con.execute(f'SELECT COUNT(*) FROM {table}__widened').fetchone()[0] != before:
                    raise RuntimeError('Row count changed while widening ' + table)
                con.execute(f'DROP TABLE {table}')
                con.execute(f'ALTER TABLE {table}__widened RENAME TO {table}')
            con.execute('COMMIT')
        except BaseException:
            con.execute('ROLLBACK')
            raise

    def _backup(self, label=None):
        """Full copy of the database before any schema change; nothing is overwritten."""
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        label = label or f'v{SCHEMA_VERSION}'
        target = self.path.with_name(f'{self.path.stem}.backup-before-{label}-{stamp}{self.path.suffix}')
        source, copy = sqlite3.connect(self.path), sqlite3.connect(target)
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()
        return target

    def _migrate(self, con):
        if 'detail_json' not in self._columns(con, 'actions'):
            con.execute('ALTER TABLE actions ADD COLUMN detail_json TEXT')
        reviewer_columns = self._columns(con, 'reviewers')
        if 'color' not in reviewer_columns:
            con.execute('ALTER TABLE reviewers ADD COLUMN color TEXT')
        if 'is_admin' not in reviewer_columns:
            con.execute('ALTER TABLE reviewers ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1))')
        for row in con.execute('SELECT name FROM reviewers WHERE color IS NULL ORDER BY reviewer_id').fetchall():
            con.execute('UPDATE reviewers SET color = ? WHERE name = ?', (self._next_color(con, row[0]), row[0]))
        # Intelligence Operations: how an approval was given, and each reviewer's email for the Gmail channel.
        if 'approval_mode' not in self._columns(con, 'actions'):
            con.execute("ALTER TABLE actions ADD COLUMN approval_mode TEXT CHECK (approval_mode IS NULL OR "
                        "approval_mode IN ('AUTOMATIC', 'HUMAN'))")
            con.execute("UPDATE actions SET approval_mode = 'HUMAN' WHERE review_status IN "
                        "('APPROVED', 'APPROVED_MODIFIED') AND approval_mode IS NULL")
        if 'email' not in self._columns(con, 'reviewers'):
            con.execute('ALTER TABLE reviewers ADD COLUMN email TEXT')
        # Sign-in and the tactical manager role.
        if 'password_hash' not in self._columns(con, 'reviewers'):
            con.execute('ALTER TABLE reviewers ADD COLUMN password_hash TEXT')
        self._widen_role_checks(con)
        con.execute('CREATE UNIQUE INDEX IF NOT EXISTS ux_reviewer_email ON reviewers(lower(email)) '
                    'WHERE email IS NOT NULL')

    # ------------------------------------------------------------------ plumbing
    @contextmanager
    def _connect(self):
        con = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA foreign_keys = ON')
        try:
            yield con
        finally:
            con.close()

    @contextmanager
    def _transaction(self):
        with self._connect() as con:
            con.execute('BEGIN IMMEDIATE')
            try:
                yield con
            except BaseException:
                con.execute('ROLLBACK')
                raise
            con.execute('COMMIT')

    def _rows(self, sql, params=()):
        with self._connect() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------ import
    def import_action_report(self, report, actions_path=None, now=None):
        """Load a published Phase 5b report. Re-importing the same run changes nothing."""
        if report.get('phase') != '5b' or report.get('execution', {}).get('enabled') is not False:
            raise ReviewError('Not a Phase 5b action report with execution disabled')
        now = now or utc_now()
        with self._transaction() as con:
            if con.execute('SELECT 1 FROM action_runs WHERE run_id = ?', (report['run_id'],)).fetchone():
                return {'run_id': report['run_id'], 'status': 'already_imported', 'actions_added': 0,
                        'actions_refreshed': 0}
            con.execute('INSERT INTO action_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (
                report['run_id'], report['input']['phase5_run_id'], report['input']['path'],
                report['input']['sha256'], report['input'].get('phase4_run_id'), report['status'],
                report.get('acceptance', {}).get('status', 'unknown'), len(report['actions']),
                report['config']['sha256'], str(actions_path) if actions_path else None,
                report['generated_at_utc'], now))
            new_high_risk = []
            for s in report['decision_summaries']:
                values = (
                    s['decision_key'], report['input']['phase5_run_id'], report['run_id'], s['decision_id'],
                    s['problem_id'], s['group_id'], json.dumps(s['scope']), s['scope_label'], s['agency'],
                    s['complaint_type'], s['borough'], s['decision'], s['risk_level'], s['quality'],
                    s['review_role'], s['agent_status'], s['signal_score'], s['review_priority_rank'],
                    s['verified_summary'], s['agent_reasoning'], json.dumps(s['agent_uncertainties']),
                    json.dumps(s['score_components']), json.dumps(s['signals']), json.dumps(s['limitations']),
                    json.dumps(s['blocking_reasons']), json.dumps(s['stale_signals']),
                    json.dumps(s['evidence_facts']), json.dumps(s['cited_evidence_ids']),
                    s['decision_generated_at_utc'], None)
                inserted = con.execute('INSERT OR IGNORE INTO decisions VALUES (' + ','.join('?' * len(values)) + ')',
                                       values).rowcount
                if inserted and str(s['risk_level']).upper() == 'HIGH':
                    new_high_risk.append(s)
                # A newer Phase 5 run for the same scope supersedes older decisions (flag only; reviews stay).
                con.execute('UPDATE decisions SET superseded_by_phase5_run = ? WHERE group_id = ? '
                            'AND phase5_run_id <> ? AND decision_generated_at_utc < ? '
                            'AND superseded_by_phase5_run IS NULL',
                            (report['input']['phase5_run_id'], s['group_id'], report['input']['phase5_run_id'],
                             s['decision_generated_at_utc']))
            added = refreshed = 0
            for a in report['actions']:
                if a['execution'] != {'status': 'not_configured', 'enabled': False, 'action': None}:
                    raise ReviewError('Refusing to import an action with execution configured: ' + a['action_id'])
                if a['review_status'] != 'PENDING_REVIEW' or a['status'] is not None:
                    raise ReviewError('Imported actions must await review: ' + a['action_id'])
                cursor = con.execute(
                    'INSERT OR IGNORE INTO actions (action_id, action_run_id, decision_key, phase5_run_id, decision_id,'
                    ' problem_id, group_id, scope_label, decision, risk_level, quality, category, template_id, sequence,'
                    ' title, description, rationale, addresses, success_measure, signal_metric, evidence_ids_json,'
                    ' evidence_facts_json, limitations_json, priority_score, priority_band, priority_components_json,'
                    ' global_rank, required_role, escalation_required, escalated_to_role, escalation_reason,'
                    ' suggested_due_date, review_due_date, recheck_date, review_status, final_title,'
                    ' final_description, created_at_utc, updated_at_utc, detail_json)'
                    ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
                        a['action_id'], report['run_id'], a['decision_key'], a['phase5_run_id'], a['decision_id'],
                        a['problem_id'], a['group_id'], a['scope_label'], a['decision'], a['risk_level'],
                        a['quality'], a['category'], a['template_id'], a['sequence'], a['title'], a['description'],
                        a['rationale'], a['addresses'], a['success_measure'], a['signal_metric'],
                        json.dumps(a['evidence_ids']), json.dumps(a['evidence_facts']), json.dumps(a['limitations']),
                        a['priority_score'], a['priority_band'], json.dumps(a['priority_components']),
                        a['global_rank'], a['required_role'], int(a['escalation']['required']),
                        a['escalation']['to_role'], a['escalation']['reason'], a['suggested_due_date'],
                        a['review_due_date'], a['recheck_date'], 'PENDING_REVIEW', a['title'], a['description'],
                        now, now, json.dumps(a.get('detail')) if a.get('detail') else None))
                added += cursor.rowcount
                if not cursor.rowcount and a.get('detail'):
                    # Existing action: add the detail it lacks; refresh wording only while nobody has reviewed it.
                    con.execute('UPDATE actions SET detail_json = ? WHERE action_id = ? AND detail_json IS NULL',
                                (json.dumps(a['detail']), a['action_id']))
                    refreshed += con.execute(
                        'UPDATE actions SET title = ?, description = ?, rationale = ?, addresses = ?,'
                        ' success_measure = ?, final_title = ?, final_description = ?, evidence_facts_json = ?,'
                        ' limitations_json = ?, detail_json = ?, updated_at_utc = ?'
                        ' WHERE action_id = ? AND review_status = \'PENDING_REVIEW\' AND final_title = title'
                        ' AND final_description = description AND (title <> ? OR description <> ?)'
                        ' AND NOT EXISTS (SELECT 1 FROM action_reviews r WHERE r.action_id = actions.action_id)',
                        (a['title'], a['description'], a['rationale'], a['addresses'], a['success_measure'],
                         a['title'], a['description'], json.dumps(a['evidence_facts']), json.dumps(a['limitations']),
                         json.dumps(a['detail']), now, a['action_id'], a['title'], a['description'])).rowcount
                if a['escalation']['required']:
                    con.execute('INSERT OR IGNORE INTO escalations (action_id, reason_code, reason, to_role,'
                                ' created_at_utc) VALUES (?, ?, ?, ?, ?)',
                                (a['action_id'], 'DECISION_ESCALATION', a['escalation']['reason'],
                                 a['escalation']['to_role'], now))
            for s in new_high_risk:
                self._queue_decision_alert(con, s, report['actions'], now)
        return {'run_id': report['run_id'], 'status': 'imported', 'actions_added': added,
                'actions_refreshed': refreshed}

    # ------------------------------------------------------------------ reviewers and administration
    def _next_color(self, con, name):
        used = {r[0] for r in con.execute('SELECT color FROM reviewers WHERE color IS NOT NULL').fetchall()}
        preset = PRESET_COLORS.get(str(name).strip().lower())
        if preset and preset not in used:
            return preset
        reserved = set(PRESET_COLORS.values())
        for color in [c for c in PALETTE if c not in reserved] + [c for c in PALETTE if c in reserved]:
            if color not in used:
                return color
        index = 0
        while True:  # beyond the palette: evenly spread pastel hues, still unique
            hue = (index * 137.508) % 360
            color = _pastel(hue)
            if color not in used:
                return color
            index += 1

    def _admin_count(self, con):
        return con.execute('SELECT COUNT(*) FROM reviewers WHERE is_admin = 1 AND active = 1').fetchone()[0]

    def _require_admin(self, con, actor):
        """Administration needs an active administrator, except while none exists (first-time setup)."""
        if self._admin_count(con) == 0:
            return actor or 'setup'
        row = con.execute('SELECT * FROM reviewers WHERE name = ? AND active = 1', (actor,)).fetchone()
        if row is None or not row['is_admin']:
            raise PermissionDenied('Only an administrator can manage reviewers'
                                   + (f'; {actor} is not an administrator' if actor else ''))
        return row['name']

    def _event(self, con, name, event, old, new, actor, now):
        con.execute('INSERT INTO reviewer_events (reviewer_name, event, old_value, new_value, actor_name,'
                    ' occurred_at_utc) VALUES (?, ?, ?, ?, ?, ?)', (name, event, old, new, actor, now))

    def _reviewer_row(self, con, name):
        row = con.execute('SELECT * FROM reviewers WHERE name = ?', (name,)).fetchone()
        if row is None:
            raise ReviewError('Unknown reviewer: ' + str(name))
        return dict(row)

    def register_reviewer(self, name, role, created_by='administrator', now=None, *, actor=None, is_admin=False,
                          color=None):
        """Add a reviewer with a distinct identity colour. Needs an administrator once one exists."""
        name = _clean(name, 'Reviewer name', limit=120)
        if role not in ROLES:
            raise ReviewError('Unknown role: ' + str(role))
        color = _color(color) if color else None
        now = now or utc_now()
        with self._transaction() as con:
            by = self._require_admin(con, actor) if actor or self._admin_count(con) else \
                _clean(created_by, 'created_by', limit=120)
            if con.execute('SELECT 1 FROM reviewers WHERE lower(name) = lower(?)', (name,)).fetchone():
                raise ReviewError('Reviewer already registered: ' + name)
            color = color or self._next_color(con, name)
            con.execute('INSERT INTO reviewers (name, role, created_by, created_at_utc, color, is_admin)'
                        ' VALUES (?, ?, ?, ?, ?, ?)', (name, role, by, now, color, int(bool(is_admin))))
            self._event(con, name, 'REGISTERED', None, f'{role}; colour {color}', by, now)
            if is_admin:
                self._event(con, name, 'ADMIN_GRANTED', None, 'administrator', by, now)
        return self.get_reviewer(name)

    def set_reviewer_role(self, name, role, actor=None, now=None):
        if role not in ROLES:
            raise ReviewError('Unknown role: ' + str(role))
        now = now or utc_now()
        with self._transaction() as con:
            by = self._require_admin(con, actor)
            row = self._reviewer_row(con, name)
            if row['role'] != role:
                con.execute('UPDATE reviewers SET role = ? WHERE name = ?', (role, name))
                self._event(con, name, 'ROLE_CHANGED', row['role'], role, by, now)
        return self.get_reviewer(name)

    def set_reviewer_color(self, name, color, actor=None, now=None):
        """A reviewer may change their own colour; administrators may change anyone's."""
        color = _color(color)
        now = now or utc_now()
        with self._transaction() as con:
            by = actor if actor == name and self._admin_count(con) else self._require_admin(con, actor)
            row = self._reviewer_row(con, name)
            taken = con.execute('SELECT name FROM reviewers WHERE color = ? AND name <> ?', (color, name)).fetchone()
            if taken:
                raise ReviewError(f'Colour {color} is already used by {taken[0]}')
            if row['color'] != color:
                con.execute('UPDATE reviewers SET color = ? WHERE name = ?', (color, name))
                self._event(con, name, 'COLOR_CHANGED', row['color'], color, by, now)
        return self.get_reviewer(name)

    def set_reviewer_admin(self, name, is_admin, actor=None, now=None):
        now = now or utc_now()
        with self._transaction() as con:
            by = self._require_admin(con, actor)
            row = self._reviewer_row(con, name)
            if bool(row['is_admin']) == bool(is_admin):
                return self.get_reviewer(name)
            if not is_admin and row['active'] and self._admin_count(con) <= 1:
                raise ReviewError('Cannot remove the last active administrator')
            con.execute('UPDATE reviewers SET is_admin = ? WHERE name = ?', (int(bool(is_admin)), name))
            self._event(con, name, 'ADMIN_GRANTED' if is_admin else 'ADMIN_REVOKED', None, None, by, now)
        return self.get_reviewer(name)

    def set_reviewer_active(self, name, active, actor=None, now=None):
        now = now or utc_now()
        with self._transaction() as con:
            by = self._require_admin(con, actor)
            row = self._reviewer_row(con, name)
            if bool(row['active']) == bool(active):
                return
            if not active and row['is_admin'] and self._admin_count(con) <= 1:
                raise ReviewError('Cannot deactivate the last active administrator')
            con.execute('UPDATE reviewers SET active = ? WHERE name = ?', (int(bool(active)), name))
            if not active:
                con.execute('DELETE FROM auth_sessions WHERE reviewer_id = ?', (row['reviewer_id'],))
            self._event(con, name, 'ACTIVATED' if active else 'DEACTIVATED', None, None, by, now)

    def seed_team(self, actor=None, now=None):
        """Register the initial CitySignal reviewers that are missing; existing reviewers are left unchanged.

        Runs as one transaction. Once an administrator exists, `actor` must be an administrator; during
        first-time setup (no administrator yet) the whole team, including its administrators, is added."""
        now = now or utc_now()
        added, kept = [], []
        with self._transaction() as con:
            by = self._require_admin(con, actor) if self._admin_count(con) else (actor or 'seed-team')
            for name, role, admin, email in TEAM:
                if con.execute('SELECT 1 FROM reviewers WHERE lower(name) = lower(?)', (name,)).fetchone():
                    kept.append(name)
                    continue
                if not email and name in SEED_EMAIL_ENV:
                    email = (os.environ.get(SEED_EMAIL_ENV[name]) or '').strip().lower() or None
                if email and con.execute('SELECT 1 FROM reviewers WHERE lower(email) = lower(?)', (email,)).fetchone():
                    email = None  # address already linked to someone else: leave it for an administrator
                color = self._next_color(con, name)
                con.execute('INSERT INTO reviewers (name, role, created_by, created_at_utc, color, is_admin, email)'
                            ' VALUES (?, ?, ?, ?, ?, ?, ?)', (name, role, by, now, color, int(admin), email))
                self._event(con, name, 'REGISTERED', None, f'{role}; colour {color}', by, now)
                if admin:
                    self._event(con, name, 'ADMIN_GRANTED', None, 'administrator', by, now)
                added.append(name)
        return {'added': added, 'already_registered': kept}

    def _has_admin(self):
        with self._connect() as con:
            return self._admin_count(con) > 0

    def reviewer_history(self, name=None):
        sql = 'SELECT * FROM reviewer_events' + (' WHERE reviewer_name = ?' if name else '')
        return self._rows(sql + ' ORDER BY event_id DESC', (name,) if name else ())

    def get_reviewer(self, name):
        rows = self._rows('SELECT * FROM reviewers WHERE name = ?', (name,))
        return _public(rows[0]) if rows else None

    def list_reviewers(self, active_only=True):
        rows = self._rows('SELECT * FROM reviewers' + (' WHERE active = 1' if active_only else ''))
        return [_public(r) for r in sorted(rows, key=lambda r: (-ROLES.get(r['role'], 0), r['name']))]

    # ------------------------------------------------------------------ sign-in
    def _account(self, con, email):
        email = str(email or '').strip().lower()
        if not email:
            return email, None
        row = con.execute('SELECT * FROM reviewers WHERE lower(email) = ?', (email,)).fetchone()
        return email, dict(row) if row else None

    def _sign_in_event(self, con, name, email, event, actor, now):
        con.execute('INSERT INTO sign_in_events (reviewer_name, email, event, actor_name, occurred_at_utc)'
                    ' VALUES (?, ?, ?, ?, ?)', (name, email, event, actor, now))

    @staticmethod
    def _auth_token_hash(token):
        return hashlib.sha256(token.encode('utf-8')).hexdigest()

    def create_auth_session(self, reviewer_name, token, expires_at_utc, now=None):
        """Store only a hash of a random browser session token."""
        if not isinstance(token, str) or not token:
            raise ValueError('Authentication token must be a non-empty string')
        now = now or utc_now()
        expires = datetime.fromisoformat(expires_at_utc).astimezone(timezone.utc)
        current = datetime.fromisoformat(now).astimezone(timezone.utc)
        if expires <= current:
            raise ValueError('Authentication session expiry must be in the future')
        expires_at_utc = expires.isoformat(timespec='seconds')
        with self._transaction() as con:
            reviewer = self._reviewer_row(con, reviewer_name)
            if not reviewer['active']:
                raise ReviewError('This reviewer is inactive')
            con.execute('DELETE FROM auth_sessions WHERE expires_at_utc <= ?', (now,))
            con.execute('INSERT INTO auth_sessions (token_hash, reviewer_id, expires_at_utc, created_at_utc)'
                        ' VALUES (?, ?, ?, ?)',
                        (self._auth_token_hash(token), reviewer['reviewer_id'], expires_at_utc, now))
        return expires_at_utc

    def reviewer_for_auth_session(self, token, now=None):
        """Resolve an unexpired browser token to an active reviewer."""
        if not isinstance(token, str) or not token:
            return None
        now = now or utc_now()
        with self._connect() as con:
            row = con.execute(
                'SELECT r.* FROM auth_sessions s JOIN reviewers r ON r.reviewer_id = s.reviewer_id '
                'WHERE s.token_hash = ? AND s.expires_at_utc > ? AND r.active = 1',
                (self._auth_token_hash(token), now),
            ).fetchone()
        return _public(dict(row)) if row else None

    def revoke_auth_session(self, token):
        if not isinstance(token, str) or not token:
            return
        with self._transaction() as con:
            con.execute('DELETE FROM auth_sessions WHERE token_hash = ?', (self._auth_token_hash(token),))

    def account_status(self, email):
        """'ready' (has a password), 'needs_password' (first sign-in), 'inactive' or 'unknown'."""
        with self._connect() as con:
            _, row = self._account(con, email)
        if row is None:
            return 'unknown'
        if not row['active']:
            return 'inactive'
        return 'ready' if row.get('password_hash') else 'needs_password'

    def authenticate(self, email, password, now=None):
        """The active reviewer with this email and password; raises ReviewError otherwise. Attempts are logged."""
        now = now or utc_now()
        with self._transaction() as con:
            email, row = self._account(con, email)
            ok = bool(row and row['active'] and row.get('password_hash')
                      and verify_password(password, row['password_hash']))
            if email:
                self._sign_in_event(con, row['name'] if row else None, email, 'SIGNED_IN' if ok else 'FAILED',
                                    row['name'] if ok else None, now)
        if not ok:
            raise ReviewError(SIGN_IN_FAILED)
        return self.get_reviewer(row['name'])

    def set_password(self, email, new_password, current_password=None, *, confirm=None, actor=None, now=None):
        """Create (first sign-in) or change a password. A password that exists can only be changed with the current
        one, or by an administrator (`actor`)."""
        if not isinstance(new_password, str) or len(new_password) < MIN_PASSWORD:
            raise ReviewError(f'Password must be at least {MIN_PASSWORD} characters')
        if confirm is not None and confirm != new_password:
            raise ReviewError('The two passwords do not match')
        now = now or utc_now()
        with self._transaction() as con:
            email, row = self._account(con, email)
            if row is None or not row['active']:
                raise ReviewError('No active reviewer has this email address')
            if actor and actor != row['name']:
                by, event = self._require_admin(con, actor), 'PASSWORD_RESET'
            elif row.get('password_hash'):
                if not verify_password(current_password, row['password_hash']):
                    raise ReviewError('Current password is incorrect')
                by, event = row['name'], 'PASSWORD_CHANGED'
            else:
                by, event = row['name'], 'PASSWORD_SET'
            con.execute('DELETE FROM auth_sessions WHERE reviewer_id = ?', (row['reviewer_id'],))
            con.execute('UPDATE reviewers SET password_hash = ? WHERE reviewer_id = ?',
                        (hash_password(new_password), row['reviewer_id']))
            self._sign_in_event(con, row['name'], email, event, by, now)
        return self.get_reviewer(row['name'])

    def reset_password(self, name, actor, now=None):
        """Administrator: clear a password so the reviewer creates a new one at their next sign-in."""
        now = now or utc_now()
        with self._transaction() as con:
            by = self._require_admin(con, actor)
            row = self._reviewer_row(con, name)
            con.execute('DELETE FROM auth_sessions WHERE reviewer_id = ?', (row['reviewer_id'],))
            con.execute('UPDATE reviewers SET password_hash = NULL WHERE name = ?', (name,))
            self._sign_in_event(con, name, row.get('email') or '', 'PASSWORD_RESET', by, now)
        return self.get_reviewer(name)

    def sign_in_history(self, limit=100):
        return self._rows(f'SELECT * FROM sign_in_events ORDER BY event_id DESC LIMIT {int(limit)}')

    def reviewer_colors(self):
        return {r['name']: r['color'] for r in self._rows('SELECT name, color FROM reviewers')}

    # ------------------------------------------------------------------ appearance preferences
    def get_preferences(self, name):
        rows = self._rows('SELECT theme, text_size, updated_at_utc FROM ui_preferences WHERE reviewer_name = ?',
                          (name,)) if name else []
        return rows[0] if rows else {'theme': 'light', 'text_size': 'standard', 'updated_at_utc': None}

    def set_preferences(self, name, theme=None, text_size=None, now=None):
        """Each reviewer's own appearance settings. Appearance never affects data or permissions."""
        if theme is not None and theme not in THEMES:
            raise ReviewError('Theme must be light or dark')
        if text_size is not None and text_size not in TEXT_SIZES:
            raise ReviewError('Text size must be standard or large')
        current = self.get_preferences(name)
        with self._transaction() as con:
            self._reviewer_row(con, name)
            con.execute('INSERT INTO ui_preferences (reviewer_name, theme, text_size, updated_at_utc) VALUES (?,?,?,?)'
                        ' ON CONFLICT(reviewer_name) DO UPDATE SET theme = excluded.theme,'
                        ' text_size = excluded.text_size, updated_at_utc = excluded.updated_at_utc',
                        (name, theme or current['theme'], text_size or current['text_size'], now or utc_now()))
        return self.get_preferences(name)

    @staticmethod
    def can_review(reviewer_role, required_role):
        return reviewer_role in MANAGER_ROLES and ROLES[reviewer_role] >= ROLES[required_role]

    def _active_reviewer(self, con, name):
        row = con.execute('SELECT * FROM reviewers WHERE name = ? AND active = 1', (name,)).fetchone()
        if row is None:
            raise PermissionDenied('Not an active registered reviewer: ' + str(name))
        return dict(row)

    # ------------------------------------------------------------------ queries
    def _decode(self, row):
        for key in list(row):
            if key.endswith('_json') and row[key] is not None:
                row[key[:-5]] = json.loads(row.pop(key))
        return row

    def list_actions(self, review_statuses=None, statuses=None, risk_levels=None, bands=None, categories=None,
                     include_superseded=True, decisions=None, agencies=None, boroughs=None, reviewers=None,
                     search=None, due_from=None, due_to=None):
        sql = 'SELECT * FROM v_action_dashboard WHERE 1 = 1'
        params = []
        for column, values in (('review_status', review_statuses), ('implementation_status', statuses),
                               ('risk_level', risk_levels), ('priority_band', bands), ('category', categories),
                               ('decision', decisions), ('agency', agencies), ('borough', boroughs),
                               ('last_reviewed_by', reviewers)):
            if values:
                sql += f' AND {column} IN ({",".join("?" * len(values))})'
                params.extend(values)
        if search and str(search).strip():
            term = '%' + str(search).strip().lower() + '%'
            sql += (' AND (lower(final_title) LIKE ? OR lower(scope_label) LIKE ? OR lower(proposed_title) LIKE ?'
                    ' OR lower(action_id) LIKE ? OR lower(problem_id) LIKE ?)')
            params.extend([term] * 5)
        if due_from:
            sql += ' AND review_due_date >= ?'
            params.append(_date(due_from, 'From date'))
        if due_to:
            sql += ' AND review_due_date <= ?'
            params.append(_date(due_to, 'To date'))
        if not include_superseded:
            sql += ' AND superseded_by_phase5_run IS NULL'
        sql += ' ORDER BY priority_score DESC, review_priority_rank, global_rank, action_id'
        return self._rows(sql, params)

    def pending_queue(self, **filters):
        """Actions awaiting a human decision: HIGH risk first, then MEDIUM, then (rare) LOW whose checks failed.
        Automatically approved LOW-risk actions are APPROVED, so they are never in this queue."""
        rows = self.list_actions(review_statuses=list(REVIEWABLE), **filters)
        order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
        return sorted(rows, key=lambda r: order.get(r['risk_level'], 3))  # stable: keeps priority order inside a tier

    def get_action(self, action_id):
        rows = self._rows('SELECT a.*, d.verified_summary, d.agent_reasoning, d.agent_uncertainties_json, '
                          'd.score_components_json, d.signals_json, d.blocking_reasons_json, d.stale_signals_json, '
                          'd.review_role AS decision_review_role, d.agent_status, d.signal_score, '
                          'd.review_priority_rank, d.agency, d.complaint_type, d.borough, '
                          'd.decision_generated_at_utc, d.superseded_by_phase5_run, d.evidence_facts_json AS '
                          'decision_evidence_facts_json, d.limitations_json AS decision_limitations_json '
                          'FROM actions a JOIN decisions d ON d.decision_key = a.decision_key WHERE a.action_id = ?',
                          (action_id,))
        if not rows:
            return None
        action = self._decode(rows[0])
        action['stored_required_role'] = action['required_role']
        action['required_role'] = effective_required_role(action['required_role'], action['risk_level'])
        follow_up = (action.get('detail') or {}).get('follow_up')
        if isinstance(follow_up, dict) and follow_up.get('approver_role'):
            follow_up['approver_role'] = ROLE_LABELS[action['required_role']]
        if not action.get('evidence_facts'):
            # Case-level actions (assign owner, re-check, refresh) were stored without their own facts; the
            # decision they belong to holds the observed figures. Read-only fallback: nothing is invented.
            inherited = action.get('decision_evidence_facts') or []
            if inherited:
                action['evidence_facts'] = list(inherited)
                action['evidence_facts_source'] = 'decision'
        action['reviews'] = self.review_history(action_id)
        action['status_events'] = self.status_history(action_id)
        action['escalations'] = self._rows('SELECT * FROM escalations WHERE action_id = ? ORDER BY escalation_id',
                                           (action_id,))
        return action

    def review_history(self, action_id):
        return self._rows('SELECT * FROM action_reviews WHERE action_id = ? ORDER BY review_id', (action_id,))

    def status_history(self, action_id):
        return self._rows('SELECT * FROM action_status_events WHERE action_id = ? ORDER BY event_id', (action_id,))

    def audit_trail(self, action_id=None, limit=None):
        sql = 'SELECT * FROM v_action_audit' + (' WHERE action_id = ?' if action_id else '')
        sql += ' ORDER BY occurred_at_utc DESC, event_type, event_id DESC' + (f' LIMIT {int(limit)}' if limit else '')
        return self._rows(sql, (action_id,) if action_id else ())

    def list_escalations(self):
        return self._rows('SELECT e.*, v.scope_label, v.final_title, v.risk_level, v.priority_band, v.review_status,'
                          ' v.implementation_status FROM escalations e JOIN v_action_dashboard v'
                          ' ON v.action_id = e.action_id ORDER BY e.created_at_utc DESC, e.escalation_id DESC')

    def summary(self, today=None):
        today = (today or date.today()).isoformat()
        with self._connect() as con:
            one = lambda sql, p=(): con.execute(sql, p).fetchone()[0]
            return {
                'pending_review': one("SELECT COUNT(*) FROM actions WHERE review_status IN ('PENDING_REVIEW','DEFERRED')"),
                'pending_high_risk': one("SELECT COUNT(*) FROM actions WHERE review_status IN "
                                         "('PENDING_REVIEW','DEFERRED') AND risk_level = 'HIGH'"),
                'pending_p1': one("SELECT COUNT(*) FROM actions WHERE review_status IN ('PENDING_REVIEW','DEFERRED') "
                                  "AND priority_band = 'P1'"),
                'overdue_reviews': one("SELECT COUNT(*) FROM actions WHERE review_status IN "
                                       "('PENDING_REVIEW','DEFERRED') AND review_due_date < ?", (today,)),
                'approved': one("SELECT COUNT(*) FROM actions WHERE review_status IN ('APPROVED','APPROVED_MODIFIED')"),
                'rejected': one("SELECT COUNT(*) FROM actions WHERE review_status = 'REJECTED'"),
                'in_progress': one("SELECT COUNT(*) FROM actions WHERE status = 'IN_PROGRESS'"),
                'blocked': one("SELECT COUNT(*) FROM actions WHERE status = 'BLOCKED'"),
                'completed': one("SELECT COUNT(*) FROM actions WHERE status = 'COMPLETED'"),
                'escalations': one('SELECT COUNT(*) FROM escalations'),
                'total_actions': one('SELECT COUNT(*) FROM actions'),
                'decisions': one('SELECT COUNT(DISTINCT decision_key) FROM actions'),
                'deferred': one("SELECT COUNT(*) FROM actions WHERE review_status = 'DEFERRED'"),
                'approved_modified': one("SELECT COUNT(*) FROM actions WHERE review_status = 'APPROVED_MODIFIED'"),
                'not_started': one("SELECT COUNT(*) FROM actions WHERE status = 'PENDING'"),
                'cancelled': one("SELECT COUNT(*) FROM actions WHERE status = 'CANCELLED'"),
                'high_risk_total': one("SELECT COUNT(*) FROM actions WHERE risk_level = 'HIGH'"),
                'high_risk_open': one("SELECT COUNT(*) FROM actions WHERE risk_level = 'HIGH' AND review_status <> "
                                      "'REJECTED' AND (status IS NULL OR status NOT IN ('COMPLETED', 'CANCELLED'))"),
                'pending_medium': one("SELECT COUNT(*) FROM actions WHERE review_status IN ('PENDING_REVIEW','DEFERRED')"
                                      " AND risk_level = 'MEDIUM'"),
                'pending_low': one("SELECT COUNT(*) FROM actions WHERE review_status IN ('PENDING_REVIEW','DEFERRED')"
                                   " AND risk_level = 'LOW'"),
                'next_review_due': one("SELECT MIN(review_due_date) FROM actions WHERE review_status IN "
                                       "('PENDING_REVIEW','DEFERRED') AND review_due_date >= ?", (today,)),
                'auto_approved': one("SELECT COUNT(*) FROM actions WHERE approval_mode = 'AUTOMATIC'"),
                'human_approved': one("SELECT COUNT(*) FROM actions WHERE approval_mode = 'HUMAN'"
                                      " AND review_status = 'APPROVED'"),
            }

    # ------------------------------------------------------------------ human review
    def review_action(self, action_id, decision, reviewer_name, comment, modified_title=None,
                      modified_description=None, deferred_until=None, owner=None, due_date=None, now=None,
                      channel='app', source_message_id=None):
        """Record one manager decision. Approval records intent; only the agent's own analysis tasks follow from it.

        `channel` says where the decision was made (app, cli or gmail); the same rules apply to all."""
        if channel not in CHANNELS or channel == 'system':
            raise ReviewError('A manager decision must come from the app, the command line or Gmail')
        if decision not in REVIEW_DECISIONS:
            raise ReviewError('Decision must be one of ' + ', '.join(REVIEW_DECISIONS))
        comment = _clean(comment, 'Comment')
        owner = _clean(owner, 'Owner', required=False, limit=200)
        due_date = _date(due_date, 'Due date')
        deferred_until = _date(deferred_until, 'Deferred until')
        now = now or utc_now()
        with self._transaction() as con:
            reviewer = self._active_reviewer(con, reviewer_name)
            row = con.execute('SELECT * FROM actions WHERE action_id = ?', (action_id,)).fetchone()
            if row is None:
                raise ReviewError('Unknown action: ' + str(action_id))
            action = dict(row)
            if reviewer['role'] == 'viewer':
                raise PermissionDenied('Viewers cannot review actions')
            needed = effective_required_role(action['required_role'], action['risk_level'])
            if not self.can_review(reviewer['role'], needed):
                raise PermissionDenied(f"{action['risk_level']}-risk {action['category'].lower()} action requires "
                                       f"{needed} approval; {reviewer_name} is {reviewer['role']}")
            if action['review_status'] not in REVIEWABLE:
                raise ReviewError(f"Action already reviewed ({action['review_status']}); decisions are final")
            title, description = action['final_title'], action['final_description']
            if decision == 'MODIFY':
                new_title = _clean(modified_title, 'Modified title', required=False, limit=300) or title
                new_description = _clean(modified_description, 'Modified description', required=False,
                                         limit=4000) or description
                if (new_title, new_description) == (title, description):
                    raise ReviewError('MODIFY requires a changed title or description')
                title, description = new_title, new_description
            elif modified_title or modified_description:
                raise ReviewError('Only MODIFY may change the action text')
            if decision != 'DEFER' and deferred_until:
                raise ReviewError('Only DEFER may set a deferral date')
            if decision == 'DEFER' and deferred_until and deferred_until < now[:10]:
                raise ReviewError('Deferral date cannot be in the past')
            if decision not in ('APPROVE', 'MODIFY') and (owner or due_date):
                raise ReviewError('Owner and due date are set when approving')
            result = REVIEW_DECISIONS[decision]
            approved = result in APPROVED
            status = 'PENDING' if approved else None
            due = (due_date or action['suggested_due_date']) if approved else None
            updated = con.execute(
                'UPDATE actions SET review_status = ?, final_title = ?, final_description = ?, status = ?, owner = ?,'
                ' due_date = ?, deferred_until = ?, last_reviewed_by = ?, last_reviewed_role = ?,'
                ' last_reviewed_at_utc = ?, updated_at_utc = ?, approval_mode = ?'
                ' WHERE action_id = ? AND review_status = ?',
                (result, title, description, status, owner if approved else None, due,
                 deferred_until if decision == 'DEFER' else None, reviewer['name'], reviewer['role'], now, now,
                 'HUMAN' if approved else None, action_id, action['review_status']))
            if updated.rowcount != 1:
                raise ReviewError('Action changed during review; reload and try again')
            con.execute(
                'INSERT INTO action_reviews (action_id, review_decision, resulting_review_status,'
                ' previous_review_status, reviewer_name, reviewer_role, required_role, risk_level, comment,'
                ' original_title, original_description, modified_title, modified_description, deferred_until,'
                ' owner, due_date, reviewed_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (action_id, decision, result, action['review_status'], reviewer['name'], reviewer['role'],
                 needed, action['risk_level'], comment, action['final_title'],
                 action['final_description'], title if decision == 'MODIFY' else None,
                 description if decision == 'MODIFY' else None, deferred_until if decision == 'DEFER' else None,
                 owner if approved else None, due, now))
            if approved:
                con.execute('INSERT INTO action_status_events (action_id, from_status, to_status, actor_name,'
                            ' actor_role, note, owner, due_date, occurred_at_utc) VALUES (?,?,?,?,?,?,?,?,?)',
                            (action_id, None, 'PENDING', reviewer['name'], reviewer['role'],
                             'Approved. The Action Agent may now carry out this analysis task.'
                             if result == 'APPROVED' and action['template_id'] in AGENT_TEMPLATES else
                             'Approved for tracking. People carry out this action; the agent does not.',
                             owner, due, now))
            changes = None
            if decision == 'MODIFY':
                changes = {'title': [action['final_title'], title], 'description': [action['final_description'],
                                                                                      description]}
            self._log_decision(con, action, decision, 'HUMAN', channel, reviewer['name'], reviewer['role'],
                               result, status, comment, changes=changes, source_message_id=source_message_id,
                               now=now, extra={'owner': owner if approved else None, 'due_date': due,
                                               'deferred_until': deferred_until if decision == 'DEFER' else None})
            verb = {'APPROVE': 'Approved', 'MODIFY': 'Approved with changes', 'REJECT': 'Rejected',
                    'DEFER': 'Deferred'}[decision]
            self._queue_action_update(con, action_id, f"{verb} by {reviewer['name']} "
                                      f"({ROLE_LABELS[reviewer['role']]}) via {channel}.", comment, now)
        self._broadcast('action_review', action, {
            'action_id': action_id, 'problem_id': action['problem_id'], 'review_decision': decision,
            'review_status': result, 'reviewer_role': reviewer['role'], 'risk_level': action['risk_level'],
            'title': title, 'reviewed_at_utc': now,
            'summary': f"{result}: {title} ({action['risk_level']} risk, {reviewer['role']})"})
        return self.get_action(action_id)

    def _broadcast(self, topic, action, payload, sender='human_reviewer'):
        """Tell the other agents what happened to a case. Never blocks the review itself."""
        if self.message_board is None:
            return
        try:
            self.message_board.post(sender, 'all', 'outcome', topic, action['group_id'], payload,
                                    source_run=action.get('phase5_run_id'))
        except Exception:  # noqa: BLE001 - the review is already committed
            pass

    # ------------------------------------------------------------------ Intelligence Operations
    def _case_ref(self, con, action_id, now):
        """Short, stable reference (CASE-001) used in emails and replies; one per proposed action."""
        row = con.execute('SELECT case_ref FROM case_refs WHERE action_id = ?', (action_id,)).fetchone()
        if row:
            return row[0]
        seq = con.execute('INSERT INTO case_refs (action_id, created_at_utc) VALUES (?, ?)', (action_id, now)).lastrowid
        ref = f'CASE-{seq:03d}'
        con.execute('UPDATE case_refs SET case_ref = ? WHERE seq = ?', (ref, seq))
        return ref

    def case_ref(self, action_id, now=None):
        with self._transaction() as con:
            if not con.execute('SELECT 1 FROM actions WHERE action_id = ?', (action_id,)).fetchone():
                raise ReviewError('Unknown action: ' + str(action_id))
            return self._case_ref(con, action_id, now or utc_now())

    def case_refs(self):
        return {r['action_id']: r['case_ref'] for r in self._rows('SELECT action_id, case_ref FROM case_refs')}

    def action_id_for_case(self, case_ref):
        rows = self._rows('SELECT action_id FROM case_refs WHERE upper(case_ref) = upper(?)', (str(case_ref).strip(),))
        return rows[0]['action_id'] if rows else None

    def _log_decision(self, con, action, decision, decision_type, channel, maker, role, new_review_status,
                      new_status, reason, changes=None, rules=None, source_message_id=None, now=None, extra=None):
        now = now or utc_now()
        if extra:
            changes = {**(changes or {}), **{k: v for k, v in extra.items() if v}} or None
        con.execute(
            'INSERT INTO decision_log (case_ref, action_id, decision_key, decision, decision_type, channel,'
            ' decision_maker, maker_role, previous_review_status, new_review_status, previous_status, new_status,'
            ' reason, changes_json, rules_json, source_message_id, occurred_at_utc)'
            ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (self._case_ref(con, action['action_id'], now), action['action_id'], action['decision_key'], decision,
             decision_type, channel, maker, role, action['review_status'], new_review_status, action['status'],
             new_status, reason, json.dumps(changes) if changes else None, json.dumps(rules) if rules else None,
             source_message_id, now))

    # ------------------------------------------------------------------ update emails
    @staticmethod
    def is_placeholder_email(email):
        domain = str(email or '').rpartition('@')[2].lower()
        return not domain or domain in PLACEHOLDER_DOMAINS

    def _owner_email(self, con, owner):
        """The email of an action's owner: a registered reviewer's name or email, or an address typed as owner."""
        owner = str(owner or '').strip()
        if not owner:
            return None
        row = con.execute('SELECT email FROM reviewers WHERE active = 1 AND (lower(name) = lower(?) OR'
                          ' lower(email) = lower(?))', (owner, owner)).fetchone()
        if row and row[0]:
            return row[0].lower()
        local, _, domain = owner.partition('@')
        return owner.lower() if local and '.' in domain and ' ' not in owner else None

    def update_recipients(self, owner):
        """(email, reason) for an action update: its owner and every active strategic manager, placeholders left out."""
        with self._connect() as con:
            return self._update_recipients(con, owner)

    def _update_recipients(self, con, owner):
        recipients = {}
        owner_email = self._owner_email(con, owner)
        if owner_email:
            recipients[owner_email] = 'you are the owner of this action'
        for (email,) in con.execute("SELECT email FROM reviewers WHERE active = 1 AND role = 'strategic_manager'"
                                    " AND email IS NOT NULL ORDER BY name").fetchall():
            recipients.setdefault(email.lower(), 'you are a strategic manager')
        return [(e, why) for e, why in recipients.items() if not self.is_placeholder_email(e)]

    def _queue_action_update(self, con, action_id, headline, note, now):
        """Queue one update email per recipient, in the same transaction as the change it describes."""
        action = dict(con.execute('SELECT * FROM actions WHERE action_id = ?', (action_id,)).fetchone())
        ref = self._case_ref(con, action_id, now)
        subject = f'[CitySignal] Action update: {action["final_title"][:90]} ({ref})'
        lines = [
            f'CitySignal action update · {ref}', '', headline, '',
            f'Action: {action["final_title"]}',
            f'Scope: {action["scope_label"]} · {action["risk_level"]} risk · priority {action["priority_band"]}',
            f'Decision: {UPDATE_REVIEW_LABELS.get(action["review_status"], action["review_status"])}'
            + (f' · Progress: {UPDATE_STATUS_LABELS.get(action["status"], action["status"])}' if action['status'] else ''),
            f'Owner: {action["owner"] or "Not assigned"} · Due: {action["due_date"] or "not set"}',
        ]
        if note:
            lines.append(f'Note: {note}')
        lines.append(f'Recorded: {now} (UTC)')
        for email, why in self._update_recipients(con, action['owner']):
            body = '\n'.join(lines + ['', f'You receive this because {why}.',
                                      'This is a notice only: replies to it are not processed. '
                                      'CitySignal only carries out approved analysis tasks; it never changes a city service.'])
            con.execute('INSERT INTO notifications (action_id, case_ref, kind, recipient, subject, status, body,'
                        ' created_at_utc) VALUES (?,?,?,?,?,?,?,?)',
                        (action_id, ref, 'ACTION_UPDATE', email, subject, 'QUEUED', body, now))

    # ------------------------------------------------------------------ high-risk alerts
    def alert_recipients(self):
        with self._connect() as con:
            return self._alert_recipients(con)

    def _alert_recipients(self, con):
        """Every active strategic manager with a real (non-placeholder) email."""
        rows = con.execute("SELECT email FROM reviewers WHERE active = 1 AND role = 'strategic_manager'"
                           " AND email IS NOT NULL ORDER BY name").fetchall()
        return list(dict.fromkeys(e.lower() for (e,) in rows if not self.is_placeholder_email(e)))

    def _queue_alert(self, con, alert_ref, subject, lines, now):
        """Queue one HIGH_RISK_ALERT per strategic manager; never twice for the same problem and recipient."""
        body = '\n'.join(lines + ['', 'You receive this because you are a strategic manager.',
                                  'This is a notice only: replies to it are not processed. '
                                  'Open CitySignal to review the problem and decide on its actions.'])
        queued = 0
        for email in self._alert_recipients(con):
            if con.execute("SELECT 1 FROM notifications WHERE kind = 'HIGH_RISK_ALERT' AND case_ref = ?"
                           " AND recipient = ?", (alert_ref, email)).fetchone():
                continue
            con.execute('INSERT INTO notifications (action_id, case_ref, kind, recipient, subject, status, body,'
                        ' created_at_utc) VALUES (?,?,?,?,?,?,?,?)',
                        (None, alert_ref, 'HIGH_RISK_ALERT', email, subject, 'QUEUED', body, now))
            queued += 1
        return queued

    def _queue_decision_alert(self, con, s, actions, now):
        proposed = [a for a in actions if a['decision_key'] == s['decision_key']]
        lines = [f'CitySignal HIGH-RISK alert · {s["scope_label"]}', '',
                 'The decision agent rated this problem HIGH risk.', '',
                 f'Problem: {s["scope_label"]} ({s["agency"]} · {s["complaint_type"]} · {s["borough"]})',
                 f'Decision: {s["decision"]} · quality {s["quality"]} · review by {s["review_role"]}']
        if s.get('verified_summary'):
            lines.append(f'Summary: {s["verified_summary"]}')
        if proposed:
            lines += ['', 'Proposed actions awaiting a decision:']
            lines += [f'  - {a["title"]} (priority {a["priority_band"]})' for a in proposed]
        lines.append(f'Recorded: {now} (UTC)')
        subject = f'[CitySignal] HIGH-RISK alert: {s["scope_label"][:90]}'
        return self._queue_alert(con, 'DECISION:' + s['decision_key'], subject, lines, now)

    def queue_high_risk_problem_alert(self, problem_id, title, agency, service, borough, evidence=None, now=None):
        """Alert the strategic managers about a HIGH-risk problem registered in the app. Returns emails queued."""
        now = now or utc_now()
        lines = [f'CitySignal HIGH-RISK alert · problem #{problem_id}', '',
                 'A problem was registered as HIGH risk.', '',
                 f'Problem: {title}', f'Scope: {agency} · {service} · {borough}']
        if evidence:
            lines.append(f'Evidence: {str(evidence)[:1500]}')
        lines.append(f'Recorded: {now} (UTC)')
        subject = f'[CitySignal] HIGH-RISK alert: {str(title)[:90]} (problem #{problem_id})'
        with self._transaction() as con:
            return self._queue_alert(con, f'PROBLEM:{problem_id}', subject, lines, now)

    def latest_assessment(self, action_id):
        rows = self._rows('SELECT assessment_json FROM action_assessments WHERE action_id = ?'
                          ' ORDER BY assessment_id DESC LIMIT 1', (action_id,))
        return json.loads(rows[0]['assessment_json']) if rows else None

    def latest_assessments(self):
        rows = self._rows('SELECT a.action_id, a.assessment_json FROM action_assessments a JOIN ('
                          'SELECT action_id, MAX(assessment_id) AS last FROM action_assessments GROUP BY action_id) m'
                          ' ON m.last = a.assessment_id')
        return {r['action_id']: json.loads(r['assessment_json']) for r in rows}

    def record_assessment(self, action_id, assessment, now=None):
        """Store a feasibility assessment and apply its approval route in one transaction.

        Automatic approval is re-checked here against the database (defence in depth): only a
        PENDING_REVIEW action that no manager has reviewed, that is LOW risk (MEDIUM and HIGH always need
        a human) and not an escalation, and whose assessment route is AUTO_APPROVE is approved. Everything else stays
        awaiting a human decision. Unchanged assessments are not stored twice."""
        now = now or utc_now()
        route = assessment['approval']['route']
        content = {k: v for k, v in assessment.items() if k != 'assessed_at_utc'}
        digest = hashlib.sha256(json.dumps(content, sort_keys=True, default=str).encode()).hexdigest()
        with self._transaction() as con:
            row = con.execute('SELECT * FROM actions WHERE action_id = ?', (action_id,)).fetchone()
            if row is None:
                raise ReviewError('Unknown action: ' + str(action_id))
            action = dict(row)
            ref = self._case_ref(con, action_id, now)
            previous = con.execute('SELECT route, content_sha256 FROM action_assessments WHERE action_id = ?'
                                   ' ORDER BY assessment_id DESC LIMIT 1', (action_id,)).fetchone()
            if previous and previous['content_sha256'] == digest:
                return {'action_id': action_id, 'case_ref': ref, 'result': 'unchanged', 'route': route}
            con.execute(
                'INSERT INTO action_assessments (action_id, route, feasibility, budget_status, estimated_cost,'
                ' alternative_status, missing_count, config_sha256, content_sha256, assessment_json, assessed_at_utc)'
                ' VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (action_id, route, assessment['feasibility']['status'], assessment['budget']['status'],
                 assessment['budget']['estimated_cost']['value'], (assessment.get('alternative') or {}).get('status'),
                 len(assessment['missing_information']), assessment['config_sha256'], digest,
                 json.dumps(assessment, default=str), now))
            if action['review_status'] not in REVIEWABLE:
                return {'action_id': action_id, 'case_ref': ref, 'result': 'recorded', 'route': route}
            reviewed = con.execute('SELECT COUNT(*) FROM action_reviews WHERE action_id = ?', (action_id,)).fetchone()[0]
            rules = assessment['approval']['rules']
            if (route == 'AUTO_APPROVE' and action['review_status'] == 'PENDING_REVIEW' and not reviewed
                    and action['risk_level'] == 'LOW' and not action['escalation_required']
                    and all(r['passed'] is True for r in rules)):
                note = 'Automatically approved: ' + '; '.join(assessment['approval']['reasons'])
                due = action['suggested_due_date']
                updated = con.execute(
                    "UPDATE actions SET review_status = 'APPROVED', status = 'PENDING', due_date = ?,"
                    " last_reviewed_by = ?, last_reviewed_role = 'system', last_reviewed_at_utc = ?,"
                    " updated_at_utc = ?, approval_mode = 'AUTOMATIC'"
                    " WHERE action_id = ? AND review_status = 'PENDING_REVIEW'",
                    (due, AUTO_ACTOR, now, now, action_id))
                if updated.rowcount != 1:
                    raise ReviewError('Action changed during assessment; reload and try again')
                con.execute('INSERT INTO action_status_events (action_id, from_status, to_status, actor_name,'
                            ' actor_role, note, owner, due_date, occurred_at_utc) VALUES (?,?,?,?,?,?,?,?,?)',
                            (action_id, None, 'PENDING', AUTO_ACTOR, 'system',
                             note + '. Visible to managers. CitySignal changes no city service.', None, due, now))
                self._log_decision(con, action, 'AUTO_APPROVE', 'AUTOMATIC', 'system', AUTO_ACTOR, 'system',
                                   'APPROVED', 'PENDING', note, rules=rules, now=now)
                self._queue_action_update(con, action_id, 'Approved automatically by the CitySignal approval policy '
                                          '(LOW risk, every check passed).', note, now)
                result = 'auto_approved'
            else:
                decision = 'FLAG_FOR_ASSESSMENT' if route == 'FURTHER_ASSESSMENT' else 'ROUTE_TO_HUMAN'
                if previous is None or previous['route'] != route:
                    self._log_decision(con, action, decision, 'AUTOMATIC', 'system', AUTO_ACTOR, 'system',
                                       action['review_status'], action['status'],
                                       '; '.join(assessment['approval']['reasons']) or assessment['approval']['label'],
                                       rules=rules, now=now)
                result = 'routed'
        if result == 'auto_approved':
            self._broadcast('action_review', action, {
                'action_id': action_id, 'problem_id': action['problem_id'], 'review_decision': 'AUTO_APPROVE',
                'review_status': 'APPROVED', 'reviewer_role': 'system', 'risk_level': action['risk_level'],
                'title': action['final_title'], 'reviewed_at_utc': now,
                'summary': f"APPROVED automatically: {action['final_title']} ({action['risk_level']} risk)"},
                sender='action_agent')
        return {'action_id': action_id, 'case_ref': ref, 'result': result, 'route': route}

    def decision_history(self, action_id=None, decision_key=None):
        sql, params = 'SELECT * FROM v_decision_history WHERE 1 = 1', []
        if action_id:
            sql += ' AND action_id = ?'
            params.append(action_id)
        if decision_key:
            sql += ' AND decision_key = ?'
            params.append(decision_key)
        rows = self._rows(sql + ' ORDER BY occurred_at_utc, event_type, event_id', params)
        for row in rows:
            row['changes'] = json.loads(row.pop('changes_json')) if row.get('changes_json') else None
        return rows

    # ------------------------------------------------------------------ reviewer email (Gmail channel)
    def set_reviewer_email(self, name, email, actor=None, now=None):
        """A reviewer may set their own email; administrators may set anyone's."""
        email = _clean(email, 'Email', required=False, limit=254)
        if email:
            email = email.lower()
            local, _, domain = email.partition('@')
            if not local or '.' not in domain or ' ' in email:
                raise ReviewError('Email must look like name@example.com')
        now = now or utc_now()
        with self._transaction() as con:
            by = actor if actor == name and self._admin_count(con) else self._require_admin(con, actor)
            row = self._reviewer_row(con, name)
            if email:
                taken = con.execute('SELECT name FROM reviewers WHERE lower(email) = ? AND name <> ?',
                                    (email, name)).fetchone()
                if taken:
                    raise ReviewError(f'{email} is already registered to {taken[0]}')
            if (row.get('email') or None) != email:
                con.execute('UPDATE reviewers SET email = ? WHERE name = ?', (email, name))
                con.execute('INSERT INTO reviewer_contact_events (reviewer_name, old_email, new_email, actor_name,'
                            ' occurred_at_utc) VALUES (?, ?, ?, ?, ?)', (name, row.get('email'), email, by, now))
        return self.get_reviewer(name)

    def reviewer_by_email(self, email):
        rows = self._rows('SELECT * FROM reviewers WHERE lower(email) = lower(?) AND active = 1',
                          (str(email or '').strip(),))
        return _public(rows[0]) if rows else None

    # ------------------------------------------------------------------ notifications and inbound email
    def queue_notification(self, kind, recipient, subject, action_id=None, case_ref=None, related_message_id=None,
                           body=None, now=None):
        """Queue one email. Returns None when the same approval request or reply was already queued."""
        now = now or utc_now()
        with self._transaction() as con:
            try:
                cursor = con.execute(
                    'INSERT INTO notifications (action_id, case_ref, kind, recipient, subject, status,'
                    ' related_message_id, body, created_at_utc) VALUES (?,?,?,?,?,?,?,?,?)',
                    (action_id, case_ref, kind, recipient.lower(), subject, 'QUEUED', related_message_id, body, now))
            except sqlite3.IntegrityError:
                return None
            return cursor.lastrowid

    def mark_notification(self, notification_id, status, gmail_message_id=None, gmail_thread_id=None, error=None,
                          now=None):
        if status not in ('SENT', 'FAILED', 'QUEUED'):
            raise ReviewError('Unknown notification status')
        with self._transaction() as con:
            con.execute('UPDATE notifications SET status = ?, gmail_message_id = COALESCE(?, gmail_message_id),'
                        ' gmail_thread_id = COALESCE(?, gmail_thread_id), error = ?, sent_at_utc = ?'
                        ' WHERE notification_id = ?',
                        (status, gmail_message_id, gmail_thread_id, error,
                         (now or utc_now()) if status == 'SENT' else None, notification_id))

    def notifications(self, action_id=None, kind=None, status=None):
        sql, params = 'SELECT * FROM notifications WHERE 1 = 1', []
        for column, value in (('action_id', action_id), ('kind', kind), ('status', status)):
            if value:
                sql += f' AND {column} = ?'
                params.append(value)
        return self._rows(sql + ' ORDER BY notification_id', params)

    def outbound_message_ids(self):
        return {r['gmail_message_id'] for r in self._rows('SELECT gmail_message_id FROM notifications'
                                                          ' WHERE gmail_message_id IS NOT NULL')}

    def inbound_seen(self, gmail_message_id, rfc_message_id=None):
        rows = self._rows('SELECT 1 FROM inbound_emails WHERE gmail_message_id = ? OR (rfc_message_id IS NOT NULL'
                          ' AND rfc_message_id = ?)', (gmail_message_id, rfc_message_id or ''))
        return bool(rows)

    def record_inbound(self, gmail_message_id, outcome, sender=None, subject=None, rfc_message_id=None,
                       thread_id=None, received_at_utc=None, command=None, case_ref=None, action_id=None,
                       detail=None, now=None):
        """Remember a processed email so it is never applied twice. Returns False if it was already recorded."""
        if outcome not in INBOUND_OUTCOMES:
            raise ReviewError('Unknown inbound outcome')
        with self._transaction() as con:
            try:
                con.execute('INSERT INTO inbound_emails VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                            (gmail_message_id, rfc_message_id, thread_id, sender, subject, received_at_utc,
                             command, case_ref, action_id, outcome, (detail or '')[:2000], now or utc_now()))
            except sqlite3.IntegrityError:
                return False
        return True

    def inbound_emails(self, limit=50):
        return self._rows(f'SELECT * FROM inbound_emails ORDER BY processed_at_utc DESC LIMIT {int(limit)}')

    # ------------------------------------------------------------------ early-warning responses
    def record_signal_response(self, signal, response, reviewer_name, comment, owner=None, due_date=None,
                               recheck_date=None, problem_case_id=None, now=None):
        """A manager's response to an early-warning signal (append-only). Viewers cannot respond; dismissing a
        signal at the highest attention level needs a tactical or strategic manager."""
        if response not in SIGNAL_RESPONSES:
            raise ReviewError('Response must be one of ' + ', '.join(SIGNAL_RESPONSES))
        comment = _clean(comment, 'Comment')
        owner = _clean(owner, 'Owner', required=False, limit=200)
        due_date = _date(due_date, 'Due date')
        recheck_date = _date(recheck_date, 'Re-check date')
        now = now or utc_now()
        if response == 'INVESTIGATE' and not owner:
            raise ReviewError('Name who will investigate')
        if response == 'MONITOR' and not recheck_date:
            raise ReviewError('Choose when to check the signal again')
        for value, field in ((due_date, 'Due date'), (recheck_date, 'Re-check date')):
            if value and value < now[:10]:
                raise ReviewError(field + ' cannot be in the past')
        with self._transaction() as con:
            reviewer = self._active_reviewer(con, reviewer_name)
            if reviewer['role'] not in MANAGER_ROLES:
                raise PermissionDenied('Viewers cannot respond to early-warning signals')
            if response == 'DISMISS' and signal.get('attention') == 'investigate' and                     ROLES[reviewer['role']] < ROLES['tactical_manager']:
                raise PermissionDenied('Dismissing a signal marked "Investigate" needs a tactical or strategic manager')
            con.execute(
                'INSERT INTO signal_responses (signal_id, signal_type, scope_label, attention, period_label, response,'
                ' comment, owner, due_date, recheck_date, escalated_to_role, problem_case_id, reviewer_name,'
                ' reviewer_role, responded_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (signal['signal_id'], signal.get('type_label'), signal.get('scope_label'), signal.get('attention'),
                 (signal.get('period') or {}).get('label'), response, comment,
                 owner if response == 'INVESTIGATE' else None, due_date if response == 'INVESTIGATE' else None,
                 recheck_date if response == 'MONITOR' else None,
                 'strategic_manager' if response == 'ESCALATE' else None, problem_case_id,
                 reviewer['name'], reviewer['role'], now))
        if self.message_board is not None:
            try:
                self.message_board.post('human_reviewer', 'all', 'outcome', 'signal_response', signal['signal_id'],
                                        {'signal_id': signal['signal_id'], 'response': response,
                                         'reviewer_role': reviewer['role'],
                                         'summary': f"{SIGNAL_RESPONSES[response]}: {signal.get('type_label')} · "
                                                    f"{signal.get('scope_label')}"})
            except Exception:  # noqa: BLE001 - the response is already committed
                pass
        return self.signal_responses(signal['signal_id'])[0]

    def signal_responses(self, signal_id=None):
        """Responses, newest first."""
        sql = 'SELECT * FROM signal_responses' + (' WHERE signal_id = ?' if signal_id else '')
        return self._rows(sql + ' ORDER BY response_id DESC', (signal_id,) if signal_id else ())

    def latest_signal_responses(self):
        return {r['signal_id']: r for r in self._rows(
            'SELECT s.* FROM signal_responses s JOIN (SELECT signal_id, MAX(response_id) AS last FROM signal_responses'
            ' GROUP BY signal_id) m ON m.last = s.response_id')}

    # ------------------------------------------------------------------ implementation tracking
    def update_status(self, action_id, new_status, actor_name, note=None, owner=None, due_date=None, now=None):
        """Move an approved action through PENDING -> IN_PROGRESS -> COMPLETED / BLOCKED / CANCELLED."""
        if new_status not in STATUSES:
            raise ReviewError('Status must be one of ' + ', '.join(STATUSES))
        note = _clean(note, 'Note', required=new_status in NOTE_REQUIRED)
        owner = _clean(owner, 'Owner', required=False, limit=200)
        due_date = _date(due_date, 'Due date')
        now = now or utc_now()
        with self._transaction() as con:
            actor = self._active_reviewer(con, actor_name)
            if actor['role'] == 'viewer':
                raise PermissionDenied('Viewers cannot update action status')
            row = con.execute('SELECT * FROM actions WHERE action_id = ?', (action_id,)).fetchone()
            if row is None:
                raise ReviewError('Unknown action: ' + str(action_id))
            action = dict(row)
            if action['review_status'] not in APPROVED:
                raise ReviewError('Only approved actions can be tracked; review it first')
            current = action['status']
            if new_status not in TRANSITIONS[current]:
                allowed = ', '.join(TRANSITIONS[current]) or 'none (final status)'
                raise ReviewError(f'Cannot move from {current} to {new_status}; allowed: {allowed}')
            owner = owner or action['owner']
            due_date = due_date or action['due_date']
            updated = con.execute('UPDATE actions SET status = ?, owner = ?, due_date = ?, updated_at_utc = ?'
                                  ' WHERE action_id = ? AND status = ?',
                                  (new_status, owner, due_date, now, action_id, current))
            if updated.rowcount != 1:
                raise ReviewError('Action changed during update; reload and try again')
            con.execute('INSERT INTO action_status_events (action_id, from_status, to_status, actor_name, actor_role,'
                        ' note, owner, due_date, occurred_at_utc) VALUES (?,?,?,?,?,?,?,?,?)',
                        (action_id, current, new_status, actor['name'], actor['role'], note, owner, due_date, now))
            self._queue_action_update(
                con, action_id, f"Progress: {UPDATE_STATUS_LABELS[current]} → {UPDATE_STATUS_LABELS[new_status]}, "
                                f"updated by {actor['name']} ({ROLE_LABELS[actor['role']]}).", note, now)
            if new_status == 'BLOCKED':
                to_role = 'strategic_manager' if action['risk_level'] == 'HIGH' else action['required_role']
                con.execute('INSERT OR IGNORE INTO escalations (action_id, reason_code, reason, to_role,'
                            ' created_at_utc) VALUES (?, ?, ?, ?, ?)',
                            (action_id, 'ACTION_BLOCKED', 'Blocked by ' + actor['name'] + ': ' + note, to_role, now))
        self._broadcast('action_status', action, {
            'action_id': action_id, 'problem_id': action['problem_id'], 'from_status': current,
            'to_status': new_status, 'actor_role': actor['role'], 'updated_at_utc': now,
            'summary': f"Action {new_status} (was {current}): {action['final_title']}"})
        return self.get_action(action_id)

    # ------------------------------------------------------------------ actions carried out by the agent
    def _agent_gate(self, con, action_id, templates, max_attempts, retry_blocked, now):
        """Why the agent may not start this action now, or (None, authority, action, attempt).

        The approval is read from the audit tables, not only from the action row."""
        def no(reason):
            return reason, None, None, None
        row = con.execute('SELECT a.*, d.superseded_by_phase5_run FROM actions a JOIN decisions d'
                          ' ON d.decision_key = a.decision_key WHERE a.action_id = ?', (action_id,)).fetchone()
        if row is None:
            return no('Unknown action: ' + str(action_id))
        action = dict(row)
        if action['template_id'] not in AGENT_TEMPLATES or action['template_id'] not in templates:
            return no('People carry out this kind of action, not the agent')
        if action['superseded_by_phase5_run']:
            return no('A newer decision replaced the one this action belongs to')
        if action['review_status'] == 'APPROVED_MODIFIED':
            return no('A manager changed the wording of this action, so a person carries it out')
        if action['review_status'] != 'APPROVED':
            return no('Waiting for manager approval')
        if action['approval_mode'] == 'AUTOMATIC':
            log = con.execute("SELECT * FROM decision_log WHERE action_id = ? AND decision = 'AUTO_APPROVE'"
                              ' ORDER BY log_id DESC LIMIT 1', (action_id,)).fetchone()
            rules = json.loads(log['rules_json'] or '[]') if log else []
            if action['risk_level'] != 'LOW' or action['escalation_required']:
                return no('Only LOW-risk actions may run without a manager\'s approval')
            if not rules or not all(r.get('passed') is True for r in rules):
                return no('The automatic approval has no complete record of passed checks')
            authority = {'mode': 'AUTOMATIC', 'by': log['decision_maker'], 'role': 'system',
                         'at': log['occurred_at_utc']}
        else:
            review = con.execute('SELECT * FROM action_reviews WHERE action_id = ? ORDER BY review_id DESC LIMIT 1',
                                 (action_id,)).fetchone()
            needed = effective_required_role(action['required_role'], action['risk_level'])
            if review is None or review['resulting_review_status'] != 'APPROVED':
                return no('There is no recorded manager approval')
            if not self.can_review(review['reviewer_role'], needed):
                return no('The approval was not given by a senior enough manager')
            authority = {'mode': 'HUMAN', 'by': review['reviewer_name'], 'role': review['reviewer_role'],
                         'at': review['reviewed_at_utc']}
        last = con.execute('SELECT * FROM agent_executions WHERE action_id = ? ORDER BY event_id DESC LIMIT 1',
                           (action_id,)).fetchone()
        status = action['status']
        if status in ('COMPLETED', 'CANCELLED'):
            return no('This action is already ' + status.lower())
        if status in ('IN_PROGRESS', 'BLOCKED'):
            event = con.execute('SELECT actor_role FROM action_status_events WHERE action_id = ?'
                                ' ORDER BY event_id DESC LIMIT 1', (action_id,)).fetchone()
            if last is None or event['actor_role'] != 'system':
                return no('A manager is handling this action')
            if status == 'BLOCKED' and not retry_blocked:
                return no('The agent could not complete this action; a manager can ask it to try again')
        if last is not None and last['event'] == 'STARTED':
            hours = (datetime.fromisoformat(now) - datetime.fromisoformat(last['occurred_at_utc'])).total_seconds() / 3600
            if hours < AGENT_LEASE_HOURS:
                return no('The agent is already working on this action')
        attempt = (last['attempt'] if last else 0) + 1
        if attempt > min(max_attempts, AGENT_MAX_ATTEMPTS):
            return no(f'The agent has used all {attempt - 1} attempts')
        return None, authority, action, attempt

    def agent_readiness(self, action_id, templates=AGENT_TEMPLATES, max_attempts=AGENT_MAX_ATTEMPTS,
                        retry_blocked=False, now=None):
        """Read-only: None when the agent may start this action now, otherwise the reason it may not."""
        with self._connect() as con:
            return self._agent_gate(con, action_id, templates, max_attempts, retry_blocked, now or utc_now())[0]

    def start_agent_execution(self, action_id, execution_run, note, templates=AGENT_TEMPLATES,
                              max_attempts=AGENT_MAX_ATTEMPTS, retry_blocked=False, now=None):
        """Check the approval and claim the action for the agent, in one transaction. Returns the attempt number."""
        note = _clean(note, 'Note')
        now = now or utc_now()
        with self._transaction() as con:
            reason, authority, action, attempt = self._agent_gate(con, action_id, templates, max_attempts,
                                                                  retry_blocked, now)
            if reason:
                raise PermissionDenied(reason)
            self._agent_event(con, action, attempt, 'STARTED', execution_run, authority, note, None, now)
            if action['status'] != 'IN_PROGRESS':
                self._agent_status(con, action, 'IN_PROGRESS', note, now)
        if action['status'] != 'IN_PROGRESS':
            self._agent_broadcast(action, 'IN_PROGRESS', now)
        return attempt

    def finish_agent_execution(self, action_id, attempt, event, note, outputs=None, now=None):
        """Record how an attempt ended: COMPLETED, BLOCKED (a manager must look) or RETRY (the agent tries again)."""
        if event not in AGENT_EVENTS[1:]:
            raise ReviewError('An attempt ends as ' + ', '.join(AGENT_EVENTS[1:]))
        note = _clean(note, 'Note')
        now = now or utc_now()
        changed = False
        with self._transaction() as con:
            start = con.execute('SELECT * FROM agent_executions WHERE action_id = ? ORDER BY event_id DESC LIMIT 1',
                                (action_id,)).fetchone()
            if start is None or start['event'] != 'STARTED' or start['attempt'] != attempt:
                raise ReviewError('This attempt is not running')
            action = dict(con.execute('SELECT * FROM actions WHERE action_id = ?', (action_id,)).fetchone())
            authority = {'mode': start['approval_mode'], 'by': start['approved_by'], 'role': start['approved_role'],
                         'at': start['approved_at_utc']}
            self._agent_event(con, action, attempt, event, start['execution_run'], authority, note, outputs, now)
            # A manager may have closed the action while the agent was working: their status wins.
            if event != 'RETRY' and action['status'] == 'IN_PROGRESS':
                changed = True
                self._agent_status(con, action, event, note, now)
                self._queue_action_update(con, action_id, f'{UPDATE_STATUS_LABELS[event]} by the {AGENT_ACTOR}.',
                                          note, now)
                if event == 'BLOCKED':
                    to_role = 'strategic_manager' if action['risk_level'] == 'HIGH' else action['required_role']
                    con.execute('INSERT OR IGNORE INTO escalations (action_id, reason_code, reason, to_role,'
                                ' created_at_utc) VALUES (?, ?, ?, ?, ?)',
                                (action_id, 'ACTION_BLOCKED', f'Blocked by {AGENT_ACTOR}: {note}', to_role, now))
        if changed:
            self._agent_broadcast(action, event, now)
        return self.get_action(action_id)

    def agent_executions(self, action_id=None):
        rows = self._rows('SELECT * FROM agent_executions' + (' WHERE action_id = ?' if action_id else '')
                          + ' ORDER BY event_id', (action_id,) if action_id else ())
        return [self._decode(row) for row in rows]

    def _agent_event(self, con, action, attempt, event, execution_run, authority, note, outputs, now):
        con.execute('INSERT INTO agent_executions (action_id, template_id, attempt, event, execution_run, risk_level,'
                    ' approval_mode, approved_by, approved_role, approved_at_utc, note, outputs_json, occurred_at_utc)'
                    ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (action['action_id'], action['template_id'], attempt, event, execution_run, action['risk_level'],
                     authority['mode'], authority['by'], authority['role'], authority['at'], note,
                     json.dumps(outputs) if outputs else None, now))

    def _agent_status(self, con, action, status, note, now):
        if status not in TRANSITIONS[action['status']]:
            raise ReviewError(f"Cannot move from {action['status']} to {status}")
        updated = con.execute('UPDATE actions SET status = ?, updated_at_utc = ? WHERE action_id = ? AND status = ?',
                              (status, now, action['action_id'], action['status']))
        if updated.rowcount != 1:
            raise ReviewError('Action changed during update; reload and try again')
        con.execute('INSERT INTO action_status_events (action_id, from_status, to_status, actor_name, actor_role,'
                    ' note, owner, due_date, occurred_at_utc) VALUES (?,?,?,?,?,?,?,?,?)',
                    (action['action_id'], action['status'], status, AGENT_ACTOR, 'system', note, action['owner'],
                     action['due_date'], now))

    def _agent_broadcast(self, action, status, now):
        self._broadcast('action_status', action, {
            'action_id': action['action_id'], 'problem_id': action['problem_id'], 'from_status': action['status'],
            'to_status': status, 'actor_role': 'system', 'updated_at_utc': now,
            'summary': f"Action {status} by the Action Agent: {action['final_title']}"}, sender='action_agent')

    def refresh_escalations(self, today=None, now=None):
        """Record overdue reviews of HIGH-risk or P1 actions. Records only; nobody is contacted."""
        today = (today or date.today()).isoformat()
        now = now or utc_now()
        created = []
        with self._transaction() as con:
            rows = con.execute("SELECT action_id, review_due_date, risk_level, priority_band FROM actions"
                               " WHERE review_status IN ('PENDING_REVIEW', 'DEFERRED') AND review_due_date < ?"
                               " AND (risk_level = 'HIGH' OR priority_band = 'P1')", (today,)).fetchall()
            for row in rows:
                cursor = con.execute(
                    'INSERT OR IGNORE INTO escalations (action_id, reason_code, reason, to_role, created_at_utc)'
                    ' VALUES (?, ?, ?, ?, ?)',
                    (row['action_id'], 'REVIEW_OVERDUE',
                     f"{row['risk_level']}-risk {row['priority_band']} action not reviewed by {row['review_due_date']}",
                     'strategic_manager', now))
                if cursor.rowcount:
                    created.append(row['action_id'])
        return created

    # ------------------------------------------------------------------ Stage 6 / Power BI
    def export_powerbi(self, out_dir):
        """Flat CSV tables (UTF-8 with header) for Power BI or any BI tool."""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        with self._connect() as con:
            for name, sql in POWERBI_EXPORTS.items():
                cursor = con.execute(sql)
                columns = [c[0] for c in cursor.description]
                path = out / name
                with path.open('w', encoding='utf-8-sig', newline='') as stream:
                    writer = csv.writer(stream)
                    writer.writerow(columns)
                    count = 0
                    for row in cursor:
                        writer.writerow(row)
                        count += 1
                written[name] = count
        return written
