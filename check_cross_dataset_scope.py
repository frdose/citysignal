import os
import requests
import pandas as pd
from dotenv import load_dotenv

# Load token from .env
load_dotenv()
APP_TOKEN = os.getenv("NYC_APP_TOKEN")

headers = {
    "X-App-Token": APP_TOKEN
}

# Dataset #1 — 311 Service Requests from 2020 to Present
SERVICE_REQUESTS_URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"

# Dataset #3 — 311 Resolution Satisfaction Survey
RESOLUTION_SURVEY_URL = "https://data.cityofnewyork.us/resource/5ijn-vbdv.json"

print("Cross-Dataset Scope Analysis")
print("=" * 50)

print("\nChecking connection to Dataset #1...")
r1 = requests.get(
    SERVICE_REQUESTS_URL,
    headers=headers,
    params={"$limit": 1}
)

print("Service Requests status:", r1.status_code)

print("\nChecking connection to Dataset #3...")
r3 = requests.get(
    RESOLUTION_SURVEY_URL,
    headers=headers,
    params={"$limit": 1}
)

print("Resolution Satisfaction status:", r3.status_code)

if r1.status_code == 200 and r3.status_code == 200:
    print("\n✅ BOTH DATASETS CONNECTED SUCCESSFULLY")
else:
    print("\n❌ CONNECTION PROBLEM")
    print("\n" + "=" * 50)
print("STEP 3: Getting Agency + Complaint Type coverage")
print("=" * 50)

# -----------------------------
# Dataset #1 — Service Requests
# -----------------------------
service_params = {
    "$select": "agency, complaint_type, count(*) as record_count",
    "$where": "created_date >= '2022-01-01T00:00:00'",
    "$group": "agency, complaint_type",
    "$order": "record_count DESC",
    "$limit": 100
}

service_scope_response = requests.get(
    SERVICE_REQUESTS_URL,
    headers=headers,
    params=service_params
)

print("\nDataset #1 query status:", service_scope_response.status_code)

if service_scope_response.status_code == 200:
    service_scope = pd.DataFrame(service_scope_response.json())

    if not service_scope.empty:
        service_scope["record_count"] = pd.to_numeric(
            service_scope["record_count"],
            errors="coerce"
        )

        print("\nTop Agency + Complaint Type combinations in Dataset #1:")
        print(service_scope.head(20).to_string(index=False))
    else:
        print("Dataset #1 returned no rows.")
else:
    print(service_scope_response.text)


# -------------------------------------
# Dataset #3 — Resolution Satisfaction
# -------------------------------------
resolution_params = {
    "$select": "agency, complaint_type, count(*) as response_count",
    "$group": "agency, complaint_type",
    "$order": "response_count DESC",
    "$limit": 100
}

resolution_scope_response = requests.get(
    RESOLUTION_SURVEY_URL,
    headers=headers,
    params=resolution_params
)

print("\nDataset #3 query status:", resolution_scope_response.status_code)

if resolution_scope_response.status_code == 200:
    resolution_scope = pd.DataFrame(resolution_scope_response.json())

    if not resolution_scope.empty:
        resolution_scope["response_count"] = pd.to_numeric(
            resolution_scope["response_count"],
            errors="coerce"
        )

        print("\nTop Agency + Complaint Type combinations in Dataset #3:")
        print(resolution_scope.head(20).to_string(index=False))
    else:
        print("Dataset #3 returned no rows.")
else:
    print(resolution_scope_response.text)
    print("\n" + "=" * 50)
print("STEP 4: Normalizing names and finding common combinations")
print("=" * 50)

# Make normalized copies for comparison
service_scope["agency_norm"] = (
    service_scope["agency"]
    .astype(str)
    .str.strip()
    .str.upper()
)

service_scope["complaint_type_norm"] = (
    service_scope["complaint_type"]
    .astype(str)
    .str.strip()
    .str.upper()
)

resolution_scope["agency_norm"] = (
    resolution_scope["agency"]
    .astype(str)
    .str.strip()
    .str.upper()
)

resolution_scope["complaint_type_norm"] = (
    resolution_scope["complaint_type"]
    .astype(str)
    .str.strip()
    .str.upper()
)

