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
    timeout=60
)

print("\n===== EXPENSE BUDGET SCOPE CHECK =====")


# --------------------------------------------------
# 1. TOTAL NUMBER OF RECORDS
# --------------------------------------------------

print("\n--- TOTAL RECORDS ---")

results = client.get(
    DATASET_ID,
    select="count(*) as total"
)

print("Total records:", results[0]["total"])


# --------------------------------------------------
# 2. RECORDS BY FISCAL YEAR
# --------------------------------------------------

print("\n--- RECORDS BY FISCAL YEAR ---")

results = client.get(
    DATASET_ID,
    select="fiscal_year, count(*) as total",
    group="fiscal_year",
    order="fiscal_year"
)

for row in results:
    print(
        f"{row.get('fiscal_year', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 3. TOP AGENCIES BY NUMBER OF RECORDS
# --------------------------------------------------

print("\n--- TOP AGENCIES BY NUMBER OF RECORDS ---")

results = client.get(
    DATASET_ID,
    select="agency_name, count(*) as total",
    group="agency_name",
    order="total DESC",
    limit=30
)

for row in results:
    print(
        f"{row.get('agency_name', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 4. OBJECT CLASSES
# --------------------------------------------------

print("\n--- OBJECT CLASSES ---")

results = client.get(
    DATASET_ID,
    select="object_class_name, count(*) as total",
    group="object_class_name",
    order="total DESC",
    limit=30
)

for row in results:
    print(
        f"{row.get('object_class_name', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 5. CURRENT MODIFIED BUDGET BY FISCAL YEAR
# --------------------------------------------------

print("\n--- CURRENT MODIFIED BUDGET BY FISCAL YEAR ---")

results = client.get(
    DATASET_ID,
    select=(
        "fiscal_year, "
        "sum(current_modified_budget_amount) as total_budget"
    ),
    group="fiscal_year",
    order="fiscal_year"
)

for row in results:

    fiscal_year = row.get(
        "fiscal_year",
        "Unknown"
    )

    total_budget = row.get(
        "total_budget",
        "0"
    )

    print(
        f"{fiscal_year}: {total_budget}"
    )


# --------------------------------------------------
# 6. TOP AGENCIES BY CURRENT MODIFIED BUDGET
# --------------------------------------------------

print("\n--- TOP AGENCIES BY CURRENT MODIFIED BUDGET ---")

results = client.get(
    DATASET_ID,
    select=(
        "agency_name, "
        "sum(current_modified_budget_amount) as total_budget"
    ),
    group="agency_name",
    order="total_budget DESC",
    limit=30
)

for row in results:

    agency = row.get(
        "agency_name",
        "Unknown"
    )

    total_budget = row.get(
        "total_budget",
        "0"
    )

    print(
        f"{agency}: {total_budget}"
    )


print("\n===== EXPENSE BUDGET SCOPE CHECK COMPLETE =====")