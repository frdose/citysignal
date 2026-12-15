
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

from ml_monitoring_page import render as render_ml_monitoring

# The decision and action agents live in the CitySignalAA project folder above this one.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from action_agent.action_store import (  # noqa: E402
    APPROVED,
    NOTE_REQUIRED,
    REVIEWABLE,
    TRANSITIONS,
    MIN_PASSWORD,
    ActionStore,
    ReviewError,
)
from action_agent.ui_components import (  # noqa: E402
    DECISION_LABELS,
    REVIEW_LABELS,
    ROLE_LABELS,
    STATUS_LABELS,
)
from action_agent import agent_launcher, execution_ui, operations_ui  # noqa: E402
from action_agent.operations import display_status  # noqa: E402
import intelligence_pages as ip  # noqa: E402  Early Warning, What-If Simulator and City Analyst
from database.consolidation import merge_sqlite_tables  # noqa: E402
from database.importer import default_db_path  # noqa: E402


# ============================================================
# CITYSIGNAL CONFIGURATION
# ============================================================

DB_PATH = default_db_path()

# Same fallback as config/data_paths.py: the CitySignal_Data folder next to CitySignalAA.
_PROJECT_DATA = Path(__file__).resolve().parents[2] / "CitySignal_Data"

DATA_ROOT = Path(
    os.getenv("CITYSIGNAL_DATA_ROOT")
    or os.getenv("CIVICPULSE_DATA_DIR")
    or (_PROJECT_DATA if _PROJECT_DATA.is_dir() else r"D:\CitySignal_Data")
)

# Shared with citysignal_app.py and the agents: decisions, proposed actions, reviews and progress.
ACTION_DB_PATH = Path(os.getenv(
    "CITYSIGNAL_ACTION_DB",
    DB_PATH
))

OLLAMA_URL = os.getenv("CITYSIGNAL_OLLAMA_URL", "http://127.0.0.1:11434")

# The intelligence features read the same data folder and action database as the rest of the app.
ip.configure(DATA_ROOT, ACTION_DB_PATH)

MONTHLY_REQUESTS_FILE = (
    DATA_ROOT / "processed/service_requests/service_requests_monthly_aggregate.csv"
)


@st.cache_data
def first_incomplete_month():
    """First month ("YYYY-MM") that charts must leave out.

    That is the current calendar month, or an earlier month at the end of the
    data whose citywide volume collapses because the extract stopped partway
    through it (e.g. a few hundred requests against a usual ~70,000)."""
    cutoff = pd.Timestamp.today().strftime("%Y-%m")

    if not MONTHLY_REQUESTS_FILE.exists():
        return cutoff

    monthly = pd.read_csv(MONTHLY_REQUESTS_FILE, usecols=["year_month", "service_requests"])
    totals = (
        monthly.assign(year_month=monthly["year_month"].astype(str))
        .groupby("year_month")["service_requests"]
        .sum()
        .sort_index()
    )
    totals = totals[totals.index < cutoff]

    while len(totals) > 6 and totals.iloc[-1] < 0.5 * totals.iloc[-7:-1].median():
        cutoff = totals.index[-1]
        totals = totals.iloc[:-1]

    return cutoff

st.set_page_config(
    page_title="CitySignal",
    page_icon="🏙️",
    layout="wide"
)


# ============================================================
# CITYSIGNAL VISUAL DESIGN
# ============================================================

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* CitySignal Professional Typography */
html,
body,
.stApp,
[data-testid="stSidebar"],
[data-testid="stMarkdownContainer"],
[data-testid="stMetric"],
input,
textarea,
button,
select {
    font-family: 'Inter', 'Segoe UI', Arial, sans-serif !important;
}

:root {
        --cs-navy: #152B4A;
        --cs-blue: #2457A7;
        --cs-yellow: #F3C968;
        --cs-yellow-light: #FFF7E0;
        --cs-border: #DCE6F3;
        --cs-muted: #657891;
    }

    .stApp {
        background: #F8FAFE;
        color: var(--cs-navy);
    }

    [data-testid="stHeader"] {
        background: #F8FAFE;
    }

    [data-testid="stMainBlockContainer"] {
        padding-top: 5rem;
    }

    /* Professional Dark Navy Sidebar */

[data-testid="stSidebar"] {
    background: linear-gradient(
        180deg,
        #142B4B 0%,
        #1C3D68 100%
    );
    border-right: 1px solid #294B77;
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {
    color: #FFFFFF !important;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
    color: #E8F0FA;
}

[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
    color: #C3D4EA !important;
}

[data-testid="stSidebar"] [role="radiogroup"] label {
    border-radius: 10px;
    padding: 9px 12px;
    transition: background-color .15s ease;
}

[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    background: rgba(255, 255, 255, .10);
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    background: #DCE9FA;
    font-weight: 700;
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
    color: #163C72 !important;
}

[data-testid="stSidebar"] [data-testid="stAlert"] p {
    color: #163C72 !important;
}

    [data-testid="stSidebar"] [data-testid="stAlert"] {
        background: #FFFFFF;
        border-left: 4px solid var(--cs-yellow);
    }

    h1, h2, h3 {
        color: var(--cs-navy);
        letter-spacing: -.018em;
    }

    h2, h3 {
        font-weight: 700;
    }

    [data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid var(--cs-border);
        border-top: 4px solid var(--cs-yellow);
        border-radius: 15px;
        padding: 18px 20px;
        min-height: 126px;
        box-shadow: 0 5px 16px rgba(24, 54, 93, .045);
    }

    [data-testid="stMetricLabel"] {
        color: #526782;
    }

    [data-testid="stMetricValue"] {
        color: var(--cs-navy);
        font-weight: 750;
    }

    [data-testid="stVerticalBlockBorderWrapper"]:has(> div) {
        border-radius: 14px;
    }

    [data-testid="stAlert"] {
        border-radius: 13px;
    }

    /* No overflow clipping here: it hides the table toolbar, including the
       "Show chart" button that returns from a chart's "Show data" view. */
    [data-testid="stDataFrame"] {
        border: 1px solid var(--cs-border);
        border-radius: 12px;
    }

    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"] {
        background: var(--cs-blue);
        border-color: var(--cs-blue);
        color: white;
        border-radius: 10px;
        font-weight: 650;
    }

    div.stButton > button:hover,
    div.stFormSubmitButton > button:hover {
        border-color: #2457A7;
        color: #2457A7;
    }

    div.st-key-cs_sign_out > div > button,
    div.st-key-cs_sign_out > div > button:hover {
        background: #173C77;
        border-color: #173C77;
        color: #FFFFFF;
    }

    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button[kind="primary"]:hover {
        background: #173C77;
        color: white;
    }

    [data-testid="stTextInput"] input:focus,
    [data-testid="stTextArea"] textarea:focus {
        border-color: var(--cs-blue);
        box-shadow: 0 0 0 2px rgba(36, 87, 167, .12);
    }

    .cs-hero {
        background: linear-gradient(
            112deg,
            #142B4B 0%,
            #20477D 68%,
            #2B61A4 100%
        );
        border-radius: 20px;
        border-bottom: 5px solid var(--cs-yellow);
        padding: 34px 38px 31px;
        color: #FFFFFF;
        box-shadow: 0 14px 30px rgba(21, 43, 74, .12);
        margin: 0 0 22px;
    }

    .cs-eyebrow {
        font-size: .75rem;
        letter-spacing: .16em;
        font-weight: 750;
        color: #FFE6A4;
        margin-bottom: 12px;
    }

    .cs-hero-title {
        font-size: clamp(2.2rem, 4vw, 3.2rem);
        line-height: 1.13;
        font-weight: 800;
        color: #FFFFFF;
        margin-bottom: 8px;
    }

    .cs-hero-subtitle {
        font-size: clamp(1.15rem, 2vw, 1.6rem);
        font-weight: 600;
        color: #FFFFFF;
        margin-bottom: 12px;
    }

    .cs-hero-description {
        font-size: .97rem;
        color: #E5EFFD;
        margin-bottom: 18px;
    }

    .cs-chip-row {
        display: flex;
        flex-wrap: wrap;
        gap: 9px;
    }

    .cs-chip {
        display: inline-block;
        border: 1px solid rgba(255, 255, 255, .25);
        border-radius: 30px;
        background: rgba(255, 255, 255, .10);
        padding: 6px 12px;
        font-size: .76rem;
        font-weight: 650;
        color: #FFFFFF;
    }

    .cs-chip-gold {
        background: var(--cs-yellow-light);
        border-color: var(--cs-yellow-light);
        color: #6B4A0B;
    }

    .cs-status-note {
        background: #FFF8E8;
        border: 1px solid #F6E3A6;
        border-left: 5px solid var(--cs-yellow);
        border-radius: 12px;
        padding: 15px 18px;
        color: #35445B;
        margin: 10px 0 25px;
        font-size: .92rem;
        line-height: 1.55;
    }

    .cs-status-note strong {
        color: #152B4A;
    }

    @media (max-width: 720px) {
        .cs-hero {
            padding: 24px 20px;
        }

        [data-testid="stMetric"] {
            min-height: 108px;
            padding: 14px;
        }
    }

    /* Readable Streamlit headings */

    [data-testid="stHeadingWithActionElements"] h1,
    [data-testid="stHeadingWithActionElements"] h2,
    [data-testid="stHeadingWithActionElements"] h3,
    [data-testid="stHeadingWithActionElements"] h4 {
        color: #152B4A !important;
        opacity: 1 !important;
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# DATABASE CONNECTION
# ============================================================

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = connect()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agency TEXT NOT NULL,
            service TEXT NOT NULL,
            borough TEXT NOT NULL,
            title TEXT NOT NULL,
            risk_level TEXT NOT NULL,
            evidence TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING_AGENT',
            explanation TEXT,
            priority TEXT,
            recommended_actions TEXT,
            manager_decision TEXT,
            manager_name TEXT,
            manager_note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS demo_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            action_text TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            owner TEXT,
            due_date TEXT,
            note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS outcomes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            review_date TEXT NOT NULL,
            request_volume INTEGER,
            resolution_hours REAL,
            satisfaction_rate REAL,
            unresolved_rate REAL,
            note TEXT,
            created_at TEXT NOT NULL
        )
    """)

    conn.commit()
    legacy_prototype_db = Path(os.getenv(
        "CITYSIGNAL_LEGACY_PROTOTYPE_DB",
        PROJECT_ROOT / "citysignal_prototype.db",
    ))
    merge_sqlite_tables(
        legacy_prototype_db,
        DB_PATH,
        {"cases": "cases", "actions": "demo_actions", "outcomes": "outcomes"},
        "legacy_prototype_data_v1",
    )

    count = cur.execute(
        "SELECT COUNT(*) FROM cases"
    ).fetchone()[0]

    if count == 0:
        now = datetime.utcnow().isoformat(timespec="seconds")

        cur.execute("""
            INSERT INTO cases
            (
                agency, service, borough, title,
                risk_level, evidence, status,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "DPR",
            "Damaged Tree",
            "BROOKLYN",
            "Multi-signal deterioration detected",
            "HIGH",
            "Demand is elevated; resolution time is high; "
            "customer satisfaction is weak; unresolved workload "
            "is elevated; forecasting indicates continued demand pressure.",
            "PENDING_AGENT",
            now,
            now
        ))

        cur.execute("""
            INSERT INTO cases
            (
                agency, service, borough, title,
                risk_level, evidence, status,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "NYPD",
            "Illegal Parking",
            "BROOKLYN",
            "Customer experience deterioration",
            "MEDIUM",
            "Closure is high while resolution satisfaction is low. "
            "Customer experience requires review.",
            "PENDING_AGENT",
            now,
            now
        ))

    conn.commit()
    conn.close()


def fetch_all(query, params=()):
    conn = connect()

    rows = [
        dict(r)
        for r in conn.execute(query, params).fetchall()
    ]

    conn.close()
    return rows


def fetch_one(query, params=()):
    conn = connect()
    row = conn.execute(query, params).fetchone()
    conn.close()

    return dict(row) if row else None


# ============================================================
# PROBLEM CASE MANAGEMENT
# ============================================================

def create_case(agency, service, borough, title, risk, evidence):
    conn = connect()
    now = datetime.utcnow().isoformat(timespec="seconds")
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO cases
        (
            agency, service, borough, title,
            risk_level, evidence, status,
            created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, 'PENDING_AGENT', ?, ?)
    """, (
        agency,
        service,
        borough,
        title,
        risk,
        evidence,
        now,
        now
    ))

    case_id = cur.lastrowid

    conn.commit()
    conn.close()

    if str(risk).upper() == "HIGH":
        # HIGH-risk problems alert every strategic manager by email.
        try:
            action_store().queue_high_risk_problem_alert(case_id, title, agency, service, borough, evidence)
        except (ReviewError, sqlite3.Error):
            pass
        else:
            send_emails_now()

    return case_id


# "Investigate" on an early-warning signal can open a Problem Case.
ip.set_case_opener(create_case)


# ============================================================
# STAGE 5 - DECISION & ACTION AGENTS
# ============================================================
# Decisions come from the Phase 5 decision agent and proposed actions from
# the Phase 5b action agent. Both are stored in the shared action tracking
# database; every review and progress rule (roles, required comments,
# allowed status changes, audit trail) is enforced by ActionStore.

NO_REVIEWER = "— select reviewer —"

AGENT_RUNS = {
    "full": (
        "Full agent run",
        "Problem detection → decision agent → action agent. Uses the local AI model (Ollama).",
        ["run_citysignal_agents.py", "--with-actions", "--with-early-warning"],
        True
    ),
    "actions": (
        "Propose actions only",
        "Runs the action agent on the newest published decisions. No AI model needed.",
        ["run_citysignal_action_agent.py", "--db", str(ACTION_DB_PATH)],
        False
    )
}


@st.cache_resource
def action_store():
    from agent_bus.message_board import default_board

    # Review outcomes are broadcast to the other agents (CITYSIGNAL_AGENT_BUS=off disables it).
    return ActionStore(ACTION_DB_PATH, message_board=default_board())


def send_emails_now():
    """Send queued update and alert emails straight away when Gmail is set up. Otherwise they stay queued and
    go out with the next "Send approval emails" run; a failure never blocks the decision that was saved."""
    if os.environ.get("CITYSIGNAL_SEND_EMAILS", "on").lower() == "off":
        return  # tests and demos switch immediate sending off
    try:
        from action_agent import gmail_channel as gm

        settings = gm.GmailSettings.load()
        if settings.ready:
            gm.send_queued(action_store(), gm.GmailClient(gm.GoogleTransport(settings)), settings)
    except Exception:  # noqa: BLE001 - email delivery is best-effort here
        pass


NO_OWNER = "Not assigned"


def owner_choices(store, current=None):
    """Owners are registered managers, so update emails reach them; an older free-text owner stays selectable."""
    names = [r["name"] for r in store.list_reviewers() if r["role"] != "viewer"]
    if current and current not in names:
        names.append(current)
    return [NO_OWNER] + names


def agent_decisions():
    """Published decisions, newest run first, with their proposed actions counted by review state."""
    action_store()  # creates or upgrades the database schema if needed
    conn = sqlite3.connect(ACTION_DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute("""
            SELECT
                d.*,
                COUNT(a.action_id) AS action_count,
                COALESCE(SUM(a.review_status IN ('PENDING_REVIEW', 'DEFERRED')), 0) AS awaiting_count,
                COALESCE(SUM(a.review_status IN ('PENDING_REVIEW', 'DEFERRED') AND a.risk_level = 'HIGH'), 0) AS awaiting_high,
                COALESCE(SUM(a.review_status IN ('PENDING_REVIEW', 'DEFERRED') AND a.risk_level = 'MEDIUM'), 0) AS awaiting_medium,
                COALESCE(SUM(a.approval_mode = 'AUTOMATIC'), 0) AS auto_approved_count,
                COALESCE(SUM(a.review_status IN ('APPROVED', 'APPROVED_MODIFIED')), 0) AS approved_count,
                COALESCE(SUM(a.review_status = 'REJECTED'), 0) AS rejected_count
            FROM decisions d
            LEFT JOIN actions a ON a.decision_key = d.decision_key
            GROUP BY d.decision_key
            ORDER BY
                d.superseded_by_phase5_run IS NOT NULL,
                COALESCE(SUM(a.review_status IN ('PENDING_REVIEW', 'DEFERRED') AND a.risk_level = 'HIGH'), 0) = 0,
                COALESCE(SUM(a.review_status IN ('PENDING_REVIEW', 'DEFERRED') AND a.risk_level = 'MEDIUM'), 0) = 0,
                d.phase5_run_id DESC,
                d.review_priority_rank
        """).fetchall()
    finally:
        conn.close()

    decisions = []

    for row in rows:
        record = dict(row)
        for column in [c for c in record if c.endswith("_json")]:
            value = record.pop(column)
            record[column[:-5]] = json.loads(value) if value else []
        decisions.append(record)

    return decisions


AUTH_KEY = "cs_auth_user"   # session key holding the signed-in reviewer's name
AUTH_TOKEN_KEY = "cs_auth_token"
AUTH_COOKIE_NAME = "citysignal_auth_session"
AUTH_COOKIE_WIDGET_KEY = "citysignal_auth_cookies"
AUTH_SESSION_LIFETIME = timedelta(days=30)
LOGIN_KEYS = ("cs_login_email", "cs_login_password", "cs_login_new", "cs_login_confirm")


def signed_in_reviewer(store, cookies=None):
    """Resolve the current session or restore it from its browser cookie."""
    name = st.session_state.get(AUTH_KEY)
    token = st.session_state.get(AUTH_TOKEN_KEY)
    if not token and cookies is not None:
        token = cookies.get(AUTH_COOKIE_NAME)
    if token:
        reviewer = store.reviewer_for_auth_session(token)
        if reviewer:
            st.session_state[AUTH_KEY] = reviewer["name"]
            st.session_state[AUTH_TOKEN_KEY] = token
            return reviewer
        st.session_state.pop(AUTH_KEY, None)
        st.session_state.pop(AUTH_TOKEN_KEY, None)
        if cookies is not None:
            cookies.remove(AUTH_COOKIE_NAME)
            cookies.refresh()
        return None

    reviewer = store.get_reviewer(name) if name else None
    if reviewer is None or not reviewer["active"]:
        st.session_state.pop(AUTH_KEY, None)
        st.session_state.pop(AUTH_TOKEN_KEY, None)
        return None
    return reviewer


def pick_reviewer(store, key):
    """The signed-in reviewer; shown on the page instead of the old 'Reviewing as' choice."""
    reviewer = signed_in_reviewer(store)
    if reviewer:
        st.caption(f"Signed in as **{reviewer['name']}** · {ROLE_LABELS.get(reviewer['role'], reviewer['role'])}")
    return reviewer


def remembered_reviewer(store):
    """The signed-in reviewer (kept for the intelligence pages)."""
    return signed_in_reviewer(store)


def _sign_in_as(reviewer, store, cookies):
    for key in LOGIN_KEYS:
        st.session_state.pop(key, None)
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc).replace(microsecond=0) + AUTH_SESSION_LIFETIME
    store.create_auth_session(reviewer["name"], token, expires.isoformat(timespec="seconds"))
    cookies.set(
        AUTH_COOKIE_NAME,
        token,
        expires=expires,
        max_age=int(AUTH_SESSION_LIFETIME.total_seconds()),
        same_site="strict",
    )
    st.session_state[AUTH_KEY] = reviewer["name"]
    st.session_state[AUTH_TOKEN_KEY] = token
    cookies.refresh()
    return reviewer


def render_sign_in_page(store, cookies):
    """Email and password, shown before any page. On a first sign-in the reviewer creates their password."""
    st.html("<style>[data-testid='stSidebar'], [data-testid='stSidebarCollapsedControl'] {display:none;}</style>")
    _, middle, _ = st.columns([1, 1.4, 1])
    with middle:
        st.html("""
<div style="text-align:center;margin:40px 0 18px">
<div style="font-size:30px;font-weight:800;color:#152B4A">CitySignal</div>
<div style="color:#5D6B82;margin-top:4px">NYC311 Service Intelligence · Government Decision Support</div>
</div>
""")
        with st.container(border=True):
            st.subheader("Sign in")
            email = st.text_input("Email", key="cs_login_email", placeholder="name@example.com")
            status = store.account_status(email) if (email or "").strip() else None
            if status == "needs_password":
                st.info(f"First sign-in for this account: create a password (at least {MIN_PASSWORD} characters).")
                new = st.text_input("New password", type="password", key="cs_login_new")
                confirm = st.text_input("Confirm password", type="password", key="cs_login_confirm")
                if st.button("Create password and sign in", type="primary", key="cs_login_create", width="stretch"):
                    try:
                        reviewer = store.set_password(email, new, confirm=confirm)
                    except ReviewError as error:
                        st.error(str(error))
                    else:
                        return _sign_in_as(reviewer, store, cookies)
                return
            password = st.text_input("Password", type="password", key="cs_login_password")
            st.caption("An administrator can reset it (python run_citysignal_action_review.py reset-password NAME --actor ADMIN).")
            if st.button("Sign in", type="primary", key="cs_login_submit", width="stretch"):
                if status == "inactive":
                    st.error("This account has been deactivated. Ask an administrator.")
                    return
                try:
                    reviewer = store.authenticate(email, password)
                except ReviewError as error:
                    st.error(f"{error}.")
                else:
                    return _sign_in_as(reviewer, store, cookies)


def ollama_available():
    try:
        with urllib.request.urlopen(OLLAMA_URL.rstrip("/") + "/api/tags", timeout=2):
            return True
    except OSError:
        return False


def run_agent_script(arguments, log_box):
    """Run an agent script from the project folder, streaming its output into log_box."""
    process = subprocess.Popen(
        [sys.executable, "-u", *arguments],
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace"
    )

    lines = []

    for line in process.stdout:
        lines.append(line.rstrip())
        log_box.code("\n".join(lines[-40:]), language=None)

    return process.wait(), lines


# ============================================================
# OUTCOME MONITORING
# ============================================================

def add_outcome(
    case_id,
    review_date,
    volume,
    resolution,
    satisfaction,
    unresolved,
    note
):
    conn = connect()
    now = datetime.utcnow().isoformat(timespec="seconds")

    conn.execute("""
        INSERT INTO outcomes
        (
            case_id,
            review_date,
            request_volume,
            resolution_hours,
            satisfaction_rate,
            unresolved_rate,
            note,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        case_id,
        review_date,
        volume,
        resolution,
        satisfaction,
        unresolved,
        note,
        now
    ))

    conn.commit()
    conn.close()


# ============================================================
# INITIALIZE SYSTEM
# ============================================================

init_db()


# ============================================================
# SIDEBAR NAVIGATION
# ============================================================

st.markdown("""
<style>
[data-testid="stSidebar"] {
    background:
        radial-gradient(circle at 0% 0%, rgba(42,92,166,0.55) 0%, transparent 45%),
        radial-gradient(circle at 100% 100%, rgba(243,201,104,0.10) 0%, transparent 40%),
        linear-gradient(180deg, #0E2240 0%, #142B4B 50%, #1A3A63 100%) !important;
    border-right: 1px solid rgba(243,201,104,0.20) !important;
}

[data-testid="stSidebarContent"] {
    padding-top: 0.5rem;
}

.sb-brand {
    display: flex;
    align-items: center;
    gap: 13px;
    margin: 4px 0 14px;
}

.sb-logo {
    width: 46px;
    height: 46px;
    min-width: 46px;
    border-radius: 14px;
    background: linear-gradient(135deg, #F7D98A 0%, #E6B445 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 8px 20px rgba(243,201,104,0.30);
}

.sb-name {
    color: #FFFFFF;
    font-size: 23px;
    font-weight: 800;
    letter-spacing: -0.4px;
    line-height: 1.1;
}

.sb-tag {
    color: #9FB6D6;
    font-size: 12px;
    font-weight: 600;
    margin-top: 3px;
}

.sb-badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.14);
    color: #E3ECF8;
    font-size: 11px;
    font-weight: 700;
    padding: 6px 12px;
    border-radius: 100px;
    margin-bottom: 22px;
}

.sb-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #F3C968;
}

.sb-section {
    color: #F3C968;
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 1.8px;
    text-transform: uppercase;
    margin: 0 0 8px 4px;
    opacity: 0.9;
}

[data-testid="stSidebar"] [role="radiogroup"] {
    gap: 5px !important;
}

[data-testid="stSidebar"] [role="radiogroup"] label {
    width: 100% !important;
    margin: 0 !important;
    padding: 12px 14px !important;
    border-radius: 12px !important;
    border: 1px solid transparent !important;
    border-left: 3px solid transparent !important;
    background: transparent !important;
    transition: all 0.2s ease !important;
}

