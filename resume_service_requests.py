import os
import glob
import time
import requests
import pandas as pd
from dotenv import load_dotenv


# ============================================================
# SETTINGS
# ============================================================

load_dotenv()

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

if not APP_TOKEN:
    raise ValueError("NYC_APP_TOKEN was not found in .env")

URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"

HEADERS = {
    "X-App-Token": APP_TOKEN
}

OUTPUT_FOLDER = r"D:\CitySignal_Data\raw\service_requests_2024_2026"

os.makedirs(OUTPUT_FOLDER, exist_ok=True)

PAGE_SIZE = 25000
MAX_RETRIES = 6


# ============================================================
# FINAL 2024–2026 SCOPE
# ============================================================

BASE_WHERE = """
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

FIELDS = [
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


# ============================================================
# RETRY FUNCTION
# ============================================================

def request_with_retry(params):

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            response = requests.get(
                URL,
                headers=HEADERS,
                params=params,
                timeout=(30, 300)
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
# FIND EXISTING DATA
# ============================================================

part_files = sorted(
    glob.glob(
        os.path.join(
            OUTPUT_FOLDER,
            "part_*.csv"
        )
    )
)

total_saved = 0
last_created_date = None
last_unique_key = None

print("=" * 75)
print("CIVICPULSE — RESUME SERVICE REQUEST EXTRACTION")
print("=" * 75)

if part_files:

    print(
        f"\nFound {len(part_files)} completed part files."
    )

    # Count actual rows safely
    for file_path in part_files:

        temp = pd.read_csv(
            file_path,
            usecols=[
                "unique_key",
                "created_date"
            ],
            dtype=str
        )

        total_saved += len(temp)

    # Read last completed part
    last_file = part_files[-1]

    last_part = pd.read_csv(
        last_file,
        usecols=[
            "unique_key",
            "created_date"
        ],
        dtype=str
    )

    last_row = last_part.iloc[-1]

    last_created_date = last_row["created_date"]
    last_unique_key = last_row["unique_key"]

    print(
        f"Existing rows: {total_saved:,}"
    )

    print(
        f"Last completed file: "
        f"{os.path.basename(last_file)}"
    )

    print(
        f"Resume after Created Date: "
        f"{last_created_date}"
    )

    print(
        f"Resume after Unique Key: "
        f"{last_unique_key}"
    )

else:

    print("\nNo existing parts found.")
    print("Starting from the beginning.")


# ============================================================
# KEYSET PAGINATION
# ============================================================

while True:

    where = BASE_WHERE

    if (
        last_created_date is not None
        and last_unique_key is not None
    ):

        safe_date = (
            str(last_created_date)
            .replace("'", "''")
        )

        safe_key = (
            str(last_unique_key)
            .replace("'", "''")
        )

        where += f"""
        AND (
            created_date > '{safe_date}'
            OR (
                created_date = '{safe_date}'
                AND unique_key > '{safe_key}'
            )
        )
        """

    print(
        f"\nRequesting next {PAGE_SIZE:,} rows..."
    )

    params = {
        "$select": ",".join(FIELDS),
        "$where": where,
        "$limit": PAGE_SIZE,
        "$order": "created_date ASC, unique_key ASC"
    }

    response = request_with_retry(
        params
    )

    if response is None:

        print(
            "\n❌ Could not download this batch."
        )

        print(
            "Everything already downloaded is safe."
        )

        print(
            "Run this same script again later to continue."
        )

        break

    data = response.json()

    if not data:

        print("\nNo more rows returned.")
        print("Dataset #1 extraction is complete.")
        break

    df = pd.DataFrame(data)

    batch_size = len(df)

    filename = (
        f"part_{total_saved:09d}.csv"
    )

    final_path = os.path.join(
        OUTPUT_FOLDER,
        filename
    )

    temp_path = final_path + ".tmp"

    try:

        df.to_csv(
            temp_path,
            index=False,
            encoding="utf-8"
        )

        os.replace(
            temp_path,
            final_path
        )

    except OSError as error:

        print("\n❌ Saving error:")
        print(error)

        print(
            "Previously saved files are still safe."
        )

        break

    total_saved += batch_size

    last_row = df.iloc[-1]

    last_created_date = (
        last_row["created_date"]
    )

    last_unique_key = (
        str(last_row["unique_key"])
    )

    print(
        f"✅ Saved {batch_size:,} rows"
    )

    print(
        f"File: {filename}"
    )

    print(
        f"Total locally saved: "
        f"{total_saved:,}"
    )

    print(
        f"New cursor: "
        f"{last_created_date} | "
        f"{last_unique_key}"
    )

    if batch_size < PAGE_SIZE:

        print(
            "\nFinal partial batch received."
        )

        print(
            "Dataset #1 extraction is complete."
        )

        break


print("\n" + "=" * 75)
print("SERVICE REQUEST EXTRACTION SESSION FINISHED")
print("=" * 75)

print(
    f"Rows currently available locally: "
    f"{total_saved:,}"
)

print(
    f"Folder:\n{OUTPUT_FOLDER}"
)