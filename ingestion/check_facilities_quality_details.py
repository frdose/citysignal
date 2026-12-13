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


print()
print("=" * 70)
print("CITYSIGNAL FACILITIES SEMANTIC QUALITY CHECK")
print("=" * 70)


# --------------------------------------------------
# 1. UID COVERAGE / UNIQUENESS
# --------------------------------------------------

print()
print("--- UID CHECK ---")

results = client.get(
    DATASET_ID,
    select=(
        "count(*) as total, "
        "count(uid) as with_uid, "
        "count(distinct uid) as unique_uid"
    )
)

row = results[0]

print("Total rows:", row.get("total"))
print("Rows with UID:", row.get("with_uid"))
print("Unique UID values:", row.get("unique_uid"))


# --------------------------------------------------
# 2. GEOGRAPHIC COVERAGE
# --------------------------------------------------

print()
print("--- GEOGRAPHIC COVERAGE ---")

results = client.get(
    DATASET_ID,
    select=(
        "count(*) as total, "
        "count(latitude) as with_latitude, "
        "count(longitude) as with_longitude"
    )
)

row = results[0]

total = int(row.get("total", 0))
with_latitude = int(
    row.get("with_latitude", 0)
)
with_longitude = int(
    row.get("with_longitude", 0)
)

print("Total rows:", total)
print("With latitude:", with_latitude)
print("With longitude:", with_longitude)

if total > 0:
    print(
        "Latitude coverage:",
        round(
            with_latitude / total * 100,
            2
        ),
        "%"
    )

    print(
        "Longitude coverage:",
        round(
            with_longitude / total * 100,
            2
        ),
        "%"
    )


# --------------------------------------------------
# 3. CAPACITY SEMANTICS
# --------------------------------------------------

print()
print("--- CAPACITY CHECK ---")

results = client.get(
    DATASET_ID,
    select=(
        "count(*) as total, "
        "count(capacity) as with_capacity"
    )
)

print(
    "Rows with capacity:",
    results[0].get("with_capacity")
)

results = client.get(
    DATASET_ID,
    select="capacity, count(*) as total",
    group="capacity",
    order="total DESC",
    limit=20
)

print()
print("Most common capacity values:")

for row in results:
    print(
        f"{row.get('capacity', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 4. OVERSIGHT ABBREVIATIONS
# --------------------------------------------------

print()
print("--- OVERSIGHT AGENCY ABBREVIATIONS ---")

results = client.get(
    DATASET_ID,
    select="overabbrev, count(*) as total",
    group="overabbrev",
    order="total DESC",
    limit=50
)

for row in results:
    print(
        f"{row.get('overabbrev', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 5. UNKNOWN BOROUGH DETAILS
# --------------------------------------------------

print()
print("--- UNKNOWN BOROUGH COUNT ---")

results = client.get(
    DATASET_ID,
    select="count(*) as total",
    where="boro IS NULL"
)

print(
    "Rows with missing borough:",
    results[0].get("total")
)


print()
print("=" * 70)
print("FACILITIES SEMANTIC QUALITY CHECK COMPLETE")
print("=" * 70)