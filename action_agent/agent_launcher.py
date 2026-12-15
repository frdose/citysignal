"""Starts the Action Agent in the background, and says whether it is working.

start_after_approval() is called by every place where a manager can approve an action (the app, the Gmail reply and
the command line). It cannot approve anything: ActionStore.start_agent_execution() checks the approval again before
the agent starts an action. Only the project's own database is used, so copies and tests never start the agent.
CITYSIGNAL_AGENT_AUTOSTART=off, or start_on_approval=false in execution_config.json, switches the automatic start off.
"""
from __future__ import annotations

import os
import subprocess
import sys

from action_agent import executor as ex
from action_agent.action_store import AGENT_TEMPLATES
from database.importer import default_db_path

LOG = 'latest_run.log'


def start_in_background(db, retry_blocked=False, outputs=ex.OUTPUTS):
    """Start one agent run that keeps going when the page is closed. Its output goes to latest_run.log."""
    outputs.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, '-u', str(ex.ROOT / 'run_citysignal_execute_actions.py'), '--db', str(db)]
    if retry_blocked:
        command.append('--retry-blocked')
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
    with (outputs / LOG).open('w', encoding='utf-8') as log:
        process = subprocess.Popen(command, cwd=ex.ROOT, stdout=log, stderr=subprocess.STDOUT,
                                   env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, **flags)
    ex.write_progress(outputs, {'state': 'starting'})
    return process


def start_after_approval(store, action, start=start_in_background, outputs=ex.OUTPUTS, own_database_only=True):
    """Start the agent on an action a manager just approved. Returns one sentence for the manager, or None when
    the agent has nothing to do with it. The approval is already saved, so a problem here never raises."""
    if action['template_id'] not in AGENT_TEMPLATES or action['review_status'] != 'APPROVED':
        return None
    if own_database_only and (os.environ.get('CITYSIGNAL_AGENT_AUTOSTART', 'on').lower() == 'off'
                              or store.path.resolve() != default_db_path().resolve()):
        return None
    try:
        config = ex.load_config()
        if not config.get('start_on_approval', True):
            return 'The agent can now do this: start it under Agent work in the Action Tracker.'
        items = ex.plan(store, config, action_ids=[action['action_id']])
        if not items:
            return None
        if not items[0]['ready']:
            return f"The agent will not start this yet. {items[0]['reason']}."
        if ex.is_active(outputs):
            return 'The agent is busy with another task and starts this one right after it.'
        start(store.path)
        return 'The agent has started on it. Follow its progress in the Action Tracker or Outcome Monitoring.'
    except Exception as error:   # noqa: BLE001 - the decision is saved; the agent can still be started by hand
        return f'The agent could not be started ({error}). Use Agent work in the Action Tracker.'
