from datetime import datetime, timezone
import json

import pandas as pd

from config.data_paths import DATA_ROOT

from ingestion.compare_reconciliation_snapshot import (
    load_historical_window,
    load_latest_snapshot,
)


# ============================================================
# OUTPUT LOCATIONS
# ============================================================

STATE_DIR = (
    DATA_ROOT
    / "state"
    / "service_requests"
)

REPORT_DIR = (
    DATA_ROOT
    / "quality_reports"
    / "service_requests_reconciliation"
)

CANONICAL_PATH = (
    STATE_DIR
    / "canonical_current_state.csv"
)


# ============================================================
# LOAD BASE STATE
# ============================================================

def load_base_state():
    """
    Use an existing canonical state when available.

    On the first run, bootstrap the canonical state
    from the historical reconciliation window.
    """

    if CANONICAL_PATH.exists():

        print(
            "Loading existing canonical state..."
        )

        base_df = pd.read_csv(
            CANONICAL_PATH,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )

        source = "existing_canonical_state"

    else:

        print(
            "No canonical state found."
        )

        print(
            "Bootstrapping from historical window..."
        )

        base_df = load_historical_window()

        source = "historical_reconciliation_baseline"

    return base_df, source


# ============================================================
# UPSERT CURRENT SNAPSHOT
# ============================================================

def reconcile_current_state():

    base_df, base_source = (
        load_base_state()
    )

    snapshot_path, current_df = (
        load_latest_snapshot()
    )

    print()
    print("=" * 60)
    print(
        "CITYSIGNAL CANONICAL CURRENT-STATE UPSERT"
    )
    print("=" * 60)

    print(
        "Base source:",
        base_source,
    )

    print(
        "Base rows:",
        len(base_df),
    )

    print(
        "Current snapshot rows:",
        len(current_df),
    )

    # --------------------------------------------------------
    # Safety checks
    # --------------------------------------------------------

    if (
        base_df["unique_key"]
        .duplicated()
        .any()
    ):
        raise ValueError(
            "Base state contains duplicate unique_key values."
        )

    if (
        current_df["unique_key"]
        .duplicated()
        .any()
    ):
        raise ValueError(
            "Current snapshot contains duplicate unique_key values."
        )

    # --------------------------------------------------------
    # Align schemas
    # --------------------------------------------------------

    all_columns = list(
        dict.fromkeys(
            list(base_df.columns)
            + list(current_df.columns)
        )
    )

    base_df = base_df.reindex(
        columns=all_columns,
        fill_value="",
    )

    current_df = current_df.reindex(
        columns=all_columns,
        fill_value="",
    )

    # --------------------------------------------------------
    # Determine reconciliation categories
    # --------------------------------------------------------

    base_keys = set(
        base_df["unique_key"]
    )

    current_keys = set(
        current_df["unique_key"]
    )

    new_keys = (
        current_keys
        - base_keys
    )

    overlapping_keys = (
        current_keys
        & base_keys
    )

    missing_from_current = (
        base_keys
        - current_keys
    )

    # --------------------------------------------------------
    # Current snapshot receives higher priority.
    #
    # Historical-only records are retained rather than
    # silently deleted if they disappear from an API snapshot.
    # --------------------------------------------------------

    base_with_priority = (
        base_df.copy()
    )

    current_with_priority = (
        current_df.copy()
    )

    base_with_priority[
        "_source_priority"
    ] = 0

    current_with_priority[
        "_source_priority"
    ] = 1

    combined = pd.concat(
        [
            base_with_priority,
            current_with_priority,
        ],
        ignore_index=True,
    )

    combined = combined.sort_values(
        "_source_priority"
    )

    canonical_df = (
        combined
        .drop_duplicates(
            subset=["unique_key"],
            keep="last",
        )
        .drop(
            columns=[
                "_source_priority"
            ]
        )
        .reset_index(
            drop=True
        )
    )

    # --------------------------------------------------------
    # Final safety validation
    # --------------------------------------------------------

    duplicate_keys_after = int(
        canonical_df[
            "unique_key"
        ]
        .duplicated()
        .sum()
    )

    if duplicate_keys_after != 0:
        raise ValueError(
            "Canonical state still contains duplicate keys."
        )

    expected_union_count = len(
        base_keys | current_keys
    )

    if (
        len(canonical_df)
        != expected_union_count
    ):
        raise ValueError(
            "Canonical row count does not match key union."
        )

    # --------------------------------------------------------
    # Save canonical state
    # --------------------------------------------------------

    STATE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    canonical_df.to_csv(
        CANONICAL_PATH,
        index=False,
    )

    # --------------------------------------------------------
    # Save audit report
    # --------------------------------------------------------

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    report = {
        "run_utc": timestamp,
        "base_source": base_source,
        "base_rows": len(base_df),
        "current_snapshot_rows": len(
            current_df
        ),
        "overlapping_keys": len(
            overlapping_keys
        ),
        "new_current_keys": len(
            new_keys
        ),
        "base_missing_from_current": len(
            missing_from_current
        ),
        "canonical_rows": len(
            canonical_df
        ),
        "canonical_unique_keys": int(
            canonical_df[
                "unique_key"
            ].nunique()
        ),
        "duplicate_keys_after_upsert": (
            duplicate_keys_after
        ),
        "snapshot_file": str(
            snapshot_path
        ),
        "canonical_file": str(
            CANONICAL_PATH
        ),
    }

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path = (
        REPORT_DIR
        / "latest_canonical_upsert_report.json"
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

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------

    print()
    print(
        "Overlapping keys:",
        len(overlapping_keys),
    )

    print(
        "New current keys:",
        len(new_keys),
    )

    print(
        "Base missing from current:",
        len(missing_from_current),
    )

    print()
    print(
        "Canonical rows:",
        len(canonical_df),
    )

    print(
        "Canonical unique keys:",
        canonical_df[
            "unique_key"
        ].nunique(),
    )

    print(
        "Duplicate keys after upsert:",
        duplicate_keys_after,
    )

    print()
    print(
        "Canonical file:",
        CANONICAL_PATH,
    )

    print(
        "Audit report:",
        report_path,
    )


if __name__ == "__main__":
    reconcile_current_state()