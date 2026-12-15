"""Two-way Gmail channel for manager approvals (standard library only).

Outbound: approval-request emails for actions that need a human decision, plus confirmations,
clarification requests and security alerts.
Inbound: manager replies such as ``APPROVE - CASE-001`` or ``REJECT - CASE-001 - Budget is insufficient``.

Security rules for inbound email (all enforced before anything changes):
* the sender address must be listed in CITYSIGNAL_MANAGER_EMAILS **and** linked to an active reviewer;
* Gmail must have authenticated the sender (DMARC or aligned DKIM pass), or the message was sent
  from the connected account itself;
* the case reference must exist and the action must still await a human decision;
* the decision goes through ActionStore.review_action, so role rules (HIGH risk -> strategic
  manager), required comments and allowed transitions are the same as in the app;
* every Gmail message is processed at most once (message id and RFC Message-ID are recorded);
* unclear replies change nothing and get a clarification request; unauthorized senders change
  nothing, get no reply, and the managers receive a security alert.

Credentials never live in source code: the OAuth client file and the token file are paths taken
from the environment (or gmail.env, which is git-ignored).
"""
from __future__ import annotations

import base64
import hashlib
import html
import http.server
import json
import os
import re
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr
from pathlib import Path

from action_agent.action_store import REVIEWABLE, ReviewError
from action_agent.agent_launcher import start_after_approval
from action_agent.feasibility import FEASIBILITY_LABELS, PROVENANCE, money

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCOPES = ('https://www.googleapis.com/auth/gmail.send', 'https://www.googleapis.com/auth/gmail.readonly')
API = 'https://gmail.googleapis.com/gmail/v1/users/me'
COMMAND = re.compile(r'^\s*(APPROVE|REJECT|MODIFY|DEFER)\b\s*(?:[-–—:]\s*)?(CASE-\d{3,})?\s*(?:[-–—:]\s*(.*))?$',
                     re.IGNORECASE)
CASE = re.compile(r'\bCASE-\d{3,}\b', re.IGNORECASE)
SUBJECT_TAG = '[CitySignal]'


class GmailError(RuntimeError):
    """Gmail is not configured, not authorised, or the API call failed."""


# ======================================================================
# Settings (environment or gmail.env; never hard-coded)
# ======================================================================

def _read_env_file(path):
    values = {}
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, _, value = line.partition('=')
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass
class GmailSettings:
    manager_emails: tuple = ()
    client_secret_file: Path | None = None
    token_file: Path | None = None
    app_url: str = 'http://localhost:8501'
    lookback_days: int = 14
    problems: list = field(default_factory=list)

    @classmethod
    def load(cls, env=None, env_file=None):
        env_file = env_file or os.environ.get('CITYSIGNAL_GMAIL_ENV') or PROJECT_ROOT / 'gmail.env'
        values = {**_read_env_file(env_file), **(env if env is not None else os.environ)}
        emails = tuple(dict.fromkeys(e.strip().lower() for e in
                                     values.get('CITYSIGNAL_MANAGER_EMAILS', '').replace(';', ',').split(',')
                                     if e.strip()))
        secret = values.get('CITYSIGNAL_GMAIL_CLIENT_SECRET')
        token = values.get('CITYSIGNAL_GMAIL_TOKEN') or str(Path.home() / '.citysignal' / 'gmail_token.json')
        settings = cls(manager_emails=emails, client_secret_file=Path(secret).expanduser() if secret else None,
                       token_file=Path(token).expanduser(),
                       app_url=(values.get('CITYSIGNAL_APP_URL') or 'http://localhost:8501').rstrip('/'),
                       lookback_days=int(values.get('CITYSIGNAL_GMAIL_LOOKBACK_DAYS') or 14))
        if not emails:
            settings.problems.append('CITYSIGNAL_MANAGER_EMAILS is not set (comma-separated authorised manager emails)')
        if not settings.client_secret_file or not settings.client_secret_file.is_file():
            settings.problems.append('CITYSIGNAL_GMAIL_CLIENT_SECRET does not point to an OAuth client JSON file')
        if not settings.token_file.is_file():
            settings.problems.append(f'Not authorised yet: run "python run_citysignal_operations.py gmail-auth" '
                                     f'(token file {settings.token_file})')
        return settings

    @property
    def ready(self):
        return not self.problems

    def case_link(self, case_ref):
        return f'{self.app_url}/?page=Decision+Case&case={urllib.parse.quote(case_ref)}'


