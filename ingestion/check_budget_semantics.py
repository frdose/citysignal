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
    timeout=90,
)


CORE_AGENCIES = [
    "POLICE DEPARTMENT",
    "HOUSING PRESERVATION AND DEVELOPMENT",
    "DEPARTMENT OF SANITATION",
    "DEPARTMENT OF TRANSPORTATION",
    "DEPARTMENT OF PARKS AND RECREATION",
]


print()
print("=" * 70)
print("CITYSIGNAL BUDGET SEMANTIC / SNAPSHOT CHECK")
print("=" * 70)


# --------------------------------------------------------
# 1. Publication dates by fiscal year
# --------------------------------------------------------

print()
print("--- PUBLICATION DATES BY FISCAL YEAR ---")

results = client.get(
    DATASET_ID,
    select=(
        "fiscal_year, "
        "publication_date, "
        "count(*) as total"
    ),
    where=(
        "fiscal_year >= 2024 "
        "AND fiscal_year <= 2026"
    ),
    group=(
        "fiscal_year, "
        "publication_date"
    ),
    order=(
        "fiscal_year, "
        "publication_date"
    ),
    limit=500,
)

for row in results:

    print(
        f"FY {row.get('fiscal_year')} | "
        f"Publication {row.get('publication_date')} | "
        f"Rows {row.get('total')}"
    )


# --------------------------------------------------------
# 2. Number of publication snapshots per fiscal year
# --------------------------------------------------------

print()
print("--- SNAPSHOT COUNT BY FISCAL YEAR ---")

results = client.get(
    DATASET_ID,
    select=(
        "fiscal_year, "
        "count(distinct publication_date) as snapshots"
    ),
    where=(
        "fiscal_year >= 2024 "
        "AND fiscal_year <= 2026"
    ),
    group="fiscal_year",
    order="fiscal_year",
)

for row in results:

    print(
        f"FY {row.get('fiscal_year')}: "
        f"{row.get('snapshots')} publication snapshot(s)"
    )


# --------------------------------------------------------
# 3. Core CitySignal scope size
# --------------------------------------------------------

print()
print("--- CITYSIGNAL CORE BUDGET SCOPE ---")

agency_values = ", ".join(
    f"'{agency}'"
    for agency in CORE_AGENCIES
)

core_where = (
    "fiscal_year >= 2024 "
    "AND fiscal_year <= 2026 "
    f"AND agency_name IN ({agency_values})"
)

results = client.get(
    DATASET_ID,
    select="count(*) as total",
    where=core_where,
)

print(
    "Total scoped records:",
    results[0].get("total"),
)


# --------------------------------------------------------
# 4. Scoped records by year and agency
# --------------------------------------------------------

print()
print("--- SCOPED RECORDS BY YEAR / AGENCY ---")

results = client.get(
    DATASET_ID,
    select=(
        "fiscal_year, "
        "agency_name, "
        "count(*) as total"
    ),
    where=core_where,
    group=(
        "fiscal_year, "
        "agency_name"
    ),
    order=(
        "fiscal_year, "
        "agency_name"
    ),
    limit=100,
)

for row in results:

    print(
        f"FY {row.get('fiscal_year')} | "
        f"{row.get('agency_name')} | "
        f"{row.get('total')} rows"
    )


# --------------------------------------------------------
# 5. PS / OTPS indicator
# --------------------------------------------------------

print()
print("--- PS / OTPS INDICATOR ---")

results = client.get(
    DATASET_ID,
    select=(
        "personal_service_other_than_personal_service_indicator, "
        "count(*) as total"
    ),
    where=core_where,
    group=(
        "personal_service_other_than_personal_service_indicator"
    ),
    order="total DESC",
)

for row in results:

    print(
        f"{row.get('personal_service_other_than_personal_service_indicator', 'Unknown')}: "
        f"{row.get('total')}"
    )


# --------------------------------------------------------
# 6. Object classes inside core scope
# --------------------------------------------------------

print()
print("--- CORE SCOPE OBJECT CLASSES ---")

results = client.get(
    DATASET_ID,
    select=(
        "object_class_name, "
        "count(*) as total"
    ),
    where=core_where,
    group="object_class_name",
    order="total DESC",
    limit=50,
)

for row in results:

    print(
        f"{row.get('object_class_name', 'Unknown')}: "
        f"{row.get('total')}"
    )


print()
print("=" * 70)
print("BUDGET SEMANTIC / SNAPSHOT CHECK COMPLETE")
print("=" * 70)
