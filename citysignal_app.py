"""CitySignal - main application.

Run from the CitySignalAA folder:
    python -m streamlit run citysignal_app.py

Sections: Overview; Intelligence (Early warning, What-if simulator, City analyst); Operations (Review queue,
Action tracker, Impact tracking, Executive report); Reviewers. Dashboards are a separate product (../CitySignal_Dashboards) and are not
embedded here.

Environment (optional):
    CIVICPULSE_DATA_DIR    the CitySignal_Data folder (default: ../CitySignal_Data)
    CITYSIGNAL_DB          the shared CitySignal database (default: CitySignal_Data/citysignal.db)

Everyone signs in with their registered email and a password (created at the first sign-in). Roles: strategic
managers decide HIGH-risk and escalation actions, tactical managers MEDIUM-risk, operational managers LOW-risk and
progress updates; viewers read only.

The app and pipeline use the shared database. The app writes review decisions, progress updates, reviewer settings,
sign-in records and appearance preferences there. Nothing is executed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st  # noqa: E402

from action_agent.approval_ui import open_store, render_app  # noqa: E402
from database.importer import default_db_path  # noqa: E402

DB_PATH = Path(os.environ.get('CITYSIGNAL_ACTION_DB', default_db_path()))

st.set_page_config(page_title='CitySignal', page_icon='🏙️', layout='wide')
render_app(st, open_store(DB_PATH))
