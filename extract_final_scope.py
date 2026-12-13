import os
import time
import requests
import pandas as pd
from dotenv import load_dotenv


# ============================================================
# CIVICPULSE AI
# FINAL EXTRACTION — 2024–2026
# D Drive + Chunks + Retry + Resume
# ============================================================

load_dotenv()

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

if not APP_TOKEN:
    raise ValueError("NYC_APP_TOKEN was not found in the .env file.")

HEADERS = {
    "X-App-Token": APP_TOKEN
}

SERVICE_REQUESTS_URL = (
    "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
)

RESOLUTION_SURVEY_URL = (
    "https://data.cityofnewyork.us/resource/5ijn-vbdv.json"
)


# ============================================================
# SAVE LOCATION — D DRIVE
# ============================================================

BASE_RAW_FOLDER = r"D:\CitySignal_Data\raw"

SERVICE_FOLDER = os.path.join(
    BASE_RAW_FOLDER,
    "service_requests_2024_2026"
)

SURVEY_FOLDER = os.path.join(
    BASE_RAW_FOLDER,
    "resolution_satisfaction_2024_2026"
)

os.makedirs(SERVICE_FOLDER, exist_ok=True)
os.makedirs(SURVEY_FOLDER, exist_ok=True)


# ============================================================
# SETTINGS
# ============================================================

PAGE_SIZE = 25000
MAX_RETRIES = 6


# ============================================================
# FINAL SCOPE
# ============================================================

SERVICE_WHERE = """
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

SURVEY_WHERE = """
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


# ============================================================
# SELECTED FIELDS
# ============================================================

SERVICE_FIELDS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "location_type",
    "incident_zip",
    "status",
    "due_date",
    "resolution_description",
    "resolution_action_updated_date",
    "borough",
    "open_data_channel_type",
    "latitude",
    "longitude"
]

SURVEY_FIELDS = [
    "unique_key",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "borough",
    "resolution_description",
    "year",
    "month",
    "overall_satisfaction",
    "dissatisfaction_reason"
]


# ============================================================
# REQUEST WITH AUTOMATIC RETRY
# ============================================================

def request_with_retry(url, params):

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            response = requests.get(
                url,
                headers=HEADERS,
                params=params,
                timeout=180
            )

            if response.status_code == 200:
                return response

            print(
                f"⚠️ API status {response.status_code} "
                f"(attempt {attempt}/{MAX_RETRIES})"
            )

        except requests.RequestException as error:

            print(
                f"⚠️ Network problem "
                f"(attempt {attempt}/{MAX_RETRIES})"
            )

            print(error)

        if attempt < MAX_RETRIES:
            wait_seconds = min(2 ** attempt, 30)

            print(
                f"Waiting {wait_seconds} seconds before retry..."
            )

            time.sleep(wait_seconds)

    return None


# ============================================================
# GET CURRENT API COUNT
# ============================================================

def get_total_count(url, where):

    response = request_with_retry(
        url,
        {
            "$select": "count(*) as total",
            "$where": where
        }
    )

    if response is None:
        return None

    return int(response.json()[0]["total"])


# ============================================================
# COUNT ROWS INSIDE EXISTING PART
# ============================================================

def count_csv_rows(file_path):

    with open(
        file_path,
        "r",
        encoding="utf-8",
        errors="ignore"
    ) as file:

        return max(
            sum(1 for _ in file) - 1,
            0
        )


# ============================================================
# EXTRACTION
# ============================================================

