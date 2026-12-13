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


def normalize_keys(df):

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
        "CITYSIGNAL NORMALIZED CROSS-DATASET COVERAGE CHECK"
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

    service = normalize_keys(
        service
    )

    resolution = normalize_keys(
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

    print()
    print(
        "Service aggregate rows:",
        len(service),
    )

    print(
        "Resolution aggregate rows:",
        len(resolution),
    )

    # --------------------------------------------------------
    # 1. Normalized value check
    # --------------------------------------------------------

    print()
    print("--- NORMALIZED COMPLAINT TYPES ---")

    print("Service:")

    print(
        sorted(
            service[
                "complaint_type_join"
            ]
            .unique()
            .tolist()
        )
    )

    print("Resolution:")

    print(
        sorted(
            resolution[
                "complaint_type_join"
            ]
            .unique()
            .tolist()
        )
    )

    # --------------------------------------------------------
    # 2. Key coverage
    # --------------------------------------------------------

    service_keys = (
        service[
            join_keys
        ]
        .drop_duplicates()
    )

    resolution_keys = (
        resolution[
            join_keys
        ]
        .drop_duplicates()
    )

    comparison = service_keys.merge(
        resolution_keys,
        on=join_keys,
        how="outer",
        indicator=True,
    )

    common = comparison[
        comparison["_merge"] == "both"
    ].copy()

    service_only = comparison[
        comparison["_merge"] == "left_only"
    ].copy()

    resolution_only = comparison[
        comparison["_merge"] == "right_only"
    ].copy()

    print()
    print("--- NORMALIZED MONTHLY KEY ALIGNMENT ---")

    print(
        "Common monthly groups:",
        len(common),
    )

    print(
        "Service-only monthly groups:",
        len(service_only),
    )

    print(
        "Resolution-only monthly groups:",
        len(resolution_only),
    )

    # --------------------------------------------------------
    # 3. Common groups by service
    # --------------------------------------------------------

    print()
    print("--- COMMON GROUPS BY SERVICE ---")

    common_by_service = (
        common.groupby(
            [
                "agency_join",
                "complaint_type_join",
            ]
        )
        .size()
        .reset_index(
            name="common_groups"
        )
    )

    print(
        common_by_service.to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # 4. Common groups by year
    # --------------------------------------------------------

    print()
    print("--- COMMON GROUPS BY YEAR ---")

    print(
        common[
            "year"
        ]
        .value_counts()
        .sort_index()
    )

    # --------------------------------------------------------
    # 5. Resolution survey coverage
    # --------------------------------------------------------

    common_resolution = resolution.merge(
        common[
            join_keys
        ],
        on=join_keys,
        how="inner",
    )

    represented_survey_responses = int(
        common_resolution[
            "survey_responses"
        ].sum()
    )

    total_survey_responses = int(
        resolution[
            "survey_responses"
        ].sum()
    )

    resolution_coverage = (
        represented_survey_responses
        / total_survey_responses
        * 100
    )

    print()
    print(
        "--- RESOLUTION SATISFACTION COVERAGE ---"
    )

    print(
        "Survey responses in common groups:",
        represented_survey_responses,
    )

    print(
        "Total survey responses:",
        total_survey_responses,
    )

    print(
        "Coverage:",
        round(
            resolution_coverage,
            2,
        ),
        "%",
    )

    # --------------------------------------------------------
    # 6. Service Request coverage
    # --------------------------------------------------------

    common_service = service.merge(
        common[
            join_keys
        ],
        on=join_keys,
        how="inner",
    )

    represented_requests = int(
        common_service[
            "service_requests"
        ].sum()
    )

    total_requests = int(
        service[
            "service_requests"
        ].sum()
    )

    request_coverage = (
        represented_requests
        / total_requests
        * 100
    )

    print()
    print(
        "--- SERVICE REQUEST COVERAGE ---"
    )

    print(
        "Requests in common groups:",
        represented_requests,
    )

    print(
        "Total service requests:",
        total_requests,
    )

    print(
        "Coverage:",
        round(
            request_coverage,
            2,
        ),
        "%",
    )

    # --------------------------------------------------------
    # 7. Resolution-only groups
    # --------------------------------------------------------

    print()
    print(
        "--- RESOLUTION-ONLY GROUP SAMPLE ---"
    )

    if len(resolution_only) == 0:

        print(
            "None"
        )

    else:

        print(
            resolution_only[
                join_keys
            ]
            .head(20)
            .to_string(
                index=False
            )
        )

    # --------------------------------------------------------
    # 8. Service-only groups
    # --------------------------------------------------------

    print()
    print(
        "--- SERVICE-ONLY GROUP SAMPLE ---"
    )

    if len(service_only) == 0:

        print(
            "None"
        )

    else:

        print(
            service_only[
                join_keys
            ]
            .head(20)
            .to_string(
                index=False
            )
        )

    print()
    print("=" * 70)
    print(
        "NORMALIZED CROSS-DATASET COVERAGE CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()