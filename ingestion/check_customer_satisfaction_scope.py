import os
from sodapy import Socrata
from dotenv import load_dotenv

load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "kizp-4dfk"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN,
    timeout=60
)

print("\n===== CUSTOMER SATISFACTION SCOPE CHECK =====")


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
# 3. RESPONSES BY CAMPAIGN
# --------------------------------------------------

print("\n--- RESPONSES BY CAMPAIGN ---")

results = client.get(
    DATASET_ID,
    select="campaign, count(*) as total",
    group="campaign",
    order="total DESC"
)

for row in results:
    print(
        f"{row.get('campaign', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 4. RESPONSES BY SURVEY LANGUAGE
# --------------------------------------------------

print("\n--- RESPONSES BY SURVEY LANGUAGE ---")

results = client.get(
    DATASET_ID,
    select="survey_language, count(*) as total",
    group="survey_language",
    order="total DESC"
)

for row in results:
    print(
        f"{row.get('survey_language', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 5. CHANNEL DISTRIBUTION
# --------------------------------------------------

print("\n--- RESPONSES BY CHANNEL ---")

results = client.get(
    DATASET_ID,
    select="channel, count(*) as total",
    group="channel",
    order="total DESC"
)

for row in results:
    print(
        f"{row.get('channel', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


# --------------------------------------------------
# 6. SURVEY TYPE DISTRIBUTION
# --------------------------------------------------

print("\n--- RESPONSES BY SURVEY TYPE ---")

results = client.get(
    DATASET_ID,
    select="survey_type, count(*) as total",
    group="survey_type",
    order="total DESC"
)

for row in results:
    print(
        f"{row.get('survey_type', 'Unknown')}: "
        f"{row.get('total', '0')}"
    )


print("\n===== CUSTOMER SATISFACTION SCOPE CHECK COMPLETE =====")