"""CitySignal Phase 5b Human Approval app.

Run from the CitySignalAA folder:
    streamlit run action_agent/approval_app.py
Optional: set CITYSIGNAL_DB to choose the shared database location.

Reads and writes the action tables in the shared CitySignal database. This app records decisions and carries out none of them.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent


def _same_dir(entry, folder):
    try:
        return Path(entry or '.').resolve() == folder
    except OSError:
        return False


# `streamlit run action_agent/approval_app.py` puts this folder first on sys.path, where
# action_agent.py would shadow the action_agent package. Always import from the project root.
sys.path[:] = [str(PROJECT_ROOT)] + [p for p in sys.path
                                     if not _same_dir(p, SCRIPT_DIR) and not _same_dir(p, PROJECT_ROOT)]
if not hasattr(sys.modules.get('action_agent'), '__path__'):
    sys.modules.pop('action_agent', None)

import streamlit as st  # noqa: E402

from action_agent.approval_ui import open_store, render_app  # noqa: E402
from database.importer import default_db_path  # noqa: E402

DB_PATH = Path(os.environ.get('CITYSIGNAL_ACTION_DB', default_db_path()))

st.set_page_config(page_title='CitySignal', page_icon='🏙️', layout='wide')
render_app(st, open_store(DB_PATH), export_dir=os.environ.get('CITYSIGNAL_POWERBI_EXPORT_DIR'))
