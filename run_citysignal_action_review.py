"""Phase 5b Human-in-the-Loop review from the command line (same rules as the Streamlit app).

Examples:
  python run_citysignal_action_review.py seed-team                      # Aya, Rana, Asiya, Frdose (first-time setup)
  python run_citysignal_action_review.py set-email Lina --email lina@example.com --actor Aya
  python run_citysignal_action_review.py reset-password Lina --actor Aya  # Lina creates a new one at sign-in
  python run_citysignal_action_review.py add-reviewer --name "Lina" --role operational_manager --actor Aya
  python run_citysignal_action_review.py set-role Lina --role strategic_manager --actor Aya
  python run_citysignal_action_review.py queue
  python run_citysignal_action_review.py show a_1234abcd
  python run_citysignal_action_review.py review a_1234abcd --decision APPROVE --reviewer Aya --comment "..."
  python run_citysignal_action_review.py status a_1234abcd --to IN_PROGRESS --actor Aya --note "..."
  python run_citysignal_action_review.py export-powerbi --out action_agent/powerbi_exports
This command records a management decision; run_citysignal_execute_actions.py does the approved agent tasks.
Times are stored in UTC and shown in Dubai and New York.
"""
from __future__ import annotations

import argparse
import getpass
import json
from pathlib import Path

from action_agent import timefmt
from action_agent.action_store import ROLES, STATUSES, ActionStore, ReviewError
from action_agent.agent_launcher import start_after_approval
from database.importer import default_db_path

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = default_db_path()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('add-reviewer', help='Register a reviewer and their role')
    p.add_argument('--name', required=True)
    p.add_argument('--role', required=True, choices=sorted(ROLES))
    p.add_argument('--created-by', default='administrator')
    p.add_argument('--actor', help='Administrator making the change (required once an administrator exists)')
    p.add_argument('--admin', action='store_true', help='Give the new reviewer administrator rights')
    p.add_argument('--color', help='Identity colour (#RRGGBB); a distinct pastel is assigned if omitted')
    p = sub.add_parser('seed-team', help='Register Aya, Rana, Frdose (strategic, administrators) and Asiya (operational)')
    p.add_argument('--actor')
    p = sub.add_parser('set-role', help='Change a reviewer role (administrators only)')
    p.add_argument('name')
    p.add_argument('--role', required=True, choices=sorted(ROLES))
    p.add_argument('--actor', required=True)
    p = sub.add_parser('set-color', help='Change an identity colour (yourself, or anyone as administrator)')
    p.add_argument('name')
    p.add_argument('--color', required=True)
    p.add_argument('--actor', required=True)
    p = sub.add_parser('set-email', help='Link a reviewer to the email address used for Gmail approvals')
    p.add_argument('name')
    p.add_argument('--email', required=True, help='Address; use "" to remove it')
    p.add_argument('--actor', required=True)
    p = sub.add_parser('set-password', help="Set a reviewer's sign-in password (asked for, never echoed)")
    p.add_argument('email')
    p.add_argument('--actor', help='Administrator setting it for someone else; omit to set or change your own')
    p = sub.add_parser('reset-password', help='Clear a password so the reviewer creates a new one at next sign-in')
    p.add_argument('name')
    p.add_argument('--actor', required=True)
    p = sub.add_parser('set-admin', help='Grant or revoke administrator rights')
    p.add_argument('name')
    p.add_argument('--off', action='store_true')
    p.add_argument('--actor', required=True)
    p = sub.add_parser('set-active', help='Activate or deactivate a reviewer')
    p.add_argument('name')
    p.add_argument('--off', action='store_true')
    p.add_argument('--actor', required=True)
    p = sub.add_parser('reviewers', help='List reviewers with role, administrator flag and colour')
    p.add_argument('--all', action='store_true', help='Include inactive reviewers')
    p = sub.add_parser('queue', help='Actions awaiting review, highest priority first')
    p.add_argument('--risk', action='append')
    p = sub.add_parser('actions', help='All actions with review and implementation status')
    p = sub.add_parser('show', help='Full detail and history for one action')
    p.add_argument('action_id')
    p = sub.add_parser('review', help='Approve, modify, reject or defer an action')
    p.add_argument('action_id')
    p.add_argument('--decision', required=True, choices=['APPROVE', 'MODIFY', 'REJECT', 'DEFER'])
    p.add_argument('--reviewer', required=True)
    p.add_argument('--comment', required=True)
    p.add_argument('--title', help='MODIFY: new title')
    p.add_argument('--description', help='MODIFY: new description')
    p.add_argument('--defer-until', help='DEFER: date to revisit (YYYY-MM-DD)')
    p.add_argument('--owner', help='APPROVE/MODIFY: accountable owner')
    p.add_argument('--due-date', help='APPROVE/MODIFY: due date (YYYY-MM-DD)')
    p = sub.add_parser('status', help='Update implementation status of an approved action')
    p.add_argument('action_id')
    p.add_argument('--to', required=True, choices=list(STATUSES))
    p.add_argument('--actor', required=True)
    p.add_argument('--note')
    p.add_argument('--owner')
    p.add_argument('--due-date')
    sub.add_parser('escalations', help='Record overdue HIGH/P1 reviews, then list escalations')
    p = sub.add_parser('audit', help='Audit trail (reviews, status changes, escalations)')
    p.add_argument('--action-id')
    p = sub.add_parser('export-powerbi', help='Write flat CSV tables for Power BI')
    p.add_argument('--out', type=Path, default=ROOT / 'action_agent/powerbi_exports')
    args = parser.parse_args(argv)
    # Review outcomes reach the other agents only from the real tracking database.
    board = None
    if args.db.resolve() == DEFAULT_DB.resolve():
        from agent_bus.message_board import default_board
        board = default_board()
    store = ActionStore(args.db, message_board=board)
    try:
        if args.command == 'add-reviewer':
            print(json.dumps(store.register_reviewer(args.name, args.role, args.created_by, actor=args.actor,
                                                     is_admin=args.admin, color=args.color), indent=2))
        elif args.command == 'seed-team':
            print(json.dumps(store.seed_team(actor=args.actor), indent=2))
        elif args.command == 'set-role':
            print(json.dumps(store.set_reviewer_role(args.name, args.role, actor=args.actor), indent=2))
        elif args.command == 'set-color':
            print(json.dumps(store.set_reviewer_color(args.name, args.color, actor=args.actor), indent=2))
        elif args.command == 'set-email':
            print(json.dumps(store.set_reviewer_email(args.name, args.email, actor=args.actor), indent=2))
        elif args.command == 'set-password':
            current = None
            if not args.actor and store.account_status(args.email) == 'ready':
                current = getpass.getpass('Current password: ')
            new = getpass.getpass('New password: ')
            reviewer = store.set_password(args.email, new, current, confirm=getpass.getpass('Repeat new password: '),
                                          actor=args.actor)
            print(f"Password set for {reviewer['name']}.")
        elif args.command == 'reset-password':
            store.reset_password(args.name, actor=args.actor)
            print(f'Password cleared; {args.name} creates a new one at the next sign-in.')
        elif args.command == 'set-admin':
            print(json.dumps(store.set_reviewer_admin(args.name, not args.off, actor=args.actor), indent=2))
        elif args.command == 'set-active':
            store.set_reviewer_active(args.name, not args.off, actor=args.actor)
            print(json.dumps(store.get_reviewer(args.name), indent=2))
        elif args.command == 'reviewers':
            for r in store.list_reviewers(active_only=not args.all):
                print(f"{r['name']:<30} {r['role']:<20} {r['color'] or '-':<8} {'admin' if r['is_admin'] else '':<6}"
                      f"{'' if r['active'] else 'inactive'}")
        elif args.command in ('queue', 'actions'):
            rows = store.pending_queue(risk_levels=args.risk) if args.command == 'queue' else store.list_actions()
            for a in rows:
                print(f"{a['action_id']} {a['priority_band']} {a['risk_level']:<10} {a['review_status']:<17} "
                      f"{a['implementation_status'] or '-':<11} {a['required_role']:<19} {a['final_title']}")
            print(f'{len(rows)} action(s)')
        elif args.command == 'show':
            action = store.get_action(args.action_id)
            if action is None:
                raise ReviewError('Unknown action: ' + args.action_id)
            print(json.dumps(action, indent=2, default=str))
        elif args.command == 'review':
            action = store.review_action(args.action_id, args.decision, args.reviewer, args.comment,
                                         modified_title=args.title, modified_description=args.description,
                                         deferred_until=args.defer_until, owner=args.owner, due_date=args.due_date,
                                         channel='cli')
            print(f"{action['action_id']}: {action['review_status']} | status {action['status'] or '-'} | "
                  'execution not configured')
            agent_note = start_after_approval(store, action)
            if agent_note:
                print(agent_note)
        elif args.command == 'status':
            action = store.update_status(args.action_id, args.to, args.actor, args.note, args.owner, args.due_date)
            print(f"{action['action_id']}: {action['status']}")
        elif args.command == 'escalations':
            created = store.refresh_escalations()
            print(f'{len(created)} new overdue-review escalation(s) recorded (no notifications are sent).')
            for e in store.list_escalations():
                print(f"{timefmt.timestamp(e['created_at_utc'])} | {e['reason_code']:<20} -> {e['to_role']:<19} {e['action_id']} {e['reason']}")
        elif args.command == 'audit':
            for e in store.audit_trail(args.action_id):
                print(f"{timefmt.timestamp(e['occurred_at_utc'])} | {e['event_type']:<10} {e['event']:<20} {e['actor_name']:<20} "
                      f"{e['actor_role'] or '-':<19} {e['action_id']} {e['comment'] or ''}")
        elif args.command == 'export-powerbi':
            for name, count in store.export_powerbi(args.out).items():
                print(f'{args.out / name}: {count} rows')
        return 0
    except ReviewError as error:
        print('Not recorded:', error)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
