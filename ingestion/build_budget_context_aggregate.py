from pathlib import Path

import pandas as pd


INPUT_FILE = Path(
    r"D:\CitySignal_Data\processed\budget"
    r"\expense_budget_core_2024_2026_processed.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\processed\budget"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL BUDGET CONTEXT AGGREGATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        INPUT_FILE,
        low_memory=False,
    )

    print()
    print(
        "Input budget rows:",
        len(df),
    )

    # --------------------------------------------------------
    # Agency + Fiscal Year aggregate
    # --------------------------------------------------------

    budget_context = (
        df.groupby(
            [
                "fiscal_year",
                "citysignal_agency",
            ],
            dropna=False,
        )
        .agg(
            budget_line_records=(
                "agency_name",
                "size",
            ),

            adopted_budget_amount=(
                "adopted_budget_amount",
                "sum",
            ),

            current_modified_budget_amount=(
                "current_modified_budget_amount",
                "sum",
            ),

            financial_plan_amount=(
                "financial_plan_amount",
                "sum",
            ),

            adopted_budget_positions=(
                "adopted_budget_position",
                "sum",
            ),

            current_modified_budget_positions=(
                "current_modified_budget_position",
                "sum",
            ),

            financial_plan_positions=(
                "financial_plan_position",
                "sum",
            ),

            adopted_contracts=(
                "adopted_budget_number_of_contracts",
                "sum",
            ),

            current_modified_contracts=(
                "current_modified_budget_number_of_contracts",
                "sum",
            ),

            financial_plan_contracts=(
                "financial_plan_number_of_contracts",
                "sum",
            ),

            financial_plan_savings_records=(
                "is_financial_plan_savings",
                "sum",
            ),

            negative_modified_budget_records=(
                "is_negative_current_modified_budget",
                "sum",
            ),

            zero_modified_budget_records=(
                "is_zero_current_modified_budget",
                "sum",
            ),
        )
        .reset_index()
    )

    # --------------------------------------------------------
    # Budget change features at aggregate level
    # --------------------------------------------------------

    budget_context[
        "budget_change_amount"
    ] = (
        budget_context[
            "current_modified_budget_amount"
        ]
        -
        budget_context[
            "adopted_budget_amount"
        ]
    )

    budget_context[
        "budget_change_pct"
    ] = (
        budget_context[
            "budget_change_amount"
        ]
        /
        budget_context[
            "adopted_budget_amount"
        ].abs()
        * 100
    ).round(2)

    budget_context[
        "current_vs_financial_plan_amount"
    ] = (
        budget_context[
            "current_modified_budget_amount"
        ]
        -
        budget_context[
            "financial_plan_amount"
        ]
    )

    # --------------------------------------------------------
    # Sort
    # --------------------------------------------------------

    budget_context = (
        budget_context
        .sort_values(
            [
                "fiscal_year",
                "citysignal_agency",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    output_file = (
        OUTPUT_FOLDER
        / "budget_agency_fiscal_year_context.csv"
    )

    budget_context.to_csv(
        output_file,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Aggregate rows:",
        len(budget_context),
    )

    print(
        "Budget rows represented:",
        int(
            budget_context[
                "budget_line_records"
            ].sum()
        ),
    )

    print(
        "Agencies:",
        budget_context[
            "citysignal_agency"
        ].nunique(),
    )

    print(
        "Fiscal years:",
        budget_context[
            "fiscal_year"
        ].nunique(),
    )

    print()
    print(
        "Current modified budget represented:",
        int(
            budget_context[
                "current_modified_budget_amount"
            ].sum()
        ),
    )

    print()
    print(
        "--- AGENCY / YEAR ROWS ---"
    )

    print(
        budget_context[
            [
                "fiscal_year",
                "citysignal_agency",
                "current_modified_budget_amount",
                "budget_change_amount",
                "budget_change_pct",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print(
        "Output file:",
        output_file,
    )

    print()
    print("=" * 70)
    print(
        "BUDGET CONTEXT AGGREGATION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()