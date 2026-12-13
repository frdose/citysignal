"""Shared fixtures for the Phase 5b tests.

Primary test data is the team's actual published Phase 5 run. Paths the published
data never exercises (a fresh HIGH-risk ESCALATE_FOR_REVIEW decision; a rules-only
UNASSESSED run) are produced by running the unmodified Decision Agent code itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from decision_agent import decision_agent as da

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED_RUN = ROOT / 'decision_agent/decision_outputs/2026-10-27_160256_phase5_a2d05802'
PUBLISHED = PUBLISHED_RUN / 'decisions.json'
CONFIG = ROOT / 'action_agent/action_config.json'
AS_OF = datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc)
# The seeded administrator's sign-in email (read by ActionStore.seed_team). A placeholder: never a real address.
TEST_ADMIN_EMAIL = 'frdose@example.com'
os.environ['CITYSIGNAL_ADMIN_EMAIL'] = TEST_ADMIN_EMAIL


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def published_report():
    return da.read_json(PUBLISHED)


def escalation_phase5_report(directory):
    """Publish a Phase 5 report whose HIGH-risk ESCALATE_FOR_REVIEW decision comes from the real
    Decision Agent tool loop (DecisionSession / run_case / publish), driven by a scripted model."""
    directory = Path(directory)
    source = directory / 'source.csv'
    source.write_text('value\n1\n')
    scope = {'complaint_type': 'ILLEGAL PARKING', 'borough_analysis': 'BRONX'}

    def entry(eid, kind, value):
        return {'evidence_id': eid, 'source_id': 's1', 'locator': {'csv_line': 2}, 'kind': kind, 'value': value}

    case = {'problem_id': 'p_escalate', 'group_id': 'complaint_type=ILLEGAL PARKING | borough_analysis=BRONX',
            'scope': scope, 'limitations': ['Cause unknown.'], 'evidence_ids': ['e1', 'e2', 'e3', 'e4'],
            'verified_explanation': 'resolution_time: worsening_delay; resolution_satisfaction: sustained_decline',
            'signals': [{'metric': 'resolution_time', 'classification': 'worsening_delay', 'period': '2026-10-01',
                         'evidence_ids': ['e1', 'e2', 'e3']},
                        {'metric': 'resolution_satisfaction', 'classification': 'sustained_decline',
                         'period': '2026-10-01', 'evidence_ids': ['e4', 'e2', 'e3']}]}
    phase4 = {'schema_version': '1.0', 'phase': 4, 'run_id': 'r4_escalate', 'status': 'completed',
              'generated_at_utc': '2026-10-26T12:00:00+00:00', 'problems': [case],
              'sources': [{'source_id': 's1', 'path': str(source), 'sha256': sha256(source)}],
              'evidence': [
                  entry('e1', 'ml_trend', {'metric': 'resolution_time', 'classification': 'worsening_delay',
                                           'latest_month': '2026-10-01', 'recent_values': '[96.0, 104.5, 121.0]',
                                           'recent_deviation_pct': '[22.0, 31.5, 48.2]'}),
                  entry('e2', 'operational', {'scope': scope, 'summary': [
                      {'month': '2026-09', 'service_requests': 4100, 'avg_resolution_hours': 104.5},
                      {'month': '2026-10', 'service_requests': 4230, 'avg_resolution_hours': 121.0}]}),
                  entry('e3', 'resolution_experience', {'scope': scope, 'summary': [
                      {'month': '2026-09', 'survey_responses': 310, 'satisfaction_rate_pct': 14.0},
                      {'month': '2026-10', 'survey_responses': 290, 'satisfaction_rate_pct': 11.2}]}),
                  entry('e4', 'ml_trend', {'metric': 'resolution_satisfaction', 'classification': 'sustained_decline',
                                           'latest_month': '2026-10-01', 'recent_satisfied_pct': '[15.1, 14.0, 11.2]',
                                           'baseline_satisfied_pct': '17.4', 'recent_responses': '[320, 310, 290]'}),
              ]}
    da.validate_phase4(phase4)
    now = datetime(2026, 10, 27, tzinfo=timezone.utc)
    policy = da.load_policy(ROOT / 'decision_agent/decision_config.json')
    checks = da.verify_sources(phase4, [directory])

    class ScriptedModel:
        """Plays the model's role; the Decision Agent's own session enforces every rule."""
        def turn(self, messages):
            n = sum(m.get('role') == 'assistant' for m in messages)
            if n == 0:
                name, args = 'inspect_case', {}
            elif n == 1:
                name, args = 'assess_risk', {}
            else:
                assessment = json.loads(messages[-1]['content'])
                name, args = 'record_decision', {
                    'decision': 'ESCALATE_FOR_REVIEW', 'evidence_ids': assessment['required_evidence_ids'],
                    'rationale': 'Corroborated delay and satisfaction decline at HIGH risk.',
                    'uncertainties': ['Cause unknown.']}
            return {'role': 'assistant', 'content': '', 'tool_calls': [{'function': {'name': name, 'arguments': args}}]}

    trace = []
    decision = da.run_case(case, phase4, checks, policy, now, ScriptedModel(), trace.append)
    decision['review_priority_rank'] = 1
    run_id = '2026-10-27_000000_phase5_escalate'
    destination = directory / run_id
    destination.mkdir()
    report = {'schema_version': '1.0', 'phase': 5, 'run_id': run_id, 'generated_at_utc': now.isoformat(),
              'input': {'path': 'problems.json', 'sha256': '0' * 64, 'phase4_run_id': phase4['run_id'],
                        'phase4_status': 'completed', 'generated_at_utc': phase4['generated_at_utc']},
              'policy': {'path': 'decision_config.json', 'sha256': '0' * 64, 'configuration': policy},
              'coverage': {'available_cases': 1, 'selected_cases': 1}, 'source_verification': checks,
              'warnings': [], 'errors': [], 'decisions': [decision],
              'input_snapshot': {'problems': phase4['problems'], 'evidence': phase4['evidence'],
                                 'sources': phase4['sources'], 'guardrails': []},
              'execution': {'status': 'not_configured', 'enabled': False, 'action': None},
              'integrity': {'changed_during_run': []}, 'status': 'completed',
              'agent': {'model': 'qwen3:8b', 'transport': 'scripted_test', 'status': 'completed'}}
    da.publish(report, destination)
    return destination / 'decisions.json'


def rules_only_phase5_report(directory):
    """Run the real Decision Agent CLI in --rules-only mode on the published Phase 4 report.
    Outside the original machine its source paths cannot be verified, so every case is UNASSESSED."""
    out = Path(directory) / 'phase5_rules_only'
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'run_citysignal_decision_agent.py'), '--rules-only',
                             '--output-dir', str(out)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    if result.returncode not in (0, 2):
        raise RuntimeError(result.stdout + result.stderr)
    return next(out.glob('*/decisions.json'))


class Rerun(Exception):
    pass


class FakeStreamlit:
    """Minimal recording stand-in for the Streamlit API used by approval_ui.

    Widget values come from `values` (by widget key); buttons in `clicks` return True.
    `values['reviewer_name']` signs that reviewer in for the session (None: nobody is signed in).
    Used where Streamlit itself is not installed; real-Streamlit tests use AppTest."""

    def __init__(self, values=None, clicks=()):
        self.values = dict(values or {})
        self.clicks = set(clicks)
        signed_in = self.values.pop('reviewer_name', None)
        self.session_state = {'auth_user': signed_in} if signed_in else {}
        self.calls = []
        self.rendered_keys = []
        self.sidebar = self

    # layout
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def columns(self, spec, **kwargs):
        return [self] * (spec if isinstance(spec, int) else len(spec))

    def expander(self, label, *args, **kwargs):
        self._record('expander', label)
        return self

    def container(self, *args, **kwargs):
        return self

    # output
    def _record(self, name, *args, **kwargs):
        self.calls.append((name, args, kwargs))

    def __getattr__(self, name):
        if name in ('title', 'caption', 'markdown', 'write', 'info', 'warning', 'error', 'success', 'metric',
                    'dataframe', 'divider', 'subheader', 'header', 'set_page_config', 'download_button'):
            return lambda *a, **k: self._record(name, *a, **k)
        raise AttributeError(name)

    # widgets (value order: test-supplied value, then session state, then the widget default)
    def _value(self, key, default):
        self.rendered_keys.append(key)
        if key in self.values:
            value = self.values[key]
        elif key is not None and key in self.session_state:
            value = self.session_state[key]
        else:
            value = default
        if key is not None:
            self.session_state[key] = value
        return value

    def selectbox(self, label, options, index=0, key=None, format_func=str, **kwargs):
        options = list(options)
        default = options[index] if options and index is not None else None
        value = self._value(key, default)
        if options and value not in options:
            raise AssertionError(f'{value!r} is not an option of {key}')
        self._record('selectbox', label, [format_func(o) for o in options])
        return value

    def radio(self, label, options, index=0, key=None, format_func=str, **kwargs):
        return self.selectbox(label, options, index=index, key=key, format_func=format_func)

    def multiselect(self, label, options, default=None, key=None, **kwargs):
        return self._value(key, default or [])

    def checkbox(self, label, value=False, key=None, **kwargs):
        return self._value(key, value)

    def text_input(self, label, value='', key=None, **kwargs):
        return self._value(key, value)

    def text_area(self, label, value='', key=None, **kwargs):
        return self._value(key, value)

    def date_input(self, label, value=None, key=None, **kwargs):
        return self._value(key, value)

    def color_picker(self, label, value='#000000', key=None, **kwargs):
        return self._value(key, value)

    def slider(self, label, min_value=None, max_value=None, value=None, step=None, key=None, **kwargs):
        self._record('slider', label)
        return self._value(key, value if value is not None else min_value)

    def select_slider(self, label, options=(), value=None, key=None, **kwargs):
        self._record('select_slider', label)
        return self._value(key, value if value is not None else list(options)[0])

    def spinner(self, text='', **kwargs):
        self._record('spinner', text)
        return self

    def chat_input(self, placeholder='', key=None, **kwargs):
        self.rendered_keys.append(key)
        return self.values.get(key)

    def chat_message(self, name, **kwargs):
        self._record('chat_message', name)
        return self

    def button(self, label, key=None, **kwargs):
        self.rendered_keys.append(key)
        self._record('button', label, **({'help': kwargs['help']} if kwargs.get('help') else {}))
        return key in self.clicks

    def rerun(self):
        raise Rerun()

    def text(self):
        parts = []
        for _, args, kwargs in self.calls:
            parts.extend(str(a) for a in args)
            parts.extend(str(v) for v in kwargs.values())
        return '\n'.join(parts)
