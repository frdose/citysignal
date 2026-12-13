from datetime import datetime, timezone
from pathlib import Path
import sys

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.data_paths import DATA_ROOT

from ingestion.incremental_window import (
    get_incremental_window,
)

from ingestion.incremental_state import (
    load_ingestion_state,
    save_ingestion_state,
)

from ingestion.service_requests_fetcher import (
    fetch_service_requests_page,
    PAGE_SIZE,
)


# ============================================================
# OUTPUT LOCATION
# ============================================================

OUTPUT_DIR = (
    DATA_ROOT
    / "raw"
    / "service_requests_incremental"
)


# ============================================================
# FETCH COMPLETE INCREMENTAL WINDOW
# ============================================================

def fetch_incremental_service_requests():
    """
    Fetch all CitySignal core-service records
    inside the current incremental window.

    Raw source data is preserved unchanged.
    """

    window = get_incremental_window()

    if window["bootstrap_required"]:
        raise RuntimeError(
            "Historical checkpoint must be initialized first."
        )

    start_date = window[
        "incremental_start"
    ]

    end_date = window[
        "incremental_end"
    ]

    batches = []

    offset = 0

    print()
    print(
        "CITYSIGNAL INCREMENTAL SERVICE REQUEST INGESTION"
    )
    print("=" * 60)

    print(
        "Start:",
        start_date,
    )

    print(
        "End:",
        end_date,
    )

    while True:

        print()
        print(
            f"Fetching offset {offset}..."
        )

        batch = fetch_service_requests_page(
            start_date=start_date,
            end_date=end_date,
            limit=PAGE_SIZE,
            offset=offset,
            core_services_only=True,
        )

        if batch.empty:
            break

        batches.append(
            batch
        )

        print(
            "Rows fetched:",
            len(batch),
        )

        if len(batch) < PAGE_SIZE:
            break

        offset += PAGE_SIZE

    if not batches:

        print()
        print(
            "No incremental records found."
        )

        return pd.DataFrame(), None

    incremental_df = pd.concat(
        batches,
        ignore_index=True,
    )

    return incremental_df, window


# ============================================================
# SAVE RAW BATCH
# ============================================================

def save_raw_incremental_batch(
    df,
    window,
):
    """
    Save the incremental source batch without
    modifying or cleaning its values.
    """

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime(
        "%Y%m%dT%H%M%SZ"
    )

    filename = (
        f"service_requests_"
        f"{window['incremental_start']}_"
        f"to_"
        f"{window['incremental_end']}_"
        f"{timestamp}.csv"
    )

    output_path = (
        OUTPUT_DIR / filename
    )

    df.to_csv(
        output_path,
        index=False,
    )

    return output_path


# ============================================================
# UPDATE CHECKPOINT AFTER SUCCESS
# ============================================================

def update_checkpoint_after_success(
    df,
):
    """
    Advance the checkpoint only after the
    raw incremental batch was successfully saved.
    """

    created_dates = pd.to_datetime(
        df["created_date"],
        errors="coerce",
    )

    valid_dates = (
        created_dates.dropna()
    )

    if valid_dates.empty:
        raise ValueError(
            "Cannot advance checkpoint because "
            "no valid created_date values were found."
        )

    latest_created_date = (
        valid_dates.max()
    )

    state = load_ingestion_state()

    state["last_created_date"] = (
        latest_created_date.isoformat()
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
# RUN
# ============================================================

if __name__ == "__main__":

    incremental_df, window = (
        fetch_incremental_service_requests()
    )

    if incremental_df.empty:

        print()
        print(
            "No new raw batch was saved."
        )

    else:

        output_path = (
            save_raw_incremental_batch(
                incremental_df,
                window,
            )
        )

        state = (
            update_checkpoint_after_success(
                incremental_df
            )
        )

        print()
        print("=" * 60)
        print(
            "CITYSIGNAL INCREMENTAL INGESTION COMPLETE"
        )
        print("=" * 60)

        print(
            "Rows downloaded:",
            len(incremental_df),
        )

        print(
            "Raw file:",
            output_path,
        )

        print(
            "New checkpoint:",
            state["last_created_date"],
        )