# ======================================================================
# OAuth 2.0 (installed application, loopback redirect, PKCE)
# ======================================================================

def _client(settings):
    data = json.loads(Path(settings.client_secret_file).read_text(encoding='utf-8'))
    client = data.get('installed') or data.get('web')
    if not client or not client.get('client_id'):
        raise GmailError('The OAuth client file must be a Google "Desktop app" client (installed)')
    return client


def _post_form(url, fields, opener=urllib.request.urlopen):
    request = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(),
                                     headers={'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with opener(request, timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise GmailError(f'Google token endpoint returned {error.code}: {error.read()[:300]!r}') from error


def _save_token(path, token):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(token), encoding='utf-8')
    try:
        os.chmod(temporary, 0o600)
    except OSError:  # pragma: no cover - Windows permissions
        pass
    temporary.replace(path)


def authorize(settings, open_browser=True, port=0):
    """One-time consent in the browser. Stores a refresh token in settings.token_file (never in the project)."""
    if not settings.client_secret_file or not settings.client_secret_file.is_file():
        raise GmailError('Set CITYSIGNAL_GMAIL_CLIENT_SECRET to the downloaded OAuth client JSON first')
    client = _client(settings)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    state = secrets.token_urlsafe(24)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - http.server API
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if query.get('state', [''])[0] == state:
                result.update({k: v[0] for k, v in query.items()})
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(b'<p>CitySignal: authorisation received. You can close this tab.</p>')

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(('127.0.0.1', port), Handler)
    redirect = f'http://127.0.0.1:{server.server_port}/'
    url = client.get('auth_uri', 'https://accounts.google.com/o/oauth2/auth') + '?' + urllib.parse.urlencode({
        'client_id': client['client_id'], 'redirect_uri': redirect, 'response_type': 'code',
        'scope': ' '.join(SCOPES), 'access_type': 'offline', 'prompt': 'consent', 'state': state,
        'code_challenge': challenge, 'code_challenge_method': 'S256'})
    print('Open this address to authorise CitySignal to send and read email:\n' + url, flush=True)
    if open_browser:
        webbrowser.open(url)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    thread.join(timeout=300)
    server.server_close()
    if 'code' not in result:
        raise GmailError('No authorisation code was received (timed out or denied)')
    token = _post_form(client.get('token_uri', 'https://oauth2.googleapis.com/token'), {
        'code': result['code'], 'client_id': client['client_id'], 'client_secret': client.get('client_secret', ''),
        'redirect_uri': redirect, 'grant_type': 'authorization_code', 'code_verifier': verifier})
    if 'refresh_token' not in token:
        raise GmailError('Google did not return a refresh token; remove the app from your Google account and retry')
    _save_token(settings.token_file, {'refresh_token': token['refresh_token'], 'scope': token.get('scope')})
    return settings.token_file


