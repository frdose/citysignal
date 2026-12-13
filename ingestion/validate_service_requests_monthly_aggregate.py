from pathlib import Path

import pandas as pd


AGGREGATE_FILE = Path(
    r"D:\CitySignal_Data\processed\service_requests"
    r"\service_requests_monthly_aggregate.csv"
)

EXPECTED_TOTAL_REQUESTS = 2799178

EXPECTED_SERVICE_COUNTS = {
    ("NYPD", "ILLEGAL PARKING"): 1551745,
    ("HPD", "HEAT/HOT WATER"): 796077,
    ("DOT", "STREET CONDITION"): 248114,
    ("DSNY", "MISSED COLLECTION"): 103071,
    ("DPR", "DAMAGED TREE"): 100171,
}

EXPECTED_YEARS = {
    2024,
    2025,
    2026,
}

EXPECTED_BOROUGHS = {
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
    "UNSPECIFIED",
}


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL SERVICE REQUESTS "
        "MONTHLY AGGREGATE VALIDATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        AGGREGATE_FILE,
        low_memory=False,
    )

    print()
    print(
        "Aggregate rows:",
        len(df),
    )

    # --------------------------------------------------------
    # 1. Total request representation
    # --------------------------------------------------------

    total_requests = int(
        df["service_requests"].sum()
    )

    print()
    print(
        "Service requests represented:",
        total_requests,
    )

    print(
        "Expected requests:",
        EXPECTED_TOTAL_REQUESTS,
    )

    total_match = (
        total_requests
        == EXPECTED_TOTAL_REQUESTS
    )

    print(
        "Total request count match:",
        total_match,
    )

    # --------------------------------------------------------
    # 2. Duplicate aggregate groups
    # --------------------------------------------------------

    group_columns = [
        "year",
        "month",
        "year_month",
        "agency",
        "complaint_type",
        "borough_analysis",
    ]

    duplicate_groups = int(
        df.duplicated(
            subset=group_columns
        ).sum()
    )

    print()
    print(
        "Duplicate aggregate groups:",
        duplicate_groups,
    )

    # --------------------------------------------------------
    # 3. Year validation
    # --------------------------------------------------------

    actual_years = set(
        df["year"]
        .dropna()
        .astype(int)
        .unique()
    )

    unexpected_years = (
        actual_years
        - EXPECTED_YEARS
    )

    missing_years = (
        EXPECTED_YEARS
        - actual_years
    )

    print()
    print(
        "Unexpected years:",
        unexpected_years,
    )

    print(
        "Missing years:",
        missing_years,
    )

    # --------------------------------------------------------
    # 4. Borough validation
    # --------------------------------------------------------

    actual_boroughs = set(
        df["borough_analysis"]
        .dropna()
        .unique()
    )

    unexpected_boroughs = (
        actual_boroughs
        - EXPECTED_BOROUGHS
    )

    print()
    print(
        "Unexpected boroughs:",
        unexpected_boroughs,
    )

    # --------------------------------------------------------
    # 5. Exact agency / complaint pairs
    # --------------------------------------------------------

    actual_pairs = set(
        zip(
            df["agency"],
            df["complaint_type"],
        )
    )

    expected_pairs = set(
        EXPECTED_SERVICE_COUNTS.keys()
    )

    unexpected_pairs = (
        actual_pairs
        - expected_pairs
    )

    missing_pairs = (
        expected_pairs
        - actual_pairs
    )

    print()
    print(
        "Unexpected service pairs:",
        unexpected_pairs,
    )

    print(
        "Missing service pairs:",
        missing_pairs,
    )

    # --------------------------------------------------------
    # 6. Service totals
    # --------------------------------------------------------

    print()
    print("--- SERVICE TOTAL CHECK ---")

    service_totals = (
        df.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )["service_requests"]
        .sum()
    )

    service_count_errors = 0

    for pair, expected in (
        EXPECTED_SERVICE_COUNTS.items()
    ):

        actual = int(
            service_totals.get(
                pair,
                0,
            )
        )

        match = (
            actual == expected
        )

        if not match:
            service_count_errors += 1

        print(
            pair,
            "| actual:",
            actual,
            "| expected:",
            expected,
            "| match:",
            match,
        )

    # --------------------------------------------------------
    # 7. Internal count consistency
    # --------------------------------------------------------

    closed_status_too_large = int(
        (
            df["closed_status_requests"]
            > df["service_requests"]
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
            df[
                "valid_resolution_time_requests"
            ]
            > df["service_requests"]
        ).sum()
    )

    print()
    print(
        "Closed-status count > total:",
        closed_status_too_large,
    )

    print(
        "Closed-date count > total:",
        closed_date_too_large,
    )

    print(
        "Valid-resolution count > total:",
        resolution_count_too_large,
    )

    # --------------------------------------------------------
    # 8. Rate validation
    # --------------------------------------------------------

    invalid_closure_rates = int(
        (
            ~df["closure_rate_pct"]
            .between(
                0,
                100,
            )
        ).sum()
    )

    invalid_closed_date_rates = int(
        (
            ~df["closed_date_rate_pct"]
            .between(
                0,
                100,
            )
        ).sum()
    )

    print()
    print(
        "Invalid closure rates:",
        invalid_closure_rates,
    )

    print(
        "Invalid closed-date rates:",
        invalid_closed_date_rates,
    )

    # --------------------------------------------------------
    # 9. Resolution-time validation
    # --------------------------------------------------------

    invalid_resolution_average = int(
        (
            df["avg_resolution_hours"]
            .notna()
            &
            (
                df["avg_resolution_hours"]
                < 0
            )
        ).sum()
    )

    missing_avg_with_valid_rows = int(
        (
            (
                df[
                    "valid_resolution_time_requests"
                ] > 0
            )
            &
            df[
                "avg_resolution_hours"
            ].isna()
        ).sum()
    )

    print()
    print(
        "Negative average resolution hours:",
        invalid_resolution_average,
    )

    print(
        "Missing avg resolution "
        "with valid resolution rows:",
        missing_avg_with_valid_rows,
    )

    # --------------------------------------------------------
    # 10. year_month consistency
    # --------------------------------------------------------

    expected_year_month = (
        df["year"]
        .astype(int)
        .astype(str)
        + "-"
        + df["month"]
        .astype(int)
        .astype(str)
        .str.zfill(2)
    )

    invalid_year_month = int(
        (
            df["year_month"]
            .astype(str)
            != expected_year_month
        ).sum()
    )

    print()
    print(
        "Invalid year_month rows:",
        invalid_year_month,
    )

    # --------------------------------------------------------
    # 11. Partial-year awareness
    # --------------------------------------------------------

    months_2026 = sorted(
        df.loc[
            df["year"] == 2026,
            "month",
        ]
        .astype(int)
        .unique()
        .tolist()
    )

    print()
    print(
        "Months represented in 2026:",
        months_2026,
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert total_match
    assert duplicate_groups == 0

    assert len(
        unexpected_years
    ) == 0

    assert len(
        missing_years
    ) == 0

    assert len(
        unexpected_boroughs
    ) == 0

    assert len(
        unexpected_pairs
    ) == 0

    assert len(
        missing_pairs
    ) == 0

    assert service_count_errors == 0

    assert closed_status_too_large == 0
    assert closed_date_too_large == 0
    assert resolution_count_too_large == 0

    assert invalid_closure_rates == 0
    assert invalid_closed_date_rates == 0

    assert invalid_resolution_average == 0
    assert missing_avg_with_valid_rows == 0

    assert invalid_year_month == 0

    print()
    print("=" * 70)
    print(
        "SERVICE REQUESTS MONTHLY "
        "AGGREGATE VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()