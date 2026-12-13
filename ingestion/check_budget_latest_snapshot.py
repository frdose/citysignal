import os

from sodapy import Socrata
from dotenv import load_dotenv


load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "mwzb-yiwb"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN,
    timeout=120,
)


CORE_AGENCIES = [
    "POLICE DEPARTMENT",
    "HOUSING PRESERVATION AND DEVELOPMENT",
    "DEPARTMENT OF SANITATION",
    "DEPARTMENT OF TRANSPORTATION",
    "DEPARTMENT OF PARKS AND RECREATION",
]


agency_values = ", ".join(
    f"'{agency}'"
    for agency in CORE_AGENCIES
)


print()
print("=" * 70)
print("CITYSIGNAL BUDGET LATEST SNAPSHOT CHECK")
print("=" * 70)


# --------------------------------------------------------
# 1. Find latest publication date for each fiscal year
# --------------------------------------------------------

print()
print("--- LATEST PUBLICATION BY FISCAL YEAR ---")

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

latest_dates = {}

for row in results:

    year = row["fiscal_year"]
    publication = row["latest_publication"]

    latest_dates[year] = publication

    print(
        f"FY {year}: {publication}"
    )


# --------------------------------------------------------
# 2. Count core rows in latest snapshot only
# --------------------------------------------------------

print()
print("--- LATEST SNAPSHOT CORE ROW COUNTS ---")

total_latest_rows = 0

for year, publication in latest_dates.items():

    where_clause = (
        f"fiscal_year = {year} "
        f"AND publication_date = '{publication}' "
        f"AND agency_name IN ({agency_values})"
    )

    result = client.get(
        DATASET_ID,
        select="count(*) as total",
        where=where_clause,
    )

    count = int(
        result[0]["total"]
    )

    total_latest_rows += count

    print(
        f"FY {year}: {count} rows"
    )

print(
    "Total latest-snapshot scoped rows:",
    total_latest_rows,
)


# --------------------------------------------------------
# 3. Latest snapshot counts by year / agency
# --------------------------------------------------------

print()
print("--- LATEST SNAPSHOT BY YEAR / AGENCY ---")

for year, publication in latest_dates.items():

    where_clause = (
        f"fiscal_year = {year} "
        f"AND publication_date = '{publication}' "
        f"AND agency_name IN ({agency_values})"
    )

    results = client.get(
        DATASET_ID,
        select=(
            "agency_name, "
            "count(*) as total"
        ),
        where=where_clause,
        group="agency_name",
        order="agency_name",
    )

    print()
    print(
        f"FY {year} | Publication {publication}"
    )

    for row in results:

        print(
            f"{row.get('agency_name')}: "
            f"{row.get('total')} rows"
        )


# --------------------------------------------------------
# 4. Compare budget totals across all 3 snapshots
# --------------------------------------------------------

print()
print("--- SNAPSHOT BUDGET TOTAL COMPARISON ---")

results = client.get(
    DATASET_ID,
    select=(
        "fiscal_year, "
        "publication_date, "
        "sum(adopted_budget_amount) as adopted_total, "
        "sum(current_modified_budget_amount) as modified_total, "
        "sum(financial_plan_amount) as financial_plan_total"
    ),
    where=(
        "fiscal_year >= 2024 "
        "AND fiscal_year <= 2026 "
        f"AND agency_name IN ({agency_values})"
    ),
    group=(
        "fiscal_year, "
        "publication_date"
    ),
    order=(
        "fiscal_year, "
        "publication_date"
    ),
    limit=100,
)

for row in results:

    print()
    print(
        f"FY {row.get('fiscal_year')} | "
        f"Publication {row.get('publication_date')}"
    )

    print(
        "Adopted:",
        row.get("adopted_total"),
    )

    print(
        "Current modified:",
        row.get("modified_total"),
    )

    print(
        "Financial plan:",
        row.get("financial_plan_total"),
    )


# --------------------------------------------------------
# 5. Latest snapshot budget by agency
# --------------------------------------------------------

print()
print("--- LATEST SNAPSHOT BUDGET BY AGENCY ---")

for year, publication in latest_dates.items():

    where_clause = (
        f"fiscal_year = {year} "
        f"AND publication_date = '{publication}' "
        f"AND agency_name IN ({agency_values})"
    )

    results = client.get(
        DATASET_ID,
        select=(
            "agency_name, "
            "sum(adopted_budget_amount) as adopted_total, "
            "sum(current_modified_budget_amount) as modified_total, "
            "sum(financial_plan_amount) as financial_plan_total"
        ),
        where=where_clause,
        group="agency_name",
        order="agency_name",
    )

    print()
    print(
        f"FY {year} | Publication {publication}"
    )

    for row in results:

        print()
        print(
            row.get("agency_name")
        )

        print(
            "  Adopted:",
            row.get("adopted_total"),
        )

        print(
            "  Current modified:",
            row.get("modified_total"),
        )

        print(
            "  Financial plan:",
            row.get("financial_plan_total"),
        )


print()
print("=" * 70)
print("BUDGET LATEST SNAPSHOT CHECK COMPLETE")
print("=" * 70)