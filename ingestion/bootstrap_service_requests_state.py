from datetime import datetime, timezone

import pandas as pd

from config.data_paths import DATA_ROOT

from ingestion.incremental_state import (
    load_ingestion_state,
    save_ingestion_state,
)


HISTORICAL_DATA_DIR = (
    DATA_ROOT
    / "raw"
    / "service_requests_2024_2026"
)


def find_latest_created_date():
    """
    Scan historical Service Requests CSV files
    and return the latest real created_date found.

    Only the created_date column is loaded.
    Historical files are never modified.
    """

    csv_files = sorted(
        HISTORICAL_DATA_DIR.glob("*.csv")
    )

    if not csv_files:
        raise FileNotFoundError(
            f"No CSV files found in: {HISTORICAL_DATA_DIR}"
        )

    latest_created_date = None

    print()
    print("Scanning historical Service Requests...")
    print("CSV files found:", len(csv_files))

    for index, file_path in enumerate(
        csv_files,
        start=1,
    ):

        df = pd.read_csv(
            file_path,
            usecols=["created_date"],
            low_memory=False,
        )

        dates = pd.to_datetime(
            df["created_date"],
            errors="coerce",
        )

        file_max = dates.max()

        if pd.notna(file_max):

            if (
                latest_created_date is None
                or file_max > latest_created_date
            ):
                latest_created_date = file_max

        if index % 20 == 0:
            print(
                f"Processed {index} / "
                f"{len(csv_files)} files"
            )

    if latest_created_date is None:
        raise ValueError(
            "No valid created_date values were found."
        )

    return latest_created_date


def bootstrap_checkpoint():
    """
    Initialize CitySignal incremental ingestion state
    from the existing historical dataset.
    """

    latest_created_date = (
        find_latest_created_date()
    )

    state = load_ingestion_state()

    state["last_created_date"] = (
        latest_created_date.isoformat()
    )

    # This is initialization from historical data,
    # not a new successful API ingestion run.
    state["last_successful_run_utc"] = None

    state["bootstrap_initialized_utc"] = (
        datetime.now(
            timezone.utc
        ).isoformat()
    )

    state["bootstrap_source"] = str(
        HISTORICAL_DATA_DIR
    )

    save_ingestion_state(
        state
    )

    return state


if __name__ == "__main__":

    state = bootstrap_checkpoint()

    print()
    print("=" * 60)
    print("CITYSIGNAL HISTORICAL CHECKPOINT INITIALIZED")
    print("=" * 60)

    print(
        "Latest historical created_date:",
        state["last_created_date"],
    )

    print(
        "Successful API run:",
        state["last_successful_run_utc"],
    )

    print(
        "Bootstrap source:",
        state["bootstrap_source"],
    )