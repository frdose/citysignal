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

SERVICE_SUMMARY_FILE = (
    OUTPUT_FOLDER
    / "service_level_baseline_summary.csv"
)

YEAR_SUMMARY_FILE = (
    OUTPUT_FOLDER
    / "year_level_baseline_summary.csv"
)


COMMON_START = "2024-01"
COMMON_END = "2026-09"


def normalize_service_keys(df):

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

    return df


def build_service_summary(
    service,
    resolution,
):

    # --------------------------------------------------------
    # Operational evidence
    # --------------------------------------------------------

    service["resolution_hours_weighted"] = (
        service["avg_resolution_hours"]
        * service["valid_resolution_time_requests"]
    )

    operational = (
        service.groupby(
            [
                "agency",
                "complaint_type",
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
            resolution_hours_weighted=(
                "resolution_hours_weighted",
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
        operational["resolution_hours_weighted"]
        / operational["valid_resolution_time_requests"]
    ).round(2)

    operational = operational.drop(
        columns=[
            "resolution_hours_weighted",
        ]
    )

    # --------------------------------------------------------
    # Resolution satisfaction evidence
    # --------------------------------------------------------

    resolution["satisfaction_score_weighted"] = (
        resolution["avg_satisfaction_score"]
        * resolution["survey_responses"]
    )

    customer = (
        resolution.groupby(
            [
                "agency",
                "complaint_type",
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
            satisfaction_score_weighted=(
                "satisfaction_score_weighted",
                "sum",
            ),
        )
        .reset_index()
    )

    customer["avg_satisfaction_score"] = (
        customer["satisfaction_score_weighted"]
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
            "satisfaction_score_weighted",
        ]
    )

    # --------------------------------------------------------
    # Combine service-level evidence
    # --------------------------------------------------------

    summary = operational.merge(
        customer,
        on=[
            "agency",
            "complaint_type",
        ],
        how="inner",
        validate="one_to_one",
    )

    total_requests = (
        summary["service_requests"]
        .sum()
    )

    summary["request_share_pct"] = (
        summary["service_requests"]
        / total_requests
        * 100
    ).round(2)

    summary = (
        summary.sort_values(
            "service_requests",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return summary


def build_year_summary(
    service,
    resolution,
):

    # --------------------------------------------------------
    # Operational yearly evidence
    # --------------------------------------------------------

    service["resolution_hours_weighted_year"] = (
        service["avg_resolution_hours"]
        * service["valid_resolution_time_requests"]
    )

    operational = (
        service.groupby(
            "year"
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
            resolution_hours_weighted=(
                "resolution_hours_weighted_year",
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
        operational["resolution_hours_weighted"]
        / operational["valid_resolution_time_requests"]
    ).round(2)

    operational = operational.drop(
        columns=[
            "resolution_hours_weighted",
        ]
    )

    # --------------------------------------------------------
    # Resolution satisfaction yearly evidence
    # --------------------------------------------------------

    resolution["satisfaction_score_weighted_year"] = (
        resolution["avg_satisfaction_score"]
        * resolution["survey_responses"]
    )

    customer = (
        resolution.groupby(
            "year"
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
            satisfaction_score_weighted=(
                "satisfaction_score_weighted_year",
                "sum",
            ),
        )
        .reset_index()
    )

    customer["avg_satisfaction_score"] = (
        customer["satisfaction_score_weighted"]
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
            "satisfaction_score_weighted",
        ]
    )

    return operational.merge(
        customer,
        on="year",
        how="inner",
        validate="one_to_one",
    )


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL STAGE 2 - BASELINE EDA"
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

    service = normalize_service_keys(
        service
    )

    resolution = normalize_service_keys(
        resolution
    )

    # --------------------------------------------------------
    # Use the same analytical window for both datasets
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

    print()
    print(
        "Common analytical window:",
        COMMON_START,
        "to",
        COMMON_END,
    )

    print()
    print(
        "Service Requests aggregate rows:",
        len(service),
    )

    print(
        "Resolution Satisfaction aggregate rows:",
        len(resolution),
    )

    print(
        "Total Service Requests:",
        int(
            service["service_requests"]
            .sum()
        ),
    )

    print(
        "Total Resolution Satisfaction responses:",
        int(
            resolution["survey_responses"]
            .sum()
        ),
    )

    # --------------------------------------------------------
    # Service-level baseline
    # --------------------------------------------------------

    service_summary = build_service_summary(
        service.copy(),
        resolution.copy(),
    )

    service_summary.to_csv(
        SERVICE_SUMMARY_FILE,
        index=False,
    )

    print()
    print("=" * 70)
    print("SERVICE-LEVEL BASELINE")
    print("=" * 70)

    display_columns = [
        "agency",
        "complaint_type",
        "service_requests",
        "request_share_pct",
        "closure_rate_pct",
        "avg_resolution_hours",
        "survey_responses",
        "avg_satisfaction_score",
        "satisfaction_rate_pct",
        "dissatisfaction_rate_pct",
    ]

    print(
        service_summary[
            display_columns
        ].to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # Year-level baseline
    # --------------------------------------------------------

    year_summary = build_year_summary(
        service.copy(),
        resolution.copy(),
    )

    year_summary.to_csv(
        YEAR_SUMMARY_FILE,
        index=False,
    )

    print()
    print("=" * 70)
    print("YEAR-LEVEL BASELINE")
    print("=" * 70)

    print(
        year_summary.to_string(
            index=False
        )
    )

    print()
    print(
        "IMPORTANT: 2026 is a partial year "
        "covering January through September only."
    )

    print()
    print(
        "Service summary saved to:",
        SERVICE_SUMMARY_FILE,
    )

    print(
        "Year summary saved to:",
        YEAR_SUMMARY_FILE,
    )

    print()
    print("=" * 70)
    print(
        "STAGE 2 BASELINE EDA COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()