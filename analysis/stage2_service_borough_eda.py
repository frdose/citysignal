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
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

SUMMARY_FILE = (
    OUTPUT_FOLDER
    / "service_borough_baseline_summary.csv"
)

RANKING_FILE = (
    OUTPUT_FOLDER
    / "service_borough_rankings.csv"
)


COMMON_START = "2024-01"
COMMON_END = "2026-09"

CORE_BOROUGHS = [
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
]


def normalize(df):

    df = df.copy()

    df["agency"] = (
        df["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["complaint_type"] = (
        df["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["borough_analysis"] = (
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

    return df


def main():

    print()
    print("=" * 75)
    print(
        "CITYSIGNAL STAGE 2 - SERVICE x BOROUGH EDA"
    )
    print("=" * 75)

    service = pd.read_csv(
        SERVICE_FILE,
        low_memory=False,
    )

    resolution = pd.read_csv(
        RESOLUTION_FILE,
        low_memory=False,
    )

    service = normalize(service)
    resolution = normalize(resolution)

    # --------------------------------------------------------
    # Common analytical window
    # --------------------------------------------------------

    service = service[
        service["year_month"].between(
            COMMON_START,
            COMMON_END,
        )
    ].copy()

    resolution = resolution[
        resolution["year_month"].between(
            COMMON_START,
            COMMON_END,
        )
    ].copy()

    # Keep the five real boroughs for borough comparison.
    service = service[
        service["borough_analysis"].isin(
            CORE_BOROUGHS
        )
    ].copy()

    resolution = resolution[
        resolution["borough_analysis"].isin(
            CORE_BOROUGHS
        )
    ].copy()

    # --------------------------------------------------------
    # Operational evidence
    # --------------------------------------------------------

    service["weighted_resolution_hours"] = (
        service["avg_resolution_hours"]
        * service["valid_resolution_time_requests"]
    )

    operational = (
        service.groupby(
            [
                "agency",
                "complaint_type",
                "borough_analysis",
            ]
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
            valid_resolution_time_requests=(
                "valid_resolution_time_requests",
                "sum",
            ),
            weighted_resolution_hours=(
                "weighted_resolution_hours",
                "sum",
            ),
        )
        .reset_index()
    )

    operational["closure_rate_pct"] = (
        operational["closed_status_requests"]
        / operational["service_requests"]
        * 100
    ).round(2)

    operational["avg_resolution_hours"] = (
        operational["weighted_resolution_hours"]
        / operational["valid_resolution_time_requests"]
    ).round(2)

    operational = operational.drop(
        columns=[
            "weighted_resolution_hours",
        ]
    )

    # --------------------------------------------------------
    # Customer experience evidence
    # --------------------------------------------------------

    resolution["weighted_satisfaction_score"] = (
        resolution["avg_satisfaction_score"]
        * resolution["survey_responses"]
    )

    customer = (
        resolution.groupby(
            [
                "agency",
                "complaint_type",
                "borough_analysis",
            ]
        )
        .agg(
            survey_responses=(
                "survey_responses",
                "sum",
            ),
            satisfied_responses=(
                "satisfied_responses",
                "sum",
            ),
            dissatisfied_responses=(
                "dissatisfied_responses",
                "sum",
            ),
            weighted_satisfaction_score=(
                "weighted_satisfaction_score",
                "sum",
            ),
        )
        .reset_index()
    )

    customer["avg_satisfaction_score"] = (
        customer["weighted_satisfaction_score"]
        / customer["survey_responses"]
    ).round(3)

    customer["satisfaction_rate_pct"] = (
        customer["satisfied_responses"]
        / customer["survey_responses"]
        * 100
    ).round(2)

    customer["dissatisfaction_rate_pct"] = (
        customer["dissatisfied_responses"]
        / customer["survey_responses"]
        * 100
    ).round(2)

    customer = customer.drop(
        columns=[
            "weighted_satisfaction_score",
        ]
    )

    # --------------------------------------------------------
    # Combine operational + CX evidence
    # --------------------------------------------------------

    summary = operational.merge(
        customer,
        on=[
            "agency",
            "complaint_type",
            "borough_analysis",
        ],
        how="inner",
        validate="one_to_one",
    )

    # Share of each service's request volume by borough
    service_totals = (
        summary.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )["service_requests"]
        .transform("sum")
    )

    summary["borough_request_share_pct"] = (
        summary["service_requests"]
        / service_totals
        * 100
    ).round(2)

    summary = (
        summary.sort_values(
            [
                "agency",
                "complaint_type",
                "borough_analysis",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Rankings within each service
    # --------------------------------------------------------

    ranking = summary.copy()

    ranking[
        "resolution_time_rank_worst"
    ] = (
        ranking.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )["avg_resolution_hours"]
        .rank(
            method="dense",
            ascending=False,
        )
        .astype(int)
    )

    ranking[
        "dissatisfaction_rank_worst"
    ] = (
        ranking.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )["dissatisfaction_rate_pct"]
        .rank(
            method="dense",
            ascending=False,
        )
        .astype(int)
    )

    ranking[
        "satisfaction_rank_best"
    ] = (
        ranking.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )["satisfaction_rate_pct"]
        .rank(
            method="dense",
            ascending=False,
        )
        .astype(int)
    )

    ranking.to_csv(
        RANKING_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    duplicate_groups = int(
        summary.duplicated(
            subset=[
                "agency",
                "complaint_type",
                "borough_analysis",
            ]
        ).sum()
    )

    print()
    print(
        "Common analytical window:",
        COMMON_START,
        "to",
        COMMON_END,
    )

    print(
        "Service-borough rows:",
        len(summary),
    )

    print(
        "Duplicate service-borough groups:",
        duplicate_groups,
    )

    print()
    print("=" * 75)
    print("SERVICE x BOROUGH BASELINE")
    print("=" * 75)

    display_columns = [
        "agency",
        "complaint_type",
        "borough_analysis",
        "service_requests",
        "borough_request_share_pct",
        "closure_rate_pct",
        "avg_resolution_hours",
        "survey_responses",
        "satisfaction_rate_pct",
        "dissatisfaction_rate_pct",
    ]

    print(
        summary[
            display_columns
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 75)
    print("WORST BOROUGH BY RESOLUTION TIME")
    print("=" * 75)

    print(
        ranking[
            ranking[
                "resolution_time_rank_worst"
            ] == 1
        ][
            [
                "agency",
                "complaint_type",
                "borough_analysis",
                "avg_resolution_hours",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 75)
    print("WORST BOROUGH BY DISSATISFACTION")
    print("=" * 75)

    print(
        ranking[
            ranking[
                "dissatisfaction_rank_worst"
            ] == 1
        ][
            [
                "agency",
                "complaint_type",
                "borough_analysis",
                "dissatisfaction_rate_pct",
                "survey_responses",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print(
        "Summary saved to:",
        SUMMARY_FILE,
    )

    print(
        "Rankings saved to:",
        RANKING_FILE,
    )

    print()
    print("=" * 75)
    print(
        "SERVICE x BOROUGH EDA COMPLETE"
    )
    print("=" * 75)


if __name__ == "__main__":
    main()