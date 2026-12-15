"""'Agent work' panel of the Action Tracker page: what the agent does itself, and what it is waiting for.

The button starts run_citysignal_execute_actions.py in the background. It cannot approve anything: the store
checks every approval again before the agent starts an action.
"""
from __future__ import annotations

import os
import subprocess
import sys

from action_agent import executor as ex
from action_agent.action_store import AGENT_TEMPLATES

WHO_AGENT_AUTOMATIC = 'The agent does this itself; it is low risk and passed every check.'
WHO_AGENT = 'The agent does this after a manager approves it.'
WHO_PERSON = 'A person carries this out after approval.'
LOG = 'latest_run.log'


def who_does_it(action):
    """One sentence for managers: who carries out this action."""
    if action['template_id'] not in AGENT_TEMPLATES or action['review_status'] == 'APPROVED_MODIFIED':
        return WHO_PERSON
    return WHO_AGENT_AUTOMATIC if action.get('approval_mode') == 'AUTOMATIC' else WHO_AGENT


def start_in_background(db, retry_blocked=False, outputs=ex.OUTPUTS):
    """Start one agent run that keeps going when the page is closed. Its output goes to latest_run.log."""
    outputs.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, '-u', str(ex.ROOT / 'run_citysignal_execute_actions.py'), '--db', str(db)]
    if retry_blocked:
        command.append('--retry-blocked')
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
    with (outputs / LOG).open('w', encoding='utf-8') as log:
        return subprocess.Popen(command, cwd=ex.ROOT, stdout=log, stderr=subprocess.STDOUT,
                                env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, **flags)


def render_agent_work(st, store, reviewer=None, start=start_in_background, outputs=ex.OUTPUTS):
    with st.expander('Agent work: actions the agent carries out itself', expanded=False):
        st.caption('After approval, the agent can refresh evidence, re-run a decision, re-check the KPIs and watch a '
                   'signal. MEDIUM- and HIGH-risk actions always wait for a manager; only LOW-risk actions that '
                   'passed every check run without one. It never changes a city service, a budget or staffing.')
        try:
            items = ex.plan(store)
        except (ValueError, OSError) as error:
            st.error(f'The agent settings could not be read: {error}')
            return
        ready = [i for i in items if i['ready']]
        blocked = [i for i in items if i['action']['status'] == 'BLOCKED']
        running = (outputs / '.running').exists()
        if items:
            st.dataframe([{'Action': ex.LABELS[i['action']['template_id']], 'Scope': i['action']['scope_label'],
                           'Risk': i['action']['risk_level'],
                           'Agent': 'Ready to start' if i['ready'] else i['reason']}
                          for i in sorted(items, key=lambda i: not i['ready'])], width='stretch', hide_index=True)
        else:
            st.info('There is no open action for the agent.')
        allowed = reviewer is not None and reviewer['role'] != 'viewer'
        if running:
            st.info('The agent is working now. Reload this page to see new results.')
        elif not allowed:
            st.info('Sign in as a manager to start the agent. Viewers have read-only access.')
        if st.button(f'Let the agent do {len(ready)} approved action(s)', type='primary', key='at_agent_run',
                     disabled=running or not ready or not allowed):
            start(store.path)
            st.success('Started. It can take from a few minutes to over an hour; you can leave this page.')
        if blocked and st.button(f'Try {len(blocked)} blocked action(s) again', key='at_agent_retry',
                                 disabled=running or not allowed):
            start(store.path, retry_blocked=True)
            st.success('Started.')
        finished = [e for e in store.agent_executions() if e['event'] != 'STARTED'][-10:]
        if finished:
            st.markdown('**Latest results**')
            st.dataframe([{'When (UTC)': e['occurred_at_utc'][:16].replace('T', ' '),
                           'Action': ex.LABELS[e['template_id']],
                           'Scope': store.get_action(e['action_id'])['scope_label'],
                           'Result': {'COMPLETED': 'Completed', 'RETRY': 'Will try again', 'BLOCKED': 'Blocked'}[e['event']],
                           'Approved by': e['approved_by'], 'What happened': e['note']} for e in reversed(finished)],
                         width='stretch', hide_index=True)
        log = outputs / LOG
        if log.exists():
            text = log.read_text(encoding='utf-8', errors='replace').strip()
            if text:
                st.code('\n'.join(text.splitlines()[-12:]), language=None)