def extract_in_chunks(
    dataset_name,
    url,
    where,
    fields,
    output_folder,
    order_by
):

    print("\n" + "=" * 75)
    print(f"STARTING: {dataset_name}")
    print("=" * 75)

    total_expected = get_total_count(
        url,
        where
    )

    if total_expected is not None:
        print(
            f"\nCurrent API count: "
            f"{total_expected:,} rows"
        )

    offset = 0
    total_available = 0

    while True:

        filename = f"part_{offset:09d}.csv"

        final_path = os.path.join(
            output_folder,
            filename
        )

        temp_path = final_path + ".tmp"

        # ====================================================
        # RESUME: SKIP COMPLETED PARTS
        # ====================================================

        if os.path.exists(final_path):

            rows = count_csv_rows(final_path)

            print(
                f"✅ Already downloaded: {filename} "
                f"({rows:,} rows) — skipping"
            )

            total_available += rows

            if rows < PAGE_SIZE:
                break

            offset += PAGE_SIZE
            continue


        # Remove incomplete temporary file if one exists
        if os.path.exists(temp_path):
            os.remove(temp_path)


        # ====================================================
        # DOWNLOAD NEW PART
        # ====================================================

        print(
            f"\nRequesting rows "
            f"{offset:,} → "
            f"{offset + PAGE_SIZE - 1:,}"
        )

        params = {
            "$select": ",".join(fields),
            "$where": where,
            "$limit": PAGE_SIZE,
            "$offset": offset,
            "$order": order_by
        }

        response = request_with_retry(
            url,
            params
        )

        if response is None:

            print("\n❌ Download stopped.")

            print(
                "Run the same script again later. "
                "Completed parts will be skipped automatically."
            )

            return

        data = response.json()

        if not data:
            print("\nNo more rows returned.")
            break

        df = pd.DataFrame(data)

        try:

            # Write temporary file first
            df.to_csv(
                temp_path,
                index=False,
                encoding="utf-8"
            )

            # Only rename after successful write
            os.replace(
                temp_path,
                final_path
            )

        except OSError as error:

            print("\n❌ File saving error:")
            print(error)

            print(
                "\nThe completed parts are safe. "
                "Fix the storage problem and run the script again."
            )

            return


        batch_size = len(df)

        total_available += batch_size

        print(
            f"✅ Saved {batch_size:,} rows"
        )

        print(
            f"File: {filename}"
        )

        print(
            f"Total available so far: "
            f"{total_available:,}"
        )

        if batch_size < PAGE_SIZE:
            break

        offset += PAGE_SIZE


    # ========================================================
    # SUMMARY
    # ========================================================

    print("\n" + "-" * 75)

    print(
        f"{dataset_name} EXTRACTION COMPLETE"
    )

    print(
        f"Rows available locally: "
        f"{total_available:,}"
    )

    if total_expected is not None:

        print(
            f"API expected rows: "
            f"{total_expected:,}"
        )

        if total_available == total_expected:

            print("✅ ROW COUNT MATCHES")

        else:

            print(
                "⚠️ Row count does not match yet. "
                "We will verify it during the integrity check."
            )

    print(
        f"\nSaved in:\n{output_folder}"
    )

    print("-" * 75)


# ============================================================
# DATASET #1
# ============================================================

extract_in_chunks(
    dataset_name="Dataset #1 — 311 Service Requests",
    url=SERVICE_REQUESTS_URL,
    where=SERVICE_WHERE,
    fields=SERVICE_FIELDS,
    output_folder=SERVICE_FOLDER,
    order_by="created_date ASC, unique_key ASC"
)


# ============================================================
# DATASET #3
# ============================================================

extract_in_chunks(
    dataset_name="Dataset #3 — Resolution Satisfaction",
    url=RESOLUTION_SURVEY_URL,
    where=SURVEY_WHERE,
    fields=SURVEY_FIELDS,
    output_folder=SURVEY_FOLDER,
    order_by="year ASC, month ASC, unique_key ASC"
)


# ============================================================
# FINISH
# ============================================================

print("\n" + "=" * 75)
print("🎉 CIVICPULSE FINAL EXTRACTION FINISHED")
print("=" * 75)

print("\nDataset #1:")
print(SERVICE_FOLDER)

print("\nDataset #3:")
print(SURVEY_FOLDER)

print(
    "\nIf internet or power stops, simply run:"
)

print(
    "py extract_final_scope.py"
)

print(
    "\nCompleted part files will automatically be skipped."
)