class GoogleTransport:
    """Real HTTPS transport with automatic access-token refresh."""

    def __init__(self, settings, opener=urllib.request.urlopen):
        self.settings, self.opener, self.access_token = settings, opener, None

    def _refresh(self):
        client = _client(self.settings)
        stored = json.loads(Path(self.settings.token_file).read_text(encoding='utf-8'))
        token = _post_form(client.get('token_uri', 'https://oauth2.googleapis.com/token'), {
            'client_id': client['client_id'], 'client_secret': client.get('client_secret', ''),
            'refresh_token': stored['refresh_token'], 'grant_type': 'refresh_token'}, self.opener)
        self.access_token = token['access_token']

    def request(self, method, path, params=None, body=None):
        if self.access_token is None:
            self._refresh()
        url = API + path + ('?' + urllib.parse.urlencode(params, doseq=True) if params else '')
        for attempt in (1, 2):
            request = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                             headers={'Authorization': 'Bearer ' + self.access_token,
                                                      'Content-Type': 'application/json'})
            try:
                with self.opener(request, timeout=30) as response:
                    return json.loads(response.read() or b'{}')
            except urllib.error.HTTPError as error:
                if error.code == 401 and attempt == 1:
                    self._refresh()
                    continue
                raise GmailError(f'Gmail API {method} {path} returned {error.code}') from error
            except urllib.error.URLError as error:
                raise GmailError(f'Gmail is not reachable: {error.reason}') from error
        raise GmailError('Gmail authorisation failed')  # pragma: no cover


class GmailClient:
    def __init__(self, transport):
        self.transport = transport
        self._address = None

    @property
    def address(self):
        if self._address is None:
            self._address = self.transport.request('GET', '/profile')['emailAddress'].lower()
        return self._address

    def send(self, message, thread_id=None):
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        body = {'raw': raw, **({'threadId': thread_id} if thread_id else {})}
        return self.transport.request('POST', '/messages/send', body=body)

    def list_ids(self, query):
        ids, token = [], None
        while True:
            params = {'q': query, 'maxResults': 100, **({'pageToken': token} if token else {})}
            page = self.transport.request('GET', '/messages', params=params)
            ids.extend(m['id'] for m in page.get('messages', []))
            token = page.get('nextPageToken')
            if not token or len(ids) >= 500:
                return ids

    def get(self, message_id):
        return self.transport.request('GET', f'/messages/{message_id}', params={'format': 'full'})


# ======================================================================
# Composing email
# ======================================================================

def _message(sender, recipient, subject, text, in_reply_to=None, references=None):
    message = EmailMessage()
    message['From'] = formataddr(('CitySignal', sender))
    message['To'] = recipient
    message['Subject'] = subject
    message['Message-ID'] = make_msgid(domain='citysignal.local')
    if in_reply_to:
        message['In-Reply-To'] = in_reply_to
        message['References'] = references or in_reply_to
    message.set_content(text)
    return message


def approval_subject(case_ref, action):
    urgent = 'HIGH RISK - ' if action['risk_level'] == 'HIGH' else ''
    return f'{SUBJECT_TAG} {urgent}Approval required: {case_ref} - {action["final_title"][:90]}'