# Merge only where Agency + Complaint Type match after normalization
common_scope = pd.merge(
    service_scope,
    resolution_scope,
    on=["agency_norm", "complaint_type_norm"],
    how="inner",
    suffixes=("_service", "_survey")
)

# Keep useful columns
common_scope = common_scope[
    [
        "agency_service",
        "complaint_type_service",
        "record_count",
        "response_count"
    ]
]

# Sort by survey volume
common_scope = common_scope.sort_values(
    by="response_count",
    ascending=False
)

print("\nCommon Agency + Complaint Type combinations:")
print(common_scope.head(30).to_string(index=False))

print("\nTotal common combinations found:", len(common_scope))
print("\n" + "=" * 50)
print("STEP 5: Checking year coverage")
print("=" * 50)

# -----------------------------
# Dataset #1 — yearly coverage
# -----------------------------
service_year_params = {
    "$select": "date_extract_y(created_date) as year, agency, complaint_type, count(*) as record_count",
    "$where": "created_date >= '2022-01-01T00:00:00'",
    "$group": "year, agency, complaint_type",
    "$order": "year, record_count DESC",
    "$limit": 50000
}

service_year_response = requests.get(
    SERVICE_REQUESTS_URL,
    headers=headers,
    params=service_year_params
)

print("\nDataset #1 yearly query status:", service_year_response.status_code)

