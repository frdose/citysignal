"""Let the Action Agent carry out the approved actions it can do itself.

    python .\\run_citysignal_execute_actions.py --dry-run         # show what would run, carry out nothing
    python .\\run_citysignal_execute_actions.py                   # carry out everything approved and due
    python .\\run_citysignal_execute_actions.py --retry-blocked   # also try blocked agent actions again
    python .\\run_citysignal_execute_actions.py --every 60        # keep checking, every 60 minutes

MEDIUM- and HIGH-risk actions run only after a manager approved them; only LOW-risk actions approved by the
automatic policy run without one. Settings: action_agent/execution_config.json. No email is sent.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from action_agent import executor as ex  # noqa: E402
from action_agent.action_store import ActionStore  # noqa: E402
from database.importer import default_db_path  # noqa: E402


def show_plan(items):
    ready = [i for i in items if i['ready']]
    print(f'{len(ready)} action(s) ready for the agent, {len(items) - len(ready)} not ready.')
    for item in sorted(items, key=lambda i: not i['ready']):
        action = item['action']
        print(f"  {'READY' if item['ready'] else 'wait '} {action['risk_level']:<6} {ex.LABELS[action['template_id']]:<20} "
              f"{action['scope_label']}" + ('' if item['ready'] else f" | {item['reason']}"))


def run_once(args, store, board):
    config = ex.load_config(args.config)
    if args.dry_run:
        show_plan(ex.plan(store, config, retry_blocked=args.retry_blocked, action_ids=args.action))
        return 0
    summaries = ex.execute_until_idle(store, config, board, args.retry_blocked, args.action, ollama_url=args.ollama_url)
    counts = {}
    for result in [r for s in summaries for r in s['results']]:
        counts[result['result']] = counts.get(result['result'], 0) + 1
    if not counts:
        print('Nothing was carried out. Use --dry-run to see what each action is waiting for.')
        return 0
    print(f"Completed {counts.get('COMPLETED', 0)}, to retry {counts.get('RETRY', 0)}, "
          f"blocked {counts.get('BLOCKED', 0)}. Details: {', '.join(s['run_directory'] for s in summaries if s['run_directory'])}")
    return 2 if counts.get('RETRY') else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='Show what is ready and what is waiting, then stop')
    parser.add_argument('--action', action='append', help='Only this action id (repeatable)')
    parser.add_argument('--retry-blocked', action='store_true', help='Also try actions the agent marked as blocked')
    parser.add_argument('--every', type=int, help='Keep running and check again every N minutes (minimum 5)')
    parser.add_argument('--db', type=Path, default=default_db_path())
    parser.add_argument('--config', type=Path, default=ex.DEFAULT_CONFIG)
    parser.add_argument('--ollama-url', default='http://127.0.0.1:11434')
    args = parser.parse_args(argv)
    if args.every is not None and args.every < 5:
        parser.error('--every must be at least 5 minutes')
    from agent_bus.message_board import default_board
    board = default_board()
    store = ActionStore(args.db, message_board=board if args.db.resolve() == default_db_path().resolve() else None)
    while True:
        try:
            code = run_once(args, store, board)
        except (ex.ExecutionError, ValueError, OSError) as error:
            print('Stopped:', error)
            code = 1
        if args.every is None:
            return code
        time.sleep(args.every * 60)


if __name__ == '__main__':
    raise SystemExit(main())