[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {
    display: none !important;
}

[data-testid="stSidebar"] [role="radiogroup"] label p {
    color: #C5D4EA !important;
    font-size: 14.5px !important;
    font-weight: 600 !important;
}

[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    background: rgba(255,255,255,0.07) !important;
    transform: translateX(3px);
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(90deg, rgba(243,201,104,0.20) 0%, rgba(255,255,255,0.05) 100%) !important;
    border-color: rgba(243,201,104,0.22) !important;
    border-left-color: #F3C968 !important;
    box-shadow: 0 8px 20px rgba(0,0,0,0.18);
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
    color: #FFFFFF !important;
    font-weight: 800 !important;
}

.sb-card {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 16px;
    padding: 16px 16px 14px;
    margin-top: 22px;
}

.sb-card-title {
    display: flex;
    align-items: center;
    gap: 8px;
    color: #F3C968;
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 1.6px;
    text-transform: uppercase;
    margin-bottom: 8px;
}

.sb-live {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #3FD3A5;
    animation: sb-pulse 1.8s infinite;
}

@keyframes sb-pulse {
    0% { box-shadow: 0 0 0 0 rgba(63,211,165,0.6); }
    70% { box-shadow: 0 0 0 8px rgba(63,211,165,0); }
    100% { box-shadow: 0 0 0 0 rgba(63,211,165,0); }
}

.sb-stat {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 8px 0;
    color: #C5D4EA;
    font-size: 13px;
}

.sb-stat + .sb-stat {
    border-top: 1px solid rgba(255,255,255,0.08);
}

.sb-stat b {
    color: #FFFFFF;
    font-size: 17px;
    font-weight: 800;
}

.sb-stat b.sb-amber {
    color: #F3C968;
}

.sb-mini-label {
    display: flex;
    justify-content: space-between;
    color: #9FB6D6;
    font-size: 11.5px;
    font-weight: 700;
    margin: 10px 0 7px;
}

.sb-mini-label b {
    color: #3FD3A5;
}

.sb-mini-track {
    height: 7px;
    background: rgba(255,255,255,0.10);
    border-radius: 100px;
    overflow: hidden;
}

.sb-mini-fill {
    height: 100%;
    background: linear-gradient(90deg, #2EAB8D, #3FD3A5);
    border-radius: 100px;
}

.sb-note {
    display: flex;
    gap: 12px;
    background: linear-gradient(135deg, rgba(243,201,104,0.14), rgba(243,201,104,0.04));
    border: 1px solid rgba(243,201,104,0.28);
    border-radius: 16px;
    padding: 14px 15px;
    margin-top: 14px;
    color: #DCE6F4;
    font-size: 12.5px;
    line-height: 1.6;
}

.sb-note-icon {
    width: 32px;
    height: 32px;
    min-width: 32px;
    border-radius: 10px;
    background: #F3C968;
    color: #152B4A;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 15px;
}

.sb-note b {
    color: #FFFFFF;
}

.sb-footer {
    color: #7F97B8;
    font-size: 11px;
    text-align: center;
    margin-top: 18px;
    letter-spacing: 0.3px;
}
</style>
""", unsafe_allow_html=True)

# Everyone signs in before any page opens.
from streamlit_cookies_controller import CookieController

cookie_lookup_pending = AUTH_COOKIE_WIDGET_KEY not in st.session_state
auth_cookies = CookieController(key=AUTH_COOKIE_WIDGET_KEY)
cs_user = signed_in_reviewer(action_store(), auth_cookies)
if cs_user is None and cookie_lookup_pending:
    st.stop()
if cs_user is None:
    cs_user = render_sign_in_page(action_store(), auth_cookies)
if cs_user is None:
    st.stop()

st.sidebar.html("""
<div class="sb-brand">
<div class="sb-logo">
<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#152B4A" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="2 12 6 12 9 4 13 20 16 12 22 12"></polyline></svg>
</div>
<div>
<div class="sb-name">CitySignal</div>
<div class="sb-tag">NYC311 Service Intelligence</div>
</div>
</div>
<div class="sb-badge"><span class="sb-dot"></span>Government Decision Support</div>
<div class="sb-section">Workflow · 5 Stages</div>
""")

with st.sidebar.container(border=True):
    st.markdown(f"**{cs_user['name']}** · {ROLE_LABELS.get(cs_user['role'], cs_user['role'])}"
                + (" · Administrator" if cs_user.get("is_admin") else ""))
    if st.button("Sign out", key="cs_sign_out", width="stretch"):
        token = st.session_state.get(AUTH_TOKEN_KEY) or auth_cookies.get(AUTH_COOKIE_NAME)
        action_store().revoke_auth_session(token)
        if auth_cookies.get(AUTH_COOKIE_NAME):
            auth_cookies.remove(AUTH_COOKIE_NAME)
        st.session_state.pop(AUTH_KEY, None)
        st.session_state.pop(AUTH_TOKEN_KEY, None)
        auth_cookies.refresh()

nav_icons = {
    "Overview": "⌂",
    "ML Monitoring": "◈",
    "Problem Cases": "◎",
    "Decision Case": "◆",
    "Action Tracker": "☑",
    "Outcome Monitoring": "↗",
    **ip.ICONS,
}

# A link clicked on an intelligence page (City Analyst, Early Warning) opens its target page.
ip.apply_pending_navigation(st)

query_page = st.query_params.get("page")
query_case = st.query_params.get("case")

# Early warnings are computed once per session (and again when the data or agent outputs change),
# so the sidebar and the Overview can show them on every page.
ew_report, ew_error = ip.current_report(st)

page = st.sidebar.radio(
    "Navigate",
    list(nav_icons.keys()),
    index=list(nav_icons.keys()).index(query_page) if query_page in nav_icons else 0,
    format_func=lambda name: (
        ip.nav_label(name, ew_report) if name in ip.PAGES else f"{nav_icons[name]}   {name}"
    ),
    label_visibility="collapsed"
)

# Keep the page in the address so links between pages (and a browser refresh) open the right page.
if st.query_params.get("page") != page:
    st.query_params["page"] = page

sb_open = fetch_one(
    "SELECT COUNT(*) AS n FROM cases WHERE status NOT IN ('REJECTED', 'CLOSED')"
)["n"]

sb_summary = action_store().summary()

sb_awaiting = sb_summary["pending_review"]

sb_active = (
    sb_summary["not_started"]
    + sb_summary["in_progress"]
    + sb_summary["blocked"]
)

sb_total_actions = sb_summary["approved"]

sb_done_actions = sb_summary["completed"]

sb_rate = (
    sb_done_actions / sb_total_actions * 100
    if sb_total_actions
    else 0
)

st.sidebar.html(f"""
<div class="sb-card">
<div class="sb-card-title"><span class="sb-live"></span>System Pulse</div>
<div class="sb-stat"><span>Open cases</span><b>{sb_open}</b></div>
<div class="sb-stat"><span>Actions awaiting review</span><b class="sb-amber">{sb_awaiting}</b></div>
<div class="sb-stat"><span>Active actions</span><b>{sb_active}</b></div>
{ip.sidebar_pulse_rows(ew_report, ew_error)}
<div class="sb-mini-label"><span>Action completion</span><b>{sb_rate:.0f}%</b></div>
<div class="sb-mini-track"><div class="sb-mini-fill" style="width:{sb_rate:.1f}%;"></div></div>
</div>
<div class="sb-note">
<div class="sb-note-icon">✋</div>
<div>
<b>Human-in-the-loop</b><br>
Managers approve, modify, or reject proposed actions;
only verified low-risk actions are approved automatically.
After approval the agent does its own analysis tasks; it never changes a city service.
</div>
</div>
<div class="sb-footer">NYC311 historical data · Local prototype</div>
""")
cases = fetch_all(
    "SELECT * FROM cases ORDER BY id DESC"
)


def open_in_tracker_button(action):
    """Decision Case: open an approved action in the Action Tracker."""
    if action["review_status"] in APPROVED and st.button(
        "Open in Action Tracker →", key=f"dc_open_tracker_{action['action_id']}"
    ):
        ip.go(st, "Action Tracker", {"at_open_action": action["action_id"]})


if page != "Outcome Monitoring":
    st.session_state.pop("om_action", None)  # the opened result is shown for one visit only


def clear_filters(prefix):
    for key in [k for k in st.session_state if str(k).startswith(f"{prefix}_filter_")]:
        del st.session_state[key]


def filter_records(prefix, records, fields, id_column, selected_key):
    """Filters above a selection list: one multi-select per (column, label, text shown for a value). An empty filter
    means no restriction; several filters are combined. Superseded decisions are hidden until the box is ticked; it is
    ticked already when a link from another page opened a superseded one."""
    superseded = [r for r in records if r.get("superseded_by_phase5_run")]
    show_key = f"{prefix}_filter_superseded"
    if show_key not in st.session_state:
        st.session_state[show_key] = st.session_state.get(selected_key) in {r[id_column] for r in superseded}

    shown = [f for f in fields if len({r.get(f[0]) for r in records if r.get(f[0])}) > 1]
    slots = [slot for start in range(0, len(shown), 4) for slot in st.columns(4)]
    chosen = {}
    for slot, (column, label, text) in zip(slots, shown):
        key = f"{prefix}_filter_{column}"
        options = sorted({r[column] for r in records if r.get(column)}, key=lambda v: str(text(v)))
        if key in st.session_state:  # a value can disappear after an update
            st.session_state[key] = [v for v in st.session_state[key] if v in options]
        chosen[column] = slot.multiselect(label, options, format_func=text, key=key, placeholder="All")

    view_superseded = bool(superseded) and st.checkbox(
        f"View superseded decisions ({len(superseded)})", key=show_key,
        help="Superseded: a newer decision run exists for the same scope."
    )
    version = records if view_superseded else [r for r in records if not r.get("superseded_by_phase5_run")]
    kept = [r for r in version if all(r.get(column) in values for column, values in chosen.items() if values)]
    if any(chosen.values()):
        st.caption(f"Showing {len(kept)} of {len(version)}.")
        st.button("Clear filters", key=f"{prefix}_clear", on_click=clear_filters, args=(prefix,))
    return kept


def select_case(label="Select case"):
    if not cases:
        return None

    mapping = {
        (
            f"#{c['id']} · {c['agency']} · "
            f"{c['service']} · {c['borough']} · "
            f"{c['risk_level']}"
        ): c["id"]
        for c in cases
    }

    choice = st.selectbox(
        label,
        list(mapping)
    )

    return fetch_one(
        "SELECT * FROM cases WHERE id=?",
        (mapping[choice],)
    )


# ============================================================
# PAGE 1 - OVERVIEW DASHBOARD
# ============================================================

if page == "Overview":
        # NYC Skyline Hero Background
    import base64

    banner_path = Path(__file__).with_name("nyc311_banner.png")
    banner_b64 = base64.b64encode(
        banner_path.read_bytes()
    ).decode("ascii")

    st.markdown(
        f"""
        <style>
        .cs-hero {{
            background:
                linear-gradient(
                    90deg,
                    rgba(9, 26, 50, 0.92) 0%,
                    rgba(11, 32, 59, 0.72) 48%,
                    rgba(12, 33, 58, 0.30) 100%
                ),
                url("data:image/png;base64,{banner_b64}")
                center center / cover no-repeat !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="cs-hero">
          <div class="cs-eyebrow">NYC311 · SERVICE INTELLIGENCE</div>
          <div class="cs-hero-title">CitySignal</div>
          <div class="cs-hero-subtitle">AI Government Command Center</div>
          <div class="cs-hero-description">
            Operational monitoring · Customer experience · Human-led decisions
          </div>
          <div class="cs-chip-row">
            <span class="cs-chip cs-chip-gold">Evidence-based decision support</span>
            <span class="cs-chip">5 core services</span>
            <span class="cs-chip">Human-in-the-loop</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="cs-status-note">
          <strong>OUR PURPOSE</strong> — CitySignal brings operational and
          customer-experience evidence into a structured management workflow:
          identify service issues, review recommendations, approve actions,
          and monitor outcomes with human oversight.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------
    # EARLY WARNING ALERTS (computed automatically; no need to open another page)
    # --------------------------------------------------------

    ip.render_overview_alerts(st, ew_report, ew_error)

    # --------------------------------------------------------
    # MANAGEMENT KPIs
    # --------------------------------------------------------

    conn = connect()

    open_cases = conn.execute("""
        SELECT COUNT(*)
        FROM cases
        WHERE status NOT IN ('REJECTED', 'CLOSED')
    """).fetchone()[0]

    high = conn.execute("""
        SELECT COUNT(*)
        FROM cases
        WHERE risk_level='HIGH'
        AND status NOT IN ('REJECTED', 'CLOSED')
    """).fetchone()[0]

    conn.close()

    # Review and tracking figures come from the agents' action tracking database.
    ov_summary = action_store().summary()
    pending = ov_summary["pending_review"]
    pending_high = ov_summary["pending_high_risk"]
    pending_medium = ov_summary.get("pending_medium", 0)
    auto_approved = ov_summary.get("auto_approved", 0)
    active = ov_summary["not_started"] + ov_summary["in_progress"] + ov_summary["blocked"]

    st.subheader("Case Management Overview")

    st.caption(
        "CASE OPERATIONS  |  HUMAN OVERSIGHT"
    )

    ov_kpi_css = """
<style>
.ov-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin: 6px 0 10px;
}
.ov-kpi {
    background: linear-gradient(150deg, #FFFFFF 0%, var(--b) 100%);
    border: 1px solid #DCE6F3;
    border-top: 4px solid var(--a);
    border-radius: 17px;
    padding: 20px 20px 18px;
    box-shadow: 0 7px 20px rgba(21,43,74,0.04);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.ov-kpi:hover {
    transform: translateY(-4px);
    box-shadow: 0 14px 28px rgba(21,43,74,0.10);
}
.ov-kpi-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
    min-height: 52px;
}
.ov-kpi-label {
    font-size: 13px;
    font-weight: 700;
    color: #526782;
}
.ov-kpi-icon {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #FFFFFF;
    border: 1px solid rgba(21,43,74,0.08);
    color: var(--a);
    font-weight: 800;
}
.ov-kpi-num {
    font-size: 38px;
    font-weight: 800;
    color: var(--a);
    line-height: 1.1;
    margin: 14px 0 8px;
}
.ov-kpi-note {
    font-size: 12px;
    color: #6B7E99;
}
@media (max-width: 900px) {
    .ov-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
</style>
"""

    ov_kpis = [
        ("Open Problem Cases", open_cases, "Active cases under review", "#2457A7", "#F0F5FF", "▦"),
        ("High-Risk Cases", high, "Priority attention required", "#D9536C", "#FFF0F3", "!"),
        ("Awaiting Manager Decision", pending,
         f"{pending_high} HIGH · {pending_medium} MEDIUM need a manager", "#E6AE36", "#FFFAEC", "◷"),
        ("Active / Pending Actions", active, "Actions being tracked", "#15977A", "#EDF9F4", "✓")
    ]

    ov_cards = "".join(
        f'<div class="ov-kpi" style="--a:{a};--b:{b};">'
        f'<div class="ov-kpi-top"><span class="ov-kpi-label">{label}</span>'
        f'<span class="ov-kpi-icon">{icon}</span></div>'
        f'<div class="ov-kpi-num">{value}</div>'
        f'<div class="ov-kpi-note">{note_text}</div>'
        f'</div>'
        for label, value, note_text, a, b, icon in ov_kpis
    )

    st.html(ov_kpi_css + f'<div class="ov-kpi-grid">{ov_cards}</div>')

    st.caption(
        "These indicators reflect locally recorded CitySignal cases "
        "and management actions, not live NYC311 alerts."
    )

    st.caption(
        f"Approval queue: HIGH-risk cases come first, then MEDIUM. {auto_approved} LOW-risk action(s) were "
        "approved automatically after every feasibility check passed; they are in the Action Tracker and the "
        "audit history, not in the approval queue."
    )

    st.divider()

    # --------------------------------------------------------
    # SYSTEM WORKFLOW
    # --------------------------------------------------------

    st.subheader("Decision-Support Workflow")

    st.html(
        """
        <style>
        .cs-workflow-intro {
            color: #657891;
            font-size: 14px;
            margin: 0 0 20px 0;
        }

        .cs-workflow-grid {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 14px;
            margin-bottom: 28px;
        }

        .cs-workflow-card {
            background: #FFFFFF;
            border: 1px solid #233F63;
            border-top: 3px solid #F3C968;
            border-radius: 12px;
            padding: 20px 16px;
            min-height: 220px;
            box-shadow: 0 4px 12px rgba(21, 43, 74, 0.05);
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .cs-workflow-number {
            width: 36px;
            height: 36px;
            border-radius: 50%;
            background: #152B4A;
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 13px;
            font-weight: 750;
        }

        .cs-workflow-title {
            color: #152B4A;
            font-size: 17px;
            font-weight: 750;
            line-height: 1.3;
        }

        .cs-workflow-stage {
            color: #60748E;
            font-size: 12px;
            font-weight: 650;
            text-transform: uppercase;
            letter-spacing: 0.4px;
        }

        .cs-workflow-description {
            color: #344861;
            font-size: 14px;
            line-height: 1.6;
            margin-top: 3px;
        }

        @media (max-width: 1100px) {
            .cs-workflow-grid {
                grid-template-columns: repeat(3, minmax(0, 1fr));
            }
        }

        @media (max-width: 700px) {
            .cs-workflow-grid {
                grid-template-columns: 1fr;
            }
            .cs-workflow-card {
                min-height: auto;
            }
        }
        </style>

        <p class="cs-workflow-intro">
            A structured five-step process connecting service
            intelligence with human-led government decisions.
        </p>

        <div class="cs-workflow-grid">

            <div class="cs-workflow-card">
                <div class="cs-workflow-number">01</div>
                <div class="cs-workflow-title">Detect</div>
                <div class="cs-workflow-stage">Stage 4</div>
                <div class="cs-workflow-description">
                    Identify changes and potential deterioration
                    in service performance.
                </div>
            </div>

            <div class="cs-workflow-card">
                <div class="cs-workflow-number">02</div>
                <div class="cs-workflow-title">Explain</div>
                <div class="cs-workflow-stage">Stage 5</div>
                <div class="cs-workflow-description">
                    Review supporting evidence and proposed
                    management actions.
                </div>
            </div>

            <div class="cs-workflow-card">
                <div class="cs-workflow-number">03</div>
                <div class="cs-workflow-title">Approve</div>
                <div class="cs-workflow-stage">Human Manager</div>
                <div class="cs-workflow-description">
                    Approve, modify, or reject a proposed
                    course of action.
                </div>
            </div>

            <div class="cs-workflow-card">
                <div class="cs-workflow-number">04</div>
                <div class="cs-workflow-title">Track</div>
                <div class="cs-workflow-stage">Action Tracker</div>
                <div class="cs-workflow-description">
                    Assign responsibilities and monitor
                    the progress of approved actions.
                </div>
            </div>

            <div class="cs-workflow-card">
                <div class="cs-workflow-number">05</div>
                <div class="cs-workflow-title">Evaluate</div>
                <div class="cs-workflow-stage">Outcome Monitoring</div>
                <div class="cs-workflow-description">
                    Measure follow-up indicators and assess
                    the outcomes of management actions.
                </div>
            </div>

        </div>
        """,
    
    )
    ov_stages = [
        ("Detected", len(cases), "cases recorded"),
        ("Explained", ov_summary["decisions"], "agent decisions"),
        ("Decided", ov_summary["total_actions"] - ov_summary["pending_review"], "actions reviewed"),
        ("Tracked", ov_summary["approved"], "actions approved"),
        ("Evaluated", fetch_one("SELECT COUNT(*) AS n FROM outcomes")["n"], "follow-ups logged")
    ]

    ov_nodes = '<span class="ov-arrow">→</span>'.join(
        f'<div class="ov-node">'
        f'<div class="ov-node-num">{n}</div>'
        f'<div class="ov-node-label">{label}</div>'
        f'<div class="ov-node-note">{note_text}</div>'
        f'</div>'
        for label, n, note_text in ov_stages
    )

    ov_pipe_css = """
<style>
.ov-pipe {
    background: linear-gradient(115deg, #152B4A 0%, #22497E 60%, #2A5CA6 100%);
    border-left: 5px solid #F3C968;
    border-radius: 18px;
    padding: 22px 26px;
    margin: 0 0 26px;
    box-shadow: 0 12px 28px rgba(21,43,74,0.14);
}
.ov-pipe-head {
    display: flex;
    align-items: center;
    gap: 9px;
    color: #F3C968;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.6px;
    text-transform: uppercase;
    margin-bottom: 16px;
}
.ov-live-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #3FD3A5;
    animation: ov-pulse 1.8s infinite;
}
@keyframes ov-pulse {
    0% { box-shadow: 0 0 0 0 rgba(63,211,165,0.6); }
    70% { box-shadow: 0 0 0 10px rgba(63,211,165,0); }
    100% { box-shadow: 0 0 0 0 rgba(63,211,165,0); }
}
.ov-pipe-row {
    display: flex;
    align-items: center;
    gap: 10px;
}
.ov-node {
    flex: 1;
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.16);
    border-radius: 14px;
    padding: 14px 12px;
    text-align: center;
    transition: background 0.2s ease, transform 0.2s ease;
}
.ov-node:hover {
    background: rgba(255,255,255,0.14);
    transform: translateY(-3px);
}
.ov-node-num {
    font-size: 28px;
    font-weight: 800;
    color: #FFFFFF;
    line-height: 1.1;
}
.ov-node-label {
    font-size: 13px;
    font-weight: 800;
    color: #F3C968;
    margin-top: 4px;
}
.ov-node-note {
    font-size: 11px;
    color: #C9D8EE;
    margin-top: 2px;
}
.ov-arrow {
    color: #F3C968;
    font-size: 20px;
    font-weight: 800;
}
@media (max-width: 900px) {
    .ov-pipe-row {
        flex-wrap: wrap;
    }
    .ov-arrow {
        display: none;
    }
    .ov-node {
        min-width: 45%;
    }
}
</style>
"""

    st.html(
        ov_pipe_css
        + '<div class="ov-pipe">'
        + '<div class="ov-pipe-head"><span class="ov-live-dot"></span>Live Workflow Pipeline</div>'
        + f'<div class="ov-pipe-row">{ov_nodes}</div>'
        + '</div>'
    )

    st.divider()

    # --------------------------------------------------------
    # CORE SERVICES AND DATA FOUNDATION
    # --------------------------------------------------------

    left, right = st.columns([1.15, 1])

    with left:

        
        st.subheader("Core Analytical Scope")

        st.write(
            "CitySignal focuses its analytical scope on five "
            "NYC311 services. These services represent areas "
            "of analysis, not five detected problem cases."
        )

        services = pd.DataFrame([
            {
                "Agency": "NYPD",
                "Service": "Illegal Parking"
            },
            {
                "Agency": "HPD",
                "Service": "Heat/Hot Water"
            },
            {
                "Agency": "DSNY",
                "Service": "Missed Collection"
            },
            {
                "Agency": "DOT",
                "Service": "Street Condition"
            },
            {
                "Agency": "DPR",
                "Service": "Damaged Tree"
            }
        ])

        st.html(
            """
            <style>
            .cs-services-table {
                width: 100%;
                border-collapse: separate;
                border-spacing: 0;
                background: #FFFFFF;
                border: 1px solid #233F63;
                border-radius: 12px;
                overflow: hidden;
                font-family: inherit;
                font-size: 15px;
                color: #152B4A;
            }

            .cs-services-table thead th {
                background: #EAF0F8;
                color: #152B4A;
                font-weight: 700;
                text-align: left;
                padding: 15px 18px;
                border-bottom: 1px solid #233F63;
            }

            .cs-services-table tbody td {
                padding: 14px 18px;
                border-bottom: 1px solid #DCE6F3;
                color: #152B4A;
                text-align: left;
            }

            .cs-services-table tbody tr:nth-child(even) {
                background: #F7F9FD;
            }

            .cs-services-table tbody tr:last-child td {
                border-bottom: none;
            }

            .cs-services-table tbody td:first-child {
                font-weight: 700;
                color: #2457A7;
                width: 30%;
            }

            .cs-services-table tbody tr:hover {
                background: #EDF3FB;
            }
            </style>
            """
            + services.to_html(
                index=False,
                classes="cs-services-table",
                border=0,
                escape=True
            )
        )

    with right:

        st.subheader("Data Foundation")

        paths = {
            "Management KPI Dictionary":
                DATA_ROOT
                / "analysis/stage2/final_management_kpi_dictionary.csv",

            "Deterioration Candidates":
                DATA_ROOT
                / "analysis/stage2/deterioration_candidate_months.csv",

            "Service Requests Monthly Aggregate":
                DATA_ROOT
                / "processed/service_requests/service_requests_monthly_aggregate.csv"
        }

        available = sum(
            path.exists()
            for path in paths.values()
        )

        st.metric(
            "Available Reference Files",
            f"{available}/{len(paths)}"
        )

        file_rows = ""

        for label, path in paths.items():
            is_available = path.exists()

            status_class = (
                "cs-file-available"
                if is_available
                else "cs-file-missing"
            )

            status_text = (
                "Available"
                if is_available
                else "Missing"
            )

            file_rows += f"""
                <div class="cs-file-row">
                    <div class="cs-file-left">
                        <span class="cs-file-dot {status_class}"></span>
                        <span class="cs-file-name">{label}</span>
                    </div>
                    <span class="cs-file-status">{status_text}</span>
                </div>
            """

        st.html(
            """
            <style>
            .cs-file-list {
                background: #FFFFFF;
                border: 1px solid #233F63;
                border-radius: 12px;
                overflow: hidden;
                font-family: inherit;
                margin-top: 8px;
                margin-bottom: 12px;
            }

            .cs-file-row {
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 12px;
                padding: 17px 16px;
                border-bottom: 1px solid #DCE6F3;
            }

            .cs-file-row:last-child {
                border-bottom: none;
            }

            .cs-file-row:nth-child(even) {
                background: #F7F9FD;
            }

            .cs-file-left {
                display: flex;
                align-items: center;
                gap: 11px;
                min-width: 0;
            }

            .cs-file-dot {
                width: 9px;
                height: 9px;
                min-width: 9px;
                border-radius: 50%;
                display: inline-block;
            }

            .cs-file-available {
                background: #2457A7;
            }

            .cs-file-missing {
                background: #C28B36;
            }

            .cs-file-name {
                font-size: 14px;
                font-weight: 600;
                color: #152B4A;
                line-height: 1.5;
            }

            .cs-file-status {
                font-size: 12px;
                font-weight: 700;
                color: #657891;
                white-space: nowrap;
            }
            </style>

            <div class="cs-file-list">
            """
            + file_rows
            + """
            </div>
            """
        )

        st.caption(
            "Reference file availability is checked locally. "
            "It does not indicate live NYC311 data feeds or "
            "connected automated detection and AI recommendations."
        )

    st.divider()

    # --------------------------------------------------
    # MONTHLY SERVICE REQUEST TRENDS
    # --------------------------------------------------

    st.subheader("Monthly Request Trends")

    st.caption(
        "Monthly NYC311 service request volumes across "
        "the five core services, based on historical data."
    )

    monthly_file = (
        DATA_ROOT
        / "processed/service_requests/service_requests_monthly_aggregate.csv"
    )

    if monthly_file.exists():

        import altair as alt

        monthly_data = pd.read_csv(monthly_file)

        # Exclude the current incomplete month
        current_month = first_incomplete_month()

        monthly_data = monthly_data[
            monthly_data["year_month"] < current_month
        ].copy()

        monthly_trends = (
            monthly_data
            .groupby("year_month", as_index=False)["service_requests"]
            .sum()
            .sort_values("year_month")
        )

        monthly_trends["month_date"] = pd.to_datetime(
            monthly_trends["year_month"] + "-01"
        )

        base = alt.Chart(monthly_trends).encode(
            x=alt.X(
                "month_date:T",
                title=None,
                axis=alt.Axis(
                    format="%b %Y",
                    tickCount=9,
                    labelAngle=-30,
                    labelColor="#657891",
                    labelFontSize=12,
                    grid=False
                )
            ),
            y=alt.Y(
                "service_requests:Q",
                title="Number of Requests",
                scale=alt.Scale(zero=True),
                axis=alt.Axis(
                    format="~s",
                    labelColor="#657891",
                    titleColor="#152B4A",
                    grid=True,
                    gridColor="#E8EDF5"
                )
            ),
            tooltip=[
                alt.Tooltip(
                    "month_date:T",
                    title="Month",
                    format="%B %Y"
                ),
                alt.Tooltip(
                    "service_requests:Q",
                    title="Service Requests",
                    format=","
                )
            ]
        )

        # Light blue shading under the line
        area = base.mark_area(
            color="#2457A7",
            opacity=0.12,
            interpolate="monotone"
        )

        # Main blue line
        line = base.mark_line(
            color="#2457A7",
            strokeWidth=3.5,
            interpolate="monotone"
        )

        # Monthly points
        points = base.mark_circle(
            color="#2457A7",
            size=50,
            opacity=0.9
        )

        chart = (
            (area + line + points)
            .properties(height=370)
            .configure_view(stroke=None)
        )

        st.altair_chart(
            chart,
            width="stretch"
        )
        latest_row = monthly_trends.iloc[-1]
        peak_row = monthly_trends.loc[monthly_trends["service_requests"].idxmax()]
        avg_12 = monthly_trends["service_requests"].tail(12).mean()

        prev_date = latest_row["month_date"] - pd.DateOffset(years=1)
        prev_match = monthly_trends[monthly_trends["month_date"] == prev_date]

        if not prev_match.empty and prev_match.iloc[0]["service_requests"] > 0:
            prev_value = prev_match.iloc[0]["service_requests"]
            yoy = (latest_row["service_requests"] - prev_value) / prev_value * 100
            yoy_text = f"{yoy:+.1f}%"
            yoy_color = "#C63C55" if yoy > 0 else "#15977A"
            yoy_sub = f"vs {prev_date.strftime('%b %Y')}"
        else:
            yoy_text = "—"
            yoy_color = "#657891"
            yoy_sub = "No comparison month"

        ov_chips = [
            ("Latest Month", f"{int(latest_row['service_requests']):,}", latest_row["month_date"].strftime("%b %Y"), "#2457A7"),
            ("Peak Month", f"{int(peak_row['service_requests']):,}", peak_row["month_date"].strftime("%b %Y"), "#E6AE36"),
            ("12-Month Average", f"{int(avg_12):,}", "Requests per month", "#15977A"),
            ("Year-over-Year", yoy_text, yoy_sub, yoy_color)
        ]

        ov_chip_html = "".join(
            f'<div class="ov-chip" style="--a:{c};">'
            f'<div class="ov-chip-label">{label}</div>'
            f'<div class="ov-chip-value" style="color:{c};">{value}</div>'
            f'<div class="ov-chip-sub">{sub}</div>'
            f'</div>'
            for label, value, sub, c in ov_chips
        )

        ov_chip_css = """
<style>
.ov-chips {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin: 4px 0 12px;
}
.ov-chip {
    background: #FFFFFF;
    border: 1px solid #DCE6F3;
    border-left: 4px solid var(--a);
    border-radius: 13px;
    padding: 13px 16px;
    box-shadow: 0 5px 16px rgba(21,43,74,0.04);
}
.ov-chip-label {
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: #7184A0;
}
.ov-chip-value {
    font-size: 22px;
    font-weight: 800;
    margin-top: 5px;
}
.ov-chip-sub {
    font-size: 12px;
    color: #657891;
    margin-top: 2px;
}
@media (max-width: 900px) {
    .ov-chips {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
</style>
"""

        st.html(ov_chip_css + f'<div class="ov-chips">{ov_chip_html}</div>')
        st.caption(
            "Source: Historical NYC311 monthly service requests. "
            "Figures are aggregated across the five core services."
        )

    else:
        st.info("Monthly service request data is unavailable.")

    st.divider()
        # --------------------------------------------------
    # SERVICE REQUESTS BY AGENCY
    # --------------------------------------------------

    st.subheader("Service Requests by Agency")

    st.caption(
        "Distribution of NYC311 service requests across "
        "the five core agencies during the latest 12 "
        "complete months."
    )

    import altair as alt

    if monthly_file.exists():

        agency_data = pd.read_csv(monthly_file)

        current_month = first_incomplete_month()

        agency_data["year_month"] = (
            agency_data["year_month"].astype(str)
        )

        agency_data = agency_data[
            agency_data["year_month"] < current_month
        ].copy()

        latest_months = sorted(
            agency_data["year_month"].unique()
        )[-12:]

        agency_data = agency_data[
            agency_data["year_month"].isin(latest_months)
        ]

        agency_summary = (
            agency_data.groupby("agency", as_index=False)
            ["service_requests"].sum()
        )

        agency_summary = agency_summary.sort_values(
            "service_requests",
            ascending=False
        )

        if not agency_summary.empty:

            agency_colors = alt.Scale(
                domain=["NYPD", "HPD", "DSNY", "DOT", "DPR"],
                range=[
                    "#152B4A",
                    "#2457A7",
                    "#3F83C5",
                    "#E6B64B",
                    "#65A9C8"
                ]
            )

            bars = alt.Chart(agency_summary).mark_bar(
                cornerRadiusTopLeft=7,
                cornerRadiusTopRight=7,
                size=75
            ).encode(
                x=alt.X(
                    "agency:N",
                    sort=agency_summary["agency"].tolist(),
                    title=None,
                    axis=alt.Axis(
                        labelAngle=0,
                        labelFontSize=14,
                        labelColor="#152B4A"
                    )
                ),
                y=alt.Y(
                    "service_requests:Q",
                    title="Number of Requests",
                    axis=alt.Axis(
                        format="~s",
                        grid=True,
                        gridColor="#E1E8F2"
                    )
                ),
                color=alt.Color(
                    "agency:N",
                    scale=agency_colors,
                    legend=None
                ),
                tooltip=[
                    alt.Tooltip(
                        "agency:N",
                        title="Agency"
                    ),
                    alt.Tooltip(
                        "service_requests:Q",
                        title="Service Requests",
                        format=","
                    )
                ]
            )

            labels = alt.Chart(agency_summary).mark_text(
                dy=-12,
                fontSize=13,
                fontWeight="bold",
                color="#152B4A"
            ).encode(
                x=alt.X("agency:N", sort=agency_summary["agency"].tolist()),
                y=alt.Y("service_requests:Q"),
                text=alt.Text(
                    "service_requests:Q",
                    format=","
                )
            )

            agency_chart = (
                (bars + labels)
                .properties(height=340)
                .configure_view(stroke=None)
            )

            st.altair_chart(
                agency_chart,
                width="stretch"
            )

            st.caption(
                f"Source: Historical NYC311 monthly aggregate. "
                f"Period: {latest_months[0]} to "
                f"{latest_months[-1]}. "
                "Figures represent service request volumes, "
                "not detected problem cases."
            )

        else:
            st.info("No agency data available.")

    else:
        st.info("Agency request data is unavailable.")

    st.divider()
        # SERVICE REQUESTS BY BOROUGH
    st.subheader("Service Requests by Borough")

    st.caption(
        "Distribution of NYC311 service requests across the five "
        "New York City boroughs during the latest 12 complete months."
    )

    if monthly_file.exists():
        borough_data = pd.read_csv(monthly_file)

        current_month = first_incomplete_month()

        borough_data = borough_data[
            borough_data["year_month"] < current_month
        ].copy()

        latest_months = sorted(
            borough_data["year_month"].unique()
        )[-12:]

        borough_data = borough_data[
            borough_data["year_month"].isin(latest_months)
        ]

        borough_names = [
            "MANHATTAN", "BROOKLYN", "QUEENS",
            "BRONX", "STATEN ISLAND"
        ]

        borough_data = borough_data[
            borough_data["borough_analysis"].isin(borough_names)
        ]

        borough_summary = (
            borough_data.groupby("borough_analysis", as_index=False)
            ["service_requests"].sum()
        )

        borough_summary["borough_analysis"] = (
            borough_summary["borough_analysis"].str.title()
        )

        borough_chart = (
            alt.Chart(borough_summary)
            .mark_bar(cornerRadiusEnd=6)
            .encode(
                x=alt.X(
                    "service_requests:Q",
                    title="Number of Requests"
                ),
                y=alt.Y(
                    "borough_analysis:N",
                    title=None,
                    sort=["Brooklyn", "Queens", "Bronx", "Manhattan", "Staten Island"],
                ),
                color=alt.Color(
    "borough_analysis:N",
    scale=alt.Scale(
        domain=[
            "Brooklyn",
            "Queens",
            "Bronx",
            "Manhattan",
            "Staten Island"
        ],
        range=[
            "#173253",
            "#285AA8",
            "#4C88C7",
            "#65A9C7",
            "#E8B84E"
        ]
    ),
    legend=None
),
                tooltip=[
                    alt.Tooltip(
                        "borough_analysis:N",
                        title="Borough"
                    ),
                    alt.Tooltip(
                        "service_requests:Q",
                        title="Service Requests",
                        format=","
                    )
                ]
            )
            .properties(height=300)
        )

        borough_labels = (
            alt.Chart(borough_summary)
            .mark_text(
                align="left",
                baseline="middle",
                dx=8,
                fontSize=13,
                fontWeight="bold",
                color="#152B4A"
            )
            .encode(
                x=alt.X("service_requests:Q"),
                y=alt.Y(
                    "borough_analysis:N",
                    sort=["Brooklyn", "Queens", "Bronx", "Manhattan", "Staten Island"],
                    title=None
                ),
                text=alt.Text(
                    "service_requests:Q",
                    format=","
                )
            )
        )

        st.altair_chart(
            borough_chart + borough_labels,
            width="stretch"
        )
        st.caption(
            "Source: Historical NYC311 monthly aggregate. "
            "Figures represent service request volumes, not detected cases."
        )

    st.divider()
    # --------------------------------------------------------
    # RECENT CASES
    # --------------------------------------------------------

    
    st.subheader("Recent Problem Cases")

    st.caption(
        "A summary of the latest recorded service cases "
        "and their current management status."
    )

    if cases:
        from html import escape

        recent = pd.DataFrame(cases[:5])

        table_rows = ""

        for _, case in recent.iterrows():
            case_id = escape(str(case["id"]))
            agency = escape(str(case["agency"]))
            service = escape(str(case["service"]))
            borough = escape(str(case["borough"]).title())

            risk = str(case["risk_level"]).upper()
            risk_label = escape(risk.title())

            risk_class = {
                "HIGH": "cs-risk-high",
                "MEDIUM": "cs-risk-medium",
                "LOW": "cs-risk-low"
            }.get(risk, "cs-risk-default")

            status = escape(
                str(case["status"])
                .replace("_", " ")
                .title()
            )

            created = pd.to_datetime(
                case["created_at"],
                errors="coerce"
            )

            created_text = (
                created.strftime("%d %b %Y, %H:%M")
                if pd.notna(created)
                else "—"
            )

            table_rows += f"""
                <tr>
                    <td class="cs-case-id">#{case_id}</td>
                    <td class="cs-case-agency">{agency}</td>
                    <td>{service}</td>
                    <td>{borough}</td>
                    <td>
                        <span class="cs-risk-badge {risk_class}">
                            {risk_label}
                        </span>
                    </td>
                    <td>
                        <span class="cs-status-badge">
                            {status}
                        </span>
                    </td>
                    <td class="cs-case-date">{created_text}</td>
                </tr>
            """

        st.html(
            """
            <style>
            .cs-cases-wrapper {
                width: 100%;
                overflow-x: auto;
                border: 1px solid #233F63;
                border-radius: 12px;
                background: #FFFFFF;
                margin-top: 10px;
                margin-bottom: 16px;
            }

            .cs-cases-table {
                width: 100%;
                min-width: 900px;
                border-collapse: collapse;
                font-family: inherit;
                font-size: 14px;
                color: #152B4A;
            }

            .cs-cases-table thead {
                background: #EAF0F8;
            }

            .cs-cases-table th {
                padding: 16px 14px;
                text-align: left;
                color: #152B4A;
                font-size: 13px;
                font-weight: 700;
                border-bottom: 1px solid #233F63;
                white-space: nowrap;
            }

            .cs-cases-table td {
                padding: 16px 14px;
                border-bottom: 1px solid #DCE6F3;
                vertical-align: middle;
            }

            .cs-cases-table tbody tr:last-child td {
                border-bottom: none;
            }

            .cs-cases-table tbody tr:nth-child(even) {
                background: #F7F9FD;
            }

            .cs-cases-table tbody tr:hover {
                background: #EDF3FB;
            }

            .cs-case-id,
            .cs-case-agency {
                color: #2457A7;
                font-weight: 700;
            }

            .cs-case-date {
                color: #657891;
                font-size: 13px;
                white-space: nowrap;
            }

            .cs-risk-badge {
                display: inline-block;
                padding: 6px 12px;
                border-radius: 7px;
                font-size: 12px;
                font-weight: 700;
                white-space: nowrap;
            }

            .cs-risk-high {
                background: #FCE8E8;
                color: #A12C36;
            }

            .cs-risk-medium {
                background: #FFF1D6;
                color: #94620D;
            }

            .cs-risk-low {
                background: #E8F1FA;
                color: #2457A7;
            }

            .cs-risk-default {
                background: #EEF1F6;
                color: #657891;
            }

            .cs-status-badge {
                display: inline-block;
                background: #EAF0F8;
                color: #2457A7;
                border: 1px solid #D3DFEF;
                padding: 6px 10px;
                border-radius: 7px;
                font-size: 12px;
                font-weight: 600;
                white-space: nowrap;
            }
            </style>

            <div class="cs-cases-wrapper">
                <table class="cs-cases-table">
                    <thead>
                        <tr>
                            <th>Case ID</th>
                            <th>Agency</th>
                            <th>Service</th>
                            <th>Borough</th>
                            <th>Risk Level</th>
                            <th>Case Status</th>
                            <th>Created Date</th>
                        </tr>
                    </thead>
                    <tbody>
            """
            + table_rows
            + """
                    </tbody>
                </table>
            </div>
            """
        )

    else:
        st.info(
            "No problem cases recorded yet."
        )

    st.caption(
    "Sample cases for demonstration. "
    "Automated case detection is not yet connected."
)





# ============================================================
# STAGE 3 - ML MONITORING
# ============================================================

elif page == "ML Monitoring":
    render_ml_monitoring()


elif page == "Problem Cases":

    from html import escape
    import altair as alt

    st.markdown("""
    <style>

    .pc-hero {
        position: relative;
        overflow: hidden;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 30px;
        background: linear-gradient(115deg, #122846 0%, #193E70 48%, #2859A4 100%);
        border-radius: 22px;
        padding: 36px 40px;
        margin-bottom: 26px;
        border-left: 5px solid #F3C968;
        box-shadow: 0 12px 28px rgba(21,43,74,0.12);
    }

    .pc-hero::after {
        content: "";
        position: absolute;
        width: 270px;
        height: 270px;
        border-radius: 50%;
        border: 1px solid rgba(255,255,255,0.13);
        right: -75px;
        top: -125px;
        box-shadow: 0 0 0 42px rgba(255,255,255,0.035), 0 0 0 90px rgba(255,255,255,0.025);
        pointer-events: none;
    }

    .pc-hero-main {
        position: relative;
        z-index: 1;
        max-width: 760px;
    }

    .pc-eyebrow {
        color: #F3C968;
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 2px;
        text-transform: uppercase;
        margin-bottom: 15px;
    }

    .pc-hero-title {
        color: #FFFFFF;
        font-size: clamp(29px, 3vw, 41px);
        font-weight: 800;
        letter-spacing: -0.8px;
        line-height: 1.2;
        margin-bottom: 14px;
    }

    .pc-hero-subtitle {
        color: #E4EEFB;
        font-size: 16px;
        line-height: 1.8;
        margin: 0;
    }

    .pc-hero-tags {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 22px;
    }

    .pc-hero-tag {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 8px 13px;
        border: 1px solid rgba(255,255,255,0.19);
        border-radius: 30px;
        background: rgba(255,255,255,0.10);
        color: #F3F7FF;
        font-size: 12px;
        font-weight: 700;
    }

    .pc-tag-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #F3C968;
    }

    .pc-hero-side {
        position: relative;
        z-index: 1;
        min-width: 260px;
        background: rgba(255,255,255,0.08);
        border: 1px solid rgba(255,255,255,0.18);
        border-radius: 16px;
        padding: 18px 20px;
        backdrop-filter: blur(6px);
    }

    .pc-snap-title {
        display: flex;
        align-items: center;
        gap: 8px;
        color: #F3C968;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }

    .pc-live-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #3FD3A5;
        animation: pc-pulse-green 1.8s infinite;
    }

    .pc-snap-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 14px;
        padding: 9px 0;
    }

    .pc-snap-row + .pc-snap-row {
        border-top: 1px solid rgba(255,255,255,0.12);
    }

    .pc-snap-label {
        color: #D6E3F5;
        font-size: 13px;
    }

    .pc-snap-num {
        color: #FFFFFF;
        font-weight: 800;
        font-size: 20px;
    }

    .pc-snap-small {
        font-size: 14px;
    }

    @keyframes pc-pulse-green {
        0% { box-shadow: 0 0 0 0 rgba(63,211,165,0.6); }
        70% { box-shadow: 0 0 0 9px rgba(63,211,165,0); }
        100% { box-shadow: 0 0 0 0 rgba(63,211,165,0); }
    }

    @keyframes pc-pulse-red {
        0% { box-shadow: 0 0 0 0 rgba(212,86,105,0.55); }
        70% { box-shadow: 0 0 0 10px rgba(212,86,105,0); }
        100% { box-shadow: 0 0 0 0 rgba(212,86,105,0); }
    }

    .pc-kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
        margin: 0 0 26px;
    }

    .pc-kpi {
        position: relative;
        overflow: hidden;
        border: 1px solid #DFE8F5;
        border-radius: 18px;
        padding: 22px 21px;
        box-shadow: 0 5px 18px rgba(21,43,74,0.045);
        transition: transform 0.22s ease, box-shadow 0.22s ease;
    }

    .pc-kpi:hover {
        transform: translateY(-4px);
        box-shadow: 0 13px 28px rgba(21,43,74,0.11);
    }

    .pc-kpi::before {
        content: "";
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 4px;
        background: var(--pc-accent);
    }

    .pc-kpi-blue { --pc-accent: #3974D2; background: linear-gradient(145deg, #FFFFFF, #EFF5FF); }
    .pc-kpi-red { --pc-accent: #D45669; background: linear-gradient(145deg, #FFFFFF, #FFF0F2); }
    .pc-kpi-amber { --pc-accent: #E6B445; background: linear-gradient(145deg, #FFFFFF, #FFF8E8); }
    .pc-kpi-violet { --pc-accent: #8668CF; background: linear-gradient(145deg, #FFFFFF, #F4F0FF); }

    .pc-kpi-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
    }

    .pc-kpi-label {
        color: #526984;
        font-size: 13px;
        font-weight: 700;
    }

    .pc-kpi-symbol {
        width: 35px;
        height: 35px;
        border-radius: 11px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: var(--pc-accent);
        background: rgba(255,255,255,0.78);
        border: 1px solid rgba(21,43,74,0.07);
        font-size: 17px;
        font-weight: 800;
    }

    .pc-kpi-value {
        color: var(--pc-accent);
        font-size: 43px;
        font-weight: 800;
        line-height: 1.1;
        margin: 16px 0 9px;
    }

    .pc-kpi-note {
        color: #697F98;
        font-size: 12px;
        line-height: 1.5;
    }

    .pc-spot {
        display: grid;
        grid-template-columns: 1fr 230px;
        gap: 26px;
        align-items: center;
        background: linear-gradient(120deg, #FFFFFF 0%, #F7FAFF 100%);
        border: 1px solid #DCE6F3;
        border-left: 5px solid var(--c);
        border-radius: 20px;
        padding: 24px 28px;
        margin: 0 0 8px;
        box-shadow: 0 12px 30px rgba(21,43,74,0.07);
    }

    .pc-spot-kicker {
        display: flex;
        align-items: center;
        gap: 9px;
        color: var(--c);
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }

    .pc-alert-dot {
        width: 9px;
        height: 9px;
        border-radius: 50%;
        background: #D45669;
        animation: pc-pulse-red 1.8s infinite;
    }

    .pc-spot-title {
        color: #152B4A;
        font-size: 22px;
        font-weight: 800;
        margin-bottom: 12px;
    }

    .pc-spot-meta {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
        margin-bottom: 16px;
    }

    .pc-spot-chip {
        background: #F1F5FB;
        border: 1px solid #DCE6F3;
        color: #29466B;
        padding: 6px 11px;
        border-radius: 9px;
        font-size: 12px;
        font-weight: 700;
    }

    .pc-spot-why {
        color: #70839C;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1px;
        text-transform: uppercase;
        margin-bottom: 8px;
    }

    .pc-spot-reasons {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
    }

    .pc-reason {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        color: #29466B;
        padding: 7px 12px;
        border-radius: 100px;
        font-size: 12px;
        font-weight: 700;
    }

    .pc-reason b {
        color: var(--c);
    }

    .pc-spot-score {
        text-align: center;
    }

    .pc-ring {
        width: 136px;
        height: 136px;
        border-radius: 50%;
        background: conic-gradient(var(--c) calc(var(--p) * 1%), #EAF0F8 0);
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 6px auto 12px;
    }

    .pc-ring-inner {
        width: 106px;
        height: 106px;
        border-radius: 50%;
        background: #FFFFFF;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }

    .pc-ring-num {
        font-size: 34px;
        font-weight: 800;
        color: var(--c);
        line-height: 1;
    }

    .pc-ring-label {
        font-size: 11px;
        color: #70839C;
        font-weight: 700;
        margin-top: 4px;
    }

    .pc-spot-cta {
        display: inline-block;
        background: #152B4A;
        color: #FFFFFF;
        font-size: 12px;
        font-weight: 750;
        padding: 8px 14px;
        border-radius: 100px;
    }

    .pc-section {
        margin: 26px 0 17px;
    }

    .pc-section-kicker {
        color: #B58A2F;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 7px;
    }

    .pc-section-title {
        color: #152B4A;
        font-size: 25px;
        font-weight: 800;
        letter-spacing: -0.4px;
        margin: 0 0 7px;
    }

    .pc-section-subtitle {
        color: #657891;
        font-size: 14px;
        line-height: 1.65;
        margin: 0;
    }

    .pc-filter-intro {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        padding: 15px 20px;
        margin-bottom: 13px;
        background: linear-gradient(90deg, #EAF2FF, #F5F8FF);
        border: 1px solid #D7E5F9;
        border-left: 4px solid #3974D2;
        border-radius: 13px;
        color: #254B80;
        font-size: 13px;
        font-weight: 650;
    }

    .pc-filter-icon {
        display: inline-flex;
        width: 28px;
        height: 28px;
        align-items: center;
        justify-content: center;
        background: #D8E8FF;
        border-radius: 8px;
        margin-right: 9px;
        font-weight: 800;
        color: #2457A7;
    }

    div[class*="st-key-pc_filter_"] div[data-baseweb="select"] > div {
        background: #FFFFFF !important;
        border: 1px solid #C9D9EE !important;
        border-radius: 11px !important;
        min-height: 47px;
        transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
    }

    div[class*="st-key-pc_filter_"] div[data-baseweb="select"] > div:hover {
        border-color: #3974D2 !important;
        box-shadow: 0 4px 15px rgba(36,87,167,0.10);
        transform: translateY(-1px);
    }

    [data-baseweb="tab-list"] {
        gap: 6px;
        background: #EEF3FB;
        padding: 6px;
        border-radius: 14px;
        margin-top: 18px;
    }

    [data-baseweb="tab"] {
        border-radius: 10px;
        padding: 10px 18px;
        background: transparent;
        transition: background 0.2s ease;
    }

    [data-baseweb="tab"] p {
        color: #526984;
        font-weight: 700;
        font-size: 14px;
    }

    [data-baseweb="tab"]:hover {
        background: rgba(255,255,255,0.6);
    }

    [aria-selected="true"] {
        background: #FFFFFF !important;
        box-shadow: 0 4px 12px rgba(21,43,74,0.08);
    }

    [aria-selected="true"] p {
        color: #152B4A;
    }

    [data-baseweb="tab-highlight"],
    [data-baseweb="tab-border"] {
        display: none;
    }

    .pc-table-wrap {
        overflow-x: auto;
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-radius: 17px;
        box-shadow: 0 6px 22px rgba(21,43,74,0.045);
        margin-top: 13px;
    }

    .pc-table {
        width: 100%;
        min-width: 980px;
        border-collapse: collapse;
        font-size: 13px;
        color: #152B4A;
    }

    .pc-table th {
        background: linear-gradient(90deg, #E9F0FA, #F1F5FC);
        color: #29466B;
        padding: 16px 13px;
        text-align: left;
        font-weight: 750;
        white-space: nowrap;
        border-bottom: 1px solid #DCE6F3;
    }

    .pc-table td {
        padding: 16px 13px;
        border-bottom: 1px solid #E7EDF6;
        vertical-align: middle;
    }

    .pc-table tbody tr:nth-child(even) {
        background: #F8FAFF;
    }

    .pc-table tbody tr {
        transition: background 0.18s ease;
    }

    .pc-table tbody tr:hover {
        background: #EAF2FF;
    }

    .pc-table tbody tr:last-child td {
        border-bottom: none;
    }

    .pc-case-id {
        display: inline-flex;
        background: #E8F0FF;
        color: #2457A7;
        border-radius: 8px;
        padding: 6px 10px;
        font-weight: 800;
    }

    .pc-mini-score {
        display: flex;
        align-items: center;
        gap: 9px;
    }

    .pc-mini-score span {
        width: 56px;
        height: 7px;
        border-radius: 10px;
        background: linear-gradient(90deg, var(--c) calc(var(--p) * 1%), #E6EDF7 0);
    }

    .pc-mini-score b {
        color: var(--c);
        font-size: 14px;
    }

    .pc-age {
        display: inline-block;
        padding: 6px 10px;
        border-radius: 9px;
        font-size: 12px;
        font-weight: 800;
        white-space: nowrap;
    }

    .pc-age-fresh { background: #DFF5ED; color: #15785D; }
    .pc-age-warn { background: #FFF0D1; color: #9A6100; }
    .pc-age-old { background: #FDE9EC; color: #B92F47; }

    .pc-sig-count {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        color: #29466B;
        font-weight: 700;
        white-space: nowrap;
    }

    .pc-sig-count::before {
        content: "";
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #3974D2;
        box-shadow: 10px 0 0 #E6B445, 20px 0 0 #D45669;
        margin-right: 22px;
    }

    .pc-badge {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        padding: 7px 11px;
        border-radius: 9px;
        font-size: 12px;
        font-weight: 750;
        white-space: nowrap;
    }

    .pc-badge::before {
        content: "";
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: currentColor;
        opacity: 0.75;
    }

    .pc-high { background: #FDE9EC; color: #B92F47; }
    .pc-medium { background: #FFF0D1; color: #9A6100; }
    .pc-low { background: #DFF5ED; color: #15785D; }
    .pc-status-pending { background: #F1EAFF; color: #7650BA; }
    .pc-status-approved { background: #E0F4ED; color: #18765A; }
    .pc-status-rejected { background: #FCE8EA; color: #B43245; }
    .pc-status-modified { background: #EAF1FF; color: #285CA7; }
    .pc-status-default { background: #EAF1FC; color: #2457A7; }

    .pc-journey-wrap {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-radius: 18px;
        padding: 18px 22px 16px;
        margin: 14px 0 6px;
        box-shadow: 0 6px 20px rgba(21,43,74,0.045);
    }

    .pc-journey-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        color: #152B4A;
        font-weight: 800;
        font-size: 15px;
        margin-bottom: 16px;
    }

    .pc-journey-pill {
        background: #E6EFFF;
        color: #2457A7;
        font-size: 12px;
        padding: 6px 12px;
        border-radius: 100px;
    }

    .pc-journey {
        display: flex;
        align-items: center;
    }

    .pc-step {
        text-align: center;
        min-width: 86px;
    }

    .pc-step-dot {
        width: 38px;
        height: 38px;
        border-radius: 50%;
        margin: 0 auto 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 14px;
    }

    .pc-step-label {
        font-size: 12px;
        font-weight: 750;
        color: #526984;
    }

    .pc-step-done .pc-step-dot { background: #15977A; color: #FFFFFF; }
    .pc-step-done .pc-step-label { color: #15785D; }
    .pc-step-current .pc-step-dot {
        background: #FFF0CF;
        color: #A76A00;
        border: 2px solid #E6B445;
        animation: pc-pulse-amber 1.8s infinite;
    }
    .pc-step-current .pc-step-label { color: #A76A00; }
    .pc-step-todo .pc-step-dot { background: #EEF2F8; color: #8A9BB2; }

    @keyframes pc-pulse-amber {
        0% { box-shadow: 0 0 0 0 rgba(230,180,69,0.55); }
        70% { box-shadow: 0 0 0 10px rgba(230,180,69,0); }
        100% { box-shadow: 0 0 0 0 rgba(230,180,69,0); }
    }

    .pc-step-line {
        flex: 1;
        height: 3px;
        background: #E3EAF4;
        border-radius: 3px;
        margin: 0 4px 24px;
    }

    .pc-line-done {
        background: #15977A;
    }

    .pc-detail-card {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-radius: 17px;
        padding: 25px;
        margin-top: 14px;
        box-shadow: 0 5px 19px rgba(21,43,74,0.045);
    }

    .pc-detail-top {
        padding: 17px 19px;
        background: linear-gradient(110deg, #EFF5FF, #F8FAFF);
        border: 1px solid #DCE8F8;
        border-radius: 12px;
        margin-bottom: 21px;
    }

    .pc-detail-heading {
        color: #152B4A;
        font-size: 18px;
        font-weight: 800;
        line-height: 1.4;
        margin-bottom: 10px;
    }

    .pc-detail-badges {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
    }

    .pc-detail-label {
        font-size: 11px;
        color: #70839C;
        font-weight: 800;
        letter-spacing: 0.8px;
        text-transform: uppercase;
        margin-bottom: 6px;
    }

    .pc-detail-value {
        color: #152B4A;
        font-size: 14px;
        font-weight: 650;
        margin-bottom: 19px;
        overflow-wrap: anywhere;
    }

    .pc-detail-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 5px 20px;
    }

    .pc-evidence {
        background: #F0F5FD;
        border-left: 4px solid #3974D2;
        padding: 17px 18px;
        border-radius: 11px;
        color: #193B68;
        line-height: 1.8;
        font-size: 14px;
        margin: 9px 0 18px;
        overflow-wrap: anywhere;
    }

    .pc-signals {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 8px;
    }

    .pc-signal {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        padding: 7px 12px;
        border-radius: 100px;
        background: var(--b);
        color: var(--c);
        font-size: 12px;
        font-weight: 800;
        transition: transform 0.2s ease;
    }

    .pc-signal:hover {
        transform: translateY(-2px);
    }

    .pc-signal-icon {
        font-size: 13px;
    }

    .pc-signal-none {
        color: #70839C;
        font-size: 13px;
    }

    .pc-side-card {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-top: 4px solid var(--c);
        border-radius: 17px;
        padding: 22px;
        margin-top: 14px;
        text-align: center;
        box-shadow: 0 5px 19px rgba(21,43,74,0.045);
    }

    .pc-side-stats {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 10px;
        margin-top: 8px;
        text-align: left;
    }

    .pc-side-stats div {
        background: #F5F8FD;
        border-radius: 11px;
        padding: 11px 13px;
    }

    .pc-side-stats span {
        display: block;
        color: #70839C;
        font-size: 11px;
        font-weight: 700;
    }

    .pc-side-stats b {
        color: #152B4A;
        font-size: 15px;
    }

    .pc-next-card {
        margin-top: 14px;
    }

    .pc-next-step {
        background: #FFF8E9;
        border-left: 4px solid #E7B84D;
        padding: 17px 18px;
        border-radius: 11px;
        color: #76531C;
        line-height: 1.75;
        font-size: 14px;
        margin-top: 8px;
        overflow-wrap: anywhere;
    }

    [data-testid="stColumn"]:has(.pc-chart-head),
    [data-testid="column"]:has(.pc-chart-head) {
        background: linear-gradient(165deg, #FFFFFF 0%, #F3F7FE 100%);
        border: 1px solid #DCE6F3;
        border-top: 4px solid var(--pc-card-accent, #2457A7);
        border-radius: 20px;
        padding: 22px 22px 14px;
        box-shadow: 0 12px 30px rgba(21,43,74,0.06);
    }

    [data-testid="stColumn"]:has(.pc-chart-gold),
    [data-testid="column"]:has(.pc-chart-gold) {
        border-top-color: #E9B543;
    }

    [data-testid="stColumn"]:has(.pc-chart-red),
    [data-testid="column"]:has(.pc-chart-red) {
        border-top-color: #D45669;
    }

    .pc-chart-head {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        margin-bottom: 10px;
    }

    .pc-chart-kicker {
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.4px;
        color: #B58A2F;
        text-transform: uppercase;
        margin-bottom: 6px;
    }

    .pc-chart-title {
        font-size: 19px;
        font-weight: 800;
        color: #152B4A;
    }

    .pc-chart-sub {
        font-size: 13px;
        color: #657891;
        margin-top: 4px;
    }

    .pc-chart-pill {
        background: #E6EFFF;
        color: #2457A7;
        font-size: 12px;
        font-weight: 800;
        padding: 7px 13px;
        border-radius: 100px;
        white-space: nowrap;
    }

    .pc-risk-row {
        margin: 18px 0 22px;
    }

    .pc-risk-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        margin-bottom: 10px;
    }

    .pc-risk-name {
        color: #152B4A;
        font-size: 14px;
        font-weight: 750;
    }

    .pc-risk-count {
        color: #526984;
        font-size: 13px;
        font-weight: 700;
    }

    .pc-track {
        width: 100%;
        background: #EAF0F8;
        height: 12px;
        border-radius: 30px;
        overflow: hidden;
    }

    .pc-fill {
        height: 100%;
        border-radius: 30px;
    }

    .pc-risk-summary {
        margin-top: 10px;
        padding: 14px;
        border-radius: 11px;
        background: #F2F6FC;
        border: 1px solid #E1EAF6;
        color: #60758F;
        font-size: 12px;
        line-height: 1.7;
    }

    .pc-management-intro {
        background: linear-gradient(100deg, #EDF4FF, #FFF9ED);
        border: 1px solid #DDE8F6;
        border-left: 4px solid #F3C968;
        border-radius: 13px;
        padding: 17px 20px;
        color: #365777;
        font-size: 13px;
        line-height: 1.7;
        margin: 10px 0 16px;
    }

    [data-testid="stForm"] {
        background: linear-gradient(160deg, #FFFFFF 0%, #F5F9FF 60%, #FFF9EC 100%);
        border: 1px solid #DCE6F3 !important;
        border-top: 4px solid #F3C968 !important;
        border-radius: 20px !important;
        padding: 28px 30px !important;
        box-shadow: 0 14px 34px rgba(21,43,74,0.07);
    }

    [data-testid="stForm"] [data-testid="stWidgetLabel"] p {
        color: #29466B;
        font-weight: 750;
        font-size: 13px;
    }

    [data-testid="stForm"] div[data-baseweb="select"] > div,
    [data-testid="stForm"] div[data-baseweb="input"],
    [data-testid="stForm"] div[data-baseweb="textarea"] {
        background: #FFFFFF !important;
        border: 1.5px solid #D5E2F3 !important;
        border-radius: 12px !important;
    }

    [data-testid="stForm"] input,
    [data-testid="stForm"] textarea {
        background: transparent !important;
    }

    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
        background: linear-gradient(90deg, #2457A7, #3978D7) !important;
        border: none !important;
        color: #FFFFFF !important;
        border-radius: 12px !important;
        padding: 12px 28px !important;
        font-weight: 750 !important;
        box-shadow: 0 8px 20px rgba(36,87,167,0.28);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 26px rgba(36,87,167,0.36);
        color: #FFFFFF !important;
    }

    @media (max-width: 900px) {
        .pc-hero {
            flex-direction: column;
            align-items: stretch;
            padding: 27px 23px;
        }

        .pc-kpi-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }

        .pc-spot {
            grid-template-columns: 1fr;
        }

        .pc-detail-grid {
            grid-template-columns: 1fr;
        }
    }

    </style>
    """, unsafe_allow_html=True)

    status_display = {
        "PENDING_AGENT": "Awaiting Analysis",
        "APPROVED": "Approved",
        "APPROVED_MODIFIED": "Approved (Modified)",
        "REJECTED": "Rejected",
        "CLOSED": "Closed"
    }

    def pc_status_label(value):
        value = str(value or "").upper()
        return status_display.get(value, value.replace("_", " ").title())

    def pc_status_class(value):
        value = str(value or "").upper()
        if "PENDING" in value:
            return "pc-status-pending"
        if "MODIFIED" in value:
            return "pc-status-modified"
        if "APPROVED" in value:
            return "pc-status-approved"
        if "REJECTED" in value:
            return "pc-status-rejected"
        return "pc-status-default"

    risk_classes = {
        "HIGH": "pc-high",
        "MEDIUM": "pc-medium",
        "LOW": "pc-low"
    }

    signal_rules = [
        ("Demand", ("demand", "volume"), "▲", "#B92F47", "#FDE9EC"),
        ("Resolution Time", ("resolution time", "delay", "slow"), "▲", "#9A6100", "#FFF0D1"),
        ("Satisfaction", ("satisfaction",), "▼", "#7650BA", "#F1EAFF"),
        ("Unresolved Workload", ("unresolved", "backlog"), "▲", "#285CA7", "#EAF1FF"),
        ("Forecast Pressure", ("forecast",), "↗", "#15785D", "#DFF5ED"),
        ("Closure Pattern", ("closure",), "◆", "#2457A7", "#E8F0FF"),
        ("Customer Experience", ("customer experience",), "●", "#B43245", "#FCE8EA")
    ]

    def pc_signals(text):
        text = str(text or "").lower()
        return [
            rule for rule in signal_rules
            if any(keyword in text for keyword in rule[1])
        ]

    now_ts = pd.Timestamp(datetime.utcnow())

    def pc_age_days(value):
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return -1
        if parsed.tzinfo is not None:
            parsed = parsed.tz_localize(None)
        return max(int((now_ts - parsed).days), 0)

    def pc_age_badge(days):
        if days < 0:
            return '<span class="pc-age pc-age-fresh">—</span>'
        if days <= 7:
            age_class = "pc-age-fresh"
        elif days <= 30:
            age_class = "pc-age-warn"
        else:
            age_class = "pc-age-old"
        age_label = "Today" if days == 0 else f"{days}d open"
        return f'<span class="pc-age {age_class}">{age_label}</span>'

    def pc_score_color(score):
        if score >= 70:
            return "#D45669"
        if score >= 45:
            return "#E6B445"
        return "#36A88A"

    def pc_priority(row):
        if row["status"] in ("REJECTED", "CLOSED"):
            return 0
        risk_points = {"HIGH": 55, "MEDIUM": 35, "LOW": 15}.get(row["risk_level"], 10)
        status_points = 25 if "PENDING" in row["status"] else 8
        age_points = min(max(row["age_days"], 0), 30) / 30 * 10
        signal_points = min(row["signal_count"], 5) * 2
        return int(round(risk_points + status_points + age_points + signal_points))

    df = pd.DataFrame(cases) if cases else pd.DataFrame()

    for col in [
        "id", "agency", "service", "borough", "risk_level", "status",
        "created_at", "title", "evidence", "explanation", "manager_decision"
    ]:
        if col not in df.columns:
            df[col] = pd.Series(dtype="object")

    for col in [
        "agency", "service", "borough", "risk_level", "status",
        "title", "evidence", "explanation", "manager_decision"
    ]:
        df[col] = df[col].fillna("").astype(str)

    df["risk_level"] = df["risk_level"].str.upper()
    df["status"] = df["status"].str.upper()
    df["borough"] = df["borough"].str.upper()
    df["_created"] = pd.to_datetime(df["created_at"], errors="coerce")

    if not df.empty:
        df["age_days"] = df["created_at"].apply(pc_age_days)
        df["signal_count"] = df["evidence"].apply(lambda t: len(pc_signals(t)))
        df["priority_score"] = df.apply(pc_priority, axis=1)
    else:
        df["age_days"] = pd.Series(dtype="int")
        df["signal_count"] = pd.Series(dtype="int")
        df["priority_score"] = pd.Series(dtype="int")

    total_cases = len(df)
    high_cases = int((df["risk_level"] == "HIGH").sum())
    medium_cases = int((df["risk_level"] == "MEDIUM").sum())
    low_cases = int((df["risk_level"] == "LOW").sum())
    pending_cases = int(df["status"].str.contains("PENDING", na=False).sum())

    open_df = df[~df["status"].isin(["REJECTED", "CLOSED"])]
    open_count = len(open_df)

    newest = df["_created"].max() if not df.empty else pd.NaT
    newest_text = newest.strftime("%d %b %Y") if pd.notna(newest) else "—"

    st.html(f"""
<div class="pc-hero">
<div class="pc-hero-main">
<div class="pc-eyebrow">CitySignal / Service Intelligence</div>
<div class="pc-hero-title">Problem Intelligence Hub</div>
<p class="pc-hero-subtitle">
Discover recorded service challenges, assess operational risks,
and prioritize the issues that need management attention across
New York City's core services.
</p>
<div class="pc-hero-tags">
<span class="pc-hero-tag"><span class="pc-tag-dot"></span>Risk Assessment</span>
<span class="pc-hero-tag"><span class="pc-tag-dot"></span>Case Intelligence</span>
<span class="pc-hero-tag"><span class="pc-tag-dot"></span>Management Review</span>
</div>
</div>
<div class="pc-hero-side">
<div class="pc-snap-title"><span class="pc-live-dot"></span>Live Snapshot</div>
<div class="pc-snap-row"><span class="pc-snap-label">Open cases</span><span class="pc-snap-num">{open_count}</span></div>
<div class="pc-snap-row"><span class="pc-snap-label">Awaiting analysis</span><span class="pc-snap-num">{pending_cases}</span></div>
<div class="pc-snap-row"><span class="pc-snap-label">Newest case</span><span class="pc-snap-num pc-snap-small">{newest_text}</span></div>
</div>
</div>
""")

    kpi_items = [
        ("Recorded Cases", total_cases, "Total cases in the system", "blue", "▦"),
        ("High Risk", high_cases, "Priority attention required", "red", "!"),
        ("Medium Risk", medium_cases, "Further assessment needed", "amber", "◈"),
        ("Awaiting Analysis", pending_cases, "Waiting for the next workflow step", "violet", "◷")
    ]

    kpi_html = "".join(
        f'<div class="pc-kpi pc-kpi-{color}">'
        f'<div class="pc-kpi-top"><span class="pc-kpi-label">{escape(label)}</span>'
        f'<span class="pc-kpi-symbol">{symbol}</span></div>'
        f'<div class="pc-kpi-value">{value}</div>'
        f'<div class="pc-kpi-note">{escape(note_text)}</div>'
        f'</div>'
        for label, value, note_text, color, symbol in kpi_items
    )

    st.html(f'<div class="pc-kpi-grid">{kpi_html}</div>')

    if not open_df.empty:

        top = open_df.sort_values(
            ["priority_score", "_created"],
            ascending=[False, False],
            na_position="last"
        ).iloc[0]

        top_score = int(top["priority_score"])
        top_color = pc_score_color(top_score)
        top_days = int(top["age_days"])

        reasons = [
            f"{top['risk_level'].title()} risk level",
            pc_status_label(top["status"]),
            f"{int(top['signal_count'])} evidence signals",
                       "Opened today" if top_days == 0 else f"Open for {top_days} day{'s' if top_days != 1 else ''}"
        ]

        reasons_html = "".join(
            f'<span class="pc-reason"><b>✓</b>{escape(r)}</span>'
            for r in reasons
        )

        top_title = top["title"] if top["title"].strip() else top["service"]

        st.html(f"""
<div class="pc-spot" style="--c:{top_color};">
<div>
<div class="pc-spot-kicker"><span class="pc-alert-dot"></span>Priority Spotlight · Top case requiring attention</div>
<div class="pc-spot-title">{escape(top_title)}</div>
<div class="pc-spot-meta">
<span class="pc-case-id">#{escape(str(top["id"]))}</span>
<span class="pc-spot-chip">{escape(top["agency"])}</span>
<span class="pc-spot-chip">{escape(top["service"])}</span>
<span class="pc-spot-chip">{escape(top["borough"].title())}</span>
<span class="pc-badge {risk_classes.get(top["risk_level"], "pc-status-default")}">{escape(top["risk_level"].title())}</span>
<span class="pc-badge {pc_status_class(top["status"])}">{escape(pc_status_label(top["status"]))}</span>
</div>
<div class="pc-spot-why">Why this case is ranked first</div>
<div class="pc-spot-reasons">{reasons_html}</div>
</div>
<div class="pc-spot-score">
<div class="pc-ring" style="--p:{top_score};">
<div class="pc-ring-inner">
<span class="pc-ring-num">{top_score}</span>
<span class="pc-ring-label">Priority Score</span>
</div>
</div>
<span class="pc-spot-cta">Next: review in Decision Case →</span>
</div>
</div>
""")

        st.caption(
            "Priority score is a transparent rule-based ranking that combines "
            "risk level, workflow status, case age, and evidence signals. "
            "It is not an AI prediction."
        )

    st.html("""
<div class="pc-section">
<div class="pc-section-kicker">Explore & Filter</div>
<div class="pc-section-title">Case Explorer</div>
<p class="pc-section-subtitle">
Refine your view by agency, location, risk level, or workflow
status. Filters apply to every tab below.
</p>
</div>
""")

    st.html("""
<div class="pc-filter-intro">
<div><span class="pc-filter-icon">≡</span>Interactive Case Filters</div>
<span>4 filter dimensions</span>
</div>
""")

    f1, f2, f3, f4 = st.columns(4)

    agency_options = ["All Agencies"] + sorted(
        [x for x in df["agency"].unique().tolist() if x]
    )

    borough_options = ["All Boroughs"] + sorted(
        [x for x in df["borough"].unique().tolist() if x]
    )

    risk_options = ["All Risk Levels", "HIGH", "MEDIUM", "LOW"]

    status_options = ["All Statuses"] + sorted(
        [x for x in df["status"].unique().tolist() if x]
    )

    selected_agency = f1.selectbox(
        "Agency",
        agency_options,
        key="pc_filter_agency"
    )

    selected_borough = f2.selectbox(
        "Borough",
        borough_options,
        format_func=lambda v: v if v.startswith("All") else v.title(),
        key="pc_filter_borough"
    )

    selected_risk = f3.selectbox(
        "Risk Level",
        risk_options,
        format_func=lambda v: v if v.startswith("All") else v.title(),
        key="pc_filter_risk"
    )

    selected_status = f4.selectbox(
        "Case Status",
        status_options,
        format_func=lambda v: v if v.startswith("All") else pc_status_label(v),
        key="pc_filter_status"
    )

    filtered = df.copy()

    if selected_agency != "All Agencies":
        filtered = filtered[filtered["agency"] == selected_agency]

    if selected_borough != "All Boroughs":
        filtered = filtered[filtered["borough"] == selected_borough]

    if selected_risk != "All Risk Levels":
        filtered = filtered[filtered["risk_level"] == selected_risk]

    if selected_status != "All Statuses":
        filtered = filtered[filtered["status"] == selected_status]

    if not filtered.empty:
        filtered = filtered.sort_values(
            ["priority_score", "_created"],
            ascending=[False, False],
            na_position="last"
        ).reset_index(drop=True)

        if "show_register_form" not in st.session_state:
            st.session_state.show_register_form = False

    if st.button("➕ Register New Case", key="open_register_case"):
        st.session_state.show_register_form = (
            not st.session_state.show_register_form
        )

    # Manager controls first: the registration form opens directly under its button.
    pc_register_box = st.container()

    tab_register, tab_intel, tab_analytics = st.tabs([
        "▦ Case Register",
        "◎ Case Intelligence",
        "◴ Risk Analytics"
    ])

    with tab_register:

        st.html(f"""
<div class="pc-section">
<div class="pc-section-kicker">Case Register</div>
<div class="pc-section-title">Recorded Problem Cases</div>
<p class="pc-section-subtitle">
Showing {len(filtered)} of {total_cases} recorded cases,
ranked by priority score.
</p>
</div>
""")

        if not filtered.empty:

            rows_html = ""

            for _, case in filtered.iterrows():

                row_score = int(case["priority_score"])
                row_risk_class = risk_classes.get(case["risk_level"], "pc-status-default")

                rows_html += (
                    "<tr>"
                    f'<td><div class="pc-mini-score" style="--p:{row_score};--c:{pc_score_color(row_score)};">'
                    f'<span></span><b>{row_score}</b></div></td>'
                    f'<td><span class="pc-case-id">#{escape(str(case["id"]))}</span></td>'
                    f'<td><strong>{escape(case["agency"])}</strong></td>'
                    f'<td>{escape(case["service"])}</td>'
                    f'<td>{escape(case["borough"].title())}</td>'
                    f'<td><span class="pc-badge {row_risk_class}">{escape(case["risk_level"].title())}</span></td>'
                    f'<td><span class="pc-badge {pc_status_class(case["status"])}">'
                    f'{escape(pc_status_label(case["status"]))}</span></td>'
                    f'<td><span class="pc-sig-count">{int(case["signal_count"])} signals</span></td>'
                    f'<td>{pc_age_badge(int(case["age_days"]))}</td>'
                    "</tr>"
                )

            st.html(
                '<div class="pc-table-wrap"><table class="pc-table"><thead><tr>'
                '<th>Priority</th><th>Case ID</th><th>Agency</th><th>Service</th>'
                '<th>Borough</th><th>Risk Level</th><th>Status</th>'
                '<th>Evidence</th><th>Age</th>'
                f'</tr></thead><tbody>{rows_html}</tbody></table></div>'
            )

        else:

            st.info(
                "No cases match the selected filters. "
                "Try adjusting your selection."
            )

    with tab_intel:

        st.html("""
<div class="pc-section">
<div class="pc-section-kicker">Case Investigation</div>
<div class="pc-section-title">Case Intelligence</div>
<p class="pc-section-subtitle">
Follow the case journey, read the extracted evidence signals,
and see the recommended next step.
</p>
</div>
""")

        if filtered.empty:

            st.info(
                "Select filters with matching cases "
                "to review their details."
            )

        else:

            case_lookup = {
                row["id"]: row
                for _, row in filtered.iterrows()
            }

            selected_id = st.selectbox(
                "Select Problem Case",
                list(case_lookup.keys()),
                format_func=lambda cid: (
                    f"Case #{cid} — {case_lookup[cid]['service']} "
                    f"({case_lookup[cid]['borough'].title()})"
                )
            )

            sc = case_lookup[selected_id]
            sel_int = int(sc["id"])

            action_n = fetch_one(
                "SELECT COUNT(*) AS n FROM demo_actions WHERE case_id=?",
                (sel_int,)
            )["n"]

            outcome_n = fetch_one(
                "SELECT COUNT(*) AS n FROM outcomes WHERE case_id=?",
                (sel_int,)
            )["n"]

            has_analysis = bool(sc["explanation"].strip())
            has_decision = bool(sc["manager_decision"].strip())

            stages = [
                ("Detected", True),
                ("Analyzed", has_analysis),
                ("Decided", has_decision),
                ("Actions", action_n > 0),
                ("Evaluated", outcome_n > 0)
            ]

            current_index = next(
                (i for i, (_, done) in enumerate(stages) if not done),
                None
            )

            journey_html = ""

            for i, (stage_name, done) in enumerate(stages):

                if i > 0:
                    line_class = "pc-line-done" if done and stages[i - 1][1] else ""
                    journey_html += f'<div class="pc-step-line {line_class}"></div>'

                if done:
                    step_class, dot = "pc-step-done", "✓"
                elif i == current_index:
                    step_class, dot = "pc-step-current", str(i + 1)
                else:
                    step_class, dot = "pc-step-todo", str(i + 1)

                journey_html += (
                    f'<div class="pc-step {step_class}">'
                    f'<div class="pc-step-dot">{dot}</div>'
                    f'<div class="pc-step-label">{stage_name}</div>'
                    f'</div>'
                )

            completed_steps = sum(1 for _, done in stages if done)

            st.html(
                '<div class="pc-journey-wrap">'
                '<div class="pc-journey-head"><span>Case Journey</span>'
                f'<span class="pc-journey-pill">{completed_steps} of 5 stages complete</span></div>'
                f'<div class="pc-journey">{journey_html}</div>'
                '</div>'
            )

            if sc["status"] == "REJECTED":
                next_step = (
                    "The recommendation was rejected by the manager. "
                    "Continue monitoring and re-open the review if new evidence appears."
                )
            elif not has_analysis:
                next_step = (
                    "Open the Decision Case page and generate action "
                    "recommendations for this case."
                )
                if sc["risk_level"] == "HIGH":
                    next_step += " This is a high-risk case and should be treated as a priority review."
            elif not has_decision:
                next_step = (
                    "Recommendations are ready. A manager should approve, "
                    "modify, or reject them in Decision Case."
                )
            elif action_n > 0 and outcome_n == 0:
                next_step = (
                    "Actions are recorded. Track their progress in Action Tracker, "
                    "then log follow-up results in Outcome Monitoring."
                )
            elif outcome_n > 0:
                next_step = (
                    "Follow-up evidence exists. Review the outcome history "
                    "and decide whether further action is required."
                )
            else:
                next_step = (
                    "Continue monitoring this case and review it "
                    "when new evidence becomes available."
                )

            sig_list = pc_signals(sc["evidence"])

            if sig_list:
                signals_html = "".join(
                    f'<span class="pc-signal" style="--c:{c};--b:{b};">'
                    f'<span class="pc-signal-icon">{icon}</span>{escape(name)}</span>'
                    for name, _, icon, c, b in sig_list
                )
            else:
                signals_html = (
                    '<span class="pc-signal-none">'
                    'No standard signals detected in the evidence text.'
                    '</span>'
                )

            evidence_text = sc["evidence"].strip() or "No detailed evidence is available in this case record."
            case_title = sc["title"].strip() or sc["service"]
            sel_risk_class = risk_classes.get(sc["risk_level"], "pc-status-default")

            detail_col, side_col = st.columns([1.45, 1], gap="large")

            with detail_col:

                st.html(f"""
<div class="pc-detail-card">
<div class="pc-detail-top">
<div class="pc-detail-label">Selected Problem</div>
<div class="pc-detail-heading">{escape(case_title)}</div>
<div class="pc-detail-badges">
<span class="pc-badge {sel_risk_class}">{escape(sc["risk_level"].title())} Risk</span>
<span class="pc-badge {pc_status_class(sc["status"])}">{escape(pc_status_label(sc["status"]))}</span>
</div>
</div>
<div class="pc-detail-grid">
<div>
<div class="pc-detail-label">Case Reference</div>
<div class="pc-detail-value">#{sel_int}</div>
</div>
<div>
<div class="pc-detail-label">Responsible Agency</div>
<div class="pc-detail-value">{escape(sc["agency"])}</div>
</div>
<div>
<div class="pc-detail-label">Service Category</div>
<div class="pc-detail-value">{escape(sc["service"])}</div>
</div>
<div>
<div class="pc-detail-label">Affected Borough</div>
<div class="pc-detail-value">{escape(sc["borough"].title())}</div>
</div>
</div>
<div class="pc-detail-label">Supporting Evidence</div>
<div class="pc-evidence">{escape(evidence_text)}</div>
<div class="pc-detail-label">Detected Evidence Signals</div>
<div class="pc-signals">{signals_html}</div>
</div>
""")

            with side_col:

                sel_score = int(sc["priority_score"])
                sel_days = int(sc["age_days"])

                if sel_days < 0:
                    age_text = "—"
                elif sel_days == 0:
                    age_text = "Today"
                else:
                                        age_text = f"{sel_days} day{'s' if sel_days != 1 else ''}"

                st.html(f"""
<div class="pc-side-card" style="--c:{pc_score_color(sel_score)};">
<div class="pc-detail-label">Priority Score</div>
<div class="pc-ring" style="--p:{sel_score};">
<div class="pc-ring-inner">
<span class="pc-ring-num">{sel_score}</span>
<span class="pc-ring-label">of 100</span>
</div>
</div>
<div class="pc-side-stats">
<div><span>Evidence signals</span><b>{len(sig_list)}</b></div>
<div><span>Case age</span><b>{age_text}</b></div>
<div><span>Actions</span><b>{action_n}</b></div>
<div><span>Follow-ups</span><b>{outcome_n}</b></div>
</div>
</div>
<div class="pc-next-card">
<div class="pc-detail-label">Recommended Next Step</div>
<div class="pc-next-step">{escape(next_step)}</div>
</div>
""")

            st.caption(
                "Evidence signals are extracted from the recorded evidence text "
                "using keyword rules. Next-step guidance is rule-based, derived "
                "from the case's workflow stage, not an AI-generated recommendation."
            )

    with tab_analytics:

        st.html("""
<div class="pc-section">
<div class="pc-section-kicker">Risk Analytics</div>
<div class="pc-section-title">Risk & Workload Analytics</div>
<p class="pc-section-subtitle">
Understand how recorded cases are distributed across risk levels,
agencies, and workflow stages.
</p>
</div>
""")

        if df.empty:

            st.info("No recorded cases are available for analysis yet.")

        else:

            a1, a2 = st.columns(2, gap="large")

            with a1:

                risk_items = [
                    ("High Risk", high_cases, "#D45669"),
                    ("Medium Risk", medium_cases, "#E6B445"),
                    ("Low Risk", low_cases, "#36A88A")
                ]

                risk_html = ""

                for risk_label, risk_count, risk_color in risk_items:

                    percentage = (
                        risk_count / total_cases * 100
                        if total_cases > 0
                        else 0
                    )

                    risk_html += (
                        '<div class="pc-risk-row">'
                        '<div class="pc-risk-top">'
                        f'<span class="pc-risk-name">{risk_label}</span>'
                        f'<span class="pc-risk-count">{risk_count} ({percentage:.0f}%)</span>'
                        '</div>'
                        '<div class="pc-track">'
                        f'<div class="pc-fill" style="width:{percentage:.1f}%;background:{risk_color};"></div>'
                        '</div>'
                        '</div>'
                    )

                st.html(f"""
<div class="pc-chart-head pc-chart-red">
<div>
<div class="pc-chart-kicker">Risk Mix</div>
<div class="pc-chart-title">Risk Distribution</div>
<div class="pc-chart-sub">Share of recorded cases by risk level.</div>
</div>
<span class="pc-chart-pill">{total_cases} cases</span>
</div>
{risk_html}
<div class="pc-risk-summary">
Based on {total_cases} locally recorded case(s). This distribution
reflects stored records rather than live automated detection.
</div>
""")

            with a2:

                st.html(f"""
<div class="pc-chart-head">
<div>
<div class="pc-chart-kicker">Agency Load</div>
<div class="pc-chart-title">Cases by Agency</div>
<div class="pc-chart-sub">Which agencies hold the recorded cases.</div>
</div>
<span class="pc-chart-pill">{df["agency"].nunique()} agencies</span>
</div>
""")

                agency_df = (
                    df.groupby("agency", as_index=False)
                    .size()
                    .rename(columns={"size": "Cases"})
                )

                agency_arcs = alt.Chart(agency_df).mark_arc(
                    innerRadius=72,
                    outerRadius=110,
                    cornerRadius=6,
                    padAngle=0.02
                ).encode(
                    theta=alt.Theta("Cases:Q", stack=True),
                    color=alt.Color(
                        "agency:N",
                        scale=alt.Scale(
                            domain=["NYPD", "HPD", "DSNY", "DOT", "DPR"],
                            range=["#152B4A", "#2457A7", "#3F83C5", "#E6B64B", "#65A9C8"]
                        ),
                        legend=alt.Legend(
                            title=None,
                            orient="bottom",
                            columns=5,
                            labelFontSize=13,
                            labelColor="#29466B",
                            symbolType="circle",
                            symbolSize=140
                        )
                    ),
                    tooltip=[
                        alt.Tooltip("agency:N", title="Agency"),
                        alt.Tooltip("Cases:Q", title="Cases")
                    ]
                )

                agency_center = alt.Chart(
                    pd.DataFrame({"v": [str(total_cases)]})
                ).mark_text(
                    fontSize=32,
                    fontWeight=800,
                    color="#152B4A",
                    dy=-8
                ).encode(text="v:N")

                agency_center_label = alt.Chart(
                    pd.DataFrame({"v": ["Cases"]})
                ).mark_text(
                    fontSize=12,
                    fontWeight=600,
                    color="#657891",
                    dy=18
                ).encode(text="v:N")

                st.altair_chart(
                    alt.layer(agency_arcs, agency_center, agency_center_label)
                    .properties(height=300)
                    .configure_view(stroke=None),
                    width="stretch"
                )

            st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)

            matrix_col = st.columns(1)[0]

            with matrix_col:

                st.html("""
<div class="pc-chart-head pc-chart-gold">
<div>
<div class="pc-chart-kicker">Workflow × Risk</div>
<div class="pc-chart-title">Risk–Status Matrix</div>
<div class="pc-chart-sub">
Where cases sit by risk level and workflow stage.
Darker cells hold more cases.
</div>
</div>
</div>
""")

                status_values = [s for s in sorted(df["status"].unique()) if s]
                status_order = [pc_status_label(s) for s in status_values]

                matrix_rows = []

                for r in ["HIGH", "MEDIUM", "LOW"]:
                    for s in status_values:
                        matrix_rows.append({
                            "Risk": r.title(),
                            "Status": pc_status_label(s),
                            "Count": int(((df["risk_level"] == r) & (df["status"] == s)).sum())
                        })

                matrix_df = pd.DataFrame(matrix_rows)
                max_cell = max(int(matrix_df["Count"].max()), 1)

                cells = alt.Chart(matrix_df).mark_rect(
                    cornerRadius=10,
                    stroke="#FFFFFF",
                    strokeWidth=5
                ).encode(
                    x=alt.X(
                        "Status:N",
                        sort=status_order,
                        axis=alt.Axis(
                            title=None,
                            orient="top",
                            labelAngle=0,
                            labelLimit=0,
                            labelFontSize=13,
                            labelFontWeight="bold",
                            labelColor="#29466B",
                            ticks=False,
                            domain=False
                        )
                    ),
                    y=alt.Y(
                        "Risk:N",
                        sort=["High", "Medium", "Low"],
                        axis=alt.Axis(
                            title=None,
                            labelFontSize=13,
                            labelFontWeight="bold",
                            labelColor="#29466B",
                            ticks=False,
                            domain=False,
                            labelPadding=10
                        )
                    ),
                    color=alt.Color(
                        "Count:Q",
                        scale=alt.Scale(domain=[0, max_cell], range=["#EEF3FB", "#2457A7"]),
                        legend=None
                    ),
                    tooltip=["Risk:N", "Status:N", "Count:Q"]
                )

                cell_text = alt.Chart(matrix_df).mark_text(
                    fontSize=18,
                    fontWeight=800
                ).encode(
                    x=alt.X("Status:N", sort=status_order),
                    y=alt.Y("Risk:N", sort=["High", "Medium", "Low"]),
                    text="Count:Q",
                    color=alt.condition(
                        f"datum.Count > {max_cell / 2}",
                        alt.value("#FFFFFF"),
                        alt.value("#7184A0")
                    )
                )

                st.altair_chart(
                    alt.layer(cells, cell_text)
                    .properties(height=250)
                    .configure_view(stroke=None),
                    width="stretch"
                )

    with pc_register_box:
        if st.session_state.show_register_form:
            st.html(f"""
    <div class="pc-section">
    <div class="pc-section-kicker">Case Operations</div>
    <div class="pc-section-title">Register a New Case</div>
    <p class="pc-section-subtitle">
    Register a new service issue and add supporting evidence
    for management review.
    </p>
    </div>
    """)

            st.html("""
    <div class="pc-management-intro">
    <strong>Manual Case Registration</strong><br>
    New cases can be added to the local system for testing and
    workflow review. Automated case detection is not connected yet.
    Tip: mention demand, resolution time, satisfaction, unresolved
    workload, or forecasts in the evidence so CitySignal can detect signals.
    </div>
    """)

            with st.form("new_case"):

                a, b = st.columns(2)

                agency = a.selectbox(
                    "Agency",
                    ["DPR", "DOT", "DSNY", "HPD", "NYPD"]
                )

                service = b.text_input(
                    "Service / Complaint Type",
                    "Damaged Tree"
                )

                borough = a.selectbox(
                    "Borough",
                    ["BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND", "UNKNOWN"]
                )

                risk = b.selectbox(
                    "Risk Level",
                    ["LOW", "MEDIUM", "HIGH"],
                    index=2
                )

                title = st.text_input(
                    "Problem Title",
                    value="",
                    placeholder="e.g., Increasing service delays in Brooklyn"
                )

                evidence = st.text_area(
                    "Supporting Evidence",
                    value="",
                    placeholder=(
                        "e.g., Rising request volume, longer resolution times, "
                        "and declining customer satisfaction."
                    )
                )

                submitted = st.form_submit_button(
                    "Create Problem Case",
                    type="primary"
                )

                if submitted:

                    if not service.strip() or not title.strip():

                        st.error("Please provide a service type and problem title.")

                    elif not evidence.strip():

                        st.error("Please provide supporting evidence.")

                    else:

                        cid = create_case(
                            agency,
                            service.strip(),
                            borough,
                            title.strip(),
                            risk,
                            evidence.strip()
                        )

                        st.success(f"Case #{cid} created.")

                        st.rerun()

    st.caption(
        "CitySignal · Case Management | "
        "Records shown are stored locally. "
        "Automated case detection is not connected yet."
    )

# ============================================================
# PAGE 3 - DECISION INTELLIGENCE & ACTION PLANNING
# ============================================================

elif page == "Decision Case":

    from html import escape as _dc_escape
    import altair as alt

    st.markdown("""
    <style>

    .dc-hero {
        position: relative;
        overflow: hidden;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 30px;
        background: linear-gradient(115deg, #142B4B 0%, #20477B 60%, #285E9D 100%);
        border-radius: 22px;
        padding: 36px 40px;
        margin-bottom: 26px;
        border-left: 5px solid #F3C968;
        box-shadow: 0 12px 28px rgba(20,43,75,0.12);
    }

    .dc-hero::after {
        content: "";
        position: absolute;
        width: 280px;
        height: 280px;
        border-radius: 50%;
        border: 1px solid rgba(255,255,255,0.12);
        right: -80px;
        top: -130px;
        box-shadow: 0 0 0 44px rgba(255,255,255,0.035), 0 0 0 92px rgba(255,255,255,0.025);
        pointer-events: none;
    }

    .dc-hero-main {
        position: relative;
        z-index: 1;
        max-width: 780px;
    }

    .dc-eyebrow {
        color: #F3C968;
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 2px;
        text-transform: uppercase;
        margin-bottom: 14px;
    }

    .dc-hero-title {
        color: #FFFFFF;
        font-size: clamp(28px, 3vw, 40px);
        font-weight: 800;
        line-height: 1.2;
        margin-bottom: 14px;
    }

    .dc-hero-text {
        color: #DCE8F7;
        font-size: 15px;
        line-height: 1.75;
        margin: 0;
    }

    .dc-hero-tags {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 22px;
    }

    .dc-hero-tag {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 8px 13px;
        border: 1px solid rgba(255,255,255,0.19);
        border-radius: 30px;
        background: rgba(255,255,255,0.10);
        color: #F3F7FF;
        font-size: 12px;
        font-weight: 700;
    }

    .dc-tag-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #F3C968;
    }

    .dc-hero-side {
        position: relative;
        z-index: 1;
        min-width: 260px;
        background: rgba(255,255,255,0.08);
        border: 1px solid rgba(255,255,255,0.18);
        border-radius: 16px;
        padding: 18px 20px;
    }

    .dc-snap-title {
        display: flex;
        align-items: center;
        gap: 8px;
        color: #F3C968;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }

    .dc-live-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #3FD3A5;
        animation: dc-pulse-green 1.8s infinite;
    }

    .dc-snap-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 14px;
        padding: 9px 0;
    }

    .dc-snap-row + .dc-snap-row {
        border-top: 1px solid rgba(255,255,255,0.12);
    }

    .dc-snap-label {
        color: #D6E3F5;
        font-size: 13px;
    }

    .dc-snap-num {
        color: #FFFFFF;
        font-weight: 800;
        font-size: 20px;
    }

    @keyframes dc-pulse-green {
        0% { box-shadow: 0 0 0 0 rgba(63,211,165,0.6); }
        70% { box-shadow: 0 0 0 9px rgba(63,211,165,0); }
        100% { box-shadow: 0 0 0 0 rgba(63,211,165,0); }
    }

    @keyframes dc-pulse-amber {
        0% { box-shadow: 0 0 0 0 rgba(230,180,69,0.55); }
        70% { box-shadow: 0 0 0 10px rgba(230,180,69,0); }
        100% { box-shadow: 0 0 0 0 rgba(230,180,69,0); }
    }

    .dc-section {
        margin: 30px 0 14px;
    }

    .dc-section-kicker {
        color: #B58A2F;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 7px;
    }

    .dc-section-title {
        color: #142B4B;
        font-size: 24px;
        font-weight: 800;
        margin-bottom: 6px;
    }

    .dc-section-sub {
        color: #687D99;
        font-size: 14px;
        line-height: 1.7;
        margin: 0;
    }

    .dc-case-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
        flex-wrap: wrap;
        margin: 22px 0 14px;
    }

    .dc-case-title {
        color: #142B4B;
        font-size: 24px;
        font-weight: 800;
        line-height: 1.35;
    }

    .dc-pill {
        display: inline-block;
        padding: 7px 14px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 0.4px;
        text-transform: uppercase;
        white-space: nowrap;
    }

    .dc-path-wrap {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-radius: 18px;
        padding: 18px 22px 16px;
        box-shadow: 0 6px 20px rgba(21,43,74,0.045);
    }

    .dc-path-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        color: #152B4A;
        font-weight: 800;
        font-size: 15px;
        margin-bottom: 16px;
    }

    .dc-path-pill {
        background: #E6EFFF;
        color: #2457A7;
        font-size: 12px;
        padding: 6px 12px;
        border-radius: 100px;
    }

    .dc-path {
        display: flex;
        align-items: center;
    }

    .dc-step {
        text-align: center;
        min-width: 110px;
    }

    .dc-step-dot {
        width: 38px;
        height: 38px;
        border-radius: 50%;
        margin: 0 auto 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 14px;
    }

    .dc-step-label {
        font-size: 12px;
        font-weight: 750;
        color: #526984;
    }

    .dc-step-done .dc-step-dot { background: #15977A; color: #FFFFFF; }
    .dc-step-done .dc-step-label { color: #15785D; }
    .dc-step-current .dc-step-dot {
        background: #FFF0CF;
        color: #A76A00;
        border: 2px solid #E6B445;
        animation: dc-pulse-amber 1.8s infinite;
    }
    .dc-step-current .dc-step-label { color: #A76A00; }
    .dc-step-todo .dc-step-dot { background: #EEF2F8; color: #8A9BB2; }

    .dc-step-line {
        flex: 1;
        height: 3px;
        background: #E3EAF4;
        border-radius: 3px;
        margin: 0 4px 24px;
    }

    .dc-line-done {
        background: #15977A;
    }

    .dc-card-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
        margin: 18px 0 6px;
    }

    .dc-card {
        background: linear-gradient(150deg, #FFFFFF 0%, var(--b) 140%);
        border: 1px solid #DFE8F4;
        border-top: 4px solid var(--a);
        border-radius: 16px;
        padding: 20px;
        box-shadow: 0 5px 16px rgba(21,43,74,0.04);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    .dc-card:hover {
        transform: translateY(-4px);
        box-shadow: 0 14px 28px rgba(21,43,74,0.10);
    }

    .dc-card-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
    }

    .dc-card-label {
        color: #6B7E99;
        font-size: 13px;
        font-weight: 700;
    }

    .dc-card-icon {
        width: 32px;
        height: 32px;
        border-radius: 10px;
        background: var(--b);
        color: var(--a);
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
    }

    .dc-card-value {
        color: #142B4B;
        font-size: clamp(19px, 1.8vw, 25px);
        font-weight: 800;
        margin-top: 12px;
        overflow-wrap: anywhere;
    }

    .dc-card-note {
        color: #7A8CA5;
        font-size: 12px;
        margin-top: 6px;
    }

    .dc-evidence-card {
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-radius: 17px;
        padding: 22px 24px;
        box-shadow: 0 5px 16px rgba(21,43,74,0.04);
    }

    .dc-label {
        font-size: 11px;
        color: #70839C;
        font-weight: 800;
        letter-spacing: 0.8px;
        text-transform: uppercase;
        margin-bottom: 8px;
    }

    .dc-evidence {
        background: #F0F5FD;
        border-left: 4px solid #3975C4;
        border-radius: 12px;
        padding: 18px 20px;
        color: #233C60;
        font-size: 15px;
        line-height: 1.85;
        margin-bottom: 18px;
        overflow-wrap: anywhere;
    }

    .dc-signals {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
    }

    .dc-signal {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        padding: 7px 12px;
        border-radius: 100px;
        background: var(--b);
        color: var(--c);
        font-size: 12px;
        font-weight: 800;
        transition: transform 0.2s ease;
    }

    .dc-signal:hover {
        transform: translateY(-2px);
    }

    .dc-signal-none {
        color: #70839C;
        font-size: 13px;
    }

    .dc-ready-card {
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-top: 4px solid var(--c);
        border-radius: 17px;
        padding: 22px;
        box-shadow: 0 5px 16px rgba(21,43,74,0.04);
    }

    .dc-ring {
        width: 128px;
        height: 128px;
        border-radius: 50%;
        background: conic-gradient(var(--c) calc(var(--p) * 1%), #EAF0F8 0);
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 4px auto 14px;
    }

    .dc-ring-inner {
        width: 100px;
        height: 100px;
        border-radius: 50%;
        background: #FFFFFF;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }

    .dc-ring-num {
        font-size: 30px;
        font-weight: 800;
        color: var(--c);
        line-height: 1;
    }

    .dc-ring-label {
        font-size: 11px;
        color: #70839C;
        font-weight: 700;
        margin-top: 4px;
    }

    .dc-check {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 9px 0;
        border-top: 1px solid #EEF2F8;
        font-size: 13px;
        font-weight: 650;
        color: #29466B;
    }

    .dc-check-icon {
        width: 22px;
        height: 22px;
        min-width: 22px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 12px;
        font-weight: 800;
    }

    .dc-check-yes .dc-check-icon { background: #DDF5EA; color: #087C61; }
    .dc-check-no .dc-check-icon { background: #EEF2F8; color: #8A9BB2; }
    .dc-check-no { color: #8A9BB2; }

    [data-testid="stColumn"]:has(.dc-chart-head),
    [data-testid="column"]:has(.dc-chart-head) {
        background: linear-gradient(165deg, #FFFFFF 0%, #F3F7FE 100%);
        border: 1px solid #DCE6F3;
        border-top: 4px solid #2457A7;
        border-radius: 20px;
        padding: 22px 22px 14px;
        box-shadow: 0 12px 30px rgba(21,43,74,0.06);
    }

    .dc-chart-head {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        margin-bottom: 14px;
    }

    .dc-chart-kicker {
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.4px;
        color: #B58A2F;
        text-transform: uppercase;
        margin-bottom: 6px;
    }

    .dc-chart-title {
        font-size: 19px;
        font-weight: 800;
        color: #152B4A;
    }

    .dc-chart-sub {
        font-size: 13px;
        color: #657891;
        margin-top: 4px;
    }

    .dc-chart-pill {
        background: #E6EFFF;
        color: #2457A7;
        font-size: 12px;
        font-weight: 800;
        padding: 7px 13px;
        border-radius: 100px;
        white-space: nowrap;
    }

    .dc-chips {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
        margin-bottom: 12px;
    }

    .dc-chip {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-left: 4px solid var(--a);
        border-radius: 13px;
        padding: 12px 15px;
    }

    .dc-chip-label {
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1px;
        text-transform: uppercase;
        color: #7184A0;
    }

    .dc-chip-value {
        font-size: 21px;
        font-weight: 800;
        margin-top: 4px;
    }

    .dc-chip-sub {
        font-size: 12px;
        color: #657891;
        margin-top: 2px;
    }

    .dc-insight {
        background: #EDF4FF;
        border: 1px solid #D3E2FB;
        border-left: 4px solid #3978D7;
        border-radius: 12px;
        padding: 13px 17px;
        color: #204572;
        font-size: 13px;
        font-weight: 650;
        line-height: 1.6;
        margin-bottom: 6px;
    }

    .dc-cta {
        display: flex;
        align-items: center;
        gap: 16px;
        background: linear-gradient(110deg, #EAF2FF, #FFF9EC);
        border: 1px dashed #BFD3F2;
        border-radius: 16px;
        padding: 20px 24px;
        margin: 6px 0 14px;
    }

    .dc-cta-icon {
        width: 46px;
        height: 46px;
        min-width: 46px;
        border-radius: 14px;
        background: #152B4A;
        color: #F3C968;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 20px;
        font-weight: 800;
    }

    .dc-cta-title {
        color: #152B4A;
        font-weight: 800;
        font-size: 15px;
    }

    .dc-cta-text {
        color: #526984;
        font-size: 13px;
        margin-top: 3px;
        line-height: 1.6;
    }

    .dc-explanation {
        position: relative;
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-radius: 16px;
        padding: 24px 26px;
        color: #233C60;
        font-size: 15px;
        line-height: 1.9;
        margin-bottom: 16px;
        box-shadow: 0 4px 14px rgba(21,43,74,0.04);
        overflow-wrap: anywhere;
    }

    .dc-explanation-tag {
        display: inline-block;
        background: #F1F5FB;
        color: #526984;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1px;
        text-transform: uppercase;
        padding: 5px 10px;
        border-radius: 8px;
        margin-bottom: 12px;
    }

    .dc-meta-row {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
        margin: 4px 0 22px;
    }

    .dc-status-box {
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-radius: 12px;
        padding: 12px 16px;
        display: inline-flex;
        align-items: center;
        gap: 12px;
    }

    .dc-status-label {
        color: #657891;
        font-size: 13px;
        font-weight: 650;
    }

    .dc-action {
        display: flex;
        gap: 16px;
        align-items: flex-start;
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-radius: 14px;
        padding: 16px 19px;
        margin-bottom: 11px;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    .dc-action:hover {
        transform: translateX(4px);
        box-shadow: 0 8px 20px rgba(21,43,74,0.07);
    }

    .dc-action-number {
        background: #E8F0FC;
        color: #2457A7;
        border-radius: 10px;
        width: 36px;
        min-width: 36px;
        height: 36px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 14px;
    }

    .dc-action-text {
        color: #233C60;
        font-size: 15px;
        line-height: 1.7;
        overflow-wrap: anywhere;
    }

    .dc-action-tag {
        display: inline-block;
        margin-top: 8px;
        padding: 4px 10px;
        border-radius: 100px;
        font-size: 11px;
        font-weight: 800;
        background: var(--b);
        color: var(--c);
    }

    .dc-note {
        background: #FFF9EA;
        border: 1px solid #F3E0A8;
        border-radius: 12px;
        padding: 15px 19px;
        color: #665321;
        font-size: 13px;
        line-height: 1.7;
        margin: 14px 0 20px;
    }

    .dc-audit {
        background: linear-gradient(110deg, #F2FBF7, #FFFFFF);
        border: 1px solid #CDEBDD;
        border-left: 5px solid #15977A;
        border-radius: 16px;
        padding: 20px 24px;
        margin-bottom: 18px;
    }

    .dc-audit-title {
        color: #087C61;
        font-weight: 800;
        font-size: 14px;
    }

    .dc-audit-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
        margin-top: 12px;
    }

    .dc-audit-grid div {
        background: #FFFFFF;
        border: 1px solid #E1EEE8;
        border-radius: 11px;
        padding: 11px 13px;
    }

    .dc-audit-grid span {
        display: block;
        color: #70839C;
        font-size: 11px;
        font-weight: 700;
    }

    .dc-audit-grid b {
        color: #152B4A;
        font-size: 14px;
    }

    .dc-audit-note {
        color: #3F5A55;
        font-size: 13px;
        margin-top: 12px;
    }

    .dc-impact {
        border-radius: 13px;
        padding: 15px 18px;
        font-size: 13px;
        line-height: 1.65;
        font-weight: 650;
        margin: 4px 0 12px;
        background: var(--b);
        color: var(--c);
        border-left: 4px solid var(--c);
    }

    .st-key-dc_decision [role="radiogroup"] {
        gap: 10px;
    }

    .st-key-dc_decision [role="radiogroup"] > label {
        border: 1.5px solid #DFE8F4;
        background: #FFFFFF;
        border-radius: 12px;
        padding: 10px 16px;
        margin-right: 6px;
        transition: all 0.2s ease;
    }

    .st-key-dc_decision [role="radiogroup"] > label:nth-child(1) { background: #EDF9F2; border-color: #BDE7CB; }
    .st-key-dc_decision [role="radiogroup"] > label:nth-child(2) { background: #FFF8E8; border-color: #F4DDA3; }
    .st-key-dc_decision [role="radiogroup"] > label:nth-child(3) { background: #FFF0F0; border-color: #F2C3C3; }

    .st-key-dc_decision [role="radiogroup"] > label:has(input:checked) {
        box-shadow: 0 6px 16px rgba(21,43,74,0.10);
        transform: translateY(-1px);
        border-width: 2px;
    }

    div.stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #2457A7, #3978D7);
        color: white;
        border: none;
        border-radius: 12px;
        font-weight: 700;
        padding: 10px 22px;
        box-shadow: 0 8px 20px rgba(36,87,167,0.25);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    div.stButton > button[kind="primary"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 26px rgba(36,87,167,0.34);
        color: white;
    }

    @media (max-width: 900px) {
        .dc-hero {
            flex-direction: column;
            align-items: stretch;
            padding: 27px 23px;
        }

        .dc-card-grid,
        .dc-chips,
        .dc-audit-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }

    </style>
    """, unsafe_allow_html=True)

    def dc_style_for(value):
        value = str(value or "").upper()
        if "HIGH" in value or "CRITICAL" in value or value == "P1":
            return ("#FDECEC", "#B42318")
        if "MEDIUM" in value or value == "P2":
            return ("#FFF3DB", "#9A5B00")
        if "LOW" in value or value in ("P3", "P4"):
            return ("#E6F7EC", "#167347")
        return ("#EEF2F7", "#52647D")

    dc_metric_styles = {
        "request_volume": ("Demand", "▲", "#B92F47", "#FDE9EC"),
        "resolution_time": ("Resolution Time", "▲", "#9A6100", "#FFF0D1"),
        "resolution_satisfaction": ("Resolution Satisfaction", "▼", "#7650BA", "#F1EAFF"),
        "customer_satisfaction": ("Customer Satisfaction", "▼", "#B43245", "#FCE8EA")
    }

    dc_review_colors = {
        "PENDING_REVIEW": ("#9A6100", "#FFF0D1"),
        "DEFERRED": ("#52647D", "#EEF2F7"),
        "APPROVED": ("#15785D", "#DFF5ED"),
        "APPROVED_MODIFIED": ("#2457A7", "#E8F0FF"),
        "REJECTED": ("#B92F47", "#FDE9EC")
    }

    def dc_label(value):
        return str(value or "").replace("_", " ").title()

    store = action_store()
    decisions = agent_decisions()

    dc_total = len(decisions)
    dc_awaiting = sum(d["awaiting_count"] for d in decisions)
    dc_awaiting_high = sum(d["awaiting_high"] for d in decisions)
    dc_awaiting_medium = sum(d["awaiting_medium"] for d in decisions)
    dc_auto = sum(d["auto_approved_count"] for d in decisions)
    dc_decided = sum(d["approved_count"] + d["rejected_count"] for d in decisions)

    st.html(f"""
<div class="dc-hero">
<div class="dc-hero-main">
<div class="dc-eyebrow">CitySignal | Government Decision Support</div>
<div class="dc-hero-title">Decision Intelligence &amp; Action Planning</div>
<p class="dc-hero-text">
Review decisions published by the CitySignal decision agent and the
actions proposed by the action agent, then approve, modify, reject or
defer each action through accountable human review.
</p>
<div class="dc-hero-tags">
<span class="dc-hero-tag"><span class="dc-tag-dot"></span>Decision Agent</span>
<span class="dc-hero-tag"><span class="dc-tag-dot"></span>Action Agent</span>
<span class="dc-hero-tag"><span class="dc-tag-dot"></span>Human Approval</span>
</div>
</div>
<div class="dc-hero-side">
<div class="dc-snap-title"><span class="dc-live-dot"></span>Decision Queue</div>
<div class="dc-snap-row"><span class="dc-snap-label">Agent decisions</span><span class="dc-snap-num">{dc_total}</span></div>
<div class="dc-snap-row"><span class="dc-snap-label">Actions awaiting review</span><span class="dc-snap-num">{dc_awaiting}</span></div>
<div class="dc-snap-row"><span class="dc-snap-label">HIGH / MEDIUM awaiting</span><span class="dc-snap-num">{dc_awaiting_high} / {dc_awaiting_medium}</span></div>
<div class="dc-snap-row"><span class="dc-snap-label">Approved automatically (LOW)</span><span class="dc-snap-num">{dc_auto}</span></div>
<div class="dc-snap-row"><span class="dc-snap-label">Actions decided</span><span class="dc-snap-num">{dc_decided}</span></div>
</div>
</div>
""")

    # --------------------------------------------------------
    # RUN THE AGENTS
    # --------------------------------------------------------

    with st.expander("Run the decision and action agents", expanded=not decisions):

        run_mode = st.radio(
            "Run",
            list(AGENT_RUNS),
            format_func=lambda m: AGENT_RUNS[m][0],
            horizontal=True,
            key="dc_run_mode"
        )

        run_title, run_help, run_args, needs_model = AGENT_RUNS[run_mode]
        st.caption(run_help + " New actions are only proposed here; MEDIUM and HIGH risk always wait for a manager.")

        model_ready = ollama_available() if needs_model else True

        if not model_ready:
            st.warning(
                f"The local AI model is not reachable at {OLLAMA_URL}. "
                "Start Ollama before a full run, or choose “Propose actions only”."
            )

        if st.button(f"Start: {run_title}", type="primary", key="dc_run_agents", disabled=not model_ready):

            with st.status(f"{run_title} in progress…", expanded=True) as run_status:
                log_box = st.empty()
                code, lines = run_agent_script(run_args, log_box)

                if code == 0:
                    run_status.update(label=f"{run_title} finished", state="complete", expanded=False)
                    st.session_state["dc_run_result"] = ("success", f"{run_title} finished. The decisions and actions below are up to date.")
                else:
                    run_status.update(label=f"{run_title} stopped (exit code {code})", state="error")
                    st.session_state["dc_run_result"] = ("error", f"{run_title} stopped with exit code {code}. Last output:\n\n" + "\n".join(lines[-8:]))

            st.rerun()

        run_result = st.session_state.pop("dc_run_result", None)

        if run_result:
            getattr(st, run_result[0])(run_result[1])

    if not decisions:
        st.info(
            "No agent decisions are stored yet. Run the agents above "
            "to detect problems, publish decisions and propose actions."
        )
        st.stop()

    # --------------------------------------------------------
    # DECISION SELECTION
    # --------------------------------------------------------

    st.html("""
<div class="dc-section">
<div class="dc-section-kicker">Case Selection</div>
<div class="dc-section-title">Select an Agent Decision</div>
<p class="dc-section-sub">
Each decision covers one detected problem. Decisions with HIGH-risk actions
awaiting approval are listed first, then MEDIUM; superseded decisions from older runs are hidden unless you tick the box below.
</p>
</div>
""")

    decision_map = {d["decision_key"]: d for d in decisions}

    if query_case and st.session_state.get("dc_case_opened") != query_case:
        linked_action = store.action_id_for_case(query_case)
        linked = store.get_action(linked_action) if linked_action else None
        if linked and linked["decision_key"] in decision_map:
            st.session_state["dc_decision_key"] = linked["decision_key"]
            clear_filters("dc")  # the linked case must be in the list
        st.session_state["dc_case_opened"] = query_case

    matching = filter_records("dc", [
        {**d, "review_state": "Awaiting review" if d["awaiting_count"] else "Nothing awaiting review"}
        for d in decisions
    ], [
        ("risk_level", "Risk Level", str.title),
        ("borough", "Borough", str.title),
        ("agency", "Agency", str),
        ("complaint_type", "Complaint Type", str.title),
        ("decision", "Decision Type", lambda v: DECISION_LABELS.get(v, dc_label(v))),
        ("review_state", "Review", str),
    ], "decision_key", "dc_decision_key")
    decision_map = {d["decision_key"]: d for d in matching}

    if not decision_map:
        st.info("No decision to show. Change the filters or view superseded decisions.")
        st.stop()

    if st.session_state.get("dc_decision_key") not in decision_map:
        st.session_state.pop("dc_decision_key", None)

    selected_key = st.selectbox(
        "Decision",
        list(decision_map),
        format_func=lambda k: (
            f"{decision_map[k]['scope_label']} · "
            f"{DECISION_LABELS.get(decision_map[k]['decision'], dc_label(decision_map[k]['decision']))} · "
            f"{decision_map[k]['risk_level']} risk · "
            f"{decision_map[k]['awaiting_count']} awaiting review"
            + (" (HIGH risk: priority)" if decision_map[k]["awaiting_high"] else "")
            + (" · superseded" if decision_map[k]["superseded_by_phase5_run"] else "")
        ),
        key="dc_decision_key"
    )

    decision = decision_map[selected_key]

    agency = str(decision.get("agency") or "")
    complaint = str(decision.get("complaint_type") or "")
    borough = str(decision.get("borough") or "")
    risk_value = str(decision.get("risk_level") or "UNASSESSED").upper()
    decision_label = DECISION_LABELS.get(decision["decision"], dc_label(decision["decision"]))

    decision_actions = [
        store.get_action(a["action_id"])
        for a in store.list_actions()
        if a["decision_id"] == decision["decision_id"]
        and a["phase5_run_id"] == decision["phase5_run_id"]
    ]

    awaiting = sorted(
        (a for a in decision_actions if a["review_status"] in REVIEWABLE),
        key=lambda a: {"HIGH": 0, "MEDIUM": 1}.get(a["risk_level"], 2)
    )
    reviewed = [a for a in decision_actions if a["review_status"] not in REVIEWABLE]
    tracked = [a for a in decision_actions if a["review_status"] in APPROVED]

    st.html(f"""
<div class="dc-case-head">
<div class="dc-case-title">{_dc_escape(decision["scope_label"])}</div>
<span class="dc-pill" style="background:#EAF1FC;color:#2457A7;">{_dc_escape(decision_label)}</span>
</div>
""")

    if decision.get("superseded_by_phase5_run"):
        st.warning(
            f"A newer decision run ({decision['superseded_by_phase5_run']}) exists for this scope. "
            "Check whether these actions are still relevant before deciding."
        )

    # Manager controls first: review and approval, then the approval route; evidence follows.
    dc_review_box = st.container()
    dc_ops_box = st.container()

    path_stages = [
        ("Problem Detected", True),
        ("Agent Decision", True),
        ("Actions Proposed", bool(decision_actions)),
        ("Manager Review", bool(decision_actions) and not awaiting),
        ("Action Tracking", bool(tracked))
    ]

    current_index = next(
        (i for i, (_, done) in enumerate(path_stages) if not done),
        None
    )

    path_html = ""

    for i, (stage_name, done) in enumerate(path_stages):

        if i > 0:
            line_class = "dc-line-done" if done and path_stages[i - 1][1] else ""
            path_html += f'<div class="dc-step-line {line_class}"></div>'

        if done:
            step_class, dot = "dc-step-done", "✓"
        elif i == current_index:
            step_class, dot = "dc-step-current", str(i + 1)
        else:
            step_class, dot = "dc-step-todo", str(i + 1)

        path_html += (
            f'<div class="dc-step {step_class}">'
            f'<div class="dc-step-dot">{dot}</div>'
            f'<div class="dc-step-label">{stage_name}</div>'
            f'</div>'
        )

    done_steps = sum(1 for _, done in path_stages if done)

    st.html(
        '<div class="dc-path-wrap">'
        '<div class="dc-path-head"><span>Decision Pathway</span>'
        f'<span class="dc-path-pill">{done_steps} of {len(path_stages)} stages complete</span></div>'
        f'<div class="dc-path">{path_html}</div>'
        '</div>'
    )

    risk_bg, risk_fg = dc_style_for(risk_value)
    signals = decision.get("signals") or []

    dc_cards = [
        ("Responsible Agency", agency or "All core agencies", "Accountable department", "▣", "#2457A7", "#E8F0FF"),
        ("Service Category", complaint.title() or "All core services", "NYC311 complaint type", "◈", "#15977A", "#DFF5ED"),
        ("Affected Borough", borough.title() or "Citywide", f"Review by {ROLE_LABELS.get(decision['review_role'], dc_label(decision['review_role']))}", "◉", "#8668CF", "#F1EAFF"),
        ("Assessed Risk", risk_value.title(), f"Signal score {decision.get('signal_score', 0)} · {len(signals)} signal(s)", "!", risk_fg, risk_bg)
    ]

    cards_html = "".join(
        f'<div class="dc-card" style="--a:{a};--b:{b};">'
        f'<div class="dc-card-top"><span class="dc-card-label">{label}</span>'
        f'<span class="dc-card-icon">{icon}</span></div>'
        f'<div class="dc-card-value">{_dc_escape(value)}</div>'
        f'<div class="dc-card-note">{_dc_escape(note_text)}</div>'
        f'</div>'
        for label, value, note_text, icon, a, b in dc_cards
    )

    st.html(f'<div class="dc-card-grid">{cards_html}</div>')

    # --------------------------------------------------------
    # EVIDENCE AND AGENT REASONING
    # --------------------------------------------------------

    st.html("""
<div class="dc-section">
<div class="dc-section-kicker">Evidence Review</div>
<div class="dc-section-title">Verified Evidence &amp; Agent Reasoning</div>
<p class="dc-section-sub">
The verified signals behind this decision, the decision agent's
explanation, and how ready the case is for a management decision.
</p>
</div>
""")

    if signals:
        signals_html = ""
        for signal in signals:
            name, icon, c, b = dc_metric_styles.get(
                signal.get("metric"),
                (dc_label(signal.get("metric")), "●", "#2457A7", "#E8F0FF")
            )
            signals_html += (
                f'<span class="dc-signal" style="--c:{c};--b:{b};">{icon} {_dc_escape(name)} · '
                f'{_dc_escape(dc_label(signal.get("classification")))} · {_dc_escape(str(signal.get("period") or "")[:7])}</span>'
            )
    else:
        signals_html = '<span class="dc-signal-none">No verified signals are attached to this decision.</span>'

    uncertainties = decision.get("agent_uncertainties") or []
    limitations = decision.get("limitations") or []
    blocking = decision.get("blocking_reasons") or []
    stale = decision.get("stale_signals") or []

    checks = [
        ("Evidence quality sufficient", decision.get("quality") == "sufficient_for_review"),
        ("Verified signals attached", bool(signals)),
        ("Decision agent completed", decision.get("agent_status") == "completed"),
        ("No blocking or stale evidence", not blocking and not stale),
        ("Actions proposed", bool(decision_actions)),
        ("All actions reviewed", bool(decision_actions) and not awaiting)
    ]

    ready_score = int(round(sum(1 for _, ok in checks if ok) / len(checks) * 100))

    if ready_score >= 80:
        ready_color = "#15977A"
    elif ready_score >= 40:
        ready_color = "#E6B445"
    else:
        ready_color = "#D45669"

    checks_html = "".join(
        f'<div class="dc-check {"dc-check-yes" if ok else "dc-check-no"}">'
        f'<span class="dc-check-icon">{"✓" if ok else "–"}</span>{label}</div>'
        for label, ok in checks
    )

    def dc_bullets(items):
        return "".join(f"• {_dc_escape(str(item))}<br>" for item in items)

    ev_col, ready_col = st.columns([1.55, 1], gap="large")

    with ev_col:

        st.html(f"""
<div class="dc-evidence-card">
<div class="dc-label">Verified Summary</div>
<div class="dc-evidence">{_dc_escape(decision.get("verified_summary") or "No verified summary was published.")}</div>
<div class="dc-label">Verified Signals</div>
<div class="dc-signals">{signals_html}</div>
</div>
""")

        st.html(f"""
<div class="dc-explanation">
<span class="dc-explanation-tag">Decision agent reasoning{" · not independently verified" if decision.get("agent_status") == "completed" else ""}</span><br>
{_dc_escape(decision.get("agent_reasoning") or "The decision agent did not record reasoning for this decision (rules-only assessment).")}
{"<br><br><strong>Uncertainties</strong><br>" + dc_bullets(uncertainties) if uncertainties else ""}
{"<br><strong>Limitations</strong><br>" + dc_bullets(limitations) if limitations else ""}
{"<br><strong>Blocking reasons</strong><br>" + dc_bullets(blocking) if blocking else ""}
</div>
""")

    with ready_col:

        st.html(f"""
<div class="dc-ready-card" style="--c:{ready_color};">
<div class="dc-label" style="text-align:center;">Decision Readiness</div>
<div class="dc-ring" style="--p:{ready_score};">
<div class="dc-ring-inner">
<span class="dc-ring-num">{ready_score}%</span>
<span class="dc-ring-label">ready</span>
</div>
</div>
{checks_html}
</div>
""")

    # --------------------------------------------------------
    # HISTORICAL DEMAND CONTEXT
    # --------------------------------------------------------

    st.html("""
<div class="dc-section">
<div class="dc-section-kicker">Service Context</div>
<div class="dc-section-title">Historical Demand Context</div>
<p class="dc-section-sub">
How demand within this decision's scope has moved over time,
compared with its 12-month average.
</p>
</div>
""")

    monthly_path = (
        DATA_ROOT
        / "processed/service_requests/service_requests_monthly_aggregate.csv"
    )

    scope_filters = [
        (column, value)
        for column, value in (
            ("agency", agency),
            ("complaint_type", complaint),
            ("borough_analysis", borough)
        )
        if value
    ]

    scope_text = decision["scope_label"]

    context_col = st.columns(1)[0]

    with context_col:

        st.html(f"""
<div class="dc-chart-head">
<div>
<div class="dc-chart-kicker">Demand Trend</div>
<div class="dc-chart-title">{_dc_escape(scope_text)}</div>
<div class="dc-chart-sub">Monthly NYC311 requests for the latest 24 complete months.</div>
</div>
<span class="dc-chart-pill">Historical data</span>
</div>
""")

        ctx_ok = False

        if monthly_path.exists():

            ctx = pd.read_csv(monthly_path)
            needed = {"year_month", "service_requests"} | {c for c, _ in scope_filters}

            if needed.issubset(ctx.columns):

                ctx["year_month"] = ctx["year_month"].astype(str)
                current_month = first_incomplete_month()
                ctx = ctx[ctx["year_month"] < current_month]

                for column, value in scope_filters:
                    ctx = ctx[ctx[column].astype(str).str.upper() == value.upper()]

                if not ctx.empty:

                    trend = (
                        ctx.groupby("year_month", as_index=False)["service_requests"]
                        .sum()
                        .sort_values("year_month")
                        .tail(24)
                    )

                    trend["month_date"] = pd.to_datetime(
                        trend["year_month"] + "-01",
                        errors="coerce"
                    )

                    trend = trend.dropna(subset=["month_date"]).reset_index(drop=True)

                    if len(trend) >= 3:

                        ctx_ok = True

                        latest_v = int(trend["service_requests"].iloc[-1])
                        latest_m = trend["month_date"].iloc[-1].strftime("%b %Y")
                        avg12 = float(trend["service_requests"].tail(12).mean())
                        peak_row = trend.loc[trend["service_requests"].idxmax()]
                        delta = (latest_v - avg12) / avg12 * 100 if avg12 else 0
                        delta_color = "#C63C55" if delta > 0 else "#15977A"

                        chips = [
                            ("Latest Month", f"{latest_v:,}", latest_m, "#2457A7"),
                            ("12-Month Average", f"{int(avg12):,}", "Requests per month", "#E6B445"),
                            ("Peak Month", f"{int(peak_row['service_requests']):,}", peak_row["month_date"].strftime("%b %Y"), "#8668CF"),
                            ("Vs. Average", f"{delta:+.1f}%", "Latest vs 12-month avg", delta_color)
                        ]

                        chips_html = "".join(
                            f'<div class="dc-chip" style="--a:{c};">'
                            f'<div class="dc-chip-label">{label}</div>'
                            f'<div class="dc-chip-value" style="color:{c};">{value}</div>'
                            f'<div class="dc-chip-sub">{sub}</div>'
                            f'</div>'
                            for label, value, sub, c in chips
                        )

                        direction = "above" if delta >= 0 else "below"

                        st.html(
                            f'<div class="dc-chips">{chips_html}</div>'
                            f'<div class="dc-insight">Demand in the latest month is '
                            f'{abs(delta):.1f}% {direction} the 12-month average for '
                            f'{_dc_escape(scope_text)}.</div>'
                        )

                        base = alt.Chart(trend).encode(
                            x=alt.X(
                                "month_date:T",
                                title=None,
                                axis=alt.Axis(
                                    format="%b %y",
                                    labelColor="#657891",
                                    grid=False,
                                    labelAngle=0,
                                    tickCount=8
                                )
                            )
                        )

                        area = base.mark_area(
                            color="#2457A7",
                            opacity=0.10,
                            interpolate="monotone"
                        ).encode(
                            y=alt.Y(
                                "service_requests:Q",
                                title="Requests",
                                axis=alt.Axis(
                                    format="~s",
                                    gridColor="#E8EDF5",
                                    labelColor="#657891",
                                    titleColor="#29466B"
                                )
                            )
                        )

                        line = base.mark_line(
                            color="#2457A7",
                            strokeWidth=3,
                            interpolate="monotone"
                        ).encode(
                            y="service_requests:Q",
                            tooltip=[
                                alt.Tooltip("month_date:T", title="Month", format="%B %Y"),
                                alt.Tooltip("service_requests:Q", title="Requests", format=",")
                            ]
                        )

                        avg_rule = alt.Chart(
                            pd.DataFrame({"avg": [avg12]})
                        ).mark_rule(
                            color="#E6B445",
                            strokeDash=[6, 4],
                            strokeWidth=2
                        ).encode(y="avg:Q")

                        last_point = alt.Chart(trend.tail(1)).mark_circle(
                            size=150,
                            color="#D45669",
                            opacity=1
                        ).encode(
                            x="month_date:T",
                            y="service_requests:Q"
                        )

                        st.altair_chart(
                            alt.layer(area, line, avg_rule, last_point)
                            .properties(height=300)
                            .configure_view(stroke=None),
                            width="stretch"
                        )

                        st.caption(
                            "Dashed gold line: 12-month average. Red point: latest complete month. "
                            "Source: historical NYC311 monthly aggregate; figures are request "
                            "volumes, not detected problem cases."
                        )

        if not ctx_ok:
            st.info(
                "Historical demand context is not available "
                "for this decision's scope."
            )

    # --------------------------------------------------------
    # PROPOSED ACTION PLAN
    # --------------------------------------------------------

    st.html("""
<div class="dc-section">
<div class="dc-section-kicker">Action Plan</div>
<div class="dc-section-title">Actions Proposed by the Action Agent</div>
<p class="dc-section-sub">
Each action is reviewed on its own. Approved actions move to the
Action Tracker. The agent then does its own analysis tasks (refresh, re-run,
re-check, watch); people do the rest.
</p>
</div>
""")

    if not decision_actions:

        st.html("""
<div class="dc-cta">
<div class="dc-cta-icon">⚡</div>
<div>
<div class="dc-cta-title">No actions proposed for this decision yet</div>
<div class="dc-cta-text">
Open “Run the decision and action agents” above and choose
“Propose actions only” to have the action agent plan actions.
</div>
</div>
</div>
""")

    else:

        st.html(f"""
<div class="dc-meta-row">
<div class="dc-status-box">
<span class="dc-status-label">Proposed Actions</span>
<span class="dc-pill" style="background:#E6EFFF;color:#2457A7;">{len(decision_actions)}</span>
</div>
<div class="dc-status-box">
<span class="dc-status-label">Awaiting Review</span>
<span class="dc-pill" style="background:#FFF0D1;color:#9A6100;">{len(awaiting)}</span>
</div>
<div class="dc-status-box">
<span class="dc-status-label">Approved for Tracking</span>
<span class="dc-pill" style="background:#DFF5ED;color:#15785D;">{len(tracked)}</span>
</div>
</div>
""")

        plan_html = ""

        for i, action in enumerate(sorted(decision_actions, key=lambda a: a["sequence"]), 1):

            review_c, review_b = dc_review_colors.get(action["review_status"], ("#52647D", "#EEF2F7"))
            band_b, band_c = dc_style_for(action["priority_band"])
            review_text = display_status(action)

            plan_html += (
                '<div class="dc-action">'
                f'<div class="dc-action-number">{i:02d}</div>'
                '<div>'
                f'<div class="dc-action-text"><strong>{_dc_escape(action["final_title"])}</strong><br>'
                f'{_dc_escape(action["final_description"])}</div>'
                f'<span class="dc-action-tag" style="--c:{band_c};--b:{band_b};">{_dc_escape(action["priority_band"])} priority</span> '
                f'<span class="dc-action-tag" style="--c:#2457A7;--b:#E8F0FF;">{_dc_escape(dc_label(action["category"]))}</span> '
                f'<span class="dc-action-tag" style="--c:{review_c};--b:{review_b};">{_dc_escape(review_text)}</span> '
                f'<span class="dc-action-tag" style="--c:#7650BA;--b:#F1EAFF;">Needs {_dc_escape(ROLE_LABELS.get(action["required_role"], action["required_role"]))}</span>'
                '</div>'
                '</div>'
            )

        st.html(
            plan_html
            + '<div class="dc-note"><strong>Decision-support notice:</strong> '
            'Actions are proposed by the CitySignal action agent from the published decision. '
            'Approving an action records a management decision and adds it to the Action Tracker. '
            'CitySignal emails approval requests only to authorised managers; it does not deploy crews, '
            'change budgets or modify any agency system.</div>'
        )

    with dc_ops_box:
        # --------------------------------------------------------
        # INTELLIGENCE OPERATIONS: FEASIBILITY, ALTERNATIVES, APPROVAL ROUTE
        # --------------------------------------------------------

        operations_ui.render_operations(st, store, decision_actions, selected_case=query_case)

    with dc_review_box:
        # --------------------------------------------------------
        # HUMAN MANAGER REVIEW
        # --------------------------------------------------------

        st.html("""
    <div class="dc-section">
    <div class="dc-section-kicker">Human Oversight</div>
    <div class="dc-section-title">Human Manager Review &amp; Approval</div>
    <p class="dc-section-sub">
    A registered manager approves, modifies, rejects or defers each proposed
    action. Roles are enforced: HIGH-risk and escalation actions need a
    strategic manager, MEDIUM-risk actions a tactical manager. Every decision is recorded in the audit trail.
    </p>
    </div>
    """)

        for action in reviewed:

            last = action["reviews"][-1] if action["reviews"] else None

            if not last and action.get("approval_mode") == "AUTOMATIC":
                auto = next((e for e in reversed(store.decision_history(action_id=action["action_id"]))
                             if e["event"] == "AUTO_APPROVE"), None)
                st.html(f"""
    <div class="dc-audit">
    <div class="dc-audit-title">✓ {_dc_escape(action["final_title"])}</div>
    <div class="dc-audit-grid">
    <div><span>Decision</span><b>Automatically Approved</b></div>
    <div><span>Approved by</span><b>CitySignal approval policy</b></div>
    <div><span>Recorded</span><b>{_dc_escape(auto["occurred_at_utc"][:16].replace("T", " ") + " UTC" if auto else "—")}</b></div>
    <div><span>Tracking status</span><b>{_dc_escape(display_status(action))}</b></div>
    </div>
    <div class="dc-audit-note"><strong>Rules:</strong> {_dc_escape(auto["reason"] if auto else "")}</div>
    </div>
    """)
                open_in_tracker_button(action)
                continue

            if not last:
                continue

            reviewed_at = pd.to_datetime(last["reviewed_at_utc"], errors="coerce")
            reviewed_text = reviewed_at.strftime("%d %b %Y, %H:%M UTC") if pd.notna(reviewed_at) else "—"

            st.html(f"""
    <div class="dc-audit">
    <div class="dc-audit-title">✓ {_dc_escape(action["final_title"])}</div>
    <div class="dc-audit-grid">
    <div><span>Decision</span><b>{_dc_escape(REVIEW_LABELS.get(action["review_status"], (dc_label(action["review_status"]),))[0])}</b></div>
    <div><span>Manager</span><b>{_dc_escape(last["reviewer_name"])} · {_dc_escape(ROLE_LABELS.get(last["reviewer_role"], last["reviewer_role"]))}</b></div>
    <div><span>Recorded</span><b>{reviewed_text}</b></div>
    <div><span>Tracking status</span><b>{_dc_escape(STATUS_LABELS.get(action["status"], ("—",))[0] if action["status"] else "—")}</b></div>
    </div>
    <div class="dc-audit-note"><strong>Comment:</strong> {_dc_escape(last["comment"])}</div>
    </div>
    """)
            open_in_tracker_button(action)

        if not awaiting:

            if decision_actions:
                st.success("Every proposed action for this decision has been reviewed.")

        else:

            with st.container(border=True):

                reviewer = pick_reviewer(store, "dc_reviewer")

                awaiting_map = {a["action_id"]: a for a in awaiting}

                if st.session_state.get("dc_review_action") not in awaiting_map:
                    st.session_state.pop("dc_review_action", None)

                action_id = st.selectbox(
                    "Action to review",
                    list(awaiting_map),
                    format_func=lambda i: (
                        f"{awaiting_map[i]['priority_band']} · {awaiting_map[i]['final_title']}"
                        + (" · deferred" if awaiting_map[i]["review_status"] == "DEFERRED" else "")
                    ),
                    key="dc_review_action"
                )

                action = awaiting_map[action_id]

                if reviewer is None:
                    st.info("Choose who is reviewing to record a decision.")

                elif not store.can_review(reviewer["role"], action["required_role"]):
                    st.warning(
                        f"This {action['risk_level']}-risk action needs a "
                        f"{ROLE_LABELS[action['required_role']].lower()}; "
                        f"{reviewer['name']} is a {ROLE_LABELS[reviewer['role']].lower()}."
                    )

                else:

                    choice = st.radio(
                        "Management Decision",
                        ["APPROVE", "MODIFY", "REJECT", "DEFER"],
                        horizontal=True,
                        format_func=lambda value: {
                            "APPROVE": "✓ Approve",
                            "MODIFY": "✎ Modify",
                            "REJECT": "✕ Reject",
                            "DEFER": "⏸ Defer"
                        }[value],
                        key=f"dc_choice_{action_id}"
                    )

                    fields = {}

                    if choice == "MODIFY":
                        alternative = operations_ui.alternative_for_modify(store, action_id)
                        use_alternative = bool(alternative) and st.checkbox(
                            f"Use the cheaper alternative found by the Action Agent: {alternative[0]}" if alternative else "",
                            key=f"dc_use_alt_{action_id}"
                        )
                        suffix = "_alt" if use_alternative else ""
                        fields["modified_title"] = st.text_input(
                            "Modified title",
                            value=alternative[0] if use_alternative else action["final_title"],
                            key=f"dc_title_{action_id}{suffix}"
                        )
                        fields["modified_description"] = st.text_area(
                            "Modified description",
                            value=alternative[1] if use_alternative else action["final_description"],
                            height=140,
                            key=f"dc_desc_{action_id}{suffix}"
                        )

                    if choice in ("APPROVE", "MODIFY"):
                        o_col, d_col = st.columns(2)
                        picked_owner = o_col.selectbox(
                            "Accountable owner (optional)",
                            owner_choices(store),
                            key=f"dc_owner_{action_id}",
                            help="The owner and both strategic managers receive an email about every update."
                        )
                        fields["owner"] = None if picked_owner == NO_OWNER else picked_owner
                        suggested = action.get("suggested_due_date")
                        fields["due_date"] = d_col.date_input(
                            "Due date",
                            value=date.fromisoformat(suggested) if suggested else None,
                            key=f"dc_due_{action_id}"
                        )

                    if choice == "DEFER":
                        fields["deferred_until"] = st.date_input(
                            "Revisit on (optional)",
                            value=None,
                            key=f"dc_defer_{action_id}"
                        )

                    comment = st.text_area(
                        {
                            "REJECT": "Reason for rejection (required)",
                            "DEFER": "Reason for deferral (required)"
                        }.get(choice, "Comment (required)"),
                        placeholder="Explain the decision for the audit trail",
                        key=f"dc_comment_{action_id}"
                    )

                    impact_text, impact_c, impact_b = {
                        "APPROVE": (execution_ui.approval_preview(store.get_action(action_id)), "#087C61", "#E9F8F1"),
                        "MODIFY": ("Impact preview: your version moves to the Action Tracker; the original stays in the audit trail.", "#087C61", "#E9F8F1"),
                        "REJECT": ("Impact preview: the action will not be pursued. Review decisions are final.", "#B42318", "#FDECEC"),
                        "DEFER": ("Impact preview: the action returns to the review queue for a later decision.", "#9A5B00", "#FFF5E0")
                    }[choice]

                    st.html(
                        f'<div class="dc-impact" style="--c:{impact_c};--b:{impact_b};">'
                        f'{_dc_escape(impact_text)}</div>'
                    )

                    if st.button("Save Manager Decision", type="primary", key=f"dc_save_{action_id}"):

                        try:
                            result = store.review_action(
                                action_id,
                                choice,
                                reviewer["name"],
                                comment,
                                channel="app",
                                **fields
                            )
                        except ReviewError as error:
                            st.error(f"Not recorded: {error}")
                        else:
                            send_emails_now()
                            st.session_state["dc_flash"] = (
                                f"Recorded: “{result['final_title']}” → "
                                f"{REVIEW_LABELS[result['review_status']][0]}."
                            )
                            agent_note = agent_launcher.start_after_approval(store, result)
                            if agent_note:
                                st.session_state["dc_flash"] += " " + agent_note
                            st.rerun()

        flash_text = st.session_state.pop("dc_flash", None)

        if flash_text:
            st.success(flash_text)

elif page == "Action Tracker":

    import altair as alt
    from html import escape as html_escape

    st.markdown("""
    <style>

    .at-hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(
            115deg, #152B4A 0%, #1D416F 55%, #2A5CA6 100%
        );
        border-left: 5px solid #F3C968;
        border-radius: 22px;
        padding: 38px 44px;
        margin-bottom: 34px;
        box-shadow: 0 14px 32px rgba(21,43,74,0.10);
        color: white;
    }

    .at-hero::after {
        content: "";
        position: absolute;
        width: 330px;
        height: 330px;
        border: 1px solid rgba(255,255,255,0.11);
        border-radius: 50%;
        right: -115px;
        top: -170px;
        box-shadow:
            0 0 0 48px rgba(255,255,255,0.035),
            0 0 0 95px rgba(255,255,255,0.025);
        pointer-events: none;
    }

    .at-eyebrow {
        color: #F3C968;
        font-size: 13px;
        font-weight: 800;
        letter-spacing: 2px;
        text-transform: uppercase;
        margin-bottom: 18px;
    }

    .at-hero-title {
        color: #FFFFFF !important;
        font-size: clamp(29px, 3vw, 42px);
        font-weight: 800;
        line-height: 1.2;
        margin-bottom: 17px;
        position: relative;
        z-index: 1;
    }

    .at-hero-description {
        color: #E5EEFF;
        font-size: 16px;
        line-height: 1.8;
        max-width: 850px;
        position: relative;
        z-index: 1;
    }

    .at-hero-tags {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 25px;
        position: relative;
        z-index: 1;
    }

    .at-hero-tag {
        background: rgba(255,255,255,0.10);
        border: 1px solid rgba(255,255,255,0.18);
        color: #FFFFFF;
        border-radius: 100px;
        padding: 8px 14px;
        font-size: 12px;
        font-weight: 700;
    }

    .at-hero-tag::before {
        content: "";
        display: inline-block;
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #F3C968;
        margin-right: 8px;
    }

    .at-kpi-grid {
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        gap: 14px;
        margin: 12px 0 36px;
    }

    .at-kpi {
        border: 1px solid #DCE6F3;
        border-top: 4px solid var(--accent);
        background: var(--bg);
        border-radius: 17px;
        padding: 21px 17px;
        min-width: 0;
        box-shadow: 0 7px 20px rgba(21,43,74,0.035);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    .at-kpi:hover {
        transform: translateY(-4px);
        box-shadow: 0 14px 28px rgba(21,43,74,0.10);
    }

    .at-kpi-label {
        font-size: 13px;
        font-weight: 700;
        color: #58708E;
        margin-bottom: 13px;
    }

    .at-kpi-number {
        font-size: 35px;
        line-height: 1.2;
        font-weight: 800;
        color: var(--accent);
    }

    .at-kpi-note {
        color: #7184A0;
        font-size: 11px;
        line-height: 1.5;
        margin-top: 8px;
    }

    .at-section-eyebrow {
        color: #BC851E;
        text-transform: uppercase;
        letter-spacing: 1.6px;
        font-size: 12px;
        font-weight: 800;
        margin-bottom: 9px;
    }

    .at-section-title {
        color: #152B4A !important;
        font-size: 25px;
        font-weight: 800;
        margin-bottom: 8px;
    }

    .at-section-description {
        color: #657F9F;
        font-size: 14px;
        line-height: 1.7;
        margin-bottom: 24px;
    }

    .at-progress-panel {
        background: linear-gradient(110deg, #FFFFFF, #F0F6FF);
        border: 1px solid #DCE6F3;
        border-radius: 17px;
        padding: 24px;
        margin: 10px 0 30px;
    }

    .at-progress-heading {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 15px;
        color: #152B4A;
        font-weight: 750;
        margin-bottom: 14px;
    }

    .at-progress-value {
        color: #16856D;
        font-size: 21px;
        font-weight: 800;
    }

    .at-progress-track {
        height: 13px;
        background: #E3EAF4;
        border-radius: 100px;
        overflow: hidden;
    }

    .at-progress-fill {
        height: 100%;
        background: linear-gradient(90deg, #2EAB8D, #16856D);
        border-radius: 100px;
    }

    .at-progress-caption {
        font-size: 12px;
        color: #7184A0;
        margin-top: 12px;
    }

    [data-testid="stColumn"]:has(.at-chart-head),
    [data-testid="column"]:has(.at-chart-head) {
        background: linear-gradient(165deg, #FFFFFF 0%, #F3F7FE 100%);
        border: 1px solid #DCE6F3;
        border-top: 4px solid #2457A7;
        border-radius: 20px;
        padding: 22px 22px 12px;
        box-shadow: 0 12px 30px rgba(21,43,74,0.06);
    }

    [data-testid="stColumn"]:has(.at-chart-gold),
    [data-testid="column"]:has(.at-chart-gold) {
        border-top-color: #E9B543;
    }

    .at-chart-head {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        margin-bottom: 6px;
    }

    .at-chart-kicker {
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.4px;
        color: #B58A2F;
        text-transform: uppercase;
        margin-bottom: 6px;
    }

    .at-chart-title {
        font-size: 19px;
        font-weight: 800;
        color: #152B4A;
    }

    .at-chart-sub {
        font-size: 13px;
        color: #657891;
        margin-top: 4px;
    }

    .at-chart-pill {
        background: #E6EFFF;
        color: #2457A7;
        font-size: 12px;
        font-weight: 800;
        padding: 7px 13px;
        border-radius: 100px;
        white-space: nowrap;
    }

    .at-table-wrap {
        border: 1px solid #DCE6F3;
        border-radius: 17px;
        overflow-x: auto;
        margin-bottom: 18px;
        box-shadow: 0 8px 25px rgba(21,43,74,0.035);
    }

    .at-table {
        width: 100%;
        min-width: 850px;
        border-collapse: collapse;
        font-size: 13px;
        color: #17345A;
    }

    .at-table thead {
        background: #EAF0F9;
    }

    .at-table th {
        padding: 16px 13px;
        text-align: left;
        color: #17345A;
        font-weight: 800;
        white-space: nowrap;
    }

    .at-table td {
        padding: 17px 13px;
        border-top: 1px solid #E4EBF5;
        vertical-align: middle;
    }

    .at-table tbody tr {
        background: #FFFFFF;
        transition: background 0.2s ease;
    }

    .at-table tbody tr:nth-child(even) {
        background: #F6F9FF;
    }

    .at-table tbody tr:hover {
        background: #EBF3FF;
    }

    .at-action-text {
        min-width: 240px;
        max-width: 390px;
        line-height: 1.6;
        overflow-wrap: anywhere;
    }

    .at-id {
        display: inline-block;
        padding: 6px 10px;
        border-radius: 9px;
        background: #E6EFFF;
        color: #2457A7;
        font-weight: 800;
    }

    .at-status {
        display: inline-block;
        padding: 7px 11px;
        border-radius: 9px;
        font-size: 11px;
        font-weight: 800;
        white-space: nowrap;
    }

    .at-status::before {
        content: "";
        display: inline-block;
        width: 7px;
        height: 7px;
        background: currentColor;
        border-radius: 50%;
        margin-right: 7px;
        opacity: 0.65;
    }

    .at-status-completed {
        color: #087C61;
        background: #DDF5EA;
    }

    .at-status-progress {
        color: #2457A7;
        background: #E4EDFF;
    }

    .at-status-pending {
        color: #A76A00;
        background: #FFF0CF;
    }

    .at-status-blocked {
        color: #C63C55;
        background: #FFE5EA;
    }

    .at-status-other {
        color: #66758B;
        background: #EDF0F5;
    }

    .at-overdue {
        display: inline-block;
        background: #FFE5EA;
        color: #C63C55;
        font-weight: 800;
        font-size: 12px;
        padding: 6px 10px;
        border-radius: 9px;
        white-space: nowrap;
    }

    .at-insight {
        background: #EDF4FF;
        border: 1px solid #D3E2FB;
        border-left: 4px solid #3978D7;
        border-radius: 13px;
        padding: 18px 22px;
        color: #204572;
        line-height: 1.7;
        font-size: 14px;
        margin: 18px 0 28px;
    }

    .at-form-heading {
        background: linear-gradient(115deg, #152B4A 0%, #22497E 60%, #2A5CA6 100%);
        border-left: 5px solid #F3C968;
        border-radius: 16px;
        padding: 20px 24px;
        color: #FFFFFF;
        font-size: 16px;
        font-weight: 800;
        margin-bottom: 22px;
        box-shadow: 0 10px 26px rgba(21,43,74,0.14);
    }

    .at-form-heading span {
        background: rgba(243,201,104,0.16);
        border: 1px solid rgba(243,201,104,0.45);
        color: #F3C968 !important;
        padding: 5px 13px;
        border-radius: 100px;
    }

    .st-key-at_selected_action div[data-baseweb="select"] > div {
        background: #FFFFFF !important;
        border: 1.5px solid #C9D9EE !important;
        border-radius: 13px !important;
        min-height: 52px;
        box-shadow: 0 4px 14px rgba(21,43,74,0.05);
        transition: all 0.2s ease;
    }

    .st-key-at_selected_action div[data-baseweb="select"] > div:hover {
        border-color: #2457A7 !important;
        transform: translateY(-1px);
        box-shadow: 0 8px 20px rgba(36,87,167,0.12);
    }

    .st-key-at_selected_action [data-testid="stWidgetLabel"] p {
        color: #152B4A;
        font-weight: 800;
    }

    [data-testid="stForm"] {
        background: linear-gradient(160deg, #FFFFFF 0%, #F5F9FF 60%, #FFF9EC 100%);
        border: 1px solid #DCE6F3 !important;
        border-top: 4px solid #F3C968 !important;
        border-radius: 20px !important;
        padding: 28px 30px !important;
        box-shadow: 0 14px 34px rgba(21,43,74,0.07);
    }

    [data-testid="stForm"] [data-testid="stWidgetLabel"] p {
        color: #29466B;
        font-weight: 750;
        font-size: 13px;
    }

    [data-testid="stForm"] div[data-baseweb="select"] > div,
    [data-testid="stForm"] div[data-baseweb="input"],
    [data-testid="stForm"] div[data-baseweb="textarea"] {
        background: #FFFFFF !important;
        border: 1.5px solid #D5E2F3 !important;
        border-radius: 12px !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }

    [data-testid="stForm"] div[data-baseweb="select"] > div:focus-within,
    [data-testid="stForm"] div[data-baseweb="input"]:focus-within,
    [data-testid="stForm"] div[data-baseweb="textarea"]:focus-within {
        border-color: #2457A7 !important;
        box-shadow: 0 0 0 3px rgba(36,87,167,0.12);
    }

    [data-testid="stForm"] input,
    [data-testid="stForm"] textarea {
        background: transparent !important;
    }

    [data-testid="stForm"] [data-testid="stMarkdown"] strong {
        color: #29466B;
        font-size: 13px;
    }

    [data-testid="stForm"] [data-testid="stMarkdown"] p:not(:has(strong)) {
        display: inline-block;
        background: #E6EFFF;
        color: #2457A7;
        font-weight: 800;
        padding: 9px 16px;
        border-radius: 11px;
        border: 1px solid #CFE0FA;
    }

    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
        background: linear-gradient(90deg, #2457A7, #3978D7) !important;
        border: none !important;
        color: #FFFFFF !important;
        border-radius: 12px !important;
        padding: 12px 28px !important;
        font-weight: 750 !important;
        box-shadow: 0 8px 20px rgba(36,87,167,0.28);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 26px rgba(36,87,167,0.36);
        color: #FFFFFF !important;
    }
    .at-attn-wrap {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-radius: 18px;
        padding: 20px 22px;
        margin: 0 0 30px;
        box-shadow: 0 8px 24px rgba(21,43,74,0.05);
    }

    .at-attn-head {
        display: flex;
        align-items: center;
        gap: 10px;
        font-weight: 800;
        color: #152B4A;
        font-size: 15px;
        margin-bottom: 16px;
    }

    .at-attn-dot {
        width: 10px;
        height: 10px;
        border-radius: 50%;
        background: #D9536C;
        animation: at-pulse 1.8s infinite;
    }

    @keyframes at-pulse {
        0% { box-shadow: 0 0 0 0 rgba(217,83,108,0.55); }
        70% { box-shadow: 0 0 0 10px rgba(217,83,108,0); }
        100% { box-shadow: 0 0 0 0 rgba(217,83,108,0); }
    }

    .at-attn-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
    }

    .at-attn {
        background: var(--b);
        border-left: 4px solid var(--c);
        border-radius: 13px;
        padding: 14px 16px;
        transition: transform 0.2s ease;
    }

    .at-attn:hover {
        transform: translateY(-3px);
    }

    .at-attn-num {
        font-size: 26px;
        font-weight: 800;
        color: var(--c);
        line-height: 1.1;
    }

    .at-attn-label {
        font-size: 13px;
        font-weight: 800;
        color: #152B4A;
        margin-top: 6px;
    }

    .at-attn-note {
        font-size: 11px;
        color: #6B7E99;
        margin-top: 3px;
    }

    .at-attn-zero {
        opacity: 0.5;
    }

    @media (max-width: 900px) {
        .at-attn-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }
    .at-footnote {
        color: #778AA5;
        font-size: 12px;
        line-height: 1.7;
        margin-top: 15px;
    }

    @media (max-width: 1050px) {
        .at-kpi-grid {
            grid-template-columns: repeat(3, minmax(0, 1fr));
        }
    }

    @media (max-width: 650px) {
        .at-hero {
            padding: 27px 22px;
        }

        .at-kpi-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }

        .at-kpi-number {
            font-size: 29px;
        }
    }

    </style>
    """, unsafe_allow_html=True)

        # --------------------------------------------------------
    # HERO HEADER
    # --------------------------------------------------------

    st.html("""
<div class="at-hero">
    <div class="at-eyebrow">
        CITYSIGNAL / OPERATIONAL GOVERNANCE
    </div>

    <div class="at-hero-title">
        Action Management & Tracking Center
    </div>

    <div class="at-hero-description">
        Monitor approved action plans, coordinate
        responsibilities, track implementation status,
        and maintain accountability across service cases.
    </div>

    <div class="at-hero-tags">
        <span class="at-hero-tag">Action Oversight</span>
        <span class="at-hero-tag">Progress Monitoring</span>
        <span class="at-hero-tag">Manager Accountability</span>
    </div>
</div>
""")

    # Manager controls first: the action update centre sits under the header.
    at_control_box = st.container()
    # --------------------------------------------------------
    # FETCH REAL SYSTEM RECORDS
    # --------------------------------------------------------

    # Actions approved by a manager on the Decision Case page (shared action
    # tracking database). Field names are mapped to this page's layout.
    store = action_store()

    actions = [
        {
            **a,
            "id": a["action_id"],
            "case_id": a["scope_label"],
            "action_text": a["final_title"],
            "status": a["implementation_status"],
            "updated_at": a["updated_at_utc"]
        }
        for a in store.list_actions(review_statuses=list(APPROVED))
    ]

    total_actions = len(actions)

    statuses = [
        "PENDING",
        "IN_PROGRESS",
        "COMPLETED",
        "BLOCKED",
        "CANCELLED"
    ]

    status_labels = {
        "PENDING": "Not Started",
        "IN_PROGRESS": "In Progress",
        "COMPLETED": "Completed",
        "BLOCKED": "Blocked",
        "CANCELLED": "Cancelled"
    }

    status_colors = {
        "PENDING": "#E9B543",
        "IN_PROGRESS": "#3978D7",
        "COMPLETED": "#15977A",
        "BLOCKED": "#D9536C",
        "CANCELLED": "#8A9BB2"
    }

    counts = {
        status_name: sum(
            str(a.get("status") or "").upper() == status_name
            for a in actions
        )
        for status_name in statuses
    }

    pending_count = counts["PENDING"]
    progress_count = counts["IN_PROGRESS"]
    completed_count = counts["COMPLETED"]
    blocked_count = counts["BLOCKED"]

    completion_rate = (
        completed_count / total_actions * 100
        if total_actions else 0
    )
    # --------------------------------------------------------
    # KPI CARDS
    # --------------------------------------------------------

    kpi_items = [
        (
            "Total Actions",
            total_actions,
            "Recorded action items",
            "#3978D7",
            "#F0F5FF"
        ),
        (
            "Completed",
            completed_count,
            "Marked as completed",
            "#15977A",
            "#EDF9F4"
        ),
        (
            "In Progress",
            progress_count,
            "Currently being tracked",
            "#3978D7",
            "#EDF3FF"
        ),
        (
            "Not Started",
            pending_count,
            "Approved, awaiting progress",
            "#E6AE36",
            "#FFFAEC"
        ),
        (
            "Blocked",
            blocked_count,
            "Requires attention",
            "#D9536C",
            "#FFF0F3"
        )
    ]

    kpi_html = ""

    for label, value, description, color, bg in kpi_items:

        kpi_html += f"""
        <div class="at-kpi"
             style="--accent:{color};--bg:{bg};">

            <div class="at-kpi-label">
                {html_escape(label)}
            </div>

            <div class="at-kpi-number">
                {value}
            </div>

            <div class="at-kpi-note">
                {html_escape(description)}
            </div>

        </div>
        """

    st.html(
    f'<div class="at-kpi-grid">{kpi_html}</div>'
)

    # --------------------------------------------------------
    # COMPLETION PROGRESS
    # --------------------------------------------------------

    st.markdown("""
    <div class="at-section-eyebrow">
        EXECUTION OVERVIEW
    </div>

    <div class="at-section-title">
        Action Progress & Performance
    </div>

    <div class="at-section-description">
        Understand the recorded completion progress
        and current distribution of action statuses.
    </div>
    """, unsafe_allow_html=True)

    st.html(f"""
<div class="at-progress-panel">
    <div class="at-progress-heading">
        <span>Recorded Action Completion</span>
        <span class="at-progress-value">{completion_rate:.0f}%</span>
    </div>

    <div class="at-progress-track">
        <div class="at-progress-fill"
             style="width:{completion_rate:.2f}%;">
        </div>
    </div>

    <div class="at-progress-caption">
        {completed_count} of {total_actions} recorded actions
        are marked as completed.
    </div>
</div>
""")
  
    if actions:

        chart_left, chart_right = st.columns(2, gap="large")

        legend_labels = {s: f"{status_labels[s]} ({counts[s]})" for s in statuses}
        status_domain = [legend_labels[s] for s in statuses]
        status_range = [status_colors[s] for s in statuses]

        def at_norm_status(a):
            s = str(a.get("status") or "PENDING").upper()
            return s if s in statuses else "PENDING"

        with chart_left:

            st.html(f"""
<div class="at-chart-head">
<div>
<div class="at-chart-kicker">Workflow Mix</div>
<div class="at-chart-title">Action Status Distribution</div>
<div class="at-chart-sub">Share of recorded actions by workflow status.</div>
</div>
<span class="at-chart-pill">{total_actions} actions</span>
</div>
""")

            status_chart_data = pd.DataFrame(
                [
                    {"Status": legend_labels[s], "Count": counts[s]}
                    for s in statuses
                    if counts[s] > 0
                ]
            )

            arcs = alt.Chart(status_chart_data).mark_arc(
                innerRadius=82,
                outerRadius=122,
                cornerRadius=8,
                padAngle=0.025
            ).encode(
                theta=alt.Theta("Count:Q", stack=True),
                color=alt.Color(
                    "Status:N",
                    scale=alt.Scale(domain=status_domain, range=status_range),
                    legend=alt.Legend(
                        title=None,
                        orient="bottom",
                        columns=2,
                        labelFontSize=13,
                        labelColor="#29466B",
                        symbolType="circle",
                        symbolSize=140
                    )
                ),
                tooltip=[
                    alt.Tooltip("Status:N", title="Status"),
                    alt.Tooltip("Count:Q", title="Actions", format=".0f")
                ]
            )

            center_value = alt.Chart(
                pd.DataFrame({"v": [f"{completion_rate:.0f}%"]})
            ).mark_text(
                fontSize=34,
                fontWeight=800,
                color="#16856D",
                dy=-10
            ).encode(text="v:N")

            center_label = alt.Chart(
                pd.DataFrame({"v": ["Completed"]})
            ).mark_text(
                fontSize=12,
                fontWeight=600,
                color="#657891",
                dy=18
            ).encode(text="v:N")

            donut = (
                alt.layer(arcs, center_value, center_label)
                .properties(height=320)
                .configure_view(stroke=None)
            )

            st.altair_chart(donut, width="stretch")

        with chart_right:

            case_ids = sorted(
                {a["case_id"] for a in actions},
                key=lambda x: (0, int(x)) if str(x).isdigit() else (1, str(x))
            )

            st.html(f"""
<div class="at-chart-head at-chart-gold">
<div>
<div class="at-chart-kicker">Scope Workload</div>
<div class="at-chart-title">Actions by Decision Scope</div>
<div class="at-chart-sub">Number and status of approved actions for each decision scope.</div>
</div>
<span class="at-chart-pill">{len(case_ids)} scope(s)</span>
</div>
""")

            bar_rows = []

            for cid in case_ids:
                case_actions = [a for a in actions if a["case_id"] == cid]
                start = 0
                for s in statuses:
                    n = sum(1 for a in case_actions if at_norm_status(a) == s)
                    if n > 0:
                        bar_rows.append({
                            "Case": str(cid),
                            "Status": legend_labels[s],
                            "Count": n,
                            "Start": start,
                            "End": start + n,
                            "Mid": start + n / 2
                        })
                        start += n

            bar_df = pd.DataFrame(bar_rows)
            case_order = [str(cid) for cid in case_ids]
            max_count = int(bar_df["End"].max())

            bars = alt.Chart(bar_df).mark_bar(
                cornerRadius=8,
                size=40,
                stroke="#FFFFFF",
                strokeWidth=2
            ).encode(
                x=alt.X(
                    "Start:Q",
                    title="Number of Actions",
                    scale=alt.Scale(domain=[0, max_count]),
                    axis=alt.Axis(
                        tickMinStep=1,
                        format="d",
                        grid=True,
                        gridColor="#E6EDF7",
                        labelColor="#657891",
                        titleColor="#29466B",
                        domain=False
                    )
                ),
                x2="End:Q",
                y=alt.Y(
                    "Case:N",
                    title=None,
                    sort=case_order,
                    axis=alt.Axis(
                        labelFontSize=13,
                        labelFontWeight="bold",
                        labelColor="#152B4A",
                        labelLimit=280,
                        ticks=False,
                        domain=False,
                        labelPadding=10
                    )
                ),
                color=alt.Color(
                    "Status:N",
                    scale=alt.Scale(domain=status_domain, range=status_range),
                    legend=alt.Legend(
                        title=None,
                        orient="bottom",
                        columns=2,
                        labelFontSize=13,
                        labelColor="#29466B",
                        symbolType="circle",
                        symbolSize=140
                    )
                ),
                tooltip=[
                    "Case:N",
                    "Status:N",
                    alt.Tooltip("Count:Q", format=".0f")
                ]
            )

            bar_labels = alt.Chart(bar_df).mark_text(
                color="#FFFFFF",
                fontSize=14,
                fontWeight=800
            ).encode(
                x="Mid:Q",
                y=alt.Y("Case:N", sort=case_order),
                text="Count:Q"
            )

            case_chart = (
                alt.layer(bars, bar_labels)
                .properties(height=max(320, len(case_order) * 80))
                .configure_view(stroke=None)
            )

            st.altair_chart(case_chart, width="stretch")
        # ----------------------------------------------------
        # DYNAMIC MANAGEMENT INSIGHT
        # ----------------------------------------------------

        if blocked_count > 0:

            insight = (
                f"{blocked_count} action(s) are currently "
                f"marked as blocked and may require "
                f"management review."
            )

        elif pending_count > 0:

            insight = (
                f"{pending_count} action(s) remain pending. "
                f"Review assigned owners and due dates "
                f"to support timely follow-up."
            )

        elif progress_count > 0:

            insight = (
                f"{progress_count} action(s) are in progress. "
                f"Continue monitoring their status "
                f"and recorded completion."
            )

        else:

            insight = (
                "All recorded actions are marked as completed. "
                "Review their follow-up evidence in "
                "Outcome Monitoring."
            )

        st.markdown(
            f"""
            <div class="at-insight">
                <strong>Management Insight</strong>
                <div style="margin-top:7px;">
                    {html_escape(insight)}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )
        today = date.today()

        def at_parse(value):
            parsed = pd.to_datetime(value, errors="coerce")
            return None if pd.isna(parsed) else parsed.date()

        open_actions = [
            a for a in actions
            if str(a.get("status") or "").upper() != "COMPLETED"
        ]

        overdue_n = sum(
            1 for a in open_actions
            if at_parse(a.get("due_date")) and at_parse(a.get("due_date")) < today
        )

        soon_n = sum(
            1 for a in open_actions
            if at_parse(a.get("due_date"))
            and 0 <= (at_parse(a.get("due_date")) - today).days <= 7
        )

        no_date_n = sum(
            1 for a in open_actions
            if not at_parse(a.get("due_date"))
        )

        stale_n = sum(
            1 for a in open_actions
            if at_parse(a.get("updated_at"))
            and (today - at_parse(a.get("updated_at"))).days > 7
        )

        attention_items = [
            ("Overdue", overdue_n, "Past due and not completed", "#C63C55", "#FFF0F3"),
            ("Due in 7 Days", soon_n, "Upcoming deadlines", "#A76A00", "#FFF8E6"),
            ("No Due Date", no_date_n, "Open actions without a deadline", "#2457A7", "#EEF4FF"),
            ("Not Updated 7+ Days", stale_n, "May need a follow-up", "#7650BA", "#F4EFFF")
        ]

        attention_cards = "".join(
            f'<div class="at-attn {"at-attn-zero" if n == 0 else ""}" '
            f'style="--c:{c};--b:{b};">'
            f'<div class="at-attn-num">{n}</div>'
            f'<div class="at-attn-label">{label}</div>'
            f'<div class="at-attn-note">{note_text}</div>'
            f'</div>'
            for label, n, note_text, c, b in attention_items
        )

        st.html(
            f'<div class="at-attn-wrap">'
            f'<div class="at-attn-head"><span class="at-attn-dot"></span>Smart Attention Panel</div>'
            f'<div class="at-attn-grid">{attention_cards}</div>'
            f'</div>'
        )
    # --------------------------------------------------------
    # AGENT WORK (approved analysis tasks the agent does itself)
    # --------------------------------------------------------

    execution_ui.render_agent_work(st, store, signed_in_reviewer(store))

    # --------------------------------------------------------
    # ACTION REGISTER
    # --------------------------------------------------------

    st.markdown("""
    <div class="at-section-eyebrow">
        ACTION REGISTER
    </div>

    <div class="at-section-title">
        Recorded Action Portfolio
    </div>

    <div class="at-section-description">
        Review action assignments, progress,
        deadlines, and responsible owners.
    </div>
    """, unsafe_allow_html=True)

    if not actions:

        st.info(
            "No approved actions yet. Approve or modify "
            "an agent-proposed action in Decision Case "
            "to start tracking it here."
        )

    else:

        # ----------------------------------------------------
        # FORMATTING HELPERS
        # ----------------------------------------------------

        def at_format_date(value):

            if not value:
                return "Not set"

            parsed = pd.to_datetime(
                value,
                errors="coerce"
            )

            if pd.isna(parsed):
                return "Not set"

            return parsed.strftime("%d %b %Y")

        def at_status_badge(value):

            value = str(
                value or ""
            ).upper()

            styles = {
                "PENDING": "pending",
                "IN_PROGRESS": "progress",
                "COMPLETED": "completed",
                "BLOCKED": "blocked"
            }

            style = styles.get(
                value,
                "other"
            )

            label = status_labels.get(
                value,
                value.replace("_", " ").title()
            )

            return (
                f'<span class="at-status at-status-{style}">'
                f'{html_escape(label)}'
                f'</span>'
            )

        # ----------------------------------------------------
        # ACTION TABLE
        # ----------------------------------------------------

        table_rows = ""

        for a in actions:

            action_id = html_escape(
                str(a.get("id", ""))
            )

            case_id = html_escape(
                str(a.get("case_id", ""))
            )

            action_text = html_escape(
                str(a.get("action_text") or "")
            )

            owner_text = html_escape(
                str(a.get("owner") or "Unassigned")
            )

            due_text = html_escape(
                at_format_date(a.get("due_date"))
            )

            status_badge = at_status_badge(
                a.get("status")
            )

            table_rows += f"""
            <tr>
                <td>
                    <span class="at-id">#{action_id}</span>
                </td>

                <td>
                    <strong>{case_id}</strong>
                </td>

                <td class="at-action-text">
                    {action_text}
                </td>

                <td>
                    {status_badge}
                </td>

                <td>
                    {owner_text}
                </td>

                <td>
                    {due_text}
                </td>
            </tr>
            """

        table_html = f"""
<div class="at-table-wrap">
<table class="at-table">
<thead>
<tr>
<th>Action ID</th>
<th>Scope</th>
<th>Action Description</th>
<th>Status</th>
<th>Owner</th>
<th>Due Date</th>
</tr>
</thead>
<tbody>
{table_rows}
</tbody>
</table>
</div>
"""
        table_html = "\n".join(line.strip() for line in table_html.splitlines() if line.strip())
        st.markdown(table_html, unsafe_allow_html=True)
        # Keep the original interactive table available.
        with st.expander("View sortable action records"):

            display_df = pd.DataFrame(actions)

            display_columns = [
                "id",
                "case_id",
                "action_text",
                "status",
                "owner",
                "due_date",
                "updated_at"
            ]

            display_columns = [
                c for c in display_columns
                if c in display_df.columns
            ]

            st.dataframe(
                display_df[display_columns],
                width="stretch",
                hide_index=True
            )

        with at_control_box:
            # ----------------------------------------------------
            # ACTION UPDATE CENTER
            # ----------------------------------------------------

            st.markdown("""
            <div style="height:30px;"></div>

            <div class="at-section-eyebrow">
                ACTION CONTROL CENTER
            </div>

            <div class="at-section-title">
                Manage & Update Actions
            </div>

            <div class="at-section-description">
                Select an action to update its workflow status,
                responsible owner, due date, or implementation notes.
            </div>

            <div class="at-form-heading">
                Action Management Workspace
                <span style="
                    float:right;
                    font-size:12px;
                    color:#5378AC;
                ">
                    Record &amp; Update
                </span>
            </div>
            """, unsafe_allow_html=True)

            # An action opened from the Decision Case page is selected, whatever was filtered before.
            opened = st.session_state.pop("at_open_action", None)
            if opened in {a["id"] for a in actions}:
                clear_filters("at")
                st.session_state["at_selected_action"] = opened

            mapping = {a["id"]: a for a in filter_records("at", [
                {**a, "carried_out_by": "Person" if execution_ui.who_does_it(store.get_action(a["id"])) == execution_ui.WHO_PERSON
                 else "Agent"} for a in actions
            ], [
                ("status", "Status", lambda v: status_labels.get(v, v)),
                ("risk_level", "Risk Level", str.title),
                ("borough", "Borough", str.title),
                ("agency", "Agency", str),
                ("complaint_type", "Complaint Type", str.title),
                ("carried_out_by", "Carried Out By", str),
                ("owner", "Owner", str),
            ], "id", "at_selected_action")}

            if not mapping:
                st.info("No action to show. Change the filters or view superseded decisions.")
                if st.session_state.get("at_flash"):
                    st.success(st.session_state.pop("at_flash"))
                st.stop()

            if st.session_state.get("at_selected_action") not in mapping:
                st.session_state.pop("at_selected_action", None)

            selected_id = st.selectbox(
                "Select Action to Update",
                list(mapping),
                format_func=lambda i: (
                    f"{mapping[i]['final_title'][:75]} · "
                    f"{mapping[i]['scope_label']} · "
                    f"{status_labels.get(mapping[i]['status'], mapping[i]['status'])}"
                    + (" · superseded" if mapping[i].get("superseded_by_phase5_run") else "")
                ),
                key="at_selected_action"
            )

            selected = mapping[selected_id]

            selected_status = str(selected.get("status") or "PENDING").upper()

            allowed = list(TRANSITIONS.get(selected_status, ()))

            last_event = next(
                (e for e in reversed(store.status_history(selected_id)) if e.get("note")),
                None
            )

            st.html(
                f'<div class="at-insight"><strong>{html_escape(selected["final_title"])}</strong>'
                f'<div style="margin-top:7px;">{html_escape(selected.get("final_description") or "")}</div>'
                f'<div style="margin-top:7px;"><strong>Success measure:</strong> '
                f'{html_escape(selected.get("success_measure") or "—")}</div>'
                f'<div style="margin-top:7px;"><strong>Approved by:</strong> '
                f'{html_escape(selected.get("last_reviewed_by") or "—")} · '
                f'<strong>Current status:</strong> {html_escape(status_labels.get(selected_status, selected_status))}'
                f' · <strong>Who does it:</strong> {html_escape(execution_ui.who_does_it(store.get_action(selected_id)))}'
                + (
                    f' · <strong>Latest note:</strong> {html_escape(last_event["note"])}'
                    if last_event else ""
                )
                + '</div></div>'
            )

            if execution_ui.has_result(store, store.get_action(selected_id)):
                if st.button("View result in Outcome Monitoring →", key=f"at_view_result_{selected_id}"):
                    ip.go(st, "Outcome Monitoring", {"om_action": selected_id})

            reviewer = pick_reviewer(store, "at_reviewer")

            if not allowed:

                st.info(
                    f"{status_labels.get(selected_status, selected_status)} "
                    "is a final status; this action can no longer change."
                )

            elif reviewer is None or reviewer["role"] == "viewer":

                st.info(
                    "An operational, tactical or strategic manager can "
                    "update progress. Viewers have read-only access."
                )

            else:

                saved_due = (
                    date.fromisoformat(str(selected["due_date"])[:10])
                    if selected.get("due_date") else None
                )

                with st.form(
                    key=f"at_update_form_{selected_id}",
                    clear_on_submit=False
                ):

                    col1, col2 = st.columns(2)

                    with col1:

                        status = st.selectbox(
                            "Move to",
                            allowed,
                            format_func=lambda s: status_labels[s],
                            key=f"at_status_{selected_id}"
                        )

                    with col2:

                        owner_list = owner_choices(store, selected.get("owner"))
                        owner = st.selectbox(
                            "Responsible Owner",
                            owner_list,
                            index=owner_list.index(selected["owner"]) if selected.get("owner") else 0,
                            key=f"at_owner_{selected_id}",
                            help="The owner and both strategic managers receive an email about every update."
                        )

                    col3, col4 = st.columns(2)

                    with col3:

                        due = st.date_input(
                            "Target Due Date",
                            value=saved_due,
                            key=f"at_due_{selected_id}"
                        )

                    with col4:

                        st.markdown("**Decision Scope**")
                        st.markdown(selected["scope_label"])

                    note = st.text_area(
                        "Implementation Notes (required for Completed, Blocked or Cancelled)",
                        height=125,
                        placeholder=(
                            "Document progress, blockers, completion "
                            "evidence or follow-up observations."
                        ),
                        key=f"at_note_{selected_id}"
                    )

                    st.caption(
                        "Every update is recorded in the action's audit trail "
                        "in the shared CitySignal tracking database."
                    )

                    submitted = st.form_submit_button(
                        "Save Action Update",
                        type="primary",
                        width="content"
                    )

                if submitted:

                    if status in NOTE_REQUIRED and not note.strip():

                        st.error(
                            f"A note is required when moving an action to "
                            f"{status_labels[status]}."
                        )

                    else:

                        try:
                            store.update_status(
                                selected_id,
                                status,
                                reviewer["name"],
                                note,
                                None if owner == NO_OWNER else owner,
                                due
                            )
                        except ReviewError as error:
                            st.error(f"Not saved: {error}")
                        else:
                            send_emails_now()
                            st.session_state["at_flash"] = (
                                f"Progress updated to {status_labels[status]}."
                            )
                            st.rerun()

            flash_text = st.session_state.pop("at_flash", None)

            if flash_text:
                st.success(flash_text)


    # --------------------------------------------------------
    # GOVERNANCE FOOTNOTE
    # --------------------------------------------------------

    st.markdown("""
    <div class="at-footnote">
        <strong>Governance note:</strong>
        This page tracks actions and statuses recorded
        within CitySignal. A completed status does not,
        by itself, verify that a real-world government
        intervention has taken place.
    </div>
    """, unsafe_allow_html=True)

# ============================================================
# PAGE 5 - OUTCOME MONITORING
# ============================================================

elif page == "Outcome Monitoring":

    from html import escape as _om_escape
    import altair as alt

    st.markdown("""
    <style>

    .om-hero {
        position: relative;
        overflow: hidden;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 30px;
        background: linear-gradient(115deg, #10324A 0%, #17506B 55%, #1F7A86 100%);
        border-radius: 22px;
        padding: 36px 40px;
        margin-bottom: 26px;
        border-left: 5px solid #F3C968;
        box-shadow: 0 12px 28px rgba(16,50,74,0.14);
    }

    .om-hero::after {
        content: "";
        position: absolute;
        width: 280px;
        height: 280px;
        border-radius: 50%;
        border: 1px solid rgba(255,255,255,0.12);
        right: -80px;
        top: -130px;
        box-shadow: 0 0 0 44px rgba(255,255,255,0.035), 0 0 0 92px rgba(255,255,255,0.025);
        pointer-events: none;
    }

    .om-hero-main {
        position: relative;
        z-index: 1;
        max-width: 760px;
    }

    .om-eyebrow {
        color: #F3C968;
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 2px;
        text-transform: uppercase;
        margin-bottom: 14px;
    }

    .om-hero-title {
        color: #FFFFFF;
        font-size: clamp(28px, 3vw, 40px);
        font-weight: 800;
        line-height: 1.2;
        margin-bottom: 14px;
    }

    .om-hero-text {
        color: #DDF0F2;
        font-size: 15px;
        line-height: 1.75;
        margin: 0;
    }

    .om-hero-tags {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 22px;
    }

    .om-hero-tag {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 8px 13px;
        border: 1px solid rgba(255,255,255,0.19);
        border-radius: 30px;
        background: rgba(255,255,255,0.10);
        color: #F3F7FF;
        font-size: 12px;
        font-weight: 700;
    }

    .om-tag-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #F3C968;
    }

    .om-hero-side {
        position: relative;
        z-index: 1;
        min-width: 260px;
        background: rgba(255,255,255,0.08);
        border: 1px solid rgba(255,255,255,0.18);
        border-radius: 16px;
        padding: 18px 20px;
    }

    .om-snap-title {
        display: flex;
        align-items: center;
        gap: 8px;
        color: #F3C968;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }

    .om-live-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #3FD3A5;
        animation: om-pulse-green 1.8s infinite;
    }

    .om-snap-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 14px;
        padding: 9px 0;
    }

    .om-snap-row + .om-snap-row {
        border-top: 1px solid rgba(255,255,255,0.12);
    }

    .om-snap-label {
        color: #D3E9EC;
        font-size: 13px;
    }

    .om-snap-num {
        color: #FFFFFF;
        font-weight: 800;
        font-size: 20px;
    }

    @keyframes om-pulse-green {
        0% { box-shadow: 0 0 0 0 rgba(63,211,165,0.6); }
        70% { box-shadow: 0 0 0 9px rgba(63,211,165,0); }
        100% { box-shadow: 0 0 0 0 rgba(63,211,165,0); }
    }

    @keyframes om-pulse-amber {
        0% { box-shadow: 0 0 0 0 rgba(230,180,69,0.55); }
        70% { box-shadow: 0 0 0 10px rgba(230,180,69,0); }
        100% { box-shadow: 0 0 0 0 rgba(230,180,69,0); }
    }

    .om-section {
        margin: 30px 0 14px;
    }

    .om-section-kicker {
        color: #B58A2F;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 7px;
    }

    .om-section-title {
        color: #142B4B;
        font-size: 24px;
        font-weight: 800;
        margin-bottom: 6px;
    }

    .om-section-sub {
        color: #687D99;
        font-size: 14px;
        line-height: 1.7;
        margin: 0;
    }

    .om-case-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
        flex-wrap: wrap;
        margin: 22px 0 14px;
    }

    .om-case-title {
        color: #142B4B;
        font-size: 24px;
        font-weight: 800;
        line-height: 1.35;
    }

    .om-pill {
        display: inline-block;
        padding: 7px 14px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 0.4px;
        text-transform: uppercase;
        white-space: nowrap;
    }

    .om-path-wrap {
        background: #FFFFFF;
        border: 1px solid #DCE6F3;
        border-radius: 18px;
        padding: 18px 22px 16px;
        box-shadow: 0 6px 20px rgba(21,43,74,0.045);
    }

    .om-path-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        color: #152B4A;
        font-weight: 800;
        font-size: 15px;
        margin-bottom: 16px;
    }

    .om-path-pill {
        background: #E2F4F2;
        color: #11746B;
        font-size: 12px;
        padding: 6px 12px;
        border-radius: 100px;
    }

    .om-path {
        display: flex;
        align-items: center;
    }

    .om-step {
        text-align: center;
        min-width: 105px;
    }

    .om-step-dot {
        width: 38px;
        height: 38px;
        border-radius: 50%;
        margin: 0 auto 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 14px;
    }

    .om-step-label {
        font-size: 12px;
        font-weight: 750;
        color: #526984;
    }

    .om-step-done .om-step-dot { background: #15977A; color: #FFFFFF; }
    .om-step-done .om-step-label { color: #15785D; }
    .om-step-current .om-step-dot {
        background: #FFF0CF;
        color: #A76A00;
        border: 2px solid #E6B445;
        animation: om-pulse-amber 1.8s infinite;
    }
    .om-step-current .om-step-label { color: #A76A00; }
    .om-step-todo .om-step-dot { background: #EEF2F8; color: #8A9BB2; }

    .om-step-line {
        flex: 1;
        height: 3px;
        background: #E3EAF4;
        border-radius: 3px;
        margin: 0 4px 24px;
    }

    .om-line-done {
        background: #15977A;
    }

    .om-kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
        margin: 18px 0 6px;
    }

    .om-kpi {
        background: linear-gradient(150deg, #FFFFFF 0%, var(--b) 140%);
        border: 1px solid #DFE8F4;
        border-top: 4px solid var(--a);
        border-radius: 16px;
        padding: 20px;
        box-shadow: 0 5px 16px rgba(21,43,74,0.04);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    .om-kpi:hover {
        transform: translateY(-4px);
        box-shadow: 0 14px 28px rgba(21,43,74,0.10);
    }

    .om-kpi-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
    }

    .om-kpi-label {
        color: #6B7E99;
        font-size: 13px;
        font-weight: 700;
    }

    .om-kpi-icon {
        width: 32px;
        height: 32px;
        border-radius: 10px;
        background: var(--b);
        color: var(--a);
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
    }

    .om-kpi-value {
        color: var(--a);
        font-size: 30px;
        font-weight: 800;
        margin-top: 12px;
        line-height: 1.15;
    }

    .om-kpi-note {
        color: #7A8CA5;
        font-size: 12px;
        margin-top: 6px;
    }

    .om-progress {
        background: linear-gradient(110deg, #FFFFFF, #EEF8F6);
        border: 1px solid #D6EAE6;
        border-radius: 16px;
        padding: 18px 22px;
        margin: 14px 0 6px;
    }

    .om-progress-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        color: #152B4A;
        font-weight: 800;
        font-size: 14px;
        margin-bottom: 12px;
    }

    .om-progress-value {
        color: #15977A;
        font-size: 19px;
    }

    .om-track {
        height: 12px;
        background: #E3EAF4;
        border-radius: 100px;
        overflow: hidden;
    }

    .om-fill {
        height: 100%;
        background: linear-gradient(90deg, #2EAB8D, #15977A);
        border-radius: 100px;
    }

    .om-progress-caption {
        font-size: 12px;
        color: #6B7E99;
        margin-top: 10px;
    }

    .om-verdict {
        display: flex;
        align-items: center;
        gap: 18px;
        background: var(--b);
        border: 1px solid var(--bd);
        border-left: 5px solid var(--c);
        border-radius: 16px;
        padding: 20px 24px;
        margin-bottom: 16px;
    }

    .om-verdict-icon {
        width: 52px;
        height: 52px;
        min-width: 52px;
        border-radius: 15px;
        background: var(--c);
        color: #FFFFFF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 24px;
        font-weight: 800;
    }

    .om-verdict-label {
        color: #6B7E99;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.2px;
        text-transform: uppercase;
    }

    .om-verdict-title {
        color: var(--c);
        font-size: 22px;
        font-weight: 800;
        margin: 2px 0 4px;
    }

    .om-verdict-text {
        color: #3E5470;
        font-size: 13px;
        line-height: 1.6;
    }

    .om-score-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
    }

    .om-score {
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-top: 4px solid var(--a);
        border-radius: 16px;
        padding: 18px;
        box-shadow: 0 5px 16px rgba(21,43,74,0.04);
    }

    .om-score-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
    }

    .om-score-name {
        color: #152B4A;
        font-size: 14px;
        font-weight: 800;
    }

    .om-score-goal {
        color: #7A8CA5;
        font-size: 11px;
        font-weight: 700;
    }

    .om-score-values {
        display: flex;
        align-items: baseline;
        gap: 8px;
        margin: 14px 0 6px;
        flex-wrap: wrap;
    }

    .om-score-base {
        color: #8A9BB2;
        font-size: 15px;
        font-weight: 700;
    }

    .om-score-arrow {
        color: #B0BDCF;
        font-weight: 800;
    }

    .om-score-last {
        color: #152B4A;
        font-size: 24px;
        font-weight: 800;
    }

    .om-score-unit {
        color: #7A8CA5;
        font-size: 12px;
        font-weight: 700;
    }

    .om-score-change {
        color: #526984;
        font-size: 12px;
        font-weight: 700;
        margin-bottom: 10px;
    }

    .om-chip {
        display: inline-block;
        padding: 5px 11px;
        border-radius: 100px;
        font-size: 11px;
        font-weight: 800;
        background: var(--b);
        color: var(--c);
    }

    [data-testid="stColumn"]:has(.om-chart-head),
    [data-testid="column"]:has(.om-chart-head) {
        background: linear-gradient(165deg, #FFFFFF 0%, #F1F9F8 100%);
        border: 1px solid #DCE6F3;
        border-top: 4px solid #1F7A86;
        border-radius: 20px;
        padding: 22px 22px 14px;
        box-shadow: 0 12px 30px rgba(21,43,74,0.06);
    }

    .om-chart-head {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        margin-bottom: 8px;
    }

    .om-chart-kicker {
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 1.4px;
        color: #B58A2F;
        text-transform: uppercase;
        margin-bottom: 6px;
    }

    .om-chart-title {
        font-size: 19px;
        font-weight: 800;
        color: #152B4A;
    }

    .om-chart-sub {
        font-size: 13px;
        color: #657891;
        margin-top: 4px;
    }

    .om-chart-pill {
        background: #E2F4F2;
        color: #11746B;
        font-size: 12px;
        font-weight: 800;
        padding: 7px 13px;
        border-radius: 100px;
        white-space: nowrap;
    }

    .om-empty {
        display: flex;
        align-items: center;
        gap: 16px;
        background: linear-gradient(110deg, #EEF8F6, #FFF9EC);
        border: 1px dashed #B9DDD7;
        border-radius: 16px;
        padding: 20px 24px;
        margin: 6px 0 10px;
    }

    .om-empty-icon {
        width: 46px;
        height: 46px;
        min-width: 46px;
        border-radius: 14px;
        background: #10324A;
        color: #F3C968;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 20px;
        font-weight: 800;
    }

    .om-empty-title {
        color: #152B4A;
        font-weight: 800;
        font-size: 15px;
    }

    .om-empty-text {
        color: #526984;
        font-size: 13px;
        margin-top: 3px;
        line-height: 1.6;
    }

    .om-timeline {
        position: relative;
        padding-left: 28px;
        margin-top: 8px;
    }

    .om-timeline::before {
        content: "";
        position: absolute;
        left: 9px;
        top: 6px;
        bottom: 6px;
        width: 3px;
        background: linear-gradient(180deg, #1F7A86, #DCE6F3);
        border-radius: 3px;
    }

    .om-tl-item {
        position: relative;
        background: #FFFFFF;
        border: 1px solid #DFE8F4;
        border-radius: 14px;
        padding: 16px 19px;
        margin-bottom: 12px;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    .om-tl-item:hover {
        transform: translateX(4px);
        box-shadow: 0 8px 20px rgba(21,43,74,0.07);
    }

    .om-tl-item::before {
        content: "";
        position: absolute;
        left: -25px;
        top: 20px;
        width: 13px;
        height: 13px;
        border-radius: 50%;
        background: #FFFFFF;
        border: 3px solid #1F7A86;
    }

    .om-tl-latest::before {
        background: #1F7A86;
    }

    .om-tl-head {
        display: flex;
        align-items: center;
        gap: 10px;
        flex-wrap: wrap;
        margin-bottom: 8px;
    }

    .om-tl-date {
        background: #E2F4F2;
        color: #11746B;
        font-size: 12px;
        font-weight: 800;
        padding: 5px 11px;
        border-radius: 9px;
    }

    .om-tl-num {
        color: #7A8CA5;
        font-size: 12px;
        font-weight: 700;
    }

    .om-tl-badge {
        background: #152B4A;
        color: #F3C968;
        font-size: 11px;
        font-weight: 800;
        padding: 4px 10px;
        border-radius: 100px;
    }

    .om-tl-note {
        color: #233C60;
        font-size: 14px;
        line-height: 1.7;
        overflow-wrap: anywhere;
    }

    .om-tl-kpis {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 10px;
    }

    .om-tl-kpi {
        background: #F3F6FB;
        border: 1px solid #E1E8F2;
        color: #29466B;
        font-size: 12px;
        font-weight: 700;
        padding: 5px 10px;
        border-radius: 9px;
    }

    .om-tip {
        background: linear-gradient(100deg, #EDF4FF, #FFF9ED);
        border: 1px solid #DDE8F6;
        border-left: 4px solid #F3C968;
        border-radius: 13px;
        padding: 15px 19px;
        color: #365777;
        font-size: 13px;
        line-height: 1.7;
        margin: 8px 0 16px;
    }

    .om-notice {
        background: #FFF9EA;
        border: 1px solid #F3E0A8;
        border-radius: 12px;
        padding: 14px 18px;
        color: #665321;
        font-size: 13px;
        line-height: 1.7;
        margin: 12px 0 6px;
    }

    [data-testid="stForm"] {
        background: linear-gradient(160deg, #FFFFFF 0%, #F2FAF9 60%, #FFF9EC 100%);
        border: 1px solid #DCE6F3 !important;
        border-top: 4px solid #F3C968 !important;
        border-radius: 20px !important;
        padding: 28px 30px !important;
        box-shadow: 0 14px 34px rgba(21,43,74,0.07);
    }

    [data-testid="stForm"] [data-testid="stWidgetLabel"] p {
        color: #29466B;
        font-weight: 750;
        font-size: 13px;
    }

    [data-testid="stForm"] div[data-baseweb="input"],
    [data-testid="stForm"] div[data-baseweb="textarea"] {
        background: #FFFFFF !important;
        border: 1.5px solid #D5E2F3 !important;
        border-radius: 12px !important;
    }

    [data-testid="stForm"] input,
    [data-testid="stForm"] textarea {
        background: transparent !important;
    }

    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
        background: linear-gradient(90deg, #17506B, #1F7A86) !important;
        border: none !important;
        color: #FFFFFF !important;
        border-radius: 12px !important;
        padding: 12px 28px !important;
        font-weight: 750 !important;
        box-shadow: 0 8px 20px rgba(31,122,134,0.28);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }

    [data-testid="stForm"] [data-testid="stFormSubmitButton"] button:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 26px rgba(31,122,134,0.36);
        color: #FFFFFF !important;
    }

    .om-footnote {
        color: #778AA5;
        font-size: 12px;
        line-height: 1.7;
        margin-top: 18px;
    }

    @media (max-width: 900px) {
        .om-hero {
            flex-direction: column;
            align-items: stretch;
            padding: 27px 23px;
        }

        .om-kpi-grid,
        .om-score-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }

    </style>
    """, unsafe_allow_html=True)

    om_metrics = [
        ("request_volume", "Request Volume", "requests", "down", "#2457A7"),
        ("resolution_hours", "Resolution Time", "hours", "down", "#E6B445"),
        ("satisfaction_rate", "Satisfaction", "%", "up", "#15977A"),
        ("unresolved_rate", "Unresolved Rate", "%", "down", "#D45669")
    ]

    om_status_display = {
        "PENDING_AGENT": "Awaiting Analysis",
        "APPROVED": "Approved",
        "APPROVED_MODIFIED": "Approved (Modified)",
        "REJECTED": "Rejected",
        "CLOSED": "Closed"
    }

    def om_num(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return None if pd.isna(number) else number

    def om_fmt(value, unit):
        if value is None:
            return "—"
        if unit == "requests":
            return f"{int(round(value)):,}"
        return f"{value:,.1f}"

    def om_date_text(value):
        parsed = pd.to_datetime(value, errors="coerce")
        return parsed.strftime("%d %b %Y") if pd.notna(parsed) else "—"

    all_outcomes = fetch_all("SELECT case_id FROM outcomes")
    evaluated_ids = {o["case_id"] for o in all_outcomes}

    approved_ids = {
        c["id"] for c in cases
        if str(c.get("manager_decision") or "").upper() in ("APPROVE", "MODIFY")
    }

    st.html(f"""
<div class="om-hero">
<div class="om-hero-main">
<div class="om-eyebrow">CitySignal | Stage 5 · Evaluate</div>
<div class="om-hero-title">Outcome Monitoring &amp; Impact Review</div>
<p class="om-hero-text">
Record follow-up evidence after an approved decision, compare service
indicators against their baseline, and judge whether the intervention
is improving the service. This is the final, accountability-closing step
of the CitySignal workflow.
</p>
<div class="om-hero-tags">
<span class="om-hero-tag"><span class="om-tag-dot"></span>Follow-up Evidence</span>
<span class="om-hero-tag"><span class="om-tag-dot"></span>Baseline Comparison</span>
<span class="om-hero-tag"><span class="om-tag-dot"></span>Impact Verdict</span>
</div>
</div>
<div class="om-hero-side">
<div class="om-snap-title"><span class="om-live-dot"></span>Evaluation Status</div>
<div class="om-snap-row"><span class="om-snap-label">Follow-ups logged</span><span class="om-snap-num">{len(all_outcomes)}</span></div>
<div class="om-snap-row"><span class="om-snap-label">Cases evaluated</span><span class="om-snap-num">{len(evaluated_ids)}</span></div>
<div class="om-snap-row"><span class="om-snap-label">Approved, not yet evaluated</span><span class="om-snap-num">{len(approved_ids - evaluated_ids)}</span></div>
</div>
</div>
""")

    execution_ui.render_agent_results(st, action_store(), selected=st.session_state.get("om_action"))

    st.html("""
<div class="om-section">
<div class="om-section-kicker">Case Selection</div>
<div class="om-section-title">Select a Case to Evaluate</div>
<p class="om-section-sub">
Choose a case to review its follow-up history and measure the
impact of the approved actions.
</p>
</div>
""")

    case = select_case()

    if case:

        case_id = int(case["id"])
        decision = str(case.get("manager_decision") or "").upper()
        status_value = str(case.get("status") or "").upper()

        outcomes = fetch_all(
            "SELECT * FROM outcomes WHERE case_id=? ORDER BY review_date, id",
            (case_id,)
        )

        case_actions = fetch_all(
            "SELECT status FROM demo_actions WHERE case_id=?",
            (case_id,)
        )

        total_a = len(case_actions)
        done_a = sum(
            1 for a in case_actions
            if str(a.get("status") or "").upper() == "COMPLETED"
        )
        done_pct = done_a / total_a * 100 if total_a else 0

        kpi_outcomes = [
            o for o in outcomes
            if any(om_num(o.get(m[0])) is not None for m in om_metrics)
        ]

        if decision:
            decided_at = pd.to_datetime(case.get("updated_at"), errors="coerce")
            days_since = (
                max(int((pd.Timestamp(datetime.utcnow()) - decided_at).days), 0)
                if pd.notna(decided_at)
                else None
            )
        else:
            days_since = None

        st.html(f"""
<div class="om-case-head">
<div class="om-case-title">Case #{case_id} · {_om_escape(str(case.get("title") or case.get("service") or ""))}</div>
<span class="om-pill" style="background:#E2F4F2;color:#11746B;">{_om_escape(om_status_display.get(status_value, status_value.replace("_", " ").title()))}</span>
</div>
""")

        # Manager controls first: recording a follow-up sits under the case header.
        om_followup_box = st.container()

        stages = [
            ("Decision Approved", decision in ("APPROVE", "MODIFY")),
            ("Actions Assigned", total_a > 0),
            ("Actions Completed", total_a > 0 and done_a == total_a),
            ("Follow-up Logged", len(outcomes) > 0),
            ("KPI Evaluation", len(kpi_outcomes) >= 2)
        ]

        current_index = next(
            (i for i, (_, done) in enumerate(stages) if not done),
            None
        )

        path_html = ""

        for i, (stage_name, done) in enumerate(stages):

            if i > 0:
                line_class = "om-line-done" if done and stages[i - 1][1] else ""
                path_html += f'<div class="om-step-line {line_class}"></div>'

            if done:
                step_class, dot = "om-step-done", "✓"
            elif i == current_index:
                step_class, dot = "om-step-current", str(i + 1)
            else:
                step_class, dot = "om-step-todo", str(i + 1)

            path_html += (
                f'<div class="om-step {step_class}">'
                f'<div class="om-step-dot">{dot}</div>'
                f'<div class="om-step-label">{stage_name}</div>'
                f'</div>'
            )

        done_steps = sum(1 for _, done in stages if done)

        st.html(
            '<div class="om-path-wrap">'
            '<div class="om-path-head"><span>Evaluation Journey</span>'
            f'<span class="om-path-pill">{done_steps} of 5 stages complete</span></div>'
            f'<div class="om-path">{path_html}</div>'
            '</div>'
        )

        if decision == "REJECT":
            st.html(
                '<div class="om-notice"><strong>Note:</strong> the recommendation for this case '
                'was rejected, so no actions were created. You can still log follow-up '
                'observations to keep monitoring the service.</div>'
            )
        elif not decision:
            st.html(
                '<div class="om-notice"><strong>Note:</strong> no manager decision has been '
                'recorded for this case yet. Outcome evaluation is most meaningful after '
                'a decision is approved in Decision Case.</div>'
            )

        if days_since is None:
            days_text, days_note = "—", "No decision recorded"
        else:
            days_text = str(days_since)
            days_note = f"day{'s' if days_since != 1 else ''} since the decision"

        latest_review = om_date_text(outcomes[-1]["review_date"]) if outcomes else "—"

        om_kpis = [
            ("Follow-ups Logged", str(len(outcomes)), f"{len(kpi_outcomes)} with KPI values", "◷", "#1F7A86", "#E2F4F2"),
            ("Actions Completed", f"{done_a}/{total_a}", f"{done_pct:.0f}% of assigned actions", "✓", "#15977A", "#DFF5ED"),
            ("Since Decision", days_text, days_note, "◆", "#8668CF", "#F1EAFF"),
            ("Latest Review", latest_review, "Most recent follow-up", "▣", "#2457A7", "#E8F0FF")
        ]

        kpi_html = "".join(
            f'<div class="om-kpi" style="--a:{a};--b:{b};">'
            f'<div class="om-kpi-top"><span class="om-kpi-label">{label}</span>'
            f'<span class="om-kpi-icon">{icon}</span></div>'
            f'<div class="om-kpi-value">{_om_escape(value)}</div>'
            f'<div class="om-kpi-note">{_om_escape(note_text)}</div>'
            f'</div>'
            for label, value, note_text, icon, a, b in om_kpis
        )

        st.html(f'<div class="om-kpi-grid">{kpi_html}</div>')

        if total_a:
            st.html(f"""
<div class="om-progress">
<div class="om-progress-head">
<span>Action Implementation Progress</span>
<span class="om-progress-value">{done_pct:.0f}%</span>
</div>
<div class="om-track"><div class="om-fill" style="width:{done_pct:.1f}%;"></div></div>
<div class="om-progress-caption">
{done_a} of {total_a} actions linked to this case are marked as completed in Action Tracker.
Outcomes are easier to attribute once actions are completed.
</div>
</div>
""")

        st.html("""
<div class="om-section">
<div class="om-section-kicker">Impact Assessment</div>
<div class="om-section-title">Outcome Scorecard</div>
<p class="om-section-sub">
Each indicator compares the first recorded value (baseline) with the
latest value. Lower is better for volume, resolution time and unresolved
rate; higher is better for satisfaction.
</p>
</div>
""")

        score_cards = ""
        improved = 0
        worsened = 0
        series_rows = []

        for key, label, unit, good, color in om_metrics:

            values = [
                (o["review_date"], om_num(o.get(key)))
                for o in outcomes
            ]
            values = [(d, v) for d, v in values if v is not None]

            for d, v in values:
                series_rows.append({
                    "Metric": label,
                    "Review": d,
                    "Value": v,
                    "Unit": unit
                })

            goal_text = "Goal: lower ↓" if good == "down" else "Goal: higher ↑"
            unit_text = "" if unit == "requests" else unit

            if len(values) >= 2:

                base, last = values[0][1], values[-1][1]
                change = last - base

                if base:
                    change_text = f"{change:+,.1f} ({change / base * 100:+.1f}%) vs baseline"
                else:
                    change_text = f"{change:+,.1f} vs baseline"

                if abs(change) < 1e-9:
                    chip = ("No change", "#52647D", "#EEF2F7")
                elif (change < 0) == (good == "down"):
                    chip = ("Improved", "#087C61", "#DDF5EA")
                    improved += 1
                else:
                    chip = ("Worsened", "#B42318", "#FDECEC")
                    worsened += 1

                values_html = (
                    f'<span class="om-score-base">{om_fmt(base, unit)}</span>'
                    '<span class="om-score-arrow">→</span>'
                    f'<span class="om-score-last">{om_fmt(last, unit)}</span>'
                    f'<span class="om-score-unit">{unit_text}</span>'
                )

            elif len(values) == 1:

                chip = ("Baseline only", "#9A5B00", "#FFF3DB")
                change_text = "Add another follow-up to compare"
                values_html = (
                    f'<span class="om-score-last">{om_fmt(values[0][1], unit)}</span>'
                    f'<span class="om-score-unit">{unit_text}</span>'
                )

            else:

                chip = ("No data", "#8A9BB2", "#EEF2F7")
                change_text = "Not recorded yet"
                values_html = '<span class="om-score-last" style="color:#B0BDCF;">—</span>'

            score_cards += (
                f'<div class="om-score" style="--a:{color};">'
                '<div class="om-score-top">'
                f'<span class="om-score-name">{label}</span>'
                f'<span class="om-score-goal">{goal_text}</span>'
                '</div>'
                f'<div class="om-score-values">{values_html}</div>'
                f'<div class="om-score-change">{change_text}</div>'
                f'<span class="om-chip" style="--c:{chip[1]};--b:{chip[2]};">{chip[0]}</span>'
                '</div>'
            )

        compared = improved + worsened

        if compared == 0:
            verdict = (
                "?", "Insufficient Evidence", "#52647D", "#F4F6FA", "#DFE5EE",
                "Record at least two follow-ups with KPI values to compare the "
                "service against its baseline."
            )
        elif worsened == 0:
            verdict = (
                "▲", "Improving", "#15977A", "#EEF9F5", "#CDEBDD",
                f"{improved} indicator(s) improved and none worsened since the baseline."
            )
        elif improved == 0:
            verdict = (
                "▼", "Deteriorating", "#C63C55", "#FFF2F4", "#F5CDD5",
                f"{worsened} indicator(s) worsened since the baseline. "
                "Consider re-opening the decision review."
            )
        else:
            verdict = (
                "◐", "Mixed Results", "#B7791F", "#FFF8EA", "#F3DFAE",
                f"{improved} indicator(s) improved while {worsened} worsened. "
                "Review which actions are working."
            )

        st.html(
            f'<div class="om-verdict" style="--c:{verdict[2]};--b:{verdict[3]};--bd:{verdict[4]};">'
            f'<div class="om-verdict-icon">{verdict[0]}</div>'
            '<div>'
            '<div class="om-verdict-label">Overall Impact Verdict</div>'
            f'<div class="om-verdict-title">{verdict[1]}</div>'
            f'<div class="om-verdict-text">{verdict[5]}</div>'
            '</div>'
            '</div>'
            f'<div class="om-score-grid">{score_cards}</div>'
        )

        st.caption(
            "The verdict is a transparent rule-based comparison of manually "
            "recorded values. It does not prove that the intervention caused the change."
        )

        st.html("""
<div class="om-section">
<div class="om-section-kicker">Trend Analysis</div>
<div class="om-section-title">Indicator Trend Over Time</div>
<p class="om-section-sub">
Follow how each recorded indicator moves across follow-up reviews,
compared with its baseline.
</p>
</div>
""")

        if series_rows:

            series_df = pd.DataFrame(series_rows)
            series_df["Review"] = pd.to_datetime(series_df["Review"], errors="coerce")
            series_df = series_df.dropna(subset=["Review"])

            available_metrics = [
                m for m in om_metrics
                if m[1] in series_df["Metric"].unique()
            ]

            chart_col = st.columns(1)[0]

            with chart_col:

                chosen_label = st.radio(
                    "Indicator",
                    [m[1] for m in available_metrics],
                    horizontal=True,
                    key="om_metric"
                )

                chosen = next(m for m in available_metrics if m[1] == chosen_label)
                metric_df = series_df[series_df["Metric"] == chosen_label].sort_values("Review")
                baseline_value = float(metric_df["Value"].iloc[0])
                goal_word = "lower is better" if chosen[3] == "down" else "higher is better"

                st.html(f"""
<div class="om-chart-head">
<div>
<div class="om-chart-kicker">Follow-up Trend</div>
<div class="om-chart-title">{chosen_label}</div>
<div class="om-chart-sub">Recorded values per review date · {goal_word}.</div>
</div>
<span class="om-chart-pill">{len(metric_df)} review(s)</span>
</div>
""")

                y_title = "Requests" if chosen[2] == "requests" else chosen[2].title() if chosen[2] != "%" else "Percent (%)"

                line = alt.Chart(metric_df).mark_line(
                    color=chosen[4],
                    strokeWidth=3,
                    point=alt.OverlayMarkDef(size=110, filled=True, color=chosen[4])
                ).encode(
                    x=alt.X(
                        "Review:T",
                        title=None,
                        axis=alt.Axis(format="%d %b %Y", labelColor="#657891", grid=False, labelAngle=0)
                    ),
                    y=alt.Y(
                        "Value:Q",
                        title=y_title,
                        scale=alt.Scale(zero=False),
                        axis=alt.Axis(gridColor="#E8EDF5", labelColor="#657891", titleColor="#29466B")
                    ),
                    tooltip=[
                        alt.Tooltip("Review:T", title="Review date", format="%d %b %Y"),
                        alt.Tooltip("Value:Q", title=chosen_label, format=",.1f")
                    ]
                )

                baseline_rule = alt.Chart(
                    pd.DataFrame({"Baseline": [baseline_value]})
                ).mark_rule(
                    color="#8A9BB2",
                    strokeDash=[6, 4],
                    strokeWidth=2
                ).encode(y="Baseline:Q")

                st.altair_chart(
                    alt.layer(baseline_rule, line)
                    .properties(height=300)
                    .configure_view(stroke=None),
                    width="stretch"
                )

                st.caption("Dashed grey line: baseline (first recorded value).")

        else:

            st.html("""
<div class="om-empty">
<div class="om-empty-icon">↗</div>
<div>
<div class="om-empty-title">No indicator values recorded yet</div>
<div class="om-empty-text">
Add request volume, resolution time, satisfaction, or unresolved rate
in the follow-up form below to unlock the trend chart and the scorecard.
</div>
</div>
</div>
""")

        st.html("""
<div class="om-section">
<div class="om-section-kicker">Evidence Log</div>
<div class="om-section-title">Follow-up Timeline</div>
<p class="om-section-sub">
Every follow-up recorded for this case, newest first.
</p>
</div>
""")

        if outcomes:

            timeline_html = ""
            total_o = len(outcomes)

            for idx, o in enumerate(reversed(outcomes)):

                number = total_o - idx
                is_latest = idx == 0

                kpi_chips = "".join(
                    f'<span class="om-tl-kpi">{label}: {om_fmt(om_num(o.get(key)), unit)}'
                    f'{"" if unit == "requests" else " " + unit}</span>'
                    for key, label, unit, _, _ in om_metrics
                    if om_num(o.get(key)) is not None
                )

                timeline_html += (
                    f'<div class="om-tl-item {"om-tl-latest" if is_latest else ""}">'
                    '<div class="om-tl-head">'
                    f'<span class="om-tl-date">{om_date_text(o["review_date"])}</span>'
                    f'<span class="om-tl-num">Follow-up #{number}</span>'
                    f'{"<span class=om-tl-badge>Latest</span>" if is_latest else ""}'
                    '</div>'
                    f'<div class="om-tl-note">{_om_escape(str(o.get("note") or "No observation text recorded."))}</div>'
                    f'{f"<div class=om-tl-kpis>{kpi_chips}</div>" if kpi_chips else ""}'
                    '</div>'
                )

            st.html(f'<div class="om-timeline">{timeline_html}</div>')

        else:

            st.html("""
<div class="om-empty">
<div class="om-empty-icon">✎</div>
<div>
<div class="om-empty-title">No follow-ups recorded yet</div>
<div class="om-empty-text">
Use the form below to record the first follow-up. The first entry
with indicator values becomes the baseline for later comparisons.
</div>
</div>
</div>
""")

        with om_followup_box:
            st.html("""
    <div class="om-section">
    <div class="om-section-kicker">New Evidence</div>
    <div class="om-section-title">Record a Follow-up</div>
    <p class="om-section-sub">
    Log what happened after the action. Indicator values are optional,
    but they power the scorecard and the trend chart.
    </p>
    </div>
    """)

            reference_text = ""
            monthly_path = (
                DATA_ROOT
                / "processed/service_requests/service_requests_monthly_aggregate.csv"
            )

            if monthly_path.exists():

                ref = pd.read_csv(monthly_path)

                if {"agency", "borough_analysis", "year_month", "service_requests"}.issubset(ref.columns):

                    ref["year_month"] = ref["year_month"].astype(str)
                    current_month = first_incomplete_month()

                    ref = ref[
                        (ref["agency"].astype(str).str.upper() == str(case["agency"]).upper())
                        & (ref["borough_analysis"].astype(str).str.upper() == str(case["borough"]).upper())
                        & (ref["year_month"] < current_month)
                    ]

                    if not ref.empty:
                        last_month = ref["year_month"].max()
                        last_total = int(ref.loc[ref["year_month"] == last_month, "service_requests"].sum())
                        month_label = pd.to_datetime(last_month + "-01").strftime("%B %Y")
                        reference_text = (
                            f"<strong>Data reference:</strong> NYC311 recorded "
                            f"<strong>{last_total:,}</strong> requests for "
                            f"{_om_escape(str(case['agency']))} in "
                            f"{_om_escape(str(case['borough']).title())} in {month_label} "
                            "(latest complete month, agency level). You can use it as a "
                            "reference value for request volume."
                        )

            if not reference_text:
                reference_text = (
                    "<strong>Tip:</strong> record the same indicators in every follow-up "
                    "so CitySignal can compare them fairly against the baseline."
                )

            st.html(f'<div class="om-tip">{reference_text}</div>')

            with st.form("followup_form", clear_on_submit=True):

                review_date = st.date_input(
                    "Review Date",
                    value=date.today()
                )

                k1, k2 = st.columns(2)

                volume = k1.number_input(
                    "Request Volume (requests)",
                    min_value=0,
                    value=None,
                    step=1,
                    placeholder="Optional"
                )

                resolution = k2.number_input(
                    "Average Resolution Time (hours)",
                    min_value=0.0,
                    value=None,
                    step=0.5,
                    placeholder="Optional"
                )

                satisfaction = k1.number_input(
                    "Satisfaction Rate (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=None,
                    step=0.5,
                    placeholder="Optional"
                )

                unresolved = k2.number_input(
                    "Unresolved Rate (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=None,
                    step=0.5,
                    placeholder="Optional"
                )

                note = st.text_area(
                    "Follow-up Observation",
                    placeholder="e.g., Resolution times dropped after extra crews were assigned in Brooklyn."
                )

                submitted = st.form_submit_button("Save Follow-up")

            if submitted:

                if not note.strip():

                    st.warning("Please enter a follow-up observation.")

                else:

                    add_outcome(
                        case_id,
                        review_date.isoformat(),
                        int(volume) if volume is not None else None,
                        resolution,
                        satisfaction,
                        unresolved,
                        note.strip()
                    )

                    st.success("Follow-up saved successfully.")
                    st.rerun()

    st.html("""
<div class="om-footnote">
<strong>Governance note:</strong> follow-up values are entered manually by
staff and stored locally in CitySignal. The impact verdict compares recorded
values only; it does not automatically measure or verify real-world
intervention outcomes.
</div>
""")


# ============================================================
# INTELLIGENCE - EARLY WARNING, WHAT-IF SIMULATOR, CITY ANALYST
# ============================================================
# The pages come from the intelligence package (system/intelligence_pages.py connects them to
# this app). They read data only; none of them approves, changes or executes anything.

elif page == "Early Warning":
    ip.render_early_warning(st, action_store(), remembered_reviewer(action_store()))

elif page == "What-If Simulator":
    # Saved scenarios belong to a reviewer, as in the Decision Case and Action Tracker pages.
    ip.render_simulator(st, action_store(), pick_reviewer(action_store(), "sim_reviewer"))

elif page == "City Analyst":
    ip.render_analyst(st, action_store(), remembered_reviewer(action_store()))
