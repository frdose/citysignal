from pathlib import Path
import json

import pandas as pd


CANONICAL_PATH = Path(
    r"D:\CitySignal_Data\state\service_requests\canonical_current_state.csv"
)

STATE_PATH = Path(
    "logs/service_requests_state.json"
)

PROCESSED_DIR = Path(
    r"D:\CitySignal_Data\processed\service_requests_incremental"
)

RECONCILIATION_DIR = Path(
    r"D:\CitySignal_Data\raw\service_requests_reconciliation"
)


def latest_file(folder, pattern):

    files = list(
        folder.glob(pattern)
    )

    if not files:
        return None

    return max(
        files,
        key=lambda path: path.stat().st_mtime,
    )


def run_final_check():

    print()
    print("=" * 65)
    print("CITYSIGNAL FINAL INTEGRITY CHECK")
    print("=" * 65)

    # --------------------------------------------------------
    # Canonical current state
    # --------------------------------------------------------

    if not CANONICAL_PATH.exists():
        raise FileNotFoundError(
            "Canonical current-state file is missing."
        )

    canonical_df = pd.read_csv(
        CANONICAL_PATH,
        dtype=str,
        low_memory=False,
    )

    canonical_rows = len(
        canonical_df
    )

    canonical_unique_keys = (
        canonical_df["unique_key"]
        .nunique()
    )

    duplicate_keys = int(
        canonical_df["unique_key"]
        .duplicated()
        .sum()
    )

    # --------------------------------------------------------
    # Incremental state
    # --------------------------------------------------------

    if not STATE_PATH.exists():
        raise FileNotFoundError(
            "Incremental state file is missing."
        )

    with open(
        STATE_PATH,
        "r",
        encoding="utf-8",
    ) as file:

        state = json.load(
            file
        )

    # --------------------------------------------------------
    # Latest processed incremental batch
    # --------------------------------------------------------

    latest_processed = latest_file(
        PROCESSED_DIR,
        "*_processed.csv",
    )

    if latest_processed is None:
        raise FileNotFoundError(
            "No processed incremental batch found."
        )

    processed_df = pd.read_csv(
        latest_processed,
        dtype=str,
        low_memory=False,
    )

    # --------------------------------------------------------
    # Latest reconciliation snapshot
    # --------------------------------------------------------

    latest_reconciliation = latest_file(
        RECONCILIATION_DIR,
        "reconciliation_*.csv",
    )

    if latest_reconciliation is None:
        raise FileNotFoundError(
            "No reconciliation snapshot found."
        )

    reconciliation_df = pd.read_csv(
        latest_reconciliation,
        dtype=str,
        low_memory=False,
    )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Canonical rows:",
        canonical_rows,
    )

    print(
        "Canonical unique keys:",
        canonical_unique_keys,
    )

    print(
        "Canonical duplicate keys:",
        duplicate_keys,
    )

    print()
    print(
        "Latest checkpoint:",
        state.get(
            "last_created_date"
        ),
    )

    print()
    print(
        "Latest processed batch:",
        latest_processed.name,
    )

    print(
        "Latest processed rows:",
        len(processed_df),
    )

    print()
    print(
        "Latest reconciliation snapshot:",
        latest_reconciliation.name,
    )

    print(
        "Reconciliation rows:",
        len(reconciliation_df),
    )

    print(
        "Reconciliation unique keys:",
        reconciliation_df[
            "unique_key"
        ].nunique(),
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert duplicate_keys == 0

    assert (
        canonical_rows
        == canonical_unique_keys
    )

    assert (
        reconciliation_df[
            "unique_key"
        ].nunique()
        == len(reconciliation_df)
    )

    print()
    print("=" * 65)
    print("CITYSIGNAL FINAL CHECK: PASS")
    print("=" * 65)


if __name__ == "__main__":
    run_final_check()