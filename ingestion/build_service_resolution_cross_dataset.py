from pathlib import Path

import pandas as pd


SERVICE_FILE = Path(
    r"D:\CitySignal_Data\processed\service_requests"
    r"\service_requests_monthly_aggregate.csv"
)

RESOLUTION_FILE = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
    r"\resolution_satisfaction_monthly_aggregate.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\processed\cross_dataset"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_FILE = (
    OUTPUT_FOLDER
    / "service_requests_resolution_monthly_cross_dataset.csv"
)


CORE_BOROUGHS = {
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
}


def normalize_join_keys(df):

    df = df.copy()

    df["agency_join"] = (
        df["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["complaint_type_join"] = (
        df["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["borough_join"] = (
        df["borough_analysis"]
        .astype(str)
        .str.strip()
        .str.upper()
        .replace(
            {
                "UNSPECIFIED": "UNKNOWN",
            }
        )
    )

    df["year_month_join"] = (
        df["year_month"]
        .astype(str)
        .str.strip()
    )

    df["year"] = pd.to_numeric(
        df["year"],
        errors="coerce",
    ).astype("Int64")

    df["month"] = pd.to_numeric(
        df["month"],
        errors="coerce",
    ).astype("Int64")

    return df


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL SERVICE REQUESTS + "
        "RESOLUTION SATISFACTION CROSS-DATASET BUILD"
    )
    print("=" * 70)

    service = pd.read_csv(
        SERVICE_FILE,
        low_memory=False,
    )

    resolution = pd.read_csv(
        RESOLUTION_FILE,
        low_memory=False,
    )

    print()
    print(
        "Service aggregate rows:",
        len(service),
    )

    print(
        "Resolution aggregate rows:",
        len(resolution),
    )

    service = normalize_join_keys(
        service
    )

    resolution = normalize_join_keys(
        resolution
    )

    join_keys = [
        "year",
        "month",
        "year_month_join",
        "agency_join",
        "complaint_type_join",
        "borough_join",
    ]

    # --------------------------------------------------------
    # 1. Verify normalized keys remain unique
    # --------------------------------------------------------

    service_duplicate_keys = int(
        service.duplicated(
            subset=join_keys
        ).sum()
    )

    resolution_duplicate_keys = int(
        resolution.duplicated(
            subset=join_keys
        ).sum()
    )

    print()
    print(
        "Service duplicate normalized keys:",
        service_duplicate_keys,
    )

    print(
        "Resolution duplicate normalized keys:",
        resolution_duplicate_keys,
    )

    if service_duplicate_keys != 0:
        raise AssertionError(
            "Service normalized join keys are not unique."
        )

    if resolution_duplicate_keys != 0:
        raise AssertionError(
            "Resolution normalized join keys are not unique."
        )

    # --------------------------------------------------------
    # 2. Select analytical columns
    # --------------------------------------------------------

    service_columns = join_keys + [
        "service_requests",
        "closed_status_requests",
        "requests_with_closed_date",
        "valid_resolution_time_requests",
        "closure_rate_pct",
        "closed_date_rate_pct",
        "avg_resolution_hours",
    ]

    resolution_columns = join_keys + [
        "survey_responses",
        "avg_satisfaction_score",
        "satisfied_responses",
        "dissatisfied_responses",
        "responses_with_dissatisfaction_reason",
        "satisfaction_rate_pct",
        "dissatisfaction_rate_pct",
    ]

    # --------------------------------------------------------
    # 3. Inner join
    #
    # Resolution is fully covered by Service Requests.
    # No missing satisfaction values are fabricated.
    # --------------------------------------------------------

    cross = resolution[
        resolution_columns
    ].merge(
        service[
            service_columns
        ],
        on=join_keys,
        how="inner",
        validate="one_to_one",
    )

    # --------------------------------------------------------
    # 4. Canonical analytical dimensions
    # --------------------------------------------------------

    cross["agency"] = (
        cross["agency_join"]
    )

    cross["complaint_type"] = (
        cross["complaint_type_join"]
    )

    cross["borough"] = (
        cross["borough_join"]
    )

    cross["year_month"] = (
        cross["year_month_join"]
    )

    cross["is_core_borough"] = (
        cross["borough"]
        .isin(CORE_BOROUGHS)
        .astype(int)
    )

    # --------------------------------------------------------
    # 5. Additional safe analytical features
    # --------------------------------------------------------

    cross[
        "unresolved_status_requests"
    ] = (
        cross["service_requests"]
        - cross["closed_status_requests"]
    )

    cross[
        "satisfaction_balance_pct"
    ] = (
        cross["satisfaction_rate_pct"]
        - cross["dissatisfaction_rate_pct"]
    ).round(2)

    # --------------------------------------------------------
    # 6. Reorder columns
    # --------------------------------------------------------

    final_columns = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
        "borough",
        "is_core_borough",

        "service_requests",
        "closed_status_requests",
        "unresolved_status_requests",
        "requests_with_closed_date",
        "valid_resolution_time_requests",
        "closure_rate_pct",
        "closed_date_rate_pct",
        "avg_resolution_hours",

        "survey_responses",
        "avg_satisfaction_score",
        "satisfied_responses",
        "dissatisfied_responses",
        "responses_with_dissatisfaction_reason",
        "satisfaction_rate_pct",
        "dissatisfaction_rate_pct",
        "satisfaction_balance_pct",
    ]

    cross = cross[
        final_columns
    ].copy()

    cross = (
        cross
        .sort_values(
            [
                "year",
                "month",
                "agency",
                "complaint_type",
                "borough",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    # --------------------------------------------------------
    # 7. Save
    # --------------------------------------------------------

    cross.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Cross-dataset rows:",
        len(cross),
    )

    print(
        "Survey responses represented:",
        int(
            cross[
                "survey_responses"
            ].sum()
        ),
    )

    print(
        "Service requests represented:",
        int(
            cross[
                "service_requests"
            ].sum()
        ),
    )

    print(
        "Core-borough rows:",
        int(
            cross[
                "is_core_borough"
            ].sum()
        ),
    )

    print(
        "Unknown-borough rows:",
        int(
            (
                cross["is_core_borough"]
                == 0
            ).sum()
        ),
    )

    print()
    print(
        "Date range:",
        cross[
            "year_month"
        ].min(),
        "to",
        cross[
            "year_month"
        ].max(),
    )

    print()
    print(
        "Output file:",
        OUTPUT_FILE,
    )

    print()
    print("=" * 70)
    print(
        "SERVICE + RESOLUTION "
        "CROSS-DATASET BUILD COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()