def approval_body(case_ref, action, assessment, settings, recipient_note=None):
    """Plain-text summary with every field the manager needs to decide, each with its provenance."""
    items = {i['n']: i for i in assessment['explanation']}
    budget = assessment['budget']

    def line(number):
        item = items[number]
        return f'{item["title"]}: {item["text"]}\n   [{PROVENANCE[item["provenance"]].split(" - ")[0]}]'

    location = ', '.join(x for x in (action.get('borough') and action['borough'].title(), action.get('agency'),
                                     action.get('complaint_type') and action['complaint_type'].title()) if x) \
        or action.get('scope_label') or 'Citywide'
    alternative = assessment.get('alternative') or {}
    lines = [
        (f'PRIORITY - HIGH RISK. CitySignal needs your decision on {case_ref}.' if action['risk_level'] == 'HIGH'
         else f'CitySignal needs your decision on {case_ref}.'), '',
        f'Case ID: {case_ref}   (action {action["action_id"]}, problem {action["problem_id"]})',
        f'Location: {location}',
        f'Risk classification: {action["risk_level"]} risk - {action["decision"].replace("_", " ").title()}', '',
        line(1), line(2), line(4), line(5), '',
        f'Estimated intervention cost: {money(budget["estimated_cost"]["value"])}'
        + (f' ({budget["estimated_cost"]["basis"]})' if budget['estimated_cost']['basis'] else ' (cannot be estimated)'),
        f'Available budget: {money(budget["remaining_before"])}'
        + ('' if budget['available_budget']['value'] is not None else ' (not configured)'),
        line(9), line(10), line(11), line(13), '',
        f'Feasibility assessment: {FEASIBILITY_LABELS[assessment["feasibility"]["status"]]}'
        + (' - ' + '; '.join(assessment['feasibility']['blockers'] + assessment['feasibility']['conditions'])
           if assessment['feasibility']['blockers'] or assessment['feasibility']['conditions'] else ''),
    ]
    if assessment['missing_information']:
        lines += ['Missing information:'] + [f'  - {m}' for m in assessment['missing_information']]
    if alternative.get('status') == 'FOUND':
        lines += ['', f'Alternative found: {alternative["title"]} - {money(alternative["estimated_cost"]["value"])} '
                      f'(original {money(alternative["original_cost"])}, shortfall {money(alternative["shortfall"])}).',
                  f'  Effectiveness: {alternative.get("effectiveness_note") or "not stated"}',
                  '  To adopt it, reply: MODIFY - ' + case_ref + ' - Use the alternative']
    lines += ['', 'Why human approval is required: ' + ('; '.join(assessment['approval']['reasons'])
                                                         or assessment['approval']['label']),
              f'Recommendation: {assessment["approval"]["recommendation"]}', '',
              f'Open the case in CitySignal: {settings.case_link(case_ref)}', '',
              'Reply to this email with ONE line at the top, for example:',
              f'  APPROVE - {case_ref}',
              f'  REJECT - {case_ref} - Budget is insufficient',
              f'  MODIFY - {case_ref} - Use a less expensive intervention',
              f'  DEFER - {case_ref} - Wait until next month',
              'REJECT, MODIFY and DEFER need a reason. Your decision is recorded under your name with the same '
              'rules as in the app. After approval the agent may do its own analysis tasks; it never changes a city service.']
    if recipient_note:
        lines += ['', recipient_note]
    return '\n'.join(lines)


# ======================================================================
# Outbound
# ======================================================================

def approval_recipients(store, action, settings):
    """Authorised managers linked to a reviewer who may decide this action."""
    allowed = []
    for email in settings.manager_emails:
        reviewer = store.reviewer_by_email(email)
        if reviewer and store.can_review(reviewer['role'], action['required_role']):
            allowed.append((email, None))
    if allowed:
        return allowed
    note = ('Note: your address is not linked to a CitySignal reviewer allowed to decide this '
            f'{action["risk_level"]}-risk action, so an email reply will be refused. Decide in the app, or ask an '
            'administrator to link your email (run_citysignal_action_review.py set-email).')
    return [(email, note) for email in settings.manager_emails]


def queue_approval_requests(store, settings, actions=None):
    """Queue one approval-request email per action awaiting a human decision (never twice)."""
    assessments = store.latest_assessments()
    queued = []
    candidates = list(actions if actions is not None else store.pending_queue())
    candidates.sort(key=lambda a: {'HIGH': 0, 'MEDIUM': 1}.get(a['risk_level'], 2))  # HIGH-risk emails go first
    for action in candidates:
        assessment = assessments.get(action['action_id'])
        if action['review_status'] not in REVIEWABLE or not assessment:
            continue
        if assessment['approval']['route'] == 'AUTO_APPROVE' or action['risk_level'] == 'LOW' and \
                action.get('approval_mode') == 'AUTOMATIC':
            continue  # automatically approved LOW-risk actions never produce an approval email
        ref = store.case_ref(action['action_id'])
        for recipient, _ in approval_recipients(store, action, settings):
            notification = store.queue_notification('APPROVAL_REQUEST', recipient, approval_subject(ref, action),
                                                    action_id=action['action_id'], case_ref=ref)
            if notification:
                queued.append(notification)
    return queued


