"""Carries out approved CitySignal actions that are analysis work inside CitySignal.

The agent does four kinds of action (action_store.AGENT_TEMPLATES) and nothing else:

* refresh_metric  - get newer evidence for one out-of-date signal, and confirm it is now recent enough;
* refresh_rerun   - after that, run the Decision Agent again for the same scope;
* recheck_kpis    - on the re-check date, scan the indicators again and run the decision again;
* monitor_watch   - the same, for a signal being watched.

MEDIUM- and HIGH-risk actions need a recorded manager approval first; only LOW-risk actions that passed every
check of the approval policy run without one. ActionStore.start_agent_execution() enforces this against the
audit tables each time, so nothing in this file can start an action that is not approved. New decisions produce
new proposed actions, which go through the same approval again.

Reports of these scoped runs are written to action_agent/execution_outputs/<run>/ and never mixed with the full
pipeline runs. No city service, budget, staff or outside system is changed, and no email is sent.
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from action_agent.action_agent import METRIC_LABELS, _action_id
from action_agent.action_store import AGENT_MAX_ATTEMPTS, AGENT_TEMPLATES, ReviewError
from action_agent.operations import assess_all
from config.data_paths import DATA_ROOT
from decision_agent.decision_agent import load_policy, max_observation_age

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / 'action_agent/execution_config.json'
DEFAULT_POLICY = ROOT / 'decision_agent/decision_config.json'
OUTPUTS = ROOT / 'action_agent/execution_outputs'
SERVICE_METRICS = ('request_volume', 'resolution_time')   # come from the NYC 311 service request data
MODEL = 'qwen3:8b'   # used by Problem Detection and the Decision Agent
STEPS = ('data', 'evidence', 'detection', 'decision', 'actions')
MONTHS_LEFT_OUT = {'request_volume': 0, 'resolution_time': 2}   # the scan skips months with many open requests
LABELS = {'refresh_metric': 'Refresh evidence', 'refresh_rerun': 'Re-run the decision',
          'recheck_kpis': 'Re-check the KPIs', 'monitor_watch': 'Watch the signal'}


# What the agent does for each kind of action, in order, as shown to managers.
STEP_LABELS = {'data': 'Update service data if needed', 'scan': 'Scan the indicators again',
               'check': 'Check how recent the evidence is', 'detect': 'Look for problems',
               'decide': 'Make a new decision', 'propose': 'Propose next actions'}
TEMPLATE_STEPS = {'refresh_metric': ('data', 'scan', 'check'), 'refresh_rerun': ('detect', 'decide', 'propose'),
                  'recheck_kpis': ('scan', 'detect', 'decide', 'propose'),
                  'monitor_watch': ('scan', 'detect', 'decide', 'propose')}
PROGRESS = 'progress.json'
INTERRUPTED = 'The run was interrupted before it finished.'
HEARTBEAT_SECONDS, LOCK_STALE_SECONDS = 15, 180   # a live run touches its lock; an old lock is from a crash
STARTING_SECONDS = 60


class ExecutionError(RuntimeError):
    """A step failed. The action is tried again later, up to its attempt limit."""


def load_config(path=None):
    config = json.loads(Path(path or DEFAULT_CONFIG).read_text(encoding='utf-8'))

    def number(value, low, high):
        return not isinstance(value, bool) and isinstance(value, (int, float)) and low <= value <= high
    problems = []
    if config.get('version') != '1.0':
        problems.append('unsupported version')
    if not isinstance(config.get('enabled_templates'), list) or \
            not set(config['enabled_templates']) <= set(AGENT_TEMPLATES):
        problems.append('enabled_templates may only contain ' + ', '.join(AGENT_TEMPLATES))
    if not isinstance(config.get('max_attempts'), int) or not number(config['max_attempts'], 1, AGENT_MAX_ATTEMPTS):
        problems.append(f'max_attempts must be 1 to {AGENT_MAX_ATTEMPTS}')
    if not number(config.get('retry_after_hours'), 0, 24 * 90):
        problems.append('retry_after_hours is invalid')
    if not number(config.get('minimum_free_disk_gb'), 0, 10_000):
        problems.append('minimum_free_disk_gb is invalid')
    if not isinstance(config.get('update_service_requests'), bool):
        problems.append('update_service_requests must be true or false')
    if not isinstance(config.get('metrics_not_updated'), dict) or \
            not set(config['metrics_not_updated']) <= set(METRIC_LABELS):
        problems.append('metrics_not_updated has an unknown metric')
    seconds = config.get('model_timeout_seconds', 1200)
    if not isinstance(seconds, int) or not number(seconds, 30, 7200):
        problems.append('model_timeout_seconds must be 30 to 7200')
    if not isinstance(config.get('start_on_approval', True), bool):
        problems.append('start_on_approval must be true or false')
    timeouts = config.get('timeout_minutes')
    if not isinstance(timeouts, dict) or set(timeouts) != set(STEPS) or \
            not all(number(v, 1, 1440) for v in timeouts.values()):
        problems.append('timeout_minutes needs ' + ', '.join(STEPS))
    if problems:
        raise ValueError('Invalid execution configuration: ' + '; '.join(problems))
    return config


# ---------------------------------------------------------------------------------------- pipeline steps
class Pipeline:
    """Runs the existing CitySignal scripts. Tests replace this class; nothing else starts a process."""

    def __init__(self, run_dir, db, config, board_path, ollama_url='http://127.0.0.1:11434', echo=print):
        self.run_dir, self.db, self.config = Path(run_dir), Path(db), config
        self.board_path, self.ollama_url, self.echo = board_path, ollama_url, echo

    def model_ready(self):
        """Load the model now: Ollama can be running while the computer has too little memory for the model."""
        request = urllib.request.Request(self.ollama_url.rstrip('/') + '/api/generate', method='POST',
                                         data=json.dumps({'model': MODEL, 'stream': False}).encode(),
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=300):
                return True
        except OSError:
            return False

    def _run(self, step, arguments, accepted=(0,)):
        env = {**os.environ, 'CITYSIGNAL_SEND_EMAILS': 'off', 'PYTHONIOENCODING': 'utf-8'}
        self.run_dir.mkdir(parents=True, exist_ok=True)
        with (self.run_dir / 'steps.log').open('a', encoding='utf-8') as log:
            log.write(f'\n=== {step}: {" ".join(map(str, arguments))}\n')
            log.flush()
            try:
                code = subprocess.run([sys.executable, '-u', *map(str, arguments)], cwd=ROOT, env=env, stdout=log,
                                      stderr=subprocess.STDOUT, check=False,
                                      timeout=self.config['timeout_minutes'][step] * 60).returncode
            except subprocess.TimeoutExpired as error:
                raise ExecutionError(f'The {step} step took too long and was stopped') from error
        if code not in accepted:
            raise ExecutionError(f'The {step} step failed (exit code {code}); see steps.log')

    def _model_options(self):
        return ['--ollama-url', self.ollama_url, '--timeout', self.config.get('model_timeout_seconds', 1200)]

    @staticmethod
    def _only(folder, name):
        found = list(Path(folder).glob('*/' + name))
        if len(found) != 1:
            raise ExecutionError(f'Expected one {name}, found {len(found)}')
        return found[0]

    def newest_service_month(self, current_month):
        """The newest finished month in the saved service request data, or None."""
        path = DATA_ROOT / 'processed/service_requests/service_requests_monthly_aggregate.csv'
        try:
            with path.open(encoding='utf-8-sig', newline='') as file:
                return max((row['year_month'] for row in csv.DictReader(file) if row['year_month'] < current_month),
                           default=None)
        except (OSError, KeyError):
            return None

    def update_service_requests(self):
        free = shutil.disk_usage(ROOT).free / 1e9
        if free < self.config['minimum_free_disk_gb']:
            raise ExecutionError(f'Only {free:.1f} GB of disk space is free, too little to update the data')
        self.echo('[execute] Updating the NYC 311 service request data.')
        self._run('data', ['run_citysignal_pipeline.py'])
        self._run('data', ['-m', 'ingestion.refresh_service_requests_monthly_aggregate'])

    def answer_requests(self, case_keys):
        self.echo(f'[execute] Asking the ML agents for newer evidence on {len(case_keys)} case(s).')
        arguments = ['run_citysignal_agent_requests.py', '--agent-bus', self.board_path]
        for key in case_keys:
            arguments += ['--case-key', key]
        self._run('evidence', arguments, accepted=(0, 1))   # 1 = some failed; each reply says which

    def detect(self, with_model, group_ids=()):
        """Problem Detection. Without the model it is quick: only signals and dates are needed. With it, every group
        is still assessed, but the model explains only the cases in group_ids."""
        self.echo('[execute] Problem Detection: ' + (f'{len(group_ids)} case(s).' if with_model
                                                     else 'checking how recent the evidence is.'))
        folder = self.run_dir / ('p4' if with_model else 'p4_check')
        arguments = ['run_citysignal_problem_detection.py', '--output-dir', folder, '--agent-bus', self.board_path]
        arguments += self._model_options() if with_model else ['--evidence-only']
        for group in group_ids:
            arguments += ['--group-id', group]
        self._run('detection', arguments, accepted=(0,) if with_model else (2,))
        path = self._only(folder, 'problems.json')
        return path, json.loads(path.read_text(encoding='utf-8'))

    def decide(self, phase4_path, problem_id):
        self.echo(f'[execute] Decision Agent: {problem_id}.')
        folder = self.run_dir / 'p5' / problem_id[-12:]
        self._run('decision', ['run_citysignal_decision_agent.py', '--phase4-file', phase4_path,
                               '--problem-id', problem_id, '--output-dir', folder, '--agent-bus', self.board_path,
                               *self._model_options()],
                  accepted=(0, 2))   # 2 = a run for selected cases only; the report itself is checked by _decide
        path = self._only(folder, 'decisions.json')
        return path, json.loads(path.read_text(encoding='utf-8'))

    def propose(self, phase5_path, problem_id):
        folder = self.run_dir / 'p5b' / problem_id[-12:]
        self._run('actions', ['run_citysignal_action_agent.py', '--phase5-file', phase5_path, '--output-dir', folder,
                              '--db', self.db, '--allow-partial-input'], accepted=(0, 2))
        path = self._only(folder, 'actions.json')
        return path, json.loads(path.read_text(encoding='utf-8'))


# ---------------------------------------------------------------------------------------- planning
def stale_metric(action):
    """The out-of-date signal a refresh_metric action is about."""
    for signal in action.get('stale_signals') or []:
        key = f"refresh:{signal.get('metric')}:{signal.get('period')}"
        if _action_id(action['decision_key'], key) == action['action_id']:
            return signal
    return None


def plan(store, config=None, now=None, retry_blocked=False, action_ids=None):
    """What the agent can do now: [{'action', 'ready', 'reason'}] for every open action of an agent-doable kind."""
    config = config or load_config()
    now = now or datetime.now(timezone.utc)
    items = []
    for row in store.list_actions(include_superseded=False):
        if action_ids and row['action_id'] not in action_ids:
            continue
        action = store.get_action(row['action_id'])
        if action['template_id'] not in config['enabled_templates'] or action['review_status'] == 'REJECTED' \
                or action['status'] in ('COMPLETED', 'CANCELLED'):
            continue
        reason = store.agent_readiness(action['action_id'], config['enabled_templates'], config['max_attempts'],
                                       retry_blocked, _iso(now)) or _not_yet(store, config, action, now)
        items.append({'action': action, 'ready': reason is None, 'reason': reason})
    return items


def _iso(now):
    return now.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _not_yet(store, config, action, now):
    """Approved, but not its turn yet."""
    log = store.agent_executions(action['action_id'])
    if log and log[-1]['event'] == 'RETRY' and not (log[-1]['note'] or '').startswith(INTERRUPTED):
        again = datetime.fromisoformat(log[-1]['occurred_at_utc']) + timedelta(hours=config['retry_after_hours'])
        if now < again:
            return f'The last attempt did not work; the agent tries again after {again:%Y-%m-%d %H:%M} UTC'
    if action['template_id'] in ('monitor_watch', 'recheck_kpis') and action.get('recheck_date') \
            and now.date() < date.fromisoformat(action['recheck_date'][:10]):
        return 'Planned for its re-check date, ' + action['recheck_date'][:10]
    if action['template_id'] == 'refresh_metric' and stale_metric(action) is None:
        return 'The signal this action refers to could not be identified'
    if action['template_id'] == 'refresh_rerun':
        reasons = []
        for other in store.list_actions(include_superseded=False):
            if (other['phase5_run_id'], other['problem_id']) != (action['phase5_run_id'], action['problem_id']):
                continue
            sibling = store.get_action(other['action_id'])
            if sibling['template_id'] != 'refresh_metric' or sibling['status'] == 'COMPLETED':
                continue
            if sibling['status'] in ('BLOCKED', 'CANCELLED') or sibling['review_status'] == 'REJECTED':
                return 'Cannot run: part of the evidence for this decision was not refreshed'
            reasons.append('Runs after the evidence refresh for the same decision is done')
        return reasons[0] if reasons else None
    return None


# ---------------------------------------------------------------------------------------- execution
def write_progress(folder, progress):
    """What the agent is doing now, for the app. Losing an update is harmless, so errors are ignored."""
    path = Path(folder) / PROGRESS
    part = path.with_suffix(f'.{os.getpid()}.part')
    try:
        part.write_text(json.dumps({**progress, 'updated_at': _iso(datetime.now(timezone.utc))}), encoding='utf-8')
        os.replace(part, path)
    except OSError:
        part.unlink(missing_ok=True)


def read_progress(folder):
    try:
        return json.loads((Path(folder) / PROGRESS).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _age_seconds(path):
    try:
        return datetime.now().timestamp() - path.stat().st_mtime
    except OSError:
        return None


def is_running(folder=OUTPUTS):
    age = _age_seconds(Path(folder) / '.running')
    return age is not None and age <= LOCK_STALE_SECONDS


def is_active(folder=OUTPUTS):
    """Running, or started a moment ago and still loading."""
    if is_running(folder):
        return True
    age = _age_seconds(Path(folder) / PROGRESS)
    return age is not None and age <= STARTING_SECONDS and read_progress(folder).get('state') == 'starting'


@contextmanager
def _single_run(folder):
    """One run at a time on this computer. A lock that is no longer touched is left over from a crash."""
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / '.running'
    if lock.exists() and not is_running(folder):
        lock.unlink(missing_ok=True)
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError as error:
        raise ExecutionError(f'Another agent run is in progress. If none is, delete {lock}') from error
    stop = threading.Event()

    def heartbeat():
        while not stop.wait(HEARTBEAT_SECONDS):
            try:
                os.utime(lock)
            except OSError:
                pass
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
        lock.unlink(missing_ok=True)


def _interrupted(store):
    """Attempts without a result. Only meaningful while no other run is working."""
    last = {}
    for event in store.agent_executions():
        last[event['action_id']] = event
    return [e for e in last.values() if e['event'] == 'STARTED']


def _recover(store, config, now):
    """After a crash or shutdown: record the attempt as interrupted, so that the action can start again."""
    for event in _interrupted(store):
        used = event['attempt'] >= config['max_attempts']
        store.finish_agent_execution(event['action_id'], event['attempt'], 'BLOCKED' if used else 'RETRY',
                                     INTERRUPTED + (f" All {event['attempt']} attempts were used." if used else ''),
                                     None, _iso(now))


class Executor:
    def __init__(self, store, board, pipeline, config, run_id, run_dir, policy=None, now=None, retry_blocked=False,
                 action_ids=None, assess=assess_all, echo=print):
        self.store, self.board, self.pipeline, self.config = store, board, pipeline, config
        self.run_id, self.run_dir = run_id, Path(run_dir)
        self.policy = policy or load_policy(DEFAULT_POLICY)
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.retry_blocked, self.action_ids, self.assess, self.echo = retry_blocked, action_ids, assess, echo
        self.waiting = None
        self.results, self.progress = [], {}

    def _step(self, step, actions, group=None):
        """Tell the app which step these actions are at. group: the one case being decided now."""
        self.progress = {'state': 'running', 'run_id': self.run_id, 'step': step, 'group': group,
                         'action_ids': [a['action_id'] for a in actions]}
        write_progress(self.run_dir.parent, self.progress)

    def run(self):
        self._stage(('refresh_metric',), self._refresh)
        self._stage(('refresh_rerun', 'recheck_kpis', 'monitor_watch'), self._rerun)
        return self.results

    # -------------------------------------------------------------- bookkeeping
    def _stage(self, templates, work):
        ready = [i['action'] for i in plan(self.store, self.config, self.now(), self.retry_blocked, self.action_ids)
                 if i['ready'] and i['action']['template_id'] in templates]
        if not ready:
            return
        if 'refresh_metric' not in templates and not self.pipeline.model_ready():
            self.waiting = f'The local AI model ({MODEL} in Ollama) is not available, so {len(ready)} action(s) wait.'
            self.echo(f'[execute] {self.waiting}')
            return
        running = {}
        for action in ready:
            try:
                attempt = self.store.start_agent_execution(
                    action['action_id'], self.run_id, LABELS[action['template_id']] + ': started by the agent.',
                    self.config['enabled_templates'], self.config['max_attempts'], self.retry_blocked,
                    _iso(self.now()))
            except ReviewError as error:   # approval or status changed since planning
                self.echo(f"[execute] Skipped {action['final_title']}: {error}")
                continue
            running[action['action_id']] = (action, attempt)

        def finish(action, event, note, outputs=None):
            _, attempt = running.pop(action['action_id'])
            if event == 'RETRY' and attempt >= self.config['max_attempts']:
                event, note = 'BLOCKED', f'{note} All {attempt} attempts were used.'
            self.store.finish_agent_execution(action['action_id'], attempt, event, note[:1900], outputs,
                                              _iso(self.now()))
            self.results.append({'action_id': action['action_id'], 'template_id': action['template_id'],
                                 'scope': action['scope_label'], 'result': event, 'note': note})
            self.echo(f"[execute] {event}: {action['scope_label']} - {LABELS[action['template_id']]}. {note}")

        started = [action for action, _ in running.values()]
        try:
            if started:
                work(started, finish)
            problem = 'The run ended without a result for this action.'
        except Exception as error:   # noqa: BLE001 - every started action must end with a recorded result
            problem = f'{error}.' if isinstance(error, ExecutionError) else \
                f'Unexpected error: {type(error).__name__}: {error}.'
        for action, _ in list(running.values()):
            finish(action, 'RETRY', problem)

    def _outputs(self, *paths):
        return {'run_directory': str(self.run_dir), **{Path(p).name: str(p) for p in paths}}

    def _request_evidence(self, wanted):
        """Ask the Forecasting / Monitoring agents through the message board: {(case, topic): reply or None}."""
        ids = {}
        for case, topic in sorted(wanted):
            recipient = 'forecasting_agent' if topic == 'forecast_refresh' else 'monitoring_agent'
            ids[case, topic] = self.board.post('action_agent', recipient, 'request', topic, case, {
                'reason': 'An approved action asks for newer evidence.', 'origin': 'agent_execution',
                'summary': f'{topic} requested for {case} by the Action Agent'},
                source_run=self.run_id)['message_id']
        self.pipeline.answer_requests(sorted({case for case, _ in wanted}))
        replies = {}
        for key, message_id in ids.items():
            replies[key] = None
            if (self.board.get(message_id) or {}).get('status') == 'answered':
                replies[key] = next((m['payload'] for m in self.board.all_messages()
                                     if m['reply_to'] == message_id), None)
        return replies

    @staticmethod
    def _cases(report):
        if any(isinstance(v, dict) and v.get('status') == 'missing' for v in (report.get('coverage') or {}).values()):
            raise ExecutionError('Problem Detection could not read all of its evidence')
        return {p['group_id']: p for p in report['problems']}

    def _age(self, period):
        return (self.now().date() - date.fromisoformat(str(period)[:10])).days

    def _limit(self, metric):
        return max_observation_age(self.policy, metric)

    def _saved_data_is_recent(self, metric):
        """The signal in the action can be older than the data already here; then a new scan is enough."""
        month = self.pipeline.newest_service_month(f'{self.now():%Y-%m}')
        if month is None:
            return False
        year, number = int(month[:4]), int(month[5:7])
        total = year * 12 + number - 1 - MONTHS_LEFT_OUT[metric]
        return self._age(f'{total // 12:04d}-{total % 12 + 1:02d}-01') <= self._limit(metric)

    # -------------------------------------------------------------- refresh_metric
    def _refresh(self, actions, finish):
        signals = {a['action_id']: stale_metric(a) for a in actions}

        def metric_of(action):
            return signals[action['action_id']]['metric']

        def topic(action):
            return 'forecast_refresh' if metric_of(action) == 'forecast' else 'trend_rescan'
        outdated = [a for a in actions if metric_of(a) in SERVICE_METRICS
                    and self._age(signals[a['action_id']]['period']) > self._limit(metric_of(a))
                    and not self._saved_data_is_recent(metric_of(a))]
        if outdated and self.config['update_service_requests']:
            self._step('data', actions)
            try:
                self.pipeline.update_service_requests()
            except ExecutionError as error:
                for action in outdated:
                    finish(action, 'RETRY', f'{error}.')
                actions = [a for a in actions if a not in outdated]
        if not actions:
            return
        self._step('scan', actions)
        replies = self._request_evidence({(a['group_id'], topic(a)) for a in actions})
        scans = []
        for action in actions:
            reply = replies[action['group_id'], topic(action)]
            if reply is None:
                finish(action, 'RETRY', 'The evidence could not be refreshed this time.')
            elif topic(action) == 'trend_rescan':
                scans.append(action)
            else:
                months = [r['month'] for r in reply.get('forecast') or []]
                if months and max(months) >= f'{self.now():%Y-%m}':
                    finish(action, 'COMPLETED', f'New forecast made; it now covers months up to {max(months)}.',
                           {'run_directory': str(ROOT / reply['run_directory'])})
                else:
                    finish(action, 'RETRY', 'The new forecast does not reach the current month yet.')
        if not scans:
            return
        self._step('check', scans)
        path, report = self.pipeline.detect(with_model=False)
        cases = self._cases(report)
        for action in scans:
            metric = metric_of(action)
            label, limit, outputs = METRIC_LABELS[metric], self._limit(metric), self._outputs(path)
            periods = [s['period'] for s in (cases.get(action['group_id']) or {}).get('signals', [])
                       if s['metric'] == metric]
            if not periods:
                finish(action, 'COMPLETED', f'Indicators scanned again: {label} is no longer flagged for this case.',
                       outputs)
                continue
            month, age = min(periods)[:7], self._age(min(periods))
            if age <= limit:
                finish(action, 'COMPLETED', f'Indicators scanned again: the {label} evidence is for {month}, {age} '
                                            f'days old, within the {limit}-day limit.', outputs)
            elif metric in self.config['metrics_not_updated']:
                finish(action, 'BLOCKED', f'The newest {label} evidence is for {month}, {age} days old, over the '
                                          f'{limit}-day limit, and {self.config["metrics_not_updated"][metric]}. '
                                          'A manager should decide how to continue.', outputs)
            else:
                finish(action, 'RETRY', f'The newest {label} evidence is still for {month}, {age} days old, over the '
                                        f'{limit}-day limit.', outputs)

    # -------------------------------------------------------------- refresh_rerun, recheck_kpis, monitor_watch
    def _rerun(self, actions, finish):
        rescans = [a for a in actions if a['template_id'] != 'refresh_rerun']   # a rerun's evidence is already new
        wanted = {(a['group_id'], 'trend_rescan') for a in rescans}
        wanted |= {(a['group_id'], 'forecast_refresh') for a in rescans
                   if any(s.get('classification') == 'forecast_demand_pressure' for s in a.get('signals') or [])}
        if wanted:
            self._step('scan', actions)
            replies = self._request_evidence(wanted)
            failed = {case for (case, _), reply in replies.items() if reply is None}
            unscanned = [a for a in rescans if a['group_id'] in failed]
            for action in unscanned:
                finish(action, 'RETRY', 'The indicators could not be scanned this time.')
            actions = [a for a in actions if a not in unscanned]
        if not actions:
            return
        self._step('detect', actions)
        phase4_path, report = self.pipeline.detect(with_model=True, group_ids=sorted({a['group_id'] for a in actions}))
        cases = self._cases(report)
        groups = {}
        for action in actions:
            groups.setdefault(action['group_id'], []).append(action)
        for group, members in groups.items():
            event, outputs = 'COMPLETED', self._outputs(phase4_path)
            if group not in cases:
                note = 'Checked again: this case is no longer flagged as a problem.'
            else:
                try:
                    note, outputs = self._decide(phase4_path, cases[group], actions)
                except ExecutionError as error:
                    event, note = 'RETRY', f'{error}.'
            for action in members:
                finish(action, event, note, outputs)
        # New LOW-risk watch actions are approved by the existing policy here; everything else waits for a manager.
        self.assess(self.store)

    def _decide(self, phase4_path, case, actions):
        self._step('decide', actions, case['group_id'])
        phase5_path, report = self.pipeline.decide(phase4_path, case['problem_id'])
        records = report.get('decisions') or []
        if len(records) != 1 or records[0].get('problem_id') != case['problem_id'] or report.get('errors') or \
                (report.get('integrity') or {}).get('changed_during_run') or \
                records[0].get('agent_status') != 'completed' or not records[0].get('decision'):
            raise ExecutionError('The Decision Agent did not complete a decision for this case')
        self._step('propose', actions, case['group_id'])
        actions_path, proposed = self.pipeline.propose(phase5_path, case['problem_id'])
        if proposed.get('errors') or (proposed.get('acceptance') or {}).get('status') != 'pass':
            raise ExecutionError('The new proposed actions did not pass their checks')
        return (f"New decision: {records[0]['decision'].replace('_', ' ').lower()} "
                f"({records[0]['assessment']['risk_level']} risk), with {len(proposed['actions'])} new proposed "
                'action(s).', self._outputs(phase4_path, phase5_path, actions_path))


def execute(store, config=None, board=None, retry_blocked=False, action_ids=None, pipeline=None, outputs=OUTPUTS,
            now=None, policy=None, ollama_url='http://127.0.0.1:11434', assess=assess_all, echo=print):
    """Run everything that is approved and due. Returns {'run_id', 'run_directory', 'results'}."""
    config = config or load_config()
    clock = now or (lambda: datetime.now(timezone.utc))
    if not is_running(outputs) and not _interrupted(store) and \
            not any(i['ready'] for i in plan(store, config, clock(), retry_blocked, action_ids)):
        write_progress(outputs, {'state': 'finished', 'results': []})
        return {'run_id': None, 'run_directory': None, 'results': []}
    if board is None:
        raise ExecutionError('The agent message board is switched off; the agent needs it to request evidence')
    with _single_run(Path(outputs)):
        _recover(store, config, clock())
        run_id = f'{datetime.now(timezone.utc):%Y-%m-%d_%H%M%S}_exec_{uuid4().hex[:6]}'
        run_dir = Path(outputs) / run_id
        run_dir.mkdir()
        pipeline = pipeline or Pipeline(run_dir, store.path, config, board.path, ollama_url, echo)
        write_progress(outputs, {'state': 'running', 'run_id': run_id, 'step': None, 'action_ids': []})
        executor = Executor(store, board, pipeline, config, run_id, run_dir, policy, clock, retry_blocked, action_ids,
                            assess, echo)
        try:
            results = executor.run()
        finally:
            write_progress(outputs, {'state': 'finished', 'run_id': run_id, 'waiting': executor.waiting})
        summary = {'run_id': run_id, 'run_directory': str(run_dir), 'results': results}
        (run_dir / 'execution.json').write_text(json.dumps({**summary, 'configuration': config}, indent=2),
                                                encoding='utf-8')
    return summary


def execute_until_idle(store, config=None, board=None, retry_blocked=False, action_ids=None, outputs=OUTPUTS, now=None,
                       **options):
    """execute(), and again while managers approve more actions in the meantime. Returns the summary of each run.

    A manager who approves while the agent works does not start a second run (is_running). Planning again after the
    lock is released means such an action is never missed."""
    config, clock = config or load_config(), now or (lambda: datetime.now(timezone.utc))
    tried, summaries = set(), []

    def ready(retry):
        return {i['action']['action_id'] for i in plan(store, config, clock(), retry, action_ids) if i['ready']}
    while True:
        tried |= ready(retry_blocked)
        try:
            summaries.append(execute(store, config, board, retry_blocked, action_ids, outputs=outputs, now=now,
                                     **options))
        except ExecutionError:
            if not summaries:
                raise
            break   # another run took over and will find the same actions
        retry_blocked = False
        if not ready(False) - tried:
            break
    return summaries
