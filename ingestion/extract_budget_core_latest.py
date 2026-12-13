import os
from pathlib import Path

import pandas as pd
from sodapy import Socrata
from dotenv import load_dotenv


load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "mwzb-yiwb"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

if not APP_TOKEN:
    raise ValueError(
        "NYC_APP_TOKEN was not found in the .env file."
    )


OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\raw\budget"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_FILE = (
    OUTPUT_FOLDER
    / "expense_budget_core_2024_2026_latest.csv"
)


CORE_AGENCIES = [
    "POLICE DEPARTMENT",
    "HOUSING PRESERVATION AND DEVELOPMENT",
    "DEPARTMENT OF SANITATION",
    "DEPARTMENT OF TRANSPORTATION",
    "DEPARTMENT OF PARKS AND RECREATION",
]


FIELDS = [
    "publication_date",
    "fiscal_year",
    "agency_number",
    "agency_name",
    "unit_appropriation_number",
    "unit_appropriation_name",
    "budget_code_number",
    "budget_code_name",
    "object_class_number",
    "object_class_name",
    "object_code",
    "object_code_name",
    "responsibility_center_code",
    "responsibility_center_name",
    "personal_service_other_than_personal_service_indicator",
    "financial_plan_savings_flag",
    "adopted_budget_amount",
    "current_modified_budget_amount",
    "financial_plan_amount",
    "adopted_budget_position",
    "current_modified_budget_position",
    "financial_plan_position",
    "adopted_budget_number_of_contracts",
    "current_modified_budget_number_of_contracts",
    "financial_plan_number_of_contracts",
    "intra_city_purchase_code",
]


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CORE BUDGET LATEST SNAPSHOT EXTRACTION"
    )
    print("=" * 70)

    client = Socrata(
        DOMAIN,
        APP_TOKEN,
        timeout=120,
    )

    # --------------------------------------------------------
    # 1. Discover latest publication for each fiscal year
    # --------------------------------------------------------

    results = client.get(
        DATASET_ID,
        select=(
            "fiscal_year, "
            "max(publication_date) as latest_publication"
        ),
        where=(
            "fiscal_year >= 2024 "
            "AND fiscal_year <= 2026"
        ),
        group="fiscal_year",
        order="fiscal_year",
    )

    latest_dates = {
        row["fiscal_year"]:
        row["latest_publication"]
        for row in results
    }

    print()
    print("Latest publications:")

    for year, publication in latest_dates.items():

        print(
            f"FY {year}: {publication}"
        )

    # --------------------------------------------------------
    # 2. Build exact latest-snapshot scope
    # --------------------------------------------------------

    agency_values = ", ".join(
        f"'{agency}'"
        for agency in CORE_AGENCIES
    )

    snapshot_conditions = []

    for year, publication in latest_dates.items():

        snapshot_conditions.append(
            "("
            f"fiscal_year = {year} "
            f"AND publication_date = '{publication}'"
            ")"
        )

    snapshot_where = (
        "("
        + " OR ".join(snapshot_conditions)
        + ")"
    )

    where_clause = (
        snapshot_where
        + f" AND agency_name IN ({agency_values})"
    )

    # --------------------------------------------------------
    # 3. Expected row count
    # --------------------------------------------------------

    count_result = client.get(
        DATASET_ID,
        select="count(*) as total",
        where=where_clause,
    )

    expected_rows = int(
        count_result[0]["total"]
    )

    print()
    print(
        "Expected scoped rows:",
        expected_rows,
    )

    # --------------------------------------------------------
    # 4. Extract
    # --------------------------------------------------------

    results = client.get(
        DATASET_ID,
        select=",".join(FIELDS),
        where=where_clause,
        limit=50000,
    )

    df = pd.DataFrame.from_records(
        results
    )

    print()
    print(
        "Rows downloaded:",
        len(df),
    )

    print(
        "Columns:",
        len(df.columns),
    )

    print(
        "Row count match:",
        len(df) == expected_rows,
    )

    if len(df) != expected_rows:

        raise AssertionError(
            "Downloaded row count does not match expected scope."
        )

    # --------------------------------------------------------
    # 5. Verify fiscal year / publication combinations
    # --------------------------------------------------------

    print()
    print(
        "--- EXTRACTED YEAR / PUBLICATION COMBINATIONS ---"
    )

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
    # 6. Verify agencies
    # --------------------------------------------------------

    print()
    print(
        "--- AGENCY COUNTS ---"
    )

    print(
        df["agency_name"]
        .value_counts()
    )

    # --------------------------------------------------------
    # 7. Save safely
    # --------------------------------------------------------

    temp_file = OUTPUT_FILE.with_suffix(
        ".tmp"
    )

    df.to_csv(
        temp_file,
        index=False,
        encoding="utf-8",
    )

    temp_file.replace(
        OUTPUT_FILE
    )

    print()
    print(
        "Raw file:",
        OUTPUT_FILE,
    )

    print()
    print("=" * 70)
    print(
        "CORE BUDGET LATEST SNAPSHOT EXTRACTION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()