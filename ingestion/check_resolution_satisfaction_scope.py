import os
from sodapy import Socrata
from dotenv import load_dotenv

load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "5ijn-vbdv"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN,
    timeout=60
)

print("\n===== RESOLUTION SATISFACTION SCOPE CHECK =====")


# --------------------------------------------------
# 1. TOTAL NUMBER OF RESPONSES
# --------------------------------------------------

print("\n--- TOTAL RESPONSES ---")

results = client.get(
    DATASET_ID,
    select="count(*) as total"
)

print("Total responses:", results[0]["total"])


# --------------------------------------------------
# 2. RESPONSES BY YEAR
# --------------------------------------------------

print("\n--- RESPONSES BY YEAR ---")

results = client.get(
    DATASET_ID,
    select="year, count(*) as total",
    group="year",
    order="year"
)

for row in results:
    print(
        f"{row.get('year', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 3. RESPONSES BY AGENCY
# --------------------------------------------------

print("\n--- RESPONSES BY AGENCY ---")

results = client.get(
    DATASET_ID,
    select="agency, count(*) as total",
    group="agency",
    order="total DESC",
    limit=100
)

for row in results:
    print(
        f"{row.get('agency', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 4. TOP COMPLAINT TYPES
# --------------------------------------------------

print("\n--- TOP COMPLAINT TYPES ---")

results = client.get(
    DATASET_ID,
    select="complaint_type, count(*) as total",
    group="complaint_type",
    order="total DESC",
    limit=30
)

for row in results:
    print(
        f"{row.get('complaint_type', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 5. RESPONSES BY BOROUGH
# --------------------------------------------------

print("\n--- RESPONSES BY BOROUGH ---")

results = client.get(
    DATASET_ID,
    select="borough, count(*) as total",
    group="borough",
    order="total DESC",
    limit=20
)

for row in results:
    print(
        f"{row.get('borough', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 6. TOP COMPLAINT TYPES BY AGENCY
# --------------------------------------------------

print("\n--- TOP COMPLAINT TYPES BY AGENCY ---")

results = client.get(
    DATASET_ID,
    select="agency, complaint_type, count(*) as total",
    group="agency, complaint_type",
    order="total DESC",
    limit=5000
)

agencies = {}

for row in results:

    agency = row.get("agency", "Unknown")
    complaint = row.get("complaint_type", "Unknown")
    total = int(row.get("total", 0))

    if agency not in agencies:
        agencies[agency] = []

    agencies[agency].append(
        (complaint, total)
    )


for agency, complaints in agencies.items():

    print(f"\n----- {agency} -----")

    top_10 = sorted(
        complaints,
        key=lambda x: x[1],
        reverse=True
    )[:10]

    for complaint, total in top_10:
        print(
            f"{complaint}: {total}"
        )


print("\n===== RESOLUTION SATISFACTION SCOPE CHECK COMPLETE =====")