from pathlib import Path

import pandas as pd


PROCESSED_FILE = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
    r"\resolution_satisfaction_2024_2026_processed.csv"
)

EXPECTED_ROWS = 160701

EXPECTED_SERVICES = {
    ("NYPD", "Illegal Parking"),
    ("HPD", "Heat/Hot Water"),
    ("DSNY", "Missed Collection"),
    ("DOT", "Street Condition"),
    ("DPR", "Damaged Tree"),
}

EXPECTED_SATISFACTION = {
    "Strongly Disagree",
    "Disagree",
    "Neutral",
    "Agree",
    "Strongly Agree",
}


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL RESOLUTION SATISFACTION "
        "FINAL VALIDATION"
    )
    print("=" * 70)

    if not PROCESSED_FILE.exists():
        raise FileNotFoundError(
            "Processed Resolution Satisfaction file not found."
        )

    df = pd.read_csv(
        PROCESSED_FILE,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # Row count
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
    # Unique key
    # --------------------------------------------------------

    duplicate_keys = int(
        df["unique_key"]
        .duplicated()
        .sum()
    )

    print(
        "Duplicate unique keys:",
        duplicate_keys,
    )

    # --------------------------------------------------------
    # Core years
    # --------------------------------------------------------

    invalid_year_rows = int(
        (
            ~df["year"]
            .isin(
                [
                    2024,
                    2025,
                    2026,
                ]
            )
        ).sum()
    )

    print(
        "Rows outside 2024-2026:",
        invalid_year_rows,
    )

    # --------------------------------------------------------
    # Core services
    # --------------------------------------------------------

    actual_services = set(
        zip(
            df["agency"],
            df["complaint_type"],
        )
    )

    unexpected_services = (
        actual_services
        - EXPECTED_SERVICES
    )

    print(
        "Unexpected services:",
        unexpected_services,
    )

    # --------------------------------------------------------
    # Satisfaction values
    # --------------------------------------------------------

    actual_satisfaction = set(
        df[
            "overall_satisfaction"
        ].dropna()
    )

    unexpected_satisfaction = (
        actual_satisfaction
        - EXPECTED_SATISFACTION
    )

    print(
        "Unexpected satisfaction values:",
        unexpected_satisfaction,
    )

    # --------------------------------------------------------
    # Satisfaction score
    # --------------------------------------------------------

    invalid_score_rows = int(
        (
            ~df["satisfaction_score"]
            .between(
                1,
                5,
            )
        ).sum()
    )

    print(
        "Invalid satisfaction scores:",
        invalid_score_rows,
    )

    # --------------------------------------------------------
    # Feature completeness
    # --------------------------------------------------------

    feature_columns = [
        "agency_name_standardized",
        "satisfaction_score",
        "satisfaction_group",
        "is_dissatisfied",
        "is_satisfied",
        "has_dissatisfaction_reason",
        "year_month",
    ]

    print()
    print("--- FEATURE MISSING VALUES ---")

    feature_missing = {}

    for column in feature_columns:

        missing = int(
            df[column]
            .isna()
            .sum()
        )

        feature_missing[column] = missing

        print(
            column,
            ":",
            missing,
        )

    # --------------------------------------------------------
    # Expected source missing values
    # --------------------------------------------------------

    print()
    print("--- PRESERVED SOURCE MISSING VALUES ---")

    print(
        "Blank descriptor:",
        int(
            df["descriptor"]
            .fillna("")
            .eq("")
            .sum()
        ),
    )

    print(
        "Blank borough:",
        int(
            df["borough"]
            .fillna("")
            .eq("")
            .sum()
        ),
    )

    print(
        "Blank resolution_description:",
        int(
            df["resolution_description"]
            .fillna("")
            .eq("")
            .sum()
        ),
    )

    print(
        "Blank dissatisfaction_reason:",
        int(
            df["dissatisfaction_reason"]
            .fillna("")
            .eq("")
            .sum()
        ),
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert duplicate_keys == 0
    assert invalid_year_rows == 0
    assert len(unexpected_services) == 0
    assert len(unexpected_satisfaction) == 0
    assert invalid_score_rows == 0
    assert all(
        value == 0
        for value in feature_missing.values()
    )

    print()
    print("=" * 70)
    print(
        "RESOLUTION SATISFACTION FINAL VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()