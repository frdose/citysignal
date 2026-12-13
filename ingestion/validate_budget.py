from pathlib import Path

import pandas as pd


PROCESSED_FILE = Path(
    r"D:\CitySignal_Data\processed\budget"
    r"\expense_budget_core_2024_2026_processed.csv"
)

EXPECTED_ROWS = 31240

EXPECTED_TOTAL_MODIFIED_BUDGET = 37930565335

EXPECTED_NEGATIVE_MODIFIED_ROWS = 123
EXPECTED_ZERO_MODIFIED_ROWS = 6228
EXPECTED_SAVINGS_ROWS = 288

EXPECTED_AGENCIES = {
    "NYPD",
    "HPD",
    "DSNY",
    "DOT",
    "DPR",
}

EXPECTED_YEARS = {
    2024,
    2025,
    2026,
}

EXPECTED_PUBLICATIONS = {
    2024: "20230630",
    2025: "20240630",
    2026: "20250630",
}


NUMERIC_COLUMNS = [
    "adopted_budget_amount",
    "current_modified_budget_amount",
    "financial_plan_amount",
    "adopted_budget_position",
    "current_modified_budget_position",
    "financial_plan_position",
    "adopted_budget_number_of_contracts",
    "current_modified_budget_number_of_contracts",
    "financial_plan_number_of_contracts",
]


def main():

    print()
    print("=" * 70)
    print("CITYSIGNAL BUDGET FINAL VALIDATION")
    print("=" * 70)

    df = pd.read_csv(
        PROCESSED_FILE,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # 1. Row integrity
    # --------------------------------------------------------

    row_count_match = (
        len(df) == EXPECTED_ROWS
    )

    exact_duplicates = int(
        df.duplicated().sum()
    )

    print()
    print(
        "Expected row count match:",
        row_count_match,
    )

    print(
        "Exact duplicate rows:",
        exact_duplicates,
    )

    # --------------------------------------------------------
    # 2. Fiscal years
    # --------------------------------------------------------

    actual_years = set(
        df["fiscal_year"]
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
        "Unexpected fiscal years:",
        unexpected_years,
    )

    print(
        "Missing fiscal years:",
        missing_years,
    )

    # --------------------------------------------------------
    # 3. Publication snapshots
    # --------------------------------------------------------

    publication_errors = 0

    print()
    print("--- FISCAL YEAR / PUBLICATION CHECK ---")

    for year, expected_pub in (
        EXPECTED_PUBLICATIONS.items()
    ):

        year_df = df[
            df["fiscal_year"] == year
        ]

        publications = set(
            year_df["publication_date"]
            .astype(str)
            .unique()
        )

        expected_set = {
            expected_pub
        }

        valid = (
            publications
            == expected_set
        )

        if not valid:
            publication_errors += 1

        print(
            f"FY {year}:",
            publications,
            "| valid:",
            valid,
        )

    # --------------------------------------------------------
    # 4. Agency mapping
    # --------------------------------------------------------

    actual_agencies = set(
        df["citysignal_agency"]
        .dropna()
        .unique()
    )

    unexpected_agencies = (
        actual_agencies
        - EXPECTED_AGENCIES
    )

    missing_agencies = (
        EXPECTED_AGENCIES
        - actual_agencies
    )

    missing_agency_mapping = int(
        df["citysignal_agency"]
        .isna()
        .sum()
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
        "Rows with missing agency mapping:",
        missing_agency_mapping,
    )

    # --------------------------------------------------------
    # 5. Numeric completeness
    # --------------------------------------------------------

    print()
    print("--- NUMERIC FIELD CHECK ---")

    numeric_missing_total = 0

    for column in NUMERIC_COLUMNS:

        numeric = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        missing = int(
            numeric.isna().sum()
        )

        numeric_missing_total += missing

        print(
            column,
            "missing/non-numeric:",
            missing,
        )

    # --------------------------------------------------------
    # 6. Current modified budget conditions
    # --------------------------------------------------------

    modified = pd.to_numeric(
        df[
            "current_modified_budget_amount"
        ],
        errors="coerce",
    )

    total_modified = int(
        modified.sum()
    )

    negative_rows = int(
        (modified < 0).sum()
    )

    zero_rows = int(
        (modified == 0).sum()
    )

    print()
    print(
        "Current modified budget total:",
        total_modified,
    )

    print(
        "Expected total:",
        EXPECTED_TOTAL_MODIFIED_BUDGET,
    )

    print(
        "Total match:",
        total_modified
        == EXPECTED_TOTAL_MODIFIED_BUDGET,
    )

    print(
        "Negative rows:",
        negative_rows,
    )

    print(
        "Zero rows:",
        zero_rows,
    )

    # --------------------------------------------------------
    # 7. Savings flag
    # --------------------------------------------------------

    savings_rows = int(
        df[
            "is_financial_plan_savings"
        ].sum()
    )

    print()
    print(
        "Financial-plan savings rows:",
        savings_rows,
    )

    # --------------------------------------------------------
    # 8. Analytical feature checks
    # --------------------------------------------------------

    invalid_service_types = set(
        df["budget_service_type"]
        .dropna()
        .unique()
    ) - {
        "Personal Service",
        "Other Than Personal Service",
    }

    missing_service_types = int(
        df["budget_service_type"]
        .isna()
        .sum()
    )

    invalid_publication_parsed = int(
        pd.to_datetime(
            df["publication_date_parsed"],
            errors="coerce",
        )
        .isna()
        .sum()
    )

    print()
    print(
        "Unexpected budget service types:",
        invalid_service_types,
    )

    print(
        "Missing budget service types:",
        missing_service_types,
    )

    print(
        "Invalid parsed publication dates:",
        invalid_publication_parsed,
    )

    # --------------------------------------------------------
    # 9. Budget-change feature consistency
    # --------------------------------------------------------

    recalculated_change = (
        pd.to_numeric(
            df[
                "current_modified_budget_amount"
            ],
            errors="coerce",
        )
        -
        pd.to_numeric(
            df[
                "adopted_budget_amount"
            ],
            errors="coerce",
        )
    )

    stored_change = pd.to_numeric(
        df["budget_change_amount"],
        errors="coerce",
    )

    invalid_change_rows = int(
        (
            stored_change
            != recalculated_change
        ).sum()
    )

    print()
    print(
        "Invalid budget_change_amount rows:",
        invalid_change_rows,
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert exact_duplicates == 0

    assert len(
        unexpected_years
    ) == 0

    assert len(
        missing_years
    ) == 0

    assert publication_errors == 0

    assert len(
        unexpected_agencies
    ) == 0

    assert len(
        missing_agencies
    ) == 0

    assert missing_agency_mapping == 0

    assert numeric_missing_total == 0

    assert (
        total_modified
        == EXPECTED_TOTAL_MODIFIED_BUDGET
    )

    assert (
        negative_rows
        == EXPECTED_NEGATIVE_MODIFIED_ROWS
    )

    assert (
        zero_rows
        == EXPECTED_ZERO_MODIFIED_ROWS
    )

    assert (
        savings_rows
        == EXPECTED_SAVINGS_ROWS
    )

    assert len(
        invalid_service_types
    ) == 0

    assert missing_service_types == 0

    assert invalid_publication_parsed == 0

    assert invalid_change_rows == 0

    print()
    print("=" * 70)
    print(
        "BUDGET FINAL VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()