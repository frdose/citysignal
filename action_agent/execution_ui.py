"""What the app shows about the agent's own work: live progress, the 'Agent work' panel and the results.

Approving an action the agent can do starts the agent at once (agent_launcher). The panel's button is for tasks that
became due later or were waiting. Nothing here can approve anything: the store checks every approval again.
"""
from __future__ import annotations

from functools import partial
from html import escape

from action_agent import executor as ex
from action_agent import timefmt
from action_agent.action_store import AGENT_TEMPLATES
from action_agent.agent_launcher import LOG, start_in_background
from action_agent.execution_report import current_signals, html_report, run_folder, zip_run

WHO_AGENT_AUTOMATIC = 'The agent does this itself; it is low risk and passed every check.'
WHO_AGENT = 'The agent does this, starting as soon as a manager approves it.'
WHO_PERSON = 'A person carries this out after approval.'
RESULTS = {'COMPLETED': ('Completed', '#087C61', '#DDF5EA'), 'RETRY': ('Will try again', '#9A5B00', '#FFF3DB'),
           'BLOCKED': ('Blocked: needs a manager', '#B42318', '#FDECEC')}
SHOWN = 10


def who_does_it(action):
    """One sentence for managers: who carries out this action."""
    if action['template_id'] not in AGENT_TEMPLATES or action['review_status'] == 'APPROVED_MODIFIED':
        return WHO_PERSON
    return WHO_AGENT_AUTOMATIC if action.get('approval_mode') == 'AUTOMATIC' else WHO_AGENT


def approval_preview(action):
    """What approving this action without changes leads to."""
    if action['template_id'] not in AGENT_TEMPLATES:
        return 'Impact preview: the action moves to the Action Tracker as Not started.'
    if action['template_id'] in ('recheck_kpis', 'monitor_watch'):
        return 'Impact preview: the agent carries this out itself on its re-check date.'
    if action['template_id'] == 'refresh_rerun':
        return 'Impact preview: the agent carries this out itself once the evidence refresh for this case is done.'
    return 'Impact preview: the agent starts on this as soon as you save.'


# ---------------------------------------------------------------------------------------- live progress
def progress_steps(action, progress):
    """[(label, 'done' | 'current' | 'todo')] for one action the agent has started."""
    steps = ex.TEMPLATE_STEPS[action['template_id']]
    step = progress.get('step')
    mine = action['action_id'] in progress.get('action_ids', []) and step in steps
    if mine and progress.get('group') and progress['group'] != action['group_id']:
        done, current = steps.index('decide'), None   # another case is being decided first
    elif mine:
        done = current = steps.index(step)
    else:
        done, current = 0, None
    return [(ex.STEP_LABELS[s], 'current' if i == current else 'done' if i < done else 'todo')
            for i, s in enumerate(steps)]


def _working_on(store):
    last = {}
    for event in store.agent_executions():
        last[event['action_id']] = event
    return [(store.get_action(e['action_id']), e) for e in last.values() if e['event'] == 'STARTED']


def render_progress(st, store, outputs=ex.OUTPUTS):
    """Live progress, refreshed every 3 seconds while the agent works. Shows nothing when it is idle."""
    if not ex.is_active(outputs):
        return

    def body():
        if not ex.is_active(outputs):
            st.rerun()   # finished: redraw the whole page with the results
            return
        working = _working_on(store) if ex.is_running(outputs) else []
        if not working:
            st.info('The agent is starting…')
            return
        progress = ex.read_progress(outputs)
        for action, event in working:
            steps = progress_steps(action, progress)
            done = sum(state == 'done' for _, state in steps)
            current = next((label for label, state in steps if state == 'current'), 'Waiting for its turn')
            st.markdown(f"**The agent is working: {ex.LABELS[action['template_id']]}, {action['scope_label']}**")
            st.progress(done / len(steps), text=f'Step {min(done + 1, len(steps))} of {len(steps)}: {current}')
            st.caption(' → '.join({'done': '✓ ', 'current': '● ', 'todo': '○ '}[state] + label
                                  for label, state in steps)
                       + f" · Started {timefmt.timestamp(event['occurred_at_utc'])}"
                       + (f", approved by {event['approved_by']}" if event['approval_mode'] == 'HUMAN' else ''))
    st.fragment(run_every=3)(body)()


# ---------------------------------------------------------------------------------------- results
def finished_work(store):
    """The latest result of every action the agent has worked on, newest first."""
    last = {}
    for event in store.agent_executions():
        if event['event'] != 'STARTED':
            last[event['action_id']] = event
    return sorted(last.values(), key=lambda e: e['event_id'], reverse=True)


def _card(title, label, color, background, facts, body):
    return ('<div style="color:#29466B;font-size:14px;line-height:1.7;">'
            '<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;">'
            f'<strong style="color:#142B4B;font-size:16px;">{escape(title)}</strong>'
            f'<span style="background:{background};color:{color};border-radius:100px;padding:4px 12px;'
            f'font-size:12px;font-weight:800;">{label}</span></div>'
            f'<div style="color:#687D99;font-size:13px;">{escape(" · ".join(f for f in facts if f))}</div>{body}</div>')


