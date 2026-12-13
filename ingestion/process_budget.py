from pathlib import Path
import json

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\budget"
    r"\expense_budget_core_2024_2026_latest.csv"
)

PROCESSED_FOLDER = Path(
    r"D:\CitySignal_Data\processed\budget"
)

QUALITY_FOLDER = Path(
    r"D:\CitySignal_Data\quality_reports\budget"
)

PROCESSED_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

QUALITY_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


AGENCY_MAP = {
    "POLICE DEPARTMENT": "NYPD",
    "HOUSING PRESERVATION AND DEVELOPMENT": "HPD",
    "DEPARTMENT OF SANITATION": "DSNY",
    "DEPARTMENT OF TRANSPORTATION": "DOT",
    "DEPARTMENT OF PARKS AND RECREATION": "DPR",
}


AMOUNT_COLUMNS = [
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
    print("CITYSIGNAL BUDGET PROCESSING")
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    raw_rows = len(df)

    print()
    print(
        "Raw rows:",
        raw_rows,
    )

    # --------------------------------------------------------
    # 1. Trim string values
    # --------------------------------------------------------

    for column in df.columns:

        df[column] = (
            df[column]
            .astype(str)
            .str.strip()
        )

    # --------------------------------------------------------
    # 2. Exact duplicate removal
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    df = (
        df
        .drop_duplicates()
        .copy()
    )

    # --------------------------------------------------------
    # 3. Fiscal year
    # --------------------------------------------------------

    df["fiscal_year"] = pd.to_numeric(
        df["fiscal_year"],
        errors="coerce",
    ).astype("Int64")

    # --------------------------------------------------------
    # 4. Publication date
    # --------------------------------------------------------

    df["publication_date_parsed"] = (
        pd.to_datetime(
            df["publication_date"],
            format="%Y%m%d",
            errors="coerce",
        )
    )

    # --------------------------------------------------------
    # 5. CitySignal agency mapping
    # --------------------------------------------------------

    df["citysignal_agency"] = (
        df["agency_name"]
        .map(AGENCY_MAP)
    )

    # --------------------------------------------------------
    # 6. Financial numeric conversion
    # --------------------------------------------------------

    numeric_columns = (
        AMOUNT_COLUMNS
        + POSITION_COLUMNS
        + CONTRACT_COLUMNS
    )

    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # --------------------------------------------------------
    # 7. PS / OTPS analytical label
    # --------------------------------------------------------

    service_type_map = {
        "P": "Personal Service",
        "O": "Other Than Personal Service",
    }

    df["budget_service_type"] = (
        df[
            "personal_service_other_than_personal_service_indicator"
        ]
        .map(service_type_map)
    )

    # --------------------------------------------------------
    # 8. Savings flag
    # --------------------------------------------------------

    df["is_financial_plan_savings"] = (
        df["financial_plan_savings_flag"]
        .eq("Y")
        .astype(int)
    )

    # --------------------------------------------------------
    # 9. Budget-change features
    # --------------------------------------------------------

    df["budget_change_amount"] = (
        df["current_modified_budget_amount"]
        - df["adopted_budget_amount"]
    )

    df["budget_change_pct"] = pd.NA

    nonzero_adopted = (
        df["adopted_budget_amount"] != 0
    )

    df.loc[
        nonzero_adopted,
        "budget_change_pct",
    ] = (
        (
            df.loc[
                nonzero_adopted,
                "budget_change_amount",
            ]
            /
            df.loc[
                nonzero_adopted,
                "adopted_budget_amount",
            ].abs()
        )
        * 100
    )

    df["budget_change_pct"] = pd.to_numeric(
        df["budget_change_pct"],
        errors="coerce",
    ).round(4)

    # --------------------------------------------------------
    # 10. Current vs financial plan
    # --------------------------------------------------------

    df["current_vs_financial_plan_amount"] = (
        df["current_modified_budget_amount"]
        - df["financial_plan_amount"]
    )

    # --------------------------------------------------------
    # 11. Financial quality / context flags
    # --------------------------------------------------------

    df[
        "is_negative_current_modified_budget"
    ] = (
        df["current_modified_budget_amount"]
        .lt(0)
        .astype(int)
    )

    df[
        "is_zero_current_modified_budget"
    ] = (
        df["current_modified_budget_amount"]
        .eq(0)
        .astype(int)
    )

    df[
        "has_responsibility_center"
    ] = (
        df["responsibility_center_code"]
        .ne("")
        .astype(int)
    )

    df[
        "has_intra_city_purchase_code"
    ] = (
        df["intra_city_purchase_code"]
        .ne("")
        .astype(int)
    )

    # --------------------------------------------------------
    # 12. Summary values
    # --------------------------------------------------------

    processed_rows = len(df)

    invalid_agency_mapping = int(
        df["citysignal_agency"]
        .isna()
        .sum()
    )

    invalid_publication_dates = int(
        df["publication_date_parsed"]
        .isna()
        .sum()
    )

    negative_modified_rows = int(
        df[
            "is_negative_current_modified_budget"
        ].sum()
    )

    zero_modified_rows = int(
        df[
            "is_zero_current_modified_budget"
        ].sum()
    )

    savings_rows = int(
        df[
            "is_financial_plan_savings"
        ].sum()
    )

    modified_budget_total = float(
        df[
            "current_modified_budget_amount"
        ].sum()
    )

    # --------------------------------------------------------
    # 13. Save processed dataset
    # --------------------------------------------------------

    output_file = (
        PROCESSED_FOLDER
        / "expense_budget_core_2024_2026_processed.csv"
    )

    temp_file = output_file.with_suffix(
        ".tmp"
    )

    df.to_csv(
        temp_file,
        index=False,
        encoding="utf-8",
    )

    temp_file.replace(
        output_file
    )

    # --------------------------------------------------------
    # 14. Quality report
    # --------------------------------------------------------

    report = {
        "raw_rows": raw_rows,
        "processed_rows": processed_rows,
        "exact_duplicates_removed": exact_duplicates,
        "invalid_agency_mapping": invalid_agency_mapping,
        "invalid_publication_dates": invalid_publication_dates,
        "negative_current_modified_budget_rows": negative_modified_rows,
        "zero_current_modified_budget_rows": zero_modified_rows,
        "financial_plan_savings_rows": savings_rows,
        "current_modified_budget_total": modified_budget_total,
        "output_file": str(output_file),
    }

    report_file = (
        QUALITY_FOLDER
        / "budget_processing_report.json"
    )

    with open(
        report_file,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
        )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Processed rows:",
        processed_rows,
    )

    print(
        "Exact duplicates removed:",
        exact_duplicates,
    )

    print(
        "Invalid agency mappings:",
        invalid_agency_mapping,
    )

    print(
        "Invalid publication dates:",
        invalid_publication_dates,
    )

    print(
        "Negative current modified budget rows:",
        negative_modified_rows,
    )

    print(
        "Zero current modified budget rows:",
        zero_modified_rows,
    )

    print(
        "Financial plan savings rows:",
        savings_rows,
    )

    print(
        "Current modified budget total:",
        modified_budget_total,
    )

    print()
    print(
        "Processed file:",
        output_file,
    )

    print(
        "Quality report:",
        report_file,
    )

    print()
    print("=" * 70)
    print("BUDGET PROCESSING COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()