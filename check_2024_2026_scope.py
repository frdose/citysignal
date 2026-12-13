import os
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

HEADERS = {
    "X-App-Token": APP_TOKEN
}

SERVICE_REQUESTS_URL = (
    "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
)

RESOLUTION_SURVEY_URL = (
    "https://data.cityofnewyork.us/resource/5ijn-vbdv.json"
)

print("=" * 70)
print("CIVICPULSE AI — 2024–2026 FINAL SCOPE VALIDATION")
print("=" * 70)

# ============================================================
# DATASET #1 — SERVICE REQUESTS
# ============================================================

service_where = """
created_date >= '2024-01-01T00:00:00'
AND created_date < '2027-01-01T00:00:00'
AND (
    (agency = 'NYPD' AND complaint_type = 'Illegal Parking')
    OR
    (agency = 'HPD' AND complaint_type = 'HEAT/HOT WATER')
    OR
    (agency = 'DSNY' AND complaint_type = 'Missed Collection')
    OR
    (agency = 'DOT' AND complaint_type = 'Street Condition')
    OR
    (agency = 'DPR' AND complaint_type = 'Damaged Tree')
)
"""

service_params = {
    "$select": """
        date_extract_y(created_date) as year,
        agency,
        complaint_type,
        count(*) as service_requests
    """,
    "$where": service_where,
    "$group": "year, agency, complaint_type",
    "$order": "agency, complaint_type, year"
}

print("\nChecking Dataset #1...")

r1 = requests.get(
    SERVICE_REQUESTS_URL,
    headers=HEADERS,
    params=service_params,
    timeout=120
)

print("Status:", r1.status_code)

if r1.status_code == 200:
    service_df = pd.DataFrame(r1.json())
    service_df["service_requests"] = pd.to_numeric(
        service_df["service_requests"]
    )

    print("\nService Requests by Year:")
    print(service_df.to_string(index=False))

    print("\nDataset #1 totals by service:")
    service_summary = (
        service_df
        .groupby(["agency", "complaint_type"])
        ["service_requests"]
        .sum()
        .reset_index()
        .sort_values(
            "service_requests",
            ascending=False
        )
    )

    print(service_summary.to_string(index=False))

    print(
        "\nTOTAL SERVICE REQUESTS:",
        f"{service_df['service_requests'].sum():,}"
    )

else:
    print(r1.text)


# ============================================================
# DATASET #3 — RESOLUTION SATISFACTION
# ============================================================

survey_where = """
year >= 2024
AND year <= 2026
AND (
    (agency = 'NYPD' AND complaint_type = 'Illegal Parking')
    OR
    (agency = 'HPD' AND complaint_type = 'Heat/Hot Water')
    OR
    (agency = 'DSNY' AND complaint_type = 'Missed Collection')
    OR
    (agency = 'DOT' AND complaint_type = 'Street Condition')
    OR
    (agency = 'DPR' AND complaint_type = 'Damaged Tree')
)
"""

survey_params = {
    "$select": """
        year,
        agency,
        complaint_type,
        count(*) as survey_responses
    """,
    "$where": survey_where,
    "$group": "year, agency, complaint_type",
    "$order": "agency, complaint_type, year"
}

print("\n" + "=" * 70)
print("Checking Dataset #3...")

r3 = requests.get(
    RESOLUTION_SURVEY_URL,
    headers=HEADERS,
    params=survey_params,
    timeout=120
)

print("Status:", r3.status_code)

if r3.status_code == 200:
    survey_df = pd.DataFrame(r3.json())
    survey_df["survey_responses"] = pd.to_numeric(
        survey_df["survey_responses"]
    )

    print("\nResolution Satisfaction by Year:")
    print(survey_df.to_string(index=False))

    print("\nDataset #3 totals by service:")
    survey_summary = (
        survey_df
        .groupby(["agency", "complaint_type"])
        ["survey_responses"]
        .sum()
        .reset_index()
        .sort_values(
            "survey_responses",
            ascending=False
        )
    )

    print(survey_summary.to_string(index=False))

    print(
        "\nTOTAL SURVEY RESPONSES:",
        f"{survey_df['survey_responses'].sum():,}"
    )

else:
    print(r3.text)


print("\n" + "=" * 70)
print("2024–2026 SCOPE VALIDATION COMPLETE")
print("=" * 70)