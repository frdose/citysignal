from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\budget"
    r"\expense_budget_core_2024_2026_latest.csv"
)


FINANCIAL_COLUMNS = [
    "adopted_budget_amount",
    "current_modified_budget_amount",
    "financial_plan_amount",
]

POSITION_COLUMNS = [
    "adopted_budget_position",
    "current_modified_budget_position",
    "financial_plan_position",
]

CONTRACT_COLUMNS = [
    "adopted_budget_number_of_contracts",
    "current_modified_budget_number_of_contracts",
    "financial_plan_number_of_contracts",
]


def main():

    print()
    print("=" * 70)
    print("CITYSIGNAL BUDGET FULL PROFILING")
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # 1. Exact duplicate rows
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    print()
    print("--- DUPLICATE CHECK ---")
    print(
        "Exact duplicate rows:",
        exact_duplicates,
    )

    # --------------------------------------------------------
    # 2. Missing / blank values
    # --------------------------------------------------------

    print()
    print("--- MISSING / BLANK VALUES ---")

    missing_results = []

    for column in df.columns:

        blank_count = int(
            df[column]
            .astype(str)
            .str.strip()
            .eq("")
            .sum()
        )

        percentage = (
            blank_count
            / len(df)
            * 100
        )

        missing_results.append(
            (
                column,
                blank_count,
                percentage,
            )
        )

    missing_results.sort(
        key=lambda x: x[1],
        reverse=True,
    )

    for column, count, percentage in missing_results:

        print(
            f"{column}: "
            f"{count:,} "
            f"({percentage:.2f}%)"
        )

    # --------------------------------------------------------
    # 3. Fiscal year / publication combinations
    # --------------------------------------------------------

    print()
    print("--- FISCAL YEAR / PUBLICATION ---")

    print(
        df.groupby(
            [
                "fiscal_year",
                "publication_date",
            ]
        )
        .size()
    )

    # --------------------------------------------------------
    # 4. Agencies
    # --------------------------------------------------------

    print()
    print("--- AGENCIES ---")

    print(
        df["agency_name"]
        .value_counts()
    )

    # --------------------------------------------------------
    # 5. PS / OTPS
    # --------------------------------------------------------

    print()
    print("--- PS / OTPS ---")

    print(
        df[
            "personal_service_other_than_personal_service_indicator"
        ]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------------
    # 6. Object classes
    # --------------------------------------------------------

    print()
    print("--- OBJECT CLASSES ---")

    print(
        df["object_class_name"]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------------
    # 7. Financial amount checks
    # --------------------------------------------------------

    print()
    print("--- FINANCIAL AMOUNT CHECK ---")

    for column in FINANCIAL_COLUMNS:

        numeric = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        print()
        print(column)

        print(
            "  Non-numeric / missing:",
            int(numeric.isna().sum()),
        )

        print(
            "  Negative:",
            int((numeric < 0).sum()),
        )

        print(
            "  Zero:",
            int((numeric == 0).sum()),
        )

        print(
            "  Positive:",
            int((numeric > 0).sum()),
        )

        print(
            "  Minimum:",
            numeric.min(),
        )

        print(
            "  Maximum:",
            numeric.max(),
        )

        print(
            "  Sum:",
            numeric.sum(),
        )

    # --------------------------------------------------------
    # 8. Position checks
    # --------------------------------------------------------

    print()
    print("--- POSITION CHECK ---")

    for column in POSITION_COLUMNS:

        numeric = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        print()
        print(column)

        print(
            "  Non-numeric / missing:",
            int(numeric.isna().sum()),
        )

        print(
            "  Negative:",
            int((numeric < 0).sum()),
        )

        print(
            "  Zero:",
            int((numeric == 0).sum()),
        )

        print(
            "  Positive:",
            int((numeric > 0).sum()),
        )

    # --------------------------------------------------------
    # 9. Contract checks
    # --------------------------------------------------------

    print()
    print("--- CONTRACT COUNT CHECK ---")

    for column in CONTRACT_COLUMNS:

        numeric = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        print()
        print(column)

        print(
            "  Non-numeric / missing:",
            int(numeric.isna().sum()),
        )

        print(
            "  Negative:",
            int((numeric < 0).sum()),
        )

        print(
            "  Zero:",
            int((numeric == 0).sum()),
        )

        print(
            "  Positive:",
            int((numeric > 0).sum()),
        )

    # --------------------------------------------------------
    # 10. Savings flag
    # --------------------------------------------------------

    print()
    print("--- FINANCIAL PLAN SAVINGS FLAG ---")

    print(
        df["financial_plan_savings_flag"]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------------
    # 11. Intra-city purchase code
    # --------------------------------------------------------

    print()
    print("--- INTRA-CITY PURCHASE CODE ---")

    print(
        df["intra_city_purchase_code"]
        .replace("", "Unknown")
        .value_counts()
        .head(30)
    )

    # --------------------------------------------------------
    # 12. Candidate business-grain duplicate check
    # --------------------------------------------------------

    candidate_key = [
        "publication_date",
        "fiscal_year",
        "agency_number",
        "unit_appropriation_number",
        "budget_code_number",
        "object_class_number",
        "object_code",
        "responsibility_center_code",
        "personal_service_other_than_personal_service_indicator",
        "financial_plan_savings_flag",
        "intra_city_purchase_code",
    ]

    candidate_duplicate_rows = int(
        df.duplicated(
            subset=candidate_key,
            keep=False,
        ).sum()
    )

    candidate_duplicate_groups = int(
        df.loc[
            df.duplicated(
                subset=candidate_key,
                keep=False,
            )
        ]
        .groupby(
            candidate_key,
            dropna=False,
        )
        .ngroups
    )

    print()
    print("--- CANDIDATE GRAIN CHECK ---")

    print(
        "Rows participating in repeated candidate key:",
        candidate_duplicate_rows,
    )

    print(
        "Repeated candidate-key groups:",
        candidate_duplicate_groups,
    )

    print()
    print("=" * 70)
    print("BUDGET FULL PROFILING COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()