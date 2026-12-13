from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\budget"
    r"\expense_budget_core_2024_2026_latest.csv"
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL BUDGET DETAILED QUALITY CHECK"
    )
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    amount_columns = [
        "adopted_budget_amount",
        "current_modified_budget_amount",
        "financial_plan_amount",
    ]

    for column in amount_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # --------------------------------------------------------
    # 1. Exact duplicates
    # --------------------------------------------------------

    print()
    print("--- EXACT DUPLICATES ---")

    exact_dup_mask = df.duplicated(
        keep=False
    )

    exact_dups = df[
        exact_dup_mask
    ].copy()

    print(
        "Rows participating in exact duplicate groups:",
        len(exact_dups),
    )

    exact_duplicate_groups = (
        exact_dups
        .groupby(
            list(df.columns),
            dropna=False,
        )
        .size()
        .reset_index(
            name="duplicate_count"
        )
    )

    print(
        "Exact duplicate groups:",
        len(exact_duplicate_groups),
    )

    print()
    print(
        "Exact duplicate rows by fiscal year:"
    )

    print(
        exact_dups[
            "fiscal_year"
        ].value_counts()
        .sort_index()
    )

    print()
    print(
        "Exact duplicate rows by agency:"
    )

    print(
        exact_dups[
            "agency_name"
        ].value_counts()
    )

    # --------------------------------------------------------
    # 2. Financial impact of dropping exact duplicates
    # --------------------------------------------------------

    print()
    print(
        "--- EXACT DUPLICATE FINANCIAL IMPACT ---"
    )

    source_total = (
        df[
            "current_modified_budget_amount"
        ].sum()
    )

    deduped_df = df.drop_duplicates()

    deduped_total = (
        deduped_df[
            "current_modified_budget_amount"
        ].sum()
    )

    difference = (
        source_total
        - deduped_total
    )

    print(
        "Source total current modified budget:",
        source_total,
    )

    print(
        "Total after exact deduplication:",
        deduped_total,
    )

    print(
        "Difference if duplicates removed:",
        difference,
    )

    # --------------------------------------------------------
    # 3. Candidate grain repeated groups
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

    print()
    print(
        "--- CANDIDATE GRAIN REPEATS ---"
    )

    repeated_mask = df.duplicated(
        subset=candidate_key,
        keep=False,
    )

    repeated = df[
        repeated_mask
    ].copy()

    print(
        "Rows in repeated candidate key:",
        len(repeated),
    )

    print()
    print(
        "Repeated rows by agency:"
    )

    print(
        repeated[
            "agency_name"
        ].value_counts()
    )

    print()
    print(
        "Repeated rows by fiscal year:"
    )

    print(
        repeated[
            "fiscal_year"
        ].value_counts()
        .sort_index()
    )

    # --------------------------------------------------------
    # 4. Check whether repeated candidate keys
    #    contain different financial values
    # --------------------------------------------------------

    grain_summary = (
        repeated
        .groupby(
            candidate_key,
            dropna=False,
        )
        .agg(
            rows=(
                "agency_name",
                "size",
            ),
            adopted_values=(
                "adopted_budget_amount",
                "nunique",
            ),
            modified_values=(
                "current_modified_budget_amount",
                "nunique",
            ),
            financial_plan_values=(
                "financial_plan_amount",
                "nunique",
            ),
        )
        .reset_index()
    )

    groups_with_different_values = int(
        (
            (grain_summary["adopted_values"] > 1)
            | (
                grain_summary[
                    "modified_values"
                ] > 1
            )
            | (
                grain_summary[
                    "financial_plan_values"
                ] > 1
            )
        ).sum()
    )

    print()
    print(
        "Repeated candidate-key groups "
        "with different financial values:",
        groups_with_different_values,
    )

    # --------------------------------------------------------
    # 5. Negative budget values
    # --------------------------------------------------------

    print()
    print(
        "--- NEGATIVE CURRENT MODIFIED BUDGET ---"
    )

    negative = df[
        df[
            "current_modified_budget_amount"
        ] < 0
    ].copy()

    print(
        "Negative rows:",
        len(negative),
    )

    print()
    print(
        "Negative rows by fiscal year:"
    )

    print(
        negative[
            "fiscal_year"
        ].value_counts()
        .sort_index()
    )

    print()
    print(
        "Negative rows by agency:"
    )

    print(
        negative[
            "agency_name"
        ].value_counts()
    )

    print()
    print(
        "Negative rows by object class:"
    )

    print(
        negative[
            "object_class_name"
        ].value_counts()
    )

    print()
    print(
        "Most negative examples:"
    )

    columns_to_show = [
        "fiscal_year",
        "agency_name",
        "unit_appropriation_name",
        "budget_code_name",
        "object_class_name",
        "object_code_name",
        "current_modified_budget_amount",
    ]

    print(
        negative[
            columns_to_show
        ]
        .sort_values(
            "current_modified_budget_amount"
        )
        .head(15)
        .to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # 6. Zero current modified budget
    # --------------------------------------------------------

    print()
    print(
        "--- ZERO CURRENT MODIFIED BUDGET ---"
    )

    zero_modified = df[
        df[
            "current_modified_budget_amount"
        ] == 0
    ]

    print(
        "Zero rows:",
        len(zero_modified),
    )

    print()
    print(
        "Zero rows by PS / OTPS:"
    )

    print(
        zero_modified[
            "personal_service_other_than_personal_service_indicator"
        ].value_counts()
    )

    print()
    print("=" * 70)
    print(
        "BUDGET DETAILED QUALITY CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()