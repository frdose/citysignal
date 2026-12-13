from datetime import datetime, timezone

import pandas as pd

from config.data_paths import DATA_ROOT

from ingestion.incremental_window import (
    get_incremental_window,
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
    / "service_requests_reconciliation"
)


# ============================================================
# FETCH CURRENT RECONCILIATION SNAPSHOT
# ============================================================

def fetch_reconciliation_snapshot():
    """
    Download the current NYC311 version of records
    inside the rolling reconciliation window.

    This does NOT update the incremental checkpoint.
    """

    window = get_incremental_window()

    start_date = window[
        "reconciliation_start"
    ]

    end_date = window[
        "incremental_end"
    ]

    batches = []
    offset = 0

    print()
    print(
        "CITYSIGNAL RECONCILIATION SNAPSHOT"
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

        return pd.DataFrame(), window

    snapshot_df = pd.concat(
        batches,
        ignore_index=True,
    )

    return snapshot_df, window


# ============================================================
# SAVE RAW SNAPSHOT
# ============================================================

def save_reconciliation_snapshot(
    df,
    window,
):
    """
    Save the API reconciliation snapshot as raw data.

    Historical raw files are never modified.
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
        f"reconciliation_"
        f"{window['reconciliation_start']}_"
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
# RUN
# ============================================================

if __name__ == "__main__":

    snapshot_df, window = (
        fetch_reconciliation_snapshot()
    )

    if snapshot_df.empty:

        print()
        print(
            "No reconciliation records found."
        )

    else:

        output_path = (
            save_reconciliation_snapshot(
                snapshot_df,
                window,
            )
        )

        print()
        print("=" * 60)
        print(
            "CITYSIGNAL RECONCILIATION DOWNLOAD COMPLETE"
        )
        print("=" * 60)

        print(
            "Rows downloaded:",
            len(snapshot_df),
        )

        print(
            "Exact duplicates:",
            int(
                snapshot_df
                .duplicated()
                .sum()
            ),
        )

        print(
            "Unique keys:",
            snapshot_df[
                "unique_key"
            ].nunique(),
        )

        print(
            "Raw snapshot:",
            output_path,
        )