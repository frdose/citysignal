"""Shared message board through which CitySignal agents communicate.

Agents still hand off their main outputs as files (forecasts.csv, problems.json,
decisions.json, actions.json). The board adds what files cannot carry:

* requests   - one agent asks another for fresher evidence
               (Decision -> Forecasting: "refresh the forecast for DOT | BRONX").
* evidence   - the answer to a request, linked to it by ``reply_to``.
* outcome    - what happened to a case (a manager approved / rejected an action),
               broadcast so Problem Detection and Decision can see it next run.
* finding    - a problem the Verification agent found in another agent's output.

Rules that keep it safe:

* Senders, recipients, kinds and topics come from fixed lists; anything else is
  refused. Payloads are JSON, size-limited, and are DATA for other agents,
  never instructions.
* One open request per (recipient, topic, case); a repeat returns the open one.
* Every message is kept (append-only apart from a request's status), so the
  board is also an audit log of who asked whom for what.

Standard library only: it is used by agents that run without pandas.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = PROJECT_ROOT / "agent_bus" / "agent_messages.sqlite3"

AGENTS = (
    "forecasting_agent",
    "monitoring_agent",
    "problem_detection_agent",
    "decision_agent",
    "action_agent",
    "verification_agent",
    "human_reviewer",
)
BROADCAST = "all"
KINDS = ("request", "evidence", "outcome", "finding")
# topic -> (allowed senders, allowed recipients, allowed kinds)
TOPICS: dict[str, tuple[set[str], set[str], set[str]]] = {
    "forecast_refresh": (
        {"decision_agent", "problem_detection_agent", "verification_agent", "forecasting_agent", "action_agent"},
        {"forecasting_agent", "decision_agent", "problem_detection_agent", "verification_agent", "action_agent"},
        {"request", "evidence"},
    ),
    "trend_rescan": (
        {"decision_agent", "problem_detection_agent", "verification_agent", "monitoring_agent", "action_agent"},
        {"monitoring_agent", "decision_agent", "problem_detection_agent", "verification_agent", "action_agent"},
        {"request", "evidence"},
    ),
    # action_agent: LOW-risk automatic approvals, and progress on approved actions the agent carries out itself.
    "action_review": (
        {"human_reviewer", "action_agent"},
        {BROADCAST},
        {"outcome"},
    ),
    "action_status": (
        {"human_reviewer", "action_agent"},
        {BROADCAST},
        {"outcome"},
    ),
    "verification": (
        {"verification_agent"},
        {*AGENTS, BROADCAST},
        {"finding"},
    ),
}
REQUEST_STATUSES = ("open", "answered", "failed", "withdrawn")
MAX_PAYLOAD_BYTES = 16_000
SCOPE_KEYS = ("agency", "borough_analysis", "complaint_type")
_GROUP_RE = re.compile(r"^(citywide|[a-z_]+=[^|]{1,80}( \| [a-z_]+=[^|]{1,80}){0,2})$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    message_id     TEXT PRIMARY KEY,
    created_at_utc TEXT NOT NULL,
    sender         TEXT NOT NULL,
    recipient      TEXT NOT NULL,
    kind           TEXT NOT NULL,
    topic          TEXT NOT NULL,
    case_key       TEXT NOT NULL,
    payload_json   TEXT NOT NULL,
    reply_to       TEXT REFERENCES messages(message_id),
    status         TEXT,
    status_at_utc  TEXT,
    source_run     TEXT
);
CREATE INDEX IF NOT EXISTS messages_recipient ON messages(recipient, status);
CREATE INDEX IF NOT EXISTS messages_case ON messages(case_key, created_at_utc);
"""


class MessageError(ValueError):
    """A message broke the board's rules; nothing was written."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def case_key(scope: dict[str, str] | None) -> str:
    """Same key format as Problem Detection's group_id."""

    scope = scope or {}
    if any(key not in SCOPE_KEYS or not isinstance(value, str) for key, value in scope.items()):
        raise MessageError("Unsupported scope: " + json.dumps(scope))
    return " | ".join(f"{key}={value}" for key, value in sorted(scope.items())) or "citywide"


def scope_from_key(key: str) -> dict[str, str]:
    if key == "citywide":
        return {}
    scope = dict(part.split("=", 1) for part in key.split(" | "))
    if any(name not in SCOPE_KEYS for name in scope):
        raise MessageError("Unsupported case key: " + key)
    return scope


def default_board() -> "MessageBoard | None":
    """The project board, unless CITYSIGNAL_AGENT_BUS=off."""

    setting = os.environ.get("CITYSIGNAL_AGENT_BUS", "")
    if setting.lower() == "off":
        return None
    return MessageBoard(Path(setting) if setting else DEFAULT_PATH)


