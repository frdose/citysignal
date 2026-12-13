from pathlib import Path

import pandas as pd


SERVICE_FILE = Path(
    r"D:\CitySignal_Data\processed\service_requests"
    r"\service_requests_monthly_aggregate.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

SERVICE_FILE_OUT = (
    OUTPUT_FOLDER
    / "unresolved_requests_by_service.csv"
)

BOROUGH_FILE_OUT = (
    OUTPUT_FOLDER
    / "unresolved_requests_by_service_borough.csv"
)

MONTHLY_FILE_OUT = (
    OUTPUT_FOLDER
    / "unresolved_requests_monthly.csv"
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


def add_unresolved_metrics(df):

    df = df.copy()

    df["unresolved_requests"] = (
        df["service_requests"]
        - df["closed_status_requests"]
    )

    df["unresolved_rate_pct"] = (
        df["unresolved_requests"]
        / df["service_requests"]
        * 100
    ).round(2)

    return df


def build_service_summary(df):

    summary = (
        df.groupby(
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
        )
        .reset_index()
    )

    summary = add_unresolved_metrics(
        summary
    )

    summary = (
        summary.sort_values(
            "unresolved_requests",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return summary


def build_borough_summary(df):

    core = df[
        df["borough_analysis"]
        .isin(
            CORE_BOROUGHS
        )
    ].copy()

    summary = (
        core.groupby(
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
        )
        .reset_index()
    )

    summary = add_unresolved_metrics(
        summary
    )

    return summary


def build_monthly_summary(df):

    summary = (
        df.groupby(
            [
                "year",
                "month",
                "year_month",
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
        )
        .reset_index()
    )

    summary = add_unresolved_metrics(
        summary
    )

    summary = (
        summary.sort_values(
            [
                "agency",
                "complaint_type",
                "year",
                "month",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    return summary


def main():

    print()
    print("=" * 80)
    print(
        "CITYSIGNAL STAGE 2 - "
        "UNRESOLVED REQUEST LOAD EDA"
    )
    print("=" * 80)

    df = pd.read_csv(
        SERVICE_FILE,
        low_memory=False,
    )

    df = normalize(
        df
    )

    df = df[
        df["year_month"].between(
            COMMON_START,
            COMMON_END,
        )
    ].copy()

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    invalid_closed = int(
        (
            df["closed_status_requests"]
            > df["service_requests"]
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
        "Aggregate rows:",
        len(df),
    )

    print(
        "Invalid rows where closed > total:",
        invalid_closed,
    )

    assert invalid_closed == 0

    # --------------------------------------------------------
    # Build outputs
    # --------------------------------------------------------

    service_summary = (
        build_service_summary(
            df.copy()
        )
    )

    borough_summary = (
        build_borough_summary(
            df.copy()
        )
    )

    monthly_summary = (
        build_monthly_summary(
            df.copy()
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    service_summary.to_csv(
        SERVICE_FILE_OUT,
        index=False,
    )

    borough_summary.to_csv(
        BOROUGH_FILE_OUT,
        index=False,
    )

    monthly_summary.to_csv(
        MONTHLY_FILE_OUT,
        index=False,
    )

    # --------------------------------------------------------
    # Output
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print(
        "UNRESOLVED REQUEST LOAD BY SERVICE"
    )
    print("=" * 80)

    print(
        service_summary.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "WORST BOROUGH BY UNRESOLVED RATE"
    )
    print("=" * 80)

    worst_borough = (
        borough_summary.loc[
            borough_summary.groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )["unresolved_rate_pct"]
            .idxmax()
        ]
        [
            [
                "agency",
                "complaint_type",
                "borough_analysis",
                "service_requests",
                "unresolved_requests",
                "unresolved_rate_pct",
            ]
        ]
    )

    print(
        worst_borough.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "HIGHEST MONTHLY UNRESOLVED RATE "
        "BY SERVICE"
    )
    print("=" * 80)

    worst_month = (
        monthly_summary.loc[
            monthly_summary.groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )["unresolved_rate_pct"]
            .idxmax()
        ]
        [
            [
                "agency",
                "complaint_type",
                "year_month",
                "service_requests",
                "unresolved_requests",
                "unresolved_rate_pct",
            ]
        ]
    )

    print(
        worst_month.to_string(
            index=False
        )
    )

    print()
    print(
        "IMPORTANT:"
    )

    print(
        "- unresolved_requests = service_requests "
        "- closed_status_requests."
    )

    print(
        "- This is NOT a historical month-end backlog."
    )

    print(
        "- The monthly grouping represents requests "
        "created in each month and their recorded status."
    )

    print(
        "- Recent months may naturally have more unresolved "
        "requests because less time has elapsed for closure."
    )

    print()
    print(
        "Service summary saved to:",
        SERVICE_FILE_OUT,
    )

    print(
        "Borough summary saved to:",
        BOROUGH_FILE_OUT,
    )

    print(
        "Monthly summary saved to:",
        MONTHLY_FILE_OUT,
    )

    print()
    print("=" * 80)
    print(
        "UNRESOLVED REQUEST LOAD EDA COMPLETE"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()