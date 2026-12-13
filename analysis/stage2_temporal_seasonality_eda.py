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

MONTHLY_FILE = (
    OUTPUT_FOLDER
    / "service_monthly_trends.csv"
)

SEASONALITY_FILE = (
    OUTPUT_FOLDER
    / "service_month_seasonality.csv"
)


COMMON_START = "2024-01"
COMMON_END = "2026-09"

MIN_SURVEY_RESPONSES = 100


MONTH_NAMES = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
}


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

    return df


def build_operational_monthly(service):

    service = service.copy()

    service["resolution_hours_weighted"] = (
        service["avg_resolution_hours"]
        * service["valid_resolution_time_requests"]
    )

    operational = (
        service.groupby(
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

    return operational


def build_customer_monthly(resolution):

    resolution = resolution.copy()

    resolution["satisfaction_score_weighted"] = (
        resolution["avg_satisfaction_score"]
        * resolution["survey_responses"]
    )

    customer = (
        resolution.groupby(
            [
                "year",
                "month",
                "year_month",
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

    return customer


def build_monthly_trends(
    operational,
    customer,
):

    join_keys = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
    ]

    # Keep every operational month.
    # Missing survey data remains missing rather than deleting the month.
    monthly = operational.merge(
        customer,
        on=join_keys,
        how="left",
        validate="one_to_one",
    )

    monthly["has_survey_data"] = (
        monthly["survey_responses"]
        .notna()
        .astype(int)
    )

    monthly = (
        monthly.sort_values(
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

    group_cols = [
        "agency",
        "complaint_type",
    ]

    monthly["request_volume_mom_pct"] = (
        monthly.groupby(
            group_cols
        )["service_requests"]
        .pct_change()
        * 100
    ).round(2)

    monthly["resolution_hours_mom_pct"] = (
        monthly.groupby(
            group_cols
        )["avg_resolution_hours"]
        .pct_change()
        * 100
    ).round(2)

    monthly["satisfaction_rate_change_pp"] = (
        monthly.groupby(
            group_cols
        )["satisfaction_rate_pct"]
        .diff()
    ).round(2)

    monthly["dissatisfaction_rate_change_pp"] = (
        monthly.groupby(
            group_cols
        )["dissatisfaction_rate_pct"]
        .diff()
    ).round(2)

    return monthly


def build_operational_seasonality(operational):

    df = operational.copy()

    df["resolution_hours_weighted"] = (
        df["avg_resolution_hours"]
        * df["valid_resolution_time_requests"]
    )

    seasonal = (
        df.groupby(
            [
                "agency",
                "complaint_type",
                "month",
            ]
        )
        .agg(
            years_observed=(
                "year",
                "nunique",
            ),
            total_requests=(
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

    seasonal["avg_monthly_requests"] = (
        seasonal["total_requests"]
        / seasonal["years_observed"]
    ).round(2)

    seasonal["avg_closure_rate_pct"] = (
        seasonal["closed_status_requests"]
        / seasonal["total_requests"]
        * 100
    ).round(2)

    seasonal["avg_resolution_hours"] = (
        seasonal["resolution_hours_weighted"]
        / seasonal["valid_resolution_time_requests"]
    ).round(2)

    seasonal = seasonal.drop(
        columns=[
            "resolution_hours_weighted",
        ]
    )

    return seasonal


def build_customer_seasonality(customer):

    df = customer.copy()

    df["satisfaction_score_weighted"] = (
        df["avg_satisfaction_score"]
        * df["survey_responses"]
    )

    seasonal = (
        df.groupby(
            [
                "agency",
                "complaint_type",
                "month",
            ]
        )
        .agg(
            customer_years_observed=(
                "year",
                "nunique",
            ),
            total_survey_responses=(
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

    seasonal["avg_satisfaction_score"] = (
        seasonal["satisfaction_score_weighted"]
        / seasonal["total_survey_responses"]
    ).round(3)

    seasonal["avg_satisfaction_rate_pct"] = (
        seasonal["satisfied_responses"]
        / seasonal["total_survey_responses"]
        * 100
    ).round(2)

    seasonal["avg_dissatisfaction_rate_pct"] = (
        seasonal["dissatisfied_responses"]
        / seasonal["total_survey_responses"]
        * 100
    ).round(2)

    seasonal = seasonal.drop(
        columns=[
            "satisfaction_score_weighted",
        ]
    )

    return seasonal


def build_seasonality(
    operational,
    customer,
):

    operational_seasonality = (
        build_operational_seasonality(
            operational
        )
    )

    customer_seasonality = (
        build_customer_seasonality(
            customer
        )
    )

    seasonality = operational_seasonality.merge(
        customer_seasonality,
        on=[
            "agency",
            "complaint_type",
            "month",
        ],
        how="left",
        validate="one_to_one",
    )

    seasonality["month_name"] = (
        seasonality["month"]
        .map(MONTH_NAMES)
    )

    return seasonality


def main():

    print()
    print("=" * 75)
    print(
        "CITYSIGNAL STAGE 2 - TEMPORAL & SEASONALITY EDA"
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

    operational = build_operational_monthly(
        service.copy()
    )

    customer = build_customer_monthly(
        resolution.copy()
    )

    monthly = build_monthly_trends(
        operational.copy(),
        customer.copy(),
    )

    seasonality = build_seasonality(
        operational.copy(),
        customer.copy(),
    )

    monthly.to_csv(
        MONTHLY_FILE,
        index=False,
    )

    seasonality.to_csv(
        SEASONALITY_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    duplicate_operational = int(
        operational.duplicated(
            subset=[
                "year_month",
                "agency",
                "complaint_type",
            ]
        ).sum()
    )

    duplicate_customer = int(
        customer.duplicated(
            subset=[
                "year_month",
                "agency",
                "complaint_type",
            ]
        ).sum()
    )

    months_with_survey = int(
        monthly["has_survey_data"]
        .sum()
    )

    months_without_survey = int(
        (
            monthly["has_survey_data"]
            == 0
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
        "Operational service-month rows:",
        len(operational),
    )

    print(
        "Customer-experience service-month rows:",
        len(customer),
    )

    print(
        "Combined monthly rows:",
        len(monthly),
    )

    print(
        "Months with survey data:",
        months_with_survey,
    )

    print(
        "Months without survey data:",
        months_without_survey,
    )

    print(
        "Duplicate operational service-month groups:",
        duplicate_operational,
    )

    print(
        "Duplicate customer service-month groups:",
        duplicate_customer,
    )

    # --------------------------------------------------------
    # Peak operational month
    # --------------------------------------------------------

    print()
    print("=" * 75)
    print(
        "PEAK REQUEST MONTH BY SERVICE"
    )
    print("=" * 75)

    peak_requests = (
        operational.loc[
            operational.groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )["service_requests"]
            .idxmax()
        ][
            [
                "agency",
                "complaint_type",
                "year_month",
                "service_requests",
            ]
        ]
    )

    print(
        peak_requests.to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # Reliable worst satisfaction month
    # --------------------------------------------------------

    reliable_customer = customer[
        customer["survey_responses"]
        >= MIN_SURVEY_RESPONSES
    ].copy()

    print()
    print("=" * 75)
    print(
        "LOWEST SATISFACTION MONTH BY SERVICE "
        f"(MIN {MIN_SURVEY_RESPONSES} RESPONSES)"
    )
    print("=" * 75)

    worst_satisfaction = (
        reliable_customer.loc[
            reliable_customer.groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )["satisfaction_rate_pct"]
            .idxmin()
        ][
            [
                "agency",
                "complaint_type",
                "year_month",
                "satisfaction_rate_pct",
                "survey_responses",
            ]
        ]
    )

    print(
        worst_satisfaction.to_string(
            index=False
        )
    )

    low_sample_months = int(
        (
            customer["survey_responses"]
            < MIN_SURVEY_RESPONSES
        ).sum()
    )

    print()
    print(
        "Customer-experience months below "
        f"{MIN_SURVEY_RESPONSES} responses:",
        low_sample_months,
    )

    # --------------------------------------------------------
    # Calendar-month request pattern
    # --------------------------------------------------------

    print()
    print("=" * 75)
    print(
        "STRONGEST CALENDAR MONTH BY REQUEST VOLUME"
    )
    print("=" * 75)

    strongest_season = (
        seasonality.loc[
            seasonality.groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )["avg_monthly_requests"]
            .idxmax()
        ][
            [
                "agency",
                "complaint_type",
                "month_name",
                "years_observed",
                "avg_monthly_requests",
            ]
        ]
    )

    print(
        strongest_season.to_string(
            index=False
        )
    )

    print()
    print(
        "NOTE: Calendar-month patterns are descriptive."
    )

    print(
        "The available history provides only 2-3 observations "
        "per calendar month, so these patterns are not treated "
        "as proven seasonality."
    )

    print()
    print(
        "Monthly trends saved to:",
        MONTHLY_FILE,
    )

    print(
        "Seasonality summary saved to:",
        SEASONALITY_FILE,
    )

    print()
    print("=" * 75)
    print(
        "TEMPORAL & SEASONALITY EDA COMPLETE"
    )
    print("=" * 75)


if __name__ == "__main__":
    main()