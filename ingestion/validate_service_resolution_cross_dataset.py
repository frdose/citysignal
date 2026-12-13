from pathlib import Path

import pandas as pd


CROSS_FILE = Path(
    r"D:\CitySignal_Data\processed\cross_dataset"
    r"\service_requests_resolution_monthly_cross_dataset.csv"
)

EXPECTED_ROWS = 813
EXPECTED_SURVEY_RESPONSES = 160701
EXPECTED_SERVICE_REQUESTS = 2792891
EXPECTED_CORE_BOROUGH_ROWS = 812
EXPECTED_UNKNOWN_BOROUGH_ROWS = 1

EXPECTED_AGENCIES = {
    "NYPD",
    "HPD",
    "DSNY",
    "DOT",
    "DPR",
}

EXPECTED_SERVICES = {
    ("NYPD", "ILLEGAL PARKING"),
    ("HPD", "HEAT/HOT WATER"),
    ("DSNY", "MISSED COLLECTION"),
    ("DOT", "STREET CONDITION"),
    ("DPR", "DAMAGED TREE"),
}

EXPECTED_BOROUGHS = {
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
    "UNKNOWN",
}


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL SERVICE + RESOLUTION "
        "CROSS-DATASET FINAL VALIDATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        CROSS_FILE,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # 1. Row count
    # --------------------------------------------------------

    row_count_match = (
        len(df) == EXPECTED_ROWS
    )

    print()
    print(
        "Expected row count match:",
        row_count_match,
    )

    # --------------------------------------------------------
    # 2. Unique analytical grain
    # --------------------------------------------------------

    key_columns = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
        "borough",
    ]

    duplicate_groups = int(
        df.duplicated(
            subset=key_columns
        ).sum()
    )

    print(
        "Duplicate analytical groups:",
        duplicate_groups,
    )

    # --------------------------------------------------------
    # 3. Total representation
    # --------------------------------------------------------

    survey_total = int(
        df["survey_responses"].sum()
    )

    service_total = int(
        df["service_requests"].sum()
    )

    print()
    print(
        "Survey responses represented:",
        survey_total,
    )

    print(
        "Expected survey responses:",
        EXPECTED_SURVEY_RESPONSES,
    )

    print(
        "Service requests represented:",
        service_total,
    )

    print(
        "Expected service requests:",
        EXPECTED_SERVICE_REQUESTS,
    )

    # --------------------------------------------------------
    # 4. Agency / service coverage
    # --------------------------------------------------------

    actual_agencies = set(
        df["agency"]
        .dropna()
        .unique()
    )

    actual_services = set(
        zip(
            df["agency"],
            df["complaint_type"],
        )
    )

    unexpected_agencies = (
        actual_agencies
        - EXPECTED_AGENCIES
    )

    missing_agencies = (
        EXPECTED_AGENCIES
        - actual_agencies
    )

    unexpected_services = (
        actual_services
        - EXPECTED_SERVICES
    )

    missing_services = (
        EXPECTED_SERVICES
        - actual_services
    )

    print()
    print(
        "Unexpected agencies:",
        unexpected_agencies,
    )

    print(
        "Missing agencies:",
        missing_agencies,
    )

    print(
        "Unexpected services:",
        unexpected_services,
    )

    print(
        "Missing services:",
        missing_services,
    )

    # --------------------------------------------------------
    # 5. Borough coverage
    # --------------------------------------------------------

    actual_boroughs = set(
        df["borough"]
        .dropna()
        .unique()
    )

    unexpected_boroughs = (
        actual_boroughs
        - EXPECTED_BOROUGHS
    )

    core_borough_rows = int(
        df["is_core_borough"].sum()
    )

    unknown_borough_rows = int(
        (
            df["is_core_borough"] == 0
        ).sum()
    )

    print()
    print(
        "Unexpected boroughs:",
        unexpected_boroughs,
    )

    print(
        "Core-borough rows:",
        core_borough_rows,
    )

    print(
        "Unknown-borough rows:",
        unknown_borough_rows,
    )

    # --------------------------------------------------------
    # 6. Operational count consistency
    # --------------------------------------------------------

    closed_too_large = int(
        (
            df["closed_status_requests"]
            > df["service_requests"]
        ).sum()
    )

    unresolved_invalid = int(
        (
            df["unresolved_status_requests"]
            != (
                df["service_requests"]
                - df["closed_status_requests"]
            )
        ).sum()
    )

    closed_date_too_large = int(
        (
            df["requests_with_closed_date"]
            > df["service_requests"]
        ).sum()
    )

    resolution_count_too_large = int(
        (
            df["valid_resolution_time_requests"]
            > df["service_requests"]
        ).sum()
    )

    print()
    print(
        "Closed count > service requests:",
        closed_too_large,
    )

    print(
        "Invalid unresolved count:",
        unresolved_invalid,
    )

    print(
        "Closed-date count > service requests:",
        closed_date_too_large,
    )

    print(
        "Resolution-time count > service requests:",
        resolution_count_too_large,
    )

    # --------------------------------------------------------
    # 7. Satisfaction count consistency
    # --------------------------------------------------------

    satisfied_too_large = int(
        (
            df["satisfied_responses"]
            > df["survey_responses"]
        ).sum()
    )

    dissatisfied_too_large = int(
        (
            df["dissatisfied_responses"]
            > df["survey_responses"]
        ).sum()
    )

    reason_too_large = int(
        (
            df["responses_with_dissatisfaction_reason"]
            > df["survey_responses"]
        ).sum()
    )

    print()
    print(
        "Satisfied count > survey responses:",
        satisfied_too_large,
    )

    print(
        "Dissatisfied count > survey responses:",
        dissatisfied_too_large,
    )

    print(
        "Reason count > survey responses:",
        reason_too_large,
    )

    # --------------------------------------------------------
    # 8. Rate validation
    # --------------------------------------------------------

    rate_columns = [
        "closure_rate_pct",
        "closed_date_rate_pct",
        "satisfaction_rate_pct",
        "dissatisfaction_rate_pct",
    ]

    invalid_rates = 0

    print()
    print("--- RATE CHECK ---")

    for column in rate_columns:

        invalid = int(
            (
                df[column].notna()
                & ~df[column].between(
                    0,
                    100,
                )
            ).sum()
        )

        invalid_rates += invalid

        print(
            column,
            "invalid:",
            invalid,
        )

    # --------------------------------------------------------
    # 9. Satisfaction score
    # --------------------------------------------------------

    invalid_satisfaction_score = int(
        (
            df["avg_satisfaction_score"]
            .notna()
            & ~df[
                "avg_satisfaction_score"
            ].between(
                1,
                5,
            )
        ).sum()
    )

    print()
    print(
        "Invalid average satisfaction scores:",
        invalid_satisfaction_score,
    )

    # --------------------------------------------------------
    # 10. Resolution-time validation
    # --------------------------------------------------------

    invalid_resolution_hours = int(
        (
            df["avg_resolution_hours"]
            .notna()
            & (
                df["avg_resolution_hours"]
                < 0
            )
        ).sum()
    )

    print(
        "Negative average resolution hours:",
        invalid_resolution_hours,
    )

    # --------------------------------------------------------
    # 11. Satisfaction balance consistency
    # --------------------------------------------------------

    expected_balance = (
        df["satisfaction_rate_pct"]
        - df["dissatisfaction_rate_pct"]
    ).round(2)

    stored_balance = (
        df["satisfaction_balance_pct"]
        .round(2)
    )

    invalid_balance = int(
        (
            expected_balance
            != stored_balance
        ).sum()
    )

    print(
        "Invalid satisfaction balance rows:",
        invalid_balance,
    )

    # --------------------------------------------------------
    # 12. Date range
    # --------------------------------------------------------

    minimum_month = str(
        df["year_month"].min()
    )

    maximum_month = str(
        df["year_month"].max()
    )

    print()
    print(
        "Minimum year_month:",
        minimum_month,
    )

    print(
        "Maximum year_month:",
        maximum_month,
    )

    # --------------------------------------------------------
    # 13. Coverage by service
    # --------------------------------------------------------

    print()
    print("--- ROW COVERAGE BY SERVICE ---")

    print(
        df.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )
        .size()
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert duplicate_groups == 0

    assert (
        survey_total
        == EXPECTED_SURVEY_RESPONSES
    )

    assert (
        service_total
        == EXPECTED_SERVICE_REQUESTS
    )

    assert len(
        unexpected_agencies
    ) == 0

    assert len(
        missing_agencies
    ) == 0

    assert len(
        unexpected_services
    ) == 0

    assert len(
        missing_services
    ) == 0

    assert len(
        unexpected_boroughs
    ) == 0

    assert (
        core_borough_rows
        == EXPECTED_CORE_BOROUGH_ROWS
    )

    assert (
        unknown_borough_rows
        == EXPECTED_UNKNOWN_BOROUGH_ROWS
    )

    assert closed_too_large == 0
    assert unresolved_invalid == 0
    assert closed_date_too_large == 0
    assert resolution_count_too_large == 0

    assert satisfied_too_large == 0
    assert dissatisfied_too_large == 0
    assert reason_too_large == 0

    assert invalid_rates == 0
    assert invalid_satisfaction_score == 0
    assert invalid_resolution_hours == 0
    assert invalid_balance == 0

    assert minimum_month == "2024-01"
    assert maximum_month == "2026-09"

    print()
    print("=" * 70)
    print(
        "SERVICE + RESOLUTION CROSS-DATASET "
        "FINAL VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()