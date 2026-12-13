import json

import pandas as pd

from config.data_paths import DATA_ROOT

from data_quality_pipeline import (
    run_data_quality_pipeline,
)


RAW_DIR = (
    DATA_ROOT
    / "raw"
    / "service_requests_incremental"
)

PROCESSED_DIR = (
    DATA_ROOT
    / "processed"
    / "service_requests_incremental"
)

QUALITY_REPORT_DIR = (
    DATA_ROOT
    / "quality_reports"
    / "service_requests_incremental"
)


def get_latest_raw_batch():
    """
    Return the most recently created CitySignal
    incremental Service Requests CSV file.
    """

    csv_files = list(
        RAW_DIR.glob(
            "service_requests_*.csv"
        )
    )

    if not csv_files:
        raise FileNotFoundError(
            f"No incremental CSV files found in {RAW_DIR}"
        )

    latest_file = max(
        csv_files,
        key=lambda path: path.stat().st_mtime,
    )

    return latest_file


def process_latest_incremental_batch():
    """
    Run the latest raw incremental batch through
    the CitySignal Data Quality Pipeline.

    The raw file is never modified.
    """

    raw_path = get_latest_raw_batch()

    print()
    print(
        "CITYSIGNAL INCREMENTAL DATA QUALITY PROCESSING"
    )
    print("=" * 60)

    print(
        "Raw file:",
        raw_path,
    )

    raw_df = pd.read_csv(
        raw_path,
        low_memory=False,
    )

    print(
        "Raw rows:",
        len(raw_df),
    )

    cleaned_df, result = (
        run_data_quality_pipeline(
            raw_df,
            check_core_scope=True,
        )
    )

    # --------------------------------------------------------
    # Create output folders
    # --------------------------------------------------------

    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    QUALITY_REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # Save processed data
    # --------------------------------------------------------

    processed_path = (
        PROCESSED_DIR
        / f"{raw_path.stem}_processed.csv"
    )

    cleaned_df.to_csv(
        processed_path,
        index=False,
    )

    # --------------------------------------------------------
    # Save quality report
    # --------------------------------------------------------

    report_path = (
        QUALITY_REPORT_DIR
        / f"{raw_path.stem}_quality_report.json"
    )

    with open(
        report_path,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            result,
            file,
            indent=2,
            default=str,
        )

    print()
    print("=" * 60)
    print(
        "CITYSIGNAL INCREMENTAL PROCESSING COMPLETE"
    )
    print("=" * 60)

    print(
        "Raw rows:",
        len(raw_df),
    )

    print(
        "Processed rows:",
        len(cleaned_df),
    )

    print(
        "Processed file:",
        processed_path,
    )

    print(
        "Quality report:",
        report_path,
    )

    print()
    print(
        "Validation issues:",
        result.get(
            "validation_issues",
            {},
        ),
    )

    print(
        "Scope issues:",
        result.get(
            "scope_issues",
            {},
        ),
    )


if __name__ == "__main__":
    process_latest_incremental_batch()