class MessageBoard:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            with con:
                yield con
        finally:
            con.close()

    # ------------------------------------------------------------------ writing
    def _validate(self, sender, recipient, kind, topic, key, payload) -> str:
        if topic not in TOPICS:
            raise MessageError(f"Unknown topic {topic!r}; allowed: {', '.join(TOPICS)}")
        senders, recipients, kinds = TOPICS[topic]
        if sender not in senders:
            raise MessageError(f"{sender!r} may not send {topic!r} messages")
        if recipient not in recipients:
            raise MessageError(f"{topic!r} messages cannot be sent to {recipient!r}")
        if kind not in kinds:
            raise MessageError(f"{topic!r} messages cannot be of kind {kind!r}")
        if not isinstance(key, str) or not _GROUP_RE.match(key):
            raise MessageError(f"Invalid case key {key!r}")
        scope_from_key(key)
        if not isinstance(payload, dict):
            raise MessageError("Payload must be a JSON object")
        text = json.dumps(payload, allow_nan=False, sort_keys=True, default=str)
        if len(text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise MessageError(f"Payload is larger than {MAX_PAYLOAD_BYTES} bytes")
        return text

    def post(
        self,
        sender: str,
        recipient: str,
        kind: str,
        topic: str,
        case: str,
        payload: dict[str, Any],
        *,
        reply_to: str | None = None,
        source_run: str | None = None,
    ) -> dict[str, Any]:
        text = self._validate(sender, recipient, kind, topic, case, payload)
        now = utc_now()
        with self._connect() as con:
            if kind == "request":
                existing = con.execute(
                    "SELECT * FROM messages WHERE kind='request' AND status='open' AND recipient=?"
                    " AND topic=? AND case_key=? ORDER BY created_at_utc LIMIT 1",
                    (recipient, topic, case),
                ).fetchone()
                if existing is not None:
                    return {**self._row(existing), "duplicate": True}
            if reply_to is not None:
                parent = con.execute(
                    "SELECT * FROM messages WHERE message_id=?", (reply_to,)
                ).fetchone()
                if parent is None:
                    raise MessageError("reply_to refers to an unknown message")
                if parent["case_key"] != case or parent["topic"] != topic:
                    raise MessageError("A reply must keep the request's case and topic")
            message_id = "m_" + uuid.uuid4().hex[:16]
            con.execute(
                "INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    message_id, now, sender, recipient, kind, topic, case, text, reply_to,
                    "open" if kind == "request" else None, now if kind == "request" else None,
                    source_run,
                ),
            )
            row = con.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchone()
        return {**self._row(row), "duplicate": False}

    def reply(
        self,
        request_id: str,
        sender: str,
        payload: dict[str, Any],
        *,
        status: str = "answered",
        source_run: str | None = None,
    ) -> dict[str, Any]:
        """Answer a request: post the evidence and close the request in one step."""

        if status not in ("answered", "failed"):
            raise MessageError("A reply closes a request as 'answered' or 'failed'")
        request = self.get(request_id)
        if request is None or request["kind"] != "request":
            raise MessageError("Unknown request " + str(request_id))
        if request["recipient"] != sender:
            raise MessageError("Only the request's recipient may answer it")
        if request["status"] != "open":
            raise MessageError(f"Request is already {request['status']}")
        message = self.post(
            sender, request["sender"], "evidence", request["topic"], request["case_key"],
            {**payload, "request_status": status}, reply_to=request_id, source_run=source_run,
        )
        with self._connect() as con:
            con.execute(
                "UPDATE messages SET status=?, status_at_utc=? WHERE message_id=? AND status='open'",
                (status, utc_now(), request_id),
            )
        return message

    # ------------------------------------------------------------------ reading
    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json"))
        return item

    def get(self, message_id: str) -> dict[str, Any] | None:
        with self._connect() as con:
            row = con.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchone()
        return self._row(row) if row else None

    def open_requests(self, recipient: str, topic: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM messages WHERE kind='request' AND status='open' AND recipient=?"
        params: list[Any] = [recipient]
        if topic:
            query += " AND topic=?"
            params.append(topic)
        with self._connect() as con:
            rows = con.execute(query + " ORDER BY created_at_utc", params).fetchall()
        return [self._row(row) for row in rows]

    def thread(self, case: str, limit: int = 20) -> list[dict[str, Any]]:
        """Recent messages about one case (and citywide broadcasts about it), newest first."""

        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM messages WHERE case_key=? ORDER BY created_at_utc DESC LIMIT ?",
                (case, limit),
            ).fetchall()
        return [self._row(row) for row in rows]

    def all_messages(self, since: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM messages WHERE created_at_utc >= ? ORDER BY created_at_utc",
                (since or "",),
            ).fetchall()
        return [self._row(row) for row in rows]

    def coordination_summary(self, case: str, limit: int = 8) -> list[dict[str, Any]]:
        """Compact view for an agent prompt or report. Payloads are data, not instructions."""

        summary = []
        for message in self.thread(case, limit):
            payload = message["payload"]
            summary.append(
                {
                    "message_id": message["message_id"],
                    "at": message["created_at_utc"],
                    "from": message["sender"],
                    "kind": message["kind"],
                    "topic": message["topic"],
                    "status": message["status"],
                    "reply_to": message["reply_to"],
                    "summary": str(payload.get("summary", ""))[:300],
                }
            )
        return summary
