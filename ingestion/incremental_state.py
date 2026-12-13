import json
import os
from datetime import datetime, timezone


# ============================================================
# PATHS
# ============================================================

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

STATE_PATH = os.path.join(
    PROJECT_ROOT,
    "logs",
    "service_requests_state.json",
)


# ============================================================
# DEFAULT STATE
# ============================================================

DEFAULT_STATE = {
    "last_created_date": None,
    "last_successful_run_utc": None,
}


# ============================================================
# LOAD STATE
# ============================================================

def load_ingestion_state():
    """
    Load the last successful Service Requests
    ingestion checkpoint.

    If no checkpoint exists yet, return
    a safe default state.
    """

    if not os.path.exists(STATE_PATH):
        return DEFAULT_STATE.copy()

    with open(
        STATE_PATH,
        "r",
        encoding="utf-8",
    ) as file:

        saved_state = json.load(file)

    state = DEFAULT_STATE.copy()

    state.update(
        saved_state
    )

    return state


# ============================================================
# SAVE STATE
# ============================================================

def save_ingestion_state(state):
    """
    Save checkpoint state atomically.

    The temporary-file approach prevents
    a partially written checkpoint.
    """

    os.makedirs(
        os.path.dirname(STATE_PATH),
        exist_ok=True,
    )

    temporary_path = (
        STATE_PATH + ".tmp"
    )

    with open(
        temporary_path,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            state,
            file,
            indent=2,
        )

    os.replace(
        temporary_path,
        STATE_PATH,
    )


# ============================================================
# MARK SUCCESSFUL INGESTION
# ============================================================

def mark_ingestion_success(
    last_created_date,
):
    """
    Update the checkpoint only after
    an ingestion run finishes successfully.
    """

    state = load_ingestion_state()

    state["last_created_date"] = (
        last_created_date
    )

    state["last_successful_run_utc"] = (
        datetime.now(
            timezone.utc
        ).isoformat()
    )

    save_ingestion_state(
        state
    )

    return state


# ============================================================
# LOCAL TEST
# ============================================================

if __name__ == "__main__":

    state = load_ingestion_state()

    print()
    print("CITYSIGNAL INGESTION STATE")
    print("=" * 50)

    print("State path:", STATE_PATH)
    print("Current state:", state)