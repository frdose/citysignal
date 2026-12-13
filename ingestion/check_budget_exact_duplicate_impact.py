from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\budget"
    r"\expense_budget_core_2024_2026_latest.csv"
)


NUMERIC_MEASURES = [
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
    print(
        "CITYSIGNAL BUDGET EXACT DUPLICATE IMPACT CHECK"
    )
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    for column in NUMERIC_MEASURES:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # --------------------------------------------------------
    # 1. Exact duplicate structure
    # --------------------------------------------------------

    duplicate_mask = df.duplicated(
        keep=False
    )

    duplicate_rows = df[
        duplicate_mask
    ].copy()

    deduped = df.drop_duplicates().copy()

    print()
    print("--- DUPLICATE STRUCTURE ---")

    print(
        "Original rows:",
        len(df),
    )

    print(
        "Rows participating in duplicate groups:",
        len(duplicate_rows),
    )

    print(
        "Extra exact duplicate rows:",
        int(df.duplicated().sum()),
    )

    print(
        "Rows after exact deduplication:",
        len(deduped),
    )

    # --------------------------------------------------------
    # 2. Impact on every numeric measure
    # --------------------------------------------------------

    print()
    print("--- MEASURE IMPACT ---")

    measures_with_difference = 0

    for column in NUMERIC_MEASURES:

        source_total = df[column].sum()

        deduped_total = (
            deduped[column].sum()
        )

        difference = (
            source_total
            - deduped_total
        )

        if difference != 0:
            measures_with_difference += 1

        print()
        print(column)
        print(
            "  Source total:",
            source_total,
        )
        print(
            "  Deduped total:",
            deduped_total,
        )
        print(
            "  Difference:",
            difference,
        )

    print()
    print(
        "Measures changed by exact deduplication:",
        measures_with_difference,
    )

    # --------------------------------------------------------
    # 3. Are duplicated rows financially all-zero?
    # --------------------------------------------------------

    print()
    print(
        "--- DUPLICATED ROW MEASURE CONTENT ---"
    )

    for column in NUMERIC_MEASURES:

        nonzero = int(
            (
                duplicate_rows[column]
                != 0
            ).sum()
        )

        print(
            f"{column} non-zero among duplicate-group rows:",
            nonzero,
        )

    # --------------------------------------------------------
    # 4. Duplicate-group categories
    # --------------------------------------------------------

    print()
    print(
        "--- DUPLICATE ROWS BY SAVINGS FLAG ---"
    )

    print(
        duplicate_rows[
            "financial_plan_savings_flag"
        ]
        .replace("", "Unknown")
        .value_counts()
    )

    print()
    print(
        "--- DUPLICATE ROWS BY PS / OTPS ---"
    )

    print(
        duplicate_rows[
            "personal_service_other_than_personal_service_indicator"
        ]
        .replace("", "Unknown")
        .value_counts()
    )

    print()
    print(
        "--- DUPLICATE ROWS BY OBJECT CLASS ---"
    )

    print(
        duplicate_rows[
            "object_class_name"
        ]
        .value_counts()
    )

    print()
    print("=" * 70)
    print(
        "BUDGET EXACT DUPLICATE IMPACT CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()