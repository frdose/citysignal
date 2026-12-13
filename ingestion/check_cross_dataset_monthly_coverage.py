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


KEYS = [
    "year",
    "month",
    "year_month",
    "agency",
    "complaint_type",
    "borough_analysis",
]


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CROSS-DATASET MONTHLY COVERAGE CHECK"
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
    print("Service Requests aggregate rows:", len(service))
    print("Resolution Satisfaction aggregate rows:", len(resolution))

    # --------------------------------------------------------
    # 1. Standardize unknown borough label for comparison only
    # --------------------------------------------------------

    service["borough_join"] = (
        service["borough_analysis"]
        .astype(str)
        .str.strip()
        .str.upper()
        .replace(
            {
                "UNSPECIFIED": "UNKNOWN",
            }
        )
    )

    resolution["borough_join"] = (
        resolution["borough_analysis"]
        .astype(str)
        .str.strip()
        .str.upper()
        .replace(
            {
                "UNSPECIFIED": "UNKNOWN",
            }
        )
    )

    join_keys = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
        "borough_join",
    ]

    # --------------------------------------------------------
    # 2. Date coverage
    # --------------------------------------------------------

    print()
    print("--- DATE COVERAGE ---")

    print(
        "Service Requests year_month range:",
        service["year_month"].min(),
        "to",
        service["year_month"].max(),
    )

    print(
        "Resolution Satisfaction year_month range:",
        resolution["year_month"].min(),
        "to",
        resolution["year_month"].max(),
    )

    print()
    print("Service months by year:")

    print(
        service.groupby("year")["month"]
        .unique()
        .apply(
            lambda x: sorted(
                [int(v) for v in x]
            )
        )
    )

    print()
    print("Resolution months by year:")

    print(
        resolution.groupby("year")["month"]
        .unique()
        .apply(
            lambda x: sorted(
                [int(v) for v in x]
            )
        )
    )

    # --------------------------------------------------------
    # 3. Unknown borough counts
    # --------------------------------------------------------

    print()
    print("--- UNKNOWN BOROUGH COVERAGE ---")

    service_unknown = service[
        service["borough_join"] == "UNKNOWN"
    ]

    resolution_unknown = resolution[
        resolution["borough_join"] == "UNKNOWN"
    ]

    print(
        "Service aggregate rows with unknown borough:",
        len(service_unknown),
    )

    print(
        "Service requests in unknown borough:",
        int(
            service_unknown["service_requests"].sum()
        ),
    )

    print(
        "Resolution aggregate rows with unknown borough:",
        len(resolution_unknown),
    )

    print(
        "Resolution survey responses in unknown borough:",
        int(
            resolution_unknown["survey_responses"].sum()
        ),
    )

    # --------------------------------------------------------
    # 4. Key coverage comparison
    # --------------------------------------------------------

    service_keys = (
        service[join_keys]
        .drop_duplicates()
    )

    resolution_keys = (
        resolution[join_keys]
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
    ]

    service_only = comparison[
        comparison["_merge"] == "left_only"
    ]

    resolution_only = comparison[
        comparison["_merge"] == "right_only"
    ]

    print()
    print("--- MONTHLY KEY ALIGNMENT ---")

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
    # 5. Common groups by service
    # --------------------------------------------------------

    print()
    print("--- COMMON GROUPS BY SERVICE ---")

    common_by_service = (
        common.groupby(
            [
                "agency",
                "complaint_type",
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
    # 6. Common groups by year
    # --------------------------------------------------------

    print()
    print("--- COMMON GROUPS BY YEAR ---")

    print(
        common["year"]
        .value_counts()
        .sort_index()
    )

    # --------------------------------------------------------
    # 7. Coverage of survey responses in common keys
    # --------------------------------------------------------

    common_resolution = resolution.merge(
        common[join_keys],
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

    print()
    print("--- RESOLUTION SURVEY COVERAGE IN COMMON KEYS ---")

    print(
        "Survey responses in common monthly groups:",
        represented_survey_responses,
    )

    print(
        "Total survey responses:",
        total_survey_responses,
    )

    print(
        "Survey response coverage:",
        round(
            represented_survey_responses
            / total_survey_responses
            * 100,
            2,
        ),
        "%",
    )

    print()
    print("=" * 70)
    print(
        "CROSS-DATASET MONTHLY COVERAGE CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()