def _agent_result(st, store, event):
    action = store.get_action(event['action_id'])
    signals = current_signals(event, action)
    body = f'<strong>Result:</strong> {escape(event["note"])}'
    if signals is not None:
        body += '<br><strong>Signals now:</strong> ' + (escape('; '.join(signals)) if signals else 'none flagged')
    approved = f"approved by {event['approved_by']}" if event['approval_mode'] == 'HUMAN' \
        else 'low risk, approved automatically'
    with st.container(border=True):
        st.html(_card(action['final_title'], *RESULTS[event['event']],
                      [ex.LABELS[event['template_id']], action['scope_label'],
                       timefmt.timestamp(event['occurred_at_utc']), approved], body))
        name = f"CitySignal_{event['template_id']}_{event['execution_run']}_{event['action_id'][-6:]}"
        c1, c2, _ = st.columns([1, 1, 2])
        # Both files are made only when a button is pressed.
        c1.download_button('Download report', partial(html_report, action, event, store.agent_executions(event['action_id'])),
                           file_name=name + '.html', mime='text/html', key=f"om_report_{event['event_id']}", type='primary',
                           help='The agent\'s explanation, the newest figures and the next step. Opens in any browser; '
                                'to keep a PDF, print it and choose "Save as PDF".')
        folder = run_folder(event)
        if folder:
            c2.download_button('All files (ZIP)', partial(zip_run, folder), file_name=folder.name + '.zip',
                               mime='application/zip', key=f"om_files_{event['event_id']}",
                               help="The agents' full technical reports, data and log of this run.")


def _person_result(st, store, action):
    """A completed action that a person carried out: there is no agent report, only the recorded note."""
    done = next((e for e in reversed(store.status_history(action['action_id'])) if e['to_status'] == 'COMPLETED'), {})
    note = done.get('note') or 'No completion note was recorded.'
    with st.container(border=True):
        st.html(_card(action['final_title'], *RESULTS['COMPLETED'],
                      ['Carried out by a person', action['scope_label'],
                       timefmt.timestamp(done['occurred_at_utc']) if done else '', f"recorded by {done['actor_name']}" if done else ''],
                      f'<strong>Completion note:</strong> {escape(note)}<br><strong>Success measure:</strong> '
                      f'{escape(action.get("success_measure") or "Not set")}'))


def has_result(store, action):
    """Whether Outcome Monitoring has something to show for this action."""
    return action['status'] == 'COMPLETED' or any(e['event'] != 'STARTED' for e in store.agent_executions(action['action_id']))


def render_agent_results(st, store, outputs=ex.OUTPUTS, selected=None):
    """Outcome Monitoring: what the agent is doing now and what finished work showed. selected: the action opened
    from the Action Tracker, shown first."""
    results = finished_work(store)
    chosen = store.get_action(selected) if selected else None
    if chosen:
        st.html('<div class="om-section"><div class="om-section-kicker">Opened From the Action Tracker</div>'
                '<div class="om-section-title">Result of This Action</div></div>')
        event = next((e for e in results if e['action_id'] == selected), None)
        if event:
            _agent_result(st, store, event)
            results.remove(event)
        elif chosen['status'] == 'COMPLETED':
            _person_result(st, store, chosen)
        else:
            st.info('This action has no result yet.')
    st.html('<div class="om-section"><div class="om-section-kicker">Agent Results</div>'
            '<div class="om-section-title">Work Carried Out by the Agent</div>'
            '<p class="om-section-sub">Results of the approved tasks the agent did itself. They show what the new '
            'evidence says; they do not prove that an intervention worked.</p></div>')
    render_progress(st, store, outputs)
    if not results:
        if not ex.is_active(outputs):
            st.info('No other agent results yet.' if chosen else
                    'No agent results yet. They appear here when the agent finishes an approved task.')
        return
    for event in results[:SHOWN]:
        _agent_result(st, store, event)
    if len(results) > SHOWN:
        with st.expander(f'Show {len(results) - SHOWN} older result(s)'):
            for event in results[SHOWN:]:
                _agent_result(st, store, event)


# ---------------------------------------------------------------------------------------- Action Tracker panel
def render_agent_work(st, store, reviewer=None, start=start_in_background, outputs=ex.OUTPUTS):
    render_progress(st, store, outputs)
    with st.expander('Agent work: actions the agent carries out itself', expanded=False):
        st.caption('As soon as a manager approves, the agent refreshes evidence, re-runs a decision, re-checks the '
                   'KPIs or watches a signal. MEDIUM- and HIGH-risk actions always wait for a manager; only LOW-risk '
                   'actions that passed every check run without one. It never changes a city service, a budget or '
                   'staffing. Results appear in Outcome Monitoring.')
        try:
            items = ex.plan(store)
        except (ValueError, OSError) as error:
            st.error(f'The agent settings could not be read: {error}')
            return
        ready = [i for i in items if i['ready']]
        blocked = [i for i in items if i['action']['status'] == 'BLOCKED']
        active = ex.is_active(outputs)
        waiting = None if active else ex.read_progress(outputs).get('waiting')
        if waiting and ready:
            st.warning(waiting + ' Start Ollama, then press the button below.')
        if items:
            st.dataframe([{'Action': ex.LABELS[i['action']['template_id']], 'Scope': i['action']['scope_label'],
                           'Risk': i['action']['risk_level'],
                           'Agent': 'Ready to start' if i['ready'] else i['reason']}
                          for i in sorted(items, key=lambda i: not i['ready'])], width='stretch', hide_index=True)
        else:
            st.info('There is no open action for the agent.')
        allowed = reviewer is not None and reviewer['role'] != 'viewer'
        if not allowed:
            st.info('Sign in as a manager to start the agent. Viewers have read-only access.')
        if st.button(f'Let the agent do {len(ready)} approved action(s)', type='primary', key='at_agent_run',
                     disabled=active or not ready or not allowed):
            start(store.path)
            st.rerun()
        if blocked and st.button(f'Try {len(blocked)} blocked action(s) again', key='at_agent_retry',
                                 disabled=active or not allowed):
            start(store.path, retry_blocked=True)
            st.rerun()
        log = outputs / LOG
        if log.exists():
            text = log.read_text(encoding='utf-8', errors='replace').strip()
            if text:
                st.code('\n'.join(text.splitlines()[-12:]), language=None)
