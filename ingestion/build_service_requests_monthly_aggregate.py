from pathlib import Path

import pandas as pd


RAW_FOLDER = Path(
    r"D:\CitySignal_Data\raw\service_requests_2024_2026"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\processed\service_requests"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_FILE = (
    OUTPUT_FOLDER
    / "service_requests_monthly_aggregate.csv"
)


CORE_SERVICES = {
    ("NYPD", "ILLEGAL PARKING"),
    ("HPD", "HEAT/HOT WATER"),
    ("DSNY", "MISSED COLLECTION"),
    ("DOT", "STREET CONDITION"),
    ("DPR", "DAMAGED TREE"),
}


USE_COLUMNS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "complaint_type",
    "status",
    "borough",
]


def process_file(file_path):

    df = pd.read_csv(
        file_path,
        usecols=USE_COLUMNS,
        low_memory=False,
    )

    # --------------------------------------------------------
    # Normalize text
    # --------------------------------------------------------

    df["agency"] = (
        df["agency"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["complaint_type"] = (
        df["complaint_type"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["borough_analysis"] = (
        df["borough"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
        .replace("", "UNKNOWN")
    )

    # --------------------------------------------------------
    # Keep exact CitySignal service scope
    # --------------------------------------------------------

    pair_index = pd.MultiIndex.from_arrays(
        [
            df["agency"],
            df["complaint_type"],
        ]
    )

    valid_pairs = pd.MultiIndex.from_tuples(
        list(CORE_SERVICES)
    )

    df = df[
        pair_index.isin(
            valid_pairs
        )
    ].copy()

    if df.empty:
        return None, None, None

    # --------------------------------------------------------
    # Dates
    # --------------------------------------------------------

    df["created_date_parsed"] = pd.to_datetime(
        df["created_date"],
        errors="coerce",
    )

    df["closed_date_parsed"] = pd.to_datetime(
        df["closed_date"],
        errors="coerce",
    )

    df = df[
        df["created_date_parsed"]
        .notna()
    ].copy()

    # CitySignal historical analytical period
    df = df[
        df["created_date_parsed"]
        .dt.year
        .isin(
            [
                2024,
                2025,
                2026,
            ]
        )
    ].copy()

    if df.empty:
        return None, None, None

    df["year"] = (
        df["created_date_parsed"]
        .dt.year
        .astype(int)
    )

    df["month"] = (
        df["created_date_parsed"]
        .dt.month
        .astype(int)
    )

    df["year_month"] = (
        df["created_date_parsed"]
        .dt.to_period("M")
        .astype(str)
    )

    # --------------------------------------------------------
    # Operational status features
    # --------------------------------------------------------

    df["is_closed_status"] = (
        df["status"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
        .eq("CLOSED")
        .astype(int)
    )

    df["has_closed_date"] = (
        df["closed_date_parsed"]
        .notna()
        .astype(int)
    )

    # --------------------------------------------------------
    # Resolution time
    # --------------------------------------------------------

    df["resolution_hours"] = (
        df["closed_date_parsed"]
        - df["created_date_parsed"]
    ).dt.total_seconds() / 3600

    # Negative durations are not valid for analysis.
    valid_resolution = (
        df["resolution_hours"]
        .notna()
        &
        (df["resolution_hours"] >= 0)
    )

    df["valid_resolution_time"] = (
        valid_resolution
        .astype(int)
    )

    df["resolution_hours_for_sum"] = (
        df["resolution_hours"]
        .where(
            valid_resolution,
            0,
        )
    )

    # --------------------------------------------------------
    # Aggregate this file
    # --------------------------------------------------------

    group_columns = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
        "borough_analysis",
    ]

    aggregate = (
        df.groupby(
            group_columns,
            dropna=False,
        )
        .agg(
            service_requests=(
                "unique_key",
                "size",
            ),
            closed_status_requests=(
                "is_closed_status",
                "sum",
            ),
            requests_with_closed_date=(
                "has_closed_date",
                "sum",
            ),
            valid_resolution_time_requests=(
                "valid_resolution_time",
                "sum",
            ),
            resolution_hours_sum=(
                "resolution_hours_for_sum",
                "sum",
            ),
        )
        .reset_index()
    )

    min_date = (
        df["created_date_parsed"]
        .min()
    )

    max_date = (
        df["created_date_parsed"]
        .max()
    )

    return (
        aggregate,
        min_date,
        max_date,
    )


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL SERVICE REQUESTS "
        "MONTHLY OPERATIONAL AGGREGATION"
    )
    print("=" * 70)

    files = sorted(
        RAW_FOLDER.glob("*.csv")
    )

    print()
    print(
        "Historical files found:",
        len(files),
    )

    if not files:
        raise FileNotFoundError(
            "No historical Service Requests CSV files found."
        )

    partial_aggregates = []

    global_min_date = None
    global_max_date = None

    total_input_rows = 0

    for index, file_path in enumerate(
        files,
        start=1,
    ):

        print(
            f"Processing file {index}/{len(files)}: "
            f"{file_path.name}"
        )

        # Count rows in this file using only unique_key.
        row_count = len(
            pd.read_csv(
                file_path,
                usecols=["unique_key"],
                low_memory=False,
            )
        )

        total_input_rows += row_count

        (
            aggregate,
            min_date,
            max_date,
        ) = process_file(
            file_path
        )

        if aggregate is not None:

            partial_aggregates.append(
                aggregate
            )

        if min_date is not None:

            if (
                global_min_date is None
                or min_date < global_min_date
            ):
                global_min_date = min_date

        if max_date is not None:

            if (
                global_max_date is None
                or max_date > global_max_date
            ):
                global_max_date = max_date

    if not partial_aggregates:

        raise RuntimeError(
            "No scoped Service Requests were found."
        )

    # --------------------------------------------------------
    # Combine partial file aggregates
    # --------------------------------------------------------

    combined = pd.concat(
        partial_aggregates,
        ignore_index=True,
    )

    group_columns = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
        "borough_analysis",
    ]

    monthly = (
        combined.groupby(
            group_columns,
            dropna=False,
        )
        .agg(
            service_requests=(
                "service_requests",
                "sum",
            ),
            closed_status_requests=(
                "closed_status_requests",
                "sum",
            ),
            requests_with_closed_date=(
                "requests_with_closed_date",
                "sum",
            ),
            valid_resolution_time_requests=(
                "valid_resolution_time_requests",
                "sum",
            ),
            resolution_hours_sum=(
                "resolution_hours_sum",
                "sum",
            ),
        )
        .reset_index()
    )

    # --------------------------------------------------------
    # Final analytical metrics
    # --------------------------------------------------------

    monthly["closure_rate_pct"] = (
        monthly[
            "closed_status_requests"
        ]
        /
        monthly[
            "service_requests"
        ]
        * 100
    ).round(2)

    monthly[
        "closed_date_rate_pct"
    ] = (
        monthly[
            "requests_with_closed_date"
        ]
        /
        monthly[
            "service_requests"
        ]
        * 100
    ).round(2)

    monthly["avg_resolution_hours"] = (
        monthly[
            "resolution_hours_sum"
        ]
        /
        monthly[
            "valid_resolution_time_requests"
        ]
    ).where(
        monthly[
            "valid_resolution_time_requests"
        ] > 0
    ).round(3)

    # Internal helper no longer needed downstream.
    monthly = monthly.drop(
        columns=[
            "resolution_hours_sum",
        ]
    )

    monthly = (
        monthly
        .sort_values(
            group_columns
        )
        .reset_index(
            drop=True
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    monthly.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Input historical rows:",
        total_input_rows,
    )

    print(
        "Service requests represented:",
        int(
            monthly[
                "service_requests"
            ].sum()
        ),
    )

    print(
        "Monthly aggregate rows:",
        len(monthly),
    )

    print()
    print(
        "Minimum created date:",
        global_min_date,
    )

    print(
        "Maximum created date:",
        global_max_date,
    )

    print()
    print(
        "Years:",
        sorted(
            monthly["year"]
            .unique()
            .tolist()
        ),
    )

    print(
        "Agencies:",
        sorted(
            monthly["agency"]
            .unique()
            .tolist()
        ),
    )

    print(
        "Boroughs:",
        sorted(
            monthly[
                "borough_analysis"
            ]
            .unique()
            .tolist()
        ),
    )

    print()
    print(
        "Output file:",
        OUTPUT_FILE,
    )

    print()
    print("=" * 70)
    print(
        "SERVICE REQUESTS MONTHLY "
        "OPERATIONAL AGGREGATION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()
    