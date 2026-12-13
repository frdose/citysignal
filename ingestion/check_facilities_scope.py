import os
from sodapy import Socrata
from dotenv import load_dotenv

load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "ji82-xba5"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN,
    timeout=60
)

print("\n===== FACILITIES SCOPE CHECK =====")


# --------------------------------------------------
# 1. TOTAL NUMBER OF FACILITIES
# --------------------------------------------------

print("\n--- TOTAL FACILITIES ---")

results = client.get(
    DATASET_ID,
    select="count(*) as total"
)

print("Total facilities:", results[0]["total"])


# --------------------------------------------------
# 2. FACILITIES BY BOROUGH
# --------------------------------------------------

print("\n--- FACILITIES BY BOROUGH ---")

results = client.get(
    DATASET_ID,
    select="boro, count(*) as total",
    group="boro",
    order="total DESC"
)

for row in results:
    print(
        f"{row.get('boro', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 3. FACILITIES BY GROUP
# --------------------------------------------------

print("\n--- FACILITIES BY GROUP ---")

results = client.get(
    DATASET_ID,
    select="facgroup, count(*) as total",
    group="facgroup",
    order="total DESC",
    limit=100
)

for row in results:
    print(
        f"{row.get('facgroup', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 4. TOP FACILITY TYPES
# --------------------------------------------------

print("\n--- TOP FACILITY TYPES ---")

results = client.get(
    DATASET_ID,
    select="factype, count(*) as total",
    group="factype",
    order="total DESC",
    limit=30
)

for row in results:
    print(
        f"{row.get('factype', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 5. OVERSIGHT AGENCIES
# --------------------------------------------------

print("\n--- TOP OVERSIGHT AGENCIES ---")

results = client.get(
    DATASET_ID,
    select="overagency, count(*) as total",
    group="overagency",
    order="total DESC",
    limit=30
)

for row in results:
    print(
        f"{row.get('overagency', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 6. CAPACITY AVAILABILITY
# --------------------------------------------------

print("\n--- CAPACITY AVAILABILITY ---")

results = client.get(
    DATASET_ID,
    select=(
        "count(*) as total, "
        "count(capacity) as with_capacity, "
        "count(captype) as with_capacity_type"
    )
)

row = results[0]

total = int(row.get("total", 0))
with_capacity = int(row.get("with_capacity", 0))
with_capacity_type = int(
    row.get("with_capacity_type", 0)
)

print("Total facilities:", total)
print("Facilities with capacity:", with_capacity)
print(
    "Facilities with capacity type:",
    with_capacity_type
)

if total > 0:
    print(
        "Capacity coverage:",
        round(
            (with_capacity / total) * 100,
            2
        ),
        "%"
    )

    print(
        "Capacity type coverage:",
        round(
            (with_capacity_type / total) * 100,
            2
        ),
        "%"
    )


# --------------------------------------------------
# 7. CAPACITY TYPES
# --------------------------------------------------

print("\n--- CAPACITY TYPES ---")

results = client.get(
    DATASET_ID,
    select="captype, count(*) as total",
    where="captype IS NOT NULL",
    group="captype",
    order="total DESC",
    limit=50
)

for row in results:
    print(
        f"{row.get('captype', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


print("\n===== FACILITIES SCOPE CHECK COMPLETE =====")