def send_queued(store, client, settings):
    """Send every queued email; failures stay visible and are retried on the next run."""
    results = {'sent': 0, 'failed': 0}
    assessments = store.latest_assessments()
    for note in store.notifications(status='QUEUED') + store.notifications(status='FAILED'):
        try:
            if note['kind'] == 'APPROVAL_REQUEST':
                action = store.get_action(note['action_id'])
                assessment = assessments.get(note['action_id'])
                if action['review_status'] not in REVIEWABLE or not assessment:
                    store.mark_notification(note['notification_id'], 'FAILED',
                                            error='No longer awaiting a decision; not sent')
                    continue
                extra = next((n for e, n in approval_recipients(store, action, settings) if e == note['recipient']), None)
                body = approval_body(note['case_ref'], action, assessment, settings, extra)
                message = _message(client.address, note['recipient'], note['subject'], body)
                sent = client.send(message)
            else:
                if not note.get('body'):
                    store.mark_notification(note['notification_id'], 'FAILED', error='No stored body; not resent')
                    continue
                sent = client.send(_message(client.address, note['recipient'], note['subject'], note['body']))
            store.mark_notification(note['notification_id'], 'SENT', sent.get('id'), sent.get('threadId'))
            results['sent'] += 1
        except (GmailError, ReviewError, KeyError) as error:
            store.mark_notification(note['notification_id'], 'FAILED', error=str(error)[:500])
            results['failed'] += 1
    return results


def _reply(store, client, kind, recipient, subject, body, related_message_id, rfc_id=None, thread_id=None,
           action_id=None, case_ref=None):
    """Queue and send one reply (confirmation, clarification or alert) at most once per inbound message."""
    notification = store.queue_notification(kind, recipient, subject, action_id=action_id, case_ref=case_ref,
                                             related_message_id=related_message_id, body=body)
    if not notification:
        return False
    try:
        message = _message(client.address, recipient, subject, body, in_reply_to=rfc_id)
        sent = client.send(message, thread_id=thread_id)
        store.mark_notification(notification, 'SENT', sent.get('id'), sent.get('threadId'))
        return True
    except GmailError as error:
        store.mark_notification(notification, 'FAILED', error=str(error)[:500])
        return False


# ======================================================================
# Inbound
# ======================================================================

def _headers(message):
    return {h['name'].lower(): h['value'] for h in message.get('payload', {}).get('headers', [])}


def _plain_text(payload):
    if payload.get('mimeType') == 'text/plain' and payload.get('body', {}).get('data'):
        return base64.urlsafe_b64decode(payload['body']['data'] + '===').decode('utf-8', 'replace')
    for part in payload.get('parts', []) or []:
        text = _plain_text(part)
        if text:
            return text
    if payload.get('mimeType') == 'text/html' and payload.get('body', {}).get('data'):
        raw = base64.urlsafe_b64decode(payload['body']['data'] + '===').decode('utf-8', 'replace')
        return html.unescape(re.sub(r'<[^>]+>', '\n', raw))
    return ''


def first_reply_line(text):
    """The manager's own first line, ignoring quoted text and the original message."""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('>'):
            continue
        if re.match(r'^On .+ wrote:$', line) or line.startswith('-----Original Message'):
            break
        return line
    return ''


def parse_command(text, subject=''):
    """(decision, case_ref, explanation) or (None, None, reason) when the reply is unclear."""
    line = first_reply_line(text)
    match = COMMAND.match(line)
    if not match:
        return None, None, ('The first line of the reply must start with APPROVE, REJECT, MODIFY or DEFER '
                            f'(received: "{line[:80]}")' if line else 'The reply contained no decision')
    decision, case_ref, explanation = match.group(1).upper(), match.group(2), (match.group(3) or '').strip()
    if not case_ref:
        refs = {r.upper() for r in CASE.findall(subject or '')}
        if len(refs) != 1:
            return None, None, 'The reply does not say which case it refers to (for example APPROVE - CASE-001)'
        case_ref = refs.pop()
    return decision, case_ref.upper(), explanation


def sender_authenticated(headers, sender, own_address, labels):
    """Gmail authenticated the sender (DMARC or aligned DKIM), or the account itself sent it."""
    if 'SENT' in labels and sender == own_address:
        return True
    domain = sender.rpartition('@')[2]
    results = ' '.join(v for k, v in headers.items() if k == 'authentication-results').lower()
    if re.search(r'dmarc=pass[^;]*header\.from=' + re.escape(domain), results):
        return True
    return bool(re.search(r'dkim=pass[^;]*header\.(?:i=@|d=)' + re.escape(domain), results))


def _received(message):
    try:
        return datetime.fromtimestamp(int(message['internalDate']) / 1000, timezone.utc).isoformat()
    except (KeyError, ValueError):
        return None


def process_replies(store, client, settings, now=None):
    """Read new replies and apply valid decisions. Returns a list of (message id, outcome, detail)."""
    own = client.address
    outbound = store.outbound_message_ids()
    query = f'subject:(CitySignal CASE) newer_than:{settings.lookback_days}d'
    results = []
    for message_id in client.list_ids(query):
        if message_id in outbound or store.inbound_seen(message_id):
            continue
        message = client.get(message_id)
        headers = _headers(message)
        rfc_id = headers.get('message-id')
        if store.inbound_seen(message_id, rfc_id):
            continue
        sender = parseaddr(headers.get('from', ''))[1].lower()
        subject = headers.get('subject', '')
        labels = message.get('labelIds', [])
        thread = message.get('threadId')
        text = _plain_text(message.get('payload', {}))
        common = dict(sender=sender, subject=subject, rfc_message_id=rfc_id, thread_id=thread,
                      received_at_utc=_received(message))
        if sender == own and 'SENT' in labels and not COMMAND.match(first_reply_line(text)):
            store.record_inbound(message_id, 'IGNORED', detail='Sent from the connected account, not a decision',
                                 **common)
            continue
        decision, case_ref, explanation = parse_command(text, subject)
        authorised = sender in settings.manager_emails and store.reviewer_by_email(sender) is not None
        if not authorised or not sender_authenticated(headers, sender, own, labels):
            detail = ('Sender is not an authorised manager' if not authorised
                      else 'Gmail could not authenticate the sender (no DMARC/DKIM pass)')
            store.record_inbound(message_id, 'UNAUTHORIZED', command=decision, case_ref=case_ref, detail=detail, **common)
            for manager in settings.manager_emails:
                _reply(store, client, 'SECURITY_ALERT', manager,
                       f'{SUBJECT_TAG} Security alert: decision email refused',
                       f'CitySignal refused a decision email.\n\nFrom: {sender or "(unknown)"}\nSubject: {subject}\n'
                       f'Reason: {detail}\n\nNo action status was changed.', message_id + ':' + manager)
            results.append((message_id, 'UNAUTHORIZED', detail))
            continue
        reviewer = store.reviewer_by_email(sender)
        if decision is None:
            store.record_inbound(message_id, 'INVALID', detail=explanation, **common)
            _reply(store, client, 'CLARIFICATION', sender, 'Re: ' + subject,
                   f'CitySignal could not process your reply: {explanation}.\nNo status was changed.\n\n'
                   'Reply with one line such as: APPROVE - CASE-001, REJECT - CASE-001 - reason, '
                   'MODIFY - CASE-001 - change, or DEFER - CASE-001 - reason.', message_id, rfc_id, thread)
            results.append((message_id, 'INVALID', explanation))
            continue
        action_id = store.action_id_for_case(case_ref)
        action = store.get_action(action_id) if action_id else None
        if action is None:
            detail = f'{case_ref} is not a CitySignal case'
            store.record_inbound(message_id, 'UNKNOWN_CASE', command=decision, case_ref=case_ref, detail=detail, **common)
            _reply(store, client, 'CLARIFICATION', sender, 'Re: ' + subject,
                   f'{detail}. Check the case reference in the approval email. No status was changed.',
                   message_id, rfc_id, thread)
            results.append((message_id, 'UNKNOWN_CASE', detail))
            continue
        if action['review_status'] not in REVIEWABLE:
            detail = (f'{case_ref} already has a decision ({action["review_status"].replace("_", " ").lower()}'
                      + (', automatically approved' if action.get('approval_mode') == 'AUTOMATIC' else '') + ')')
            store.record_inbound(message_id, 'NOT_REVIEWABLE', command=decision, case_ref=case_ref,
                                 action_id=action_id, detail=detail, **common)
            _reply(store, client, 'CLARIFICATION', sender, 'Re: ' + subject,
                   f'{detail}. Decisions are final, so nothing was changed. Open the case: {settings.case_link(case_ref)}',
                   message_id, rfc_id, thread, action_id, case_ref)
            results.append((message_id, 'NOT_REVIEWABLE', detail))
            continue
        if decision in ('REJECT', 'MODIFY', 'DEFER') and not explanation:
            detail = f'{decision} needs a reason after the case reference'
            store.record_inbound(message_id, 'INVALID', command=decision, case_ref=case_ref, action_id=action_id,
                                 detail=detail, **common)
            _reply(store, client, 'CLARIFICATION', sender, 'Re: ' + subject,
                   f'{detail}, for example: {decision} - {case_ref} - your reason. No status was changed.',
                   message_id, rfc_id, thread, action_id, case_ref)
            results.append((message_id, 'INVALID', detail))
            continue
        fields = {}
        if decision == 'MODIFY':
            assessment = store.latest_assessment(action_id) or {}
            alternative = assessment.get('alternative') or {}
            if 'alternative' in explanation.lower() and alternative.get('status') == 'FOUND':
                fields = {'modified_title': alternative['title'],
                          'modified_description': (alternative.get('description') or alternative['title'])
                          + f' (Alternative to: {action["final_title"]}.)'}
            else:
                fields = {'modified_description': action['final_description']
                          + f'\n\nManager modification by email ({reviewer["name"]}): {explanation}'}
        comment = explanation or f'Approved by email reply from {sender}'
        try:
            updated = store.review_action(action_id, decision, reviewer['name'], comment, channel='gmail',
                                          source_message_id=message_id, now=now, **fields)
        except ReviewError as error:
            store.record_inbound(message_id, 'REJECTED_BY_RULES', command=decision, case_ref=case_ref,
                                 action_id=action_id, detail=str(error), **common)
            _reply(store, client, 'CLARIFICATION', sender, 'Re: ' + subject,
                   f'Your {decision} for {case_ref} was not recorded: {error}. No status was changed.',
                   message_id, rfc_id, thread, action_id, case_ref)
            results.append((message_id, 'REJECTED_BY_RULES', str(error)))
            continue
        store.record_inbound(message_id, 'APPLIED', command=decision, case_ref=case_ref, action_id=action_id,
                             detail=updated['review_status'], **common)
        agent_note = start_after_approval(store, updated)
        agent_line = f'{agent_note}\n' if agent_note else ''
        _reply(store, client, 'CONFIRMATION', sender, 'Re: ' + subject,
               f'Recorded: {decision} for {case_ref} by {reviewer["name"]} '
               f'({updated["review_status"].replace("_", " ").lower()}).\n'
               f'Action: {updated["final_title"]}\nComment: {comment}\n{agent_line}\nOpen the case: {settings.case_link(case_ref)}',
               message_id, rfc_id, thread, action_id, case_ref)
        results.append((message_id, 'APPLIED', updated['review_status']))
    return results
