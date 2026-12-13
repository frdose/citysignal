import pandas as pd

from config.data_paths import DATA_ROOT

from ingestion.incremental_window import (
    get_incremental_window,
)


HISTORICAL_RAW_DIR = (
    DATA_ROOT
    / "raw"
    / "service_requests_2024_2026"
)


def count_historical_reconciliation_rows():

    window = get_incremental_window()

    reconciliation_start = pd.Timestamp(
        window["reconciliation_start"]
    )

    csv_files = sorted(
        HISTORICAL_RAW_DIR.glob("*.csv")
    )

    total_rows = 0
    matching_rows = 0

    print()
    print(
        "CITYSIGNAL RECONCILIATION BASELINE CHECK"
    )
    print("=" * 60)

    print(
        "Reconciliation start:",
        reconciliation_start.date(),
    )

    print(
        "Historical files:",
        len(csv_files),
    )

    for index, path in enumerate(
        csv_files,
        start=1,
    ):

        df = pd.read_csv(
            path,
            usecols=[
                "unique_key",
                "created_date",
            ],
            low_memory=False,
        )

        total_rows += len(df)

        created_date = pd.to_datetime(
            df["created_date"],
            errors="coerce",
        )

        matching_rows += int(
            (
                created_date
                >= reconciliation_start
            ).sum()
        )

        if index % 20 == 0:
            print(
                f"Processed {index} / "
                f"{len(csv_files)} files"
            )

    print()
    print(
        "Historical rows scanned:",
        total_rows,
    )

    print(
        "Rows inside reconciliation window:",
        matching_rows,
    )


if __name__ == "__main__":
    count_historical_reconciliation_rows()