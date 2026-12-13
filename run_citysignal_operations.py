"""CitySignal Intelligence Operations: feasibility verification, risk-based approval and Gmail.

    python run_citysignal_operations.py check          # configuration, datasets and Gmail readiness
    python run_citysignal_operations.py assess         # verify budget/facilities/resources and route approvals
    python run_citysignal_operations.py assess --no-email
    python run_citysignal_operations.py gmail-auth     # one-time Google consent (opens the browser)
    python run_citysignal_operations.py notify         # send approval-request emails that are due
    python run_citysignal_operations.py poll           # read manager replies and apply valid decisions
    python run_citysignal_operations.py poll --every 120   # keep checking every 2 minutes
    python run_citysignal_operations.py history CASE-001

Automatic approval follows action_agent/operations_config.json; HIGH-risk actions always need a
human. CitySignal records decisions and sends emails; it never executes an intervention.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from action_agent import feasibility as fz  # noqa: E402
from action_agent import gmail_channel as gm  # noqa: E402
from action_agent.action_store import ActionStore  # noqa: E402
from action_agent.operations import assess_all, display_status  # noqa: E402
from action_agent.operations_data import OperationalData  # noqa: E402
from database.importer import default_db_path  # noqa: E402

DEFAULT_DB = default_db_path()


def _store(path):
    from agent_bus.message_board import default_board
    return ActionStore(path, message_board=default_board() if Path(path).resolve() == DEFAULT_DB.resolve() else None)


def _gmail(settings):
    if not settings.ready:
        raise gm.GmailError('Gmail is not ready: ' + '; '.join(settings.problems))
    return gm.GmailClient(gm.GoogleTransport(settings))


def cmd_check(args, store):
    config = fz.load_config(args.config)
    data = OperationalData(args.data_root)
    status = data.status()
    print('Datasets (', status['data_root'], ')')
    for key in ('budget', 'facility_context', 'facility_types', 'resources'):
        entry = status[key]
        print(f"  {'OK ' if entry['usable'] else '-- '} {key}: {entry['file'] or ''} {entry['problem'] or ''}")
    gaps = fz.configuration_gaps(config)
    print(f'\nConfiguration {config["path"]}: {len(gaps)} value(s) still to be supplied by managers')
    for gap in gaps:
        print('  -', gap)
    settings = gm.GmailSettings.load()
    print('\nGmail:', 'ready' if settings.ready else 'not ready')
    for problem in settings.problems:
        print('  -', problem)
    linked = [r for r in store.list_reviewers() if r.get('email')]
    print('Reviewers with an email:', ', '.join(f"{r['name']} <{r['email']}>" for r in linked) or 'none')
    return 0


def cmd_assess(args, store):
    summary = assess_all(store, OperationalData(args.data_root), fz.load_config(args.config))
    print(f"Assessed {summary['assessed']} action(s): {summary['auto_approved']} approved automatically, "
          f"{summary['routed']} awaiting a human decision, {summary['unchanged']} unchanged, "
          f"{summary['recorded']} recorded for approved actions.")
    assessments = store.latest_assessments()
    refs = store.case_refs()
    for action in store.list_actions():
        assessment = assessments.get(action['action_id'])
        if assessment:
            print(f"  {refs.get(action['action_id'], '-'):<9} {display_status(action):<23} "
                  f"{assessment['feasibility']['label']:<26} {action['risk_level']:<7} {action['final_title'][:70]}")
    if args.no_email:
        return 0
    settings = gm.GmailSettings.load()
    if not settings.ready:
        print('\nApproval emails not sent - Gmail is not ready:', '; '.join(settings.problems))
        return 0
    return cmd_notify(args, store, settings)


def cmd_notify(args, store, settings=None):
    settings = settings or gm.GmailSettings.load()
    queued = gm.queue_approval_requests(store, settings)
    result = gm.send_queued(store, _gmail(settings), settings)
    print(f"Approval emails: {len(queued)} newly queued, {result['sent']} sent, {result['failed']} failed.")
    return 0 if not result['failed'] else 2


def cmd_poll(args, store):
    settings = gm.GmailSettings.load()
    client = _gmail(settings)
    while True:
        results = gm.process_replies(store, client, settings)
        for message_id, outcome, detail in results:
            print(f'  {message_id}: {outcome} - {detail}', flush=True)
        print(f'Processed {len(results)} new email(s).', flush=True)
        if not args.every:
            return 0
        time.sleep(max(30, args.every))  # Gmail API quota: never more often than every 30 seconds


def cmd_auth(args, store):
    path = gm.authorize(gm.GmailSettings.load(), open_browser=not args.no_browser)
    print('Authorised. Refresh token stored at', path, '(keep it private; it is not part of the project).')
    return 0


def cmd_history(args, store):
    action_id = store.action_id_for_case(args.case) or args.case
    action = store.get_action(action_id)
    if not action:
        print('Unknown case or action:', args.case)
        return 1
    print(f"{args.case}: {action['final_title']} - {display_status(action)}")
    for event in store.decision_history(action_id=action_id):
        print(f"  {event['occurred_at_utc']} {event['event']:<20} {event['decision_type']:<9} {event['channel']:<6} "
              f"{event['actor_name']}: {event['reason'][:100]}"
              + (f" | changes: {json.dumps(event['changes'])[:120]}" if event.get('changes') else ''))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--config', type=Path, default=fz.DEFAULT_CONFIG)
    parser.add_argument('--data-root', type=Path, help='CitySignal_Data folder (default: next to CitySignalAA)')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('check')
    assess = sub.add_parser('assess')
    assess.add_argument('--no-email', action='store_true', help='Assess and route only; do not send emails')
    sub.add_parser('notify')
    poll = sub.add_parser('poll')
    poll.add_argument('--every', type=int, help='Keep running and check again every N seconds (minimum 30)')
    auth = sub.add_parser('gmail-auth')
    auth.add_argument('--no-browser', action='store_true')
    history = sub.add_parser('history')
    history.add_argument('case', help='CASE-001 or an action id')
    args = parser.parse_args(argv)
    store = _store(args.db)
    handlers = {'check': cmd_check, 'assess': cmd_assess, 'notify': cmd_notify, 'poll': cmd_poll,
                'gmail-auth': cmd_auth, 'history': cmd_history}
    try:
        return handlers[args.command](args, store)
    except (fz.ConfigError, gm.GmailError) as error:
        print('Error:', error)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