if service_year_response.status_code == 200:
    service_year = pd.DataFrame(service_year_response.json())

    service_year["record_count"] = pd.to_numeric(
        service_year["record_count"],
        errors="coerce"
    )

    service_year["agency_norm"] = (
        service_year["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    service_year["complaint_type_norm"] = (
        service_year["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )
else:
    print(service_year_response.text)


# -------------------------------------
# Dataset #3 — yearly survey coverage
# -------------------------------------
resolution_year_params = {
    "$select": "year, agency, complaint_type, count(*) as response_count",
    "$group": "year, agency, complaint_type",
    "$order": "year, response_count DESC",
    "$limit": 50000
}

resolution_year_response = requests.get(
    RESOLUTION_SURVEY_URL,
    headers=headers,
    params=resolution_year_params
)

print("\nDataset #3 yearly query status:", resolution_year_response.status_code)

if resolution_year_response.status_code == 200:
    resolution_year = pd.DataFrame(resolution_year_response.json())

    resolution_year["response_count"] = pd.to_numeric(
        resolution_year["response_count"],
        errors="coerce"
    )

    resolution_year["agency_norm"] = (
        resolution_year["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    resolution_year["complaint_type_norm"] = (
        resolution_year["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )
else:
    print(resolution_year_response.text)


# -------------------------------------
# Compare common yearly coverage
# -------------------------------------
year_overlap = pd.merge(
    service_year,
    resolution_year,
    on=["year", "agency_norm", "complaint_type_norm"],
    how="inner",
    suffixes=("_service", "_survey")
)

print("\nCommon yearly coverage sample:")
print(
    year_overlap[
        [
            "year",
            "agency_service",
            "complaint_type_service",
            "record_count",
            "response_count"
        ]
    ]
    .sort_values(
        by=["agency_service", "complaint_type_service", "year"]
    )
    .head(50)
    .to_string(index=False)
)

# Number of common years per combination
year_summary = (
    year_overlap
    .groupby(
        ["agency_norm", "complaint_type_norm"]
    )
    .agg(
        common_years=("year", "nunique"),
        service_requests=("record_count", "sum"),
        survey_responses=("response_count", "sum")
    )
    .reset_index()
)

year_summary = year_summary.sort_values(
    by=["common_years", "survey_responses"],
    ascending=[False, False]
)

print("\nBest combinations by common-year coverage:")
print(year_summary.head(30).to_string(index=False))
print("\n" + "=" * 50)
print("STEP 6: Checking Borough / Geography coverage")
print("=" * 50)

VALID_BOROUGHS = [
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND"
]

# -------------------------------------
# Dataset #1 — Borough coverage
# -------------------------------------
service_borough_params = {
    "$select": "agency, complaint_type, borough, count(*) as record_count",
    "$where": "created_date >= '2022-01-01T00:00:00'",
    "$group": "agency, complaint_type, borough",
    "$order": "record_count DESC",
    "$limit": 50000
}

service_borough_response = requests.get(
    SERVICE_REQUESTS_URL,
    headers=headers,
    params=service_borough_params
)

print(
    "\nDataset #1 Borough query status:",
    service_borough_response.status_code
)

if service_borough_response.status_code == 200:
    service_borough = pd.DataFrame(
        service_borough_response.json()
    )

    service_borough["record_count"] = pd.to_numeric(
        service_borough["record_count"],
        errors="coerce"
    )

    service_borough["agency_norm"] = (
        service_borough["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    service_borough["complaint_type_norm"] = (
        service_borough["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    service_borough["borough_norm"] = (
        service_borough["borough"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    service_borough = service_borough[
        service_borough["borough_norm"].isin(VALID_BOROUGHS)
    ]

else:
    print(service_borough_response.text)


# -------------------------------------
# Dataset #3 — Borough coverage
# -------------------------------------
resolution_borough_params = {
    "$select": "agency, complaint_type, borough, count(*) as response_count",
    "$group": "agency, complaint_type, borough",
    "$order": "response_count DESC",
    "$limit": 50000
}

resolution_borough_response = requests.get(
    RESOLUTION_SURVEY_URL,
    headers=headers,
    params=resolution_borough_params
)

print(
    "\nDataset #3 Borough query status:",
    resolution_borough_response.status_code
)

if resolution_borough_response.status_code == 200:
    resolution_borough = pd.DataFrame(
        resolution_borough_response.json()
    )

    resolution_borough["response_count"] = pd.to_numeric(
        resolution_borough["response_count"],
        errors="coerce"
    )

    resolution_borough["agency_norm"] = (
        resolution_borough["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    resolution_borough["complaint_type_norm"] = (
        resolution_borough["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    resolution_borough["borough_norm"] = (
        resolution_borough["borough"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    resolution_borough = resolution_borough[
        resolution_borough["borough_norm"].isin(VALID_BOROUGHS)
    ]

else:
    print(resolution_borough_response.text)


# -------------------------------------
# Find common Borough coverage
# -------------------------------------
borough_overlap = pd.merge(
    service_borough,
    resolution_borough,
    on=[
        "agency_norm",
        "complaint_type_norm",
        "borough_norm"
    ],
    how="inner",
    suffixes=("_service", "_survey")
)

borough_summary = (
    borough_overlap
    .groupby(
        ["agency_norm", "complaint_type_norm"]
    )
    .agg(
        common_boroughs=("borough_norm", "nunique"),
        service_requests=("record_count", "sum"),
        survey_responses=("response_count", "sum")
    )
    .reset_index()
)

borough_summary = borough_summary.sort_values(
    by=[
        "common_boroughs",
        "survey_responses"
    ],
    ascending=[False, False]
)

print("\nBest combinations by Borough coverage:")
print(
    borough_summary
    .head(30)
    .to_string(index=False)
)
print("\n" + "=" * 50)
print("STEP 7: Validating final candidate services")
print("=" * 50)

candidates = [
    ("NYPD", "ILLEGAL PARKING"),
    ("HPD", "HEAT/HOT WATER"),
    ("DSNY", "MISSED COLLECTION"),
    ("DOT", "STREET CONDITION"),
    ("DPR", "DAMAGED TREE")
]

candidate_rows = []

for agency, complaint in candidates:
    year_match = year_summary[
        (year_summary["agency_norm"] == agency) &
        (year_summary["complaint_type_norm"] == complaint)
    ]

    borough_match = borough_summary[
        (borough_summary["agency_norm"] == agency) &
        (borough_summary["complaint_type_norm"] == complaint)
    ]

    if not year_match.empty and not borough_match.empty:
        candidate_rows.append({
            "Agency": agency,
            "Complaint Type": complaint,
            "Common Years": int(year_match.iloc[0]["common_years"]),
            "Common Boroughs": int(borough_match.iloc[0]["common_boroughs"]),
            "Service Requests": int(year_match.iloc[0]["service_requests"]),
            "Survey Responses": int(year_match.iloc[0]["survey_responses"])
        })

candidate_validation = pd.DataFrame(candidate_rows)

print("\nFinal Candidate Validation Table:")
print(candidate_validation.to_string(index=False))