import json

import pandas as pd

from config.data_paths import DATA_ROOT

from ingestion.incremental_window import (
    get_incremental_window,
)


# ============================================================
# LOCATIONS
# ============================================================

HISTORICAL_DIR = (
    DATA_ROOT
    / "raw"
    / "service_requests_2024_2026"
)

SNAPSHOT_DIR = (
    DATA_ROOT
    / "raw"
    / "service_requests_reconciliation"
)

REPORT_DIR = (
    DATA_ROOT
    / "quality_reports"
    / "service_requests_reconciliation"
)


# ============================================================
# LOAD HISTORICAL RECONCILIATION BASELINE
# ============================================================

def load_historical_window():

    window = get_incremental_window()

    start_date = pd.Timestamp(
        window["reconciliation_start"]
    )

    end_date = pd.Timestamp(
        window["incremental_end"]
    )

    frames = []

    csv_files = sorted(
        HISTORICAL_DIR.glob("*.csv")
    )

    print()
    print("Loading historical reconciliation baseline...")

    if not csv_files:
        print(
            "WARNING: No historical files found in "
            f"{HISTORICAL_DIR}. Using an empty baseline."
        )

    for index, path in enumerate(
        csv_files,
        start=1,
    ):

        df = pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )

        created = pd.to_datetime(
            df["created_date"],
            errors="coerce",
        )

        mask = (
            (created >= start_date)
            & (created < end_date)
        )

        filtered = df.loc[
            mask
        ].copy()

        if not filtered.empty:
            frames.append(
                filtered
            )

        if index % 20 == 0:

            print(
                f"Processed {index} / "
                f"{len(csv_files)} historical files"
            )

    if not frames:
        # Keep the key column so downstream comparisons still work.
        return pd.DataFrame(
            columns=["unique_key"],
            dtype=str,
        )

    return pd.concat(
        frames,
        ignore_index=True,
    )


# ============================================================
# LOAD LATEST CURRENT SNAPSHOT
# ============================================================

def load_latest_snapshot():

    files = list(
        SNAPSHOT_DIR.glob(
            "reconciliation_*.csv"
        )
    )

    if not files:

        raise FileNotFoundError(
            "No reconciliation snapshot found."
        )

    latest_file = max(
        files,
        key=lambda path: path.stat().st_mtime,
    )

    df = pd.read_csv(
        latest_file,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    return latest_file, df


# ============================================================
# COMPARE
# ============================================================

def compare_reconciliation():

    historical_df = (
        load_historical_window()
    )

    snapshot_path, current_df = (
        load_latest_snapshot()
    )

    print()
    print("=" * 60)
    print("CITYSIGNAL RECONCILIATION COMPARISON")
    print("=" * 60)

    print(
        "Historical rows:",
        len(historical_df),
    )

    print(
        "Current rows:",
        len(current_df),
    )

    # --------------------------------------------------------
    # Safety checks
    # --------------------------------------------------------

    historical_duplicate_keys = int(
        historical_df[
            "unique_key"
        ].duplicated().sum()
    )

    current_duplicate_keys = int(
        current_df[
            "unique_key"
        ].duplicated().sum()
    )

    print(
        "Historical duplicate keys:",
        historical_duplicate_keys,
    )

    print(
        "Current duplicate keys:",
        current_duplicate_keys,
    )

    if historical_duplicate_keys > 0:
        raise ValueError(
            "Historical baseline contains duplicate unique_key values."
        )

    if current_duplicate_keys > 0:
        raise ValueError(
            "Current snapshot contains duplicate unique_key values."
        )

    # --------------------------------------------------------
    # Set identifier index
    # --------------------------------------------------------

    historical_indexed = (
        historical_df
        .set_index("unique_key")
    )

    current_indexed = (
        current_df
        .set_index("unique_key")
    )

    historical_keys = set(
        historical_indexed.index
    )

    current_keys = set(
        current_indexed.index
    )

    new_keys = (
        current_keys
        - historical_keys
    )

    missing_keys = (
        historical_keys
        - current_keys
    )

    overlapping_keys = (
        historical_keys
        & current_keys
    )

    # --------------------------------------------------------
    # Compare overlapping records
    # --------------------------------------------------------

    common_columns = [
        column
        for column in current_df.columns
        if (
            column != "unique_key"
            and column
            in historical_df.columns
        )
    ]

    ordered_overlap = sorted(
        overlapping_keys
    )

    historical_overlap = (
        historical_indexed
        .loc[
            ordered_overlap,
            common_columns,
        ]
    )

    current_overlap = (
        current_indexed
        .loc[
            ordered_overlap,
            common_columns,
        ]
    )

    changed_mask = (
        historical_overlap
        .ne(current_overlap)
        .any(axis=1)
    )

    changed_keys = (
        changed_mask[
            changed_mask
        ].index.tolist()
    )

    unchanged_count = (
        len(overlapping_keys)
        - len(changed_keys)
    )

    # --------------------------------------------------------
    # Report
    # --------------------------------------------------------

    report = {
        "historical_rows": len(
            historical_df
        ),
        "current_rows": len(
            current_df
        ),
        "overlapping_keys": len(
            overlapping_keys
        ),
        "new_current_records": len(
            new_keys
        ),
        "changed_existing_records": len(
            changed_keys
        ),
        "unchanged_existing_records": (
            unchanged_count
        ),
        "historical_missing_from_current": len(
            missing_keys
        ),
        "comparison_columns": (
            common_columns
        ),
        "snapshot_file": str(
            snapshot_path
        ),
        "sample_new_keys": sorted(
            new_keys
        )[:20],
        "sample_changed_keys": (
            changed_keys[:20]
        ),
        "sample_missing_keys": sorted(
            missing_keys
        )[:20],
    }

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = (
        REPORT_DIR
        / "latest_reconciliation_comparison.json"
    )

    with open(
        report_path,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=2,
        )

    print()
    print(
        "Overlapping keys:",
        report["overlapping_keys"],
    )

    print(
        "New current records:",
        report["new_current_records"],
    )

    print(
        "Changed existing records:",
        report["changed_existing_records"],
    )

    print(
        "Unchanged existing records:",
        report["unchanged_existing_records"],
    )

    print(
        "Historical missing from current:",
        report[
            "historical_missing_from_current"
        ],
    )

    print()
    print(
        "Report:",
        report_path,
    )


if __name__ == "__main__":
    compare_reconciliation()