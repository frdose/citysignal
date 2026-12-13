from pathlib import Path

import pandas as pd


CONTEXT_FILE = Path(
    r"D:\CitySignal_Data\processed\budget"
    r"\budget_agency_fiscal_year_context.csv"
)

EXPECTED_ROWS = 15
EXPECTED_SOURCE_ROWS = 31240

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

EXPECTED_ADOPTED_TOTAL = 33730868203
EXPECTED_MODIFIED_TOTAL = 37930565335
EXPECTED_FINANCIAL_PLAN_TOTAL = 35070048274

EXPECTED_ADOPTED_POSITIONS = 216781
EXPECTED_MODIFIED_POSITIONS = 216931
EXPECTED_FINANCIAL_PLAN_POSITIONS = 216244

EXPECTED_ADOPTED_CONTRACTS = 4844
EXPECTED_MODIFIED_CONTRACTS = 4866
EXPECTED_FINANCIAL_PLAN_CONTRACTS = 4866


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL BUDGET CONTEXT "
        "AGGREGATE VALIDATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        CONTEXT_FILE,
        low_memory=False,
    )

    print()
    print(
        "Aggregate rows:",
        len(df),
    )

    # --------------------------------------------------------
    # 1. Row count / source representation
    # --------------------------------------------------------

    row_count_match = (
        len(df) == EXPECTED_ROWS
    )

    represented_rows = int(
        df["budget_line_records"].sum()
    )

    print(
        "Expected aggregate row count match:",
        row_count_match,
    )

    print()
    print(
        "Budget-line records represented:",
        represented_rows,
    )

    print(
        "Expected source rows:",
        EXPECTED_SOURCE_ROWS,
    )

    source_rows_match = (
        represented_rows
        == EXPECTED_SOURCE_ROWS
    )

    print(
        "Source row count match:",
        source_rows_match,
    )

    # --------------------------------------------------------
    # 2. Duplicate groups
    # --------------------------------------------------------

    duplicate_groups = int(
        df.duplicated(
            subset=[
                "fiscal_year",
                "citysignal_agency",
            ]
        ).sum()
    )

    print()
    print(
        "Duplicate agency-year groups:",
        duplicate_groups,
    )

    # --------------------------------------------------------
    # 3. Agency / year coverage
    # --------------------------------------------------------

    actual_agencies = set(
        df["citysignal_agency"]
        .dropna()
        .unique()
    )

    actual_years = set(
        df["fiscal_year"]
        .dropna()
        .astype(int)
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
        "Unexpected agencies:",
        unexpected_agencies,
    )

    print(
        "Missing agencies:",
        missing_agencies,
    )

    print(
        "Unexpected fiscal years:",
        unexpected_years,
    )

    print(
        "Missing fiscal years:",
        missing_years,
    )

    # --------------------------------------------------------
    # 4. Coverage per agency / year
    # --------------------------------------------------------

    print()
    print(
        "--- YEAR COVERAGE BY AGENCY ---"
    )

    years_per_agency = (
        df.groupby(
            "citysignal_agency"
        )["fiscal_year"]
        .nunique()
    )

    print(
        years_per_agency
    )

    invalid_agency_coverage = int(
        (
            years_per_agency != 3
        ).sum()
    )

    print()
    print(
        "--- AGENCY COVERAGE BY YEAR ---"
    )

    agencies_per_year = (
        df.groupby(
            "fiscal_year"
        )["citysignal_agency"]
        .nunique()
    )

    print(
        agencies_per_year
    )

    invalid_year_coverage = int(
        (
            agencies_per_year != 5
        ).sum()
    )

    # --------------------------------------------------------
    # 5. Financial totals
    # --------------------------------------------------------

    adopted_total = int(
        df[
            "adopted_budget_amount"
        ].sum()
    )

    modified_total = int(
        df[
            "current_modified_budget_amount"
        ].sum()
    )

    financial_plan_total = int(
        df[
            "financial_plan_amount"
        ].sum()
    )

    print()
    print("--- FINANCIAL TOTALS ---")

    print(
        "Adopted total:",
        adopted_total,
    )

    print(
        "Current modified total:",
        modified_total,
    )

    print(
        "Financial plan total:",
        financial_plan_total,
    )

    # --------------------------------------------------------
    # 6. Position totals
    # --------------------------------------------------------

    adopted_positions = int(
        df[
            "adopted_budget_positions"
        ].sum()
    )

    modified_positions = int(
        df[
            "current_modified_budget_positions"
        ].sum()
    )

    financial_plan_positions = int(
        df[
            "financial_plan_positions"
        ].sum()
    )

    print()
    print("--- POSITION TOTALS ---")

    print(
        "Adopted positions:",
        adopted_positions,
    )

    print(
        "Current modified positions:",
        modified_positions,
    )

    print(
        "Financial plan positions:",
        financial_plan_positions,
    )

    # --------------------------------------------------------
    # 7. Contract totals
    # --------------------------------------------------------

    adopted_contracts = int(
        df["adopted_contracts"].sum()
    )

    modified_contracts = int(
        df[
            "current_modified_contracts"
        ].sum()
    )

    financial_plan_contracts = int(
        df[
            "financial_plan_contracts"
        ].sum()
    )

    print()
    print("--- CONTRACT TOTALS ---")

    print(
        "Adopted contracts:",
        adopted_contracts,
    )

    print(
        "Current modified contracts:",
        modified_contracts,
    )

    print(
        "Financial plan contracts:",
        financial_plan_contracts,
    )

    # --------------------------------------------------------
    # 8. Budget change consistency
    # --------------------------------------------------------

    recalculated_change = (
        df[
            "current_modified_budget_amount"
        ]
        -
        df[
            "adopted_budget_amount"
        ]
    )

    invalid_change_rows = int(
        (
            recalculated_change
            != df[
                "budget_change_amount"
            ]
        ).sum()
    )

    print()
    print(
        "Invalid budget change rows:",
        invalid_change_rows,
    )

    # --------------------------------------------------------
    # 9. Internal count sanity checks
    # --------------------------------------------------------

    invalid_savings_counts = int(
        (
            df[
                "financial_plan_savings_records"
            ]
            > df[
                "budget_line_records"
            ]
        ).sum()
    )

    invalid_negative_counts = int(
        (
            df[
                "negative_modified_budget_records"
            ]
            > df[
                "budget_line_records"
            ]
        ).sum()
    )

    invalid_zero_counts = int(
        (
            df[
                "zero_modified_budget_records"
            ]
            > df[
                "budget_line_records"
            ]
        ).sum()
    )

    print()
    print(
        "Invalid savings-record counts:",
        invalid_savings_counts,
    )

    print(
        "Invalid negative-record counts:",
        invalid_negative_counts,
    )

    print(
        "Invalid zero-record counts:",
        invalid_zero_counts,
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert source_rows_match
    assert duplicate_groups == 0

    assert len(
        unexpected_agencies
    ) == 0

    assert len(
        missing_agencies
    ) == 0

    assert len(
        unexpected_years
    ) == 0

    assert len(
        missing_years
    ) == 0

    assert invalid_agency_coverage == 0
    assert invalid_year_coverage == 0

    assert (
        adopted_total
        == EXPECTED_ADOPTED_TOTAL
    )

    assert (
        modified_total
        == EXPECTED_MODIFIED_TOTAL
    )

    assert (
        financial_plan_total
        == EXPECTED_FINANCIAL_PLAN_TOTAL
    )

    assert (
        adopted_positions
        == EXPECTED_ADOPTED_POSITIONS
    )

    assert (
        modified_positions
        == EXPECTED_MODIFIED_POSITIONS
    )

    assert (
        financial_plan_positions
        == EXPECTED_FINANCIAL_PLAN_POSITIONS
    )

    assert (
        adopted_contracts
        == EXPECTED_ADOPTED_CONTRACTS
    )

    assert (
        modified_contracts
        == EXPECTED_MODIFIED_CONTRACTS
    )

    assert (
        financial_plan_contracts
        == EXPECTED_FINANCIAL_PLAN_CONTRACTS
    )

    assert invalid_change_rows == 0

    assert invalid_savings_counts == 0
    assert invalid_negative_counts == 0
    assert invalid_zero_counts == 0

    print()
    print("=" * 70)
    print(
        "BUDGET CONTEXT AGGREGATE "
        "VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()