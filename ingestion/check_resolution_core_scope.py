import os
from sodapy import Socrata
from dotenv import load_dotenv

from config.project_scope import (
    RESOLUTION_SATISFACTION_DATASET_ID,
    CORE_SERVICES,
)

load_dotenv()

DOMAIN = "data.cityofnewyork.us"
APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN,
    timeout=120
)


def build_core_services_condition():

    conditions = []

    for agency, complaint_type in CORE_SERVICES:

        agency_safe = agency.replace("'", "''")
        complaint_safe = complaint_type.replace("'", "''")

        condition = (
            f"(upper(agency) = '{agency_safe.upper()}' "
            f"AND upper(complaint_type) = '{complaint_safe.upper()}')"
        )

        conditions.append(condition)

    return "(" + " OR ".join(conditions) + ")"


year_condition = (
    "year >= '2024' AND year <= '2026'"
)

service_condition = (
    build_core_services_condition()
)

core_where = (
    f"({year_condition}) "
    f"AND ({service_condition})"
)


print()
print("=" * 65)
print("CITYSIGNAL RESOLUTION SATISFACTION CORE SCOPE")
print("=" * 65)


# Total rows in final analytical scope

results = client.get(
    RESOLUTION_SATISFACTION_DATASET_ID,
    select="count(*) as total",
    where=core_where
)

print()
print(
    "Total rows in 2024-2026 core scope:",
    results[0]["total"]
)


# Counts by service

results = client.get(
    RESOLUTION_SATISFACTION_DATASET_ID,
    select=(
        "agency, complaint_type, "
        "count(*) as total"
    ),
    where=core_where,
    group="agency, complaint_type",
    order="total DESC",
    limit=100
)

print()
print("--- CORE SERVICES ---")

for row in results:

    print(
        row["agency"],
        "-",
        row["complaint_type"],
        ":",
        row["total"]
    )


# Counts by year

results = client.get(
    RESOLUTION_SATISFACTION_DATASET_ID,
    select="year, count(*) as total",
    where=core_where,
    group="year",
    order="year"
)

print()
print("--- CORE ROWS BY YEAR ---")

for row in results:

    print(
        row["year"],
        ":",
        row["total"]
    )


# Counts by borough

results = client.get(
    RESOLUTION_SATISFACTION_DATASET_ID,
    select="borough, count(*) as total",
    where=core_where,
    group="borough",
    order="total DESC",
    limit=20
)

print()
print("--- CORE ROWS BY BOROUGH ---")

for row in results:

    print(
        row.get("borough", "Unknown"),
        ":",
        row["total"]
    )


# Satisfaction distribution

results = client.get(
    RESOLUTION_SATISFACTION_DATASET_ID,
    select=(
        "overall_satisfaction, "
        "count(*) as total"
    ),
    where=core_where,
    group="overall_satisfaction",
    order="total DESC",
    limit=20
)

print()
print("--- SATISFACTION DISTRIBUTION ---")

for row in results:

    print(
        row.get(
            "overall_satisfaction",
            "Unknown"
        ),
        ":",
        row["total"]
    )


print()
print("=" * 65)
print("CORE SCOPE CHECK COMPLETE")
print("=" * 65)