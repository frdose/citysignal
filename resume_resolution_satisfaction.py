import os
import glob
import time
import requests
import pandas as pd
from dotenv import load_dotenv


# ============================================================
# CIVICPULSE AI
# DATASET #3 — RESOLUTION SATISFACTION
# 2024–2026
# D Drive + Retry + Resume + Keyset Pagination
# ============================================================

load_dotenv()

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

if not APP_TOKEN:
    raise ValueError("NYC_APP_TOKEN was not found in the .env file.")


# ============================================================
# API SETTINGS
# ============================================================

URL = "https://data.cityofnewyork.us/resource/5ijn-vbdv.json"

HEADERS = {
    "X-App-Token": APP_TOKEN
}

PAGE_SIZE = 25000
MAX_RETRIES = 6


# ============================================================
# SAVE LOCATION — D DRIVE
# ============================================================

OUTPUT_FOLDER = (
    r"D:\CitySignal_Data\raw\resolution_satisfaction_2024_2026"
)

os.makedirs(
    OUTPUT_FOLDER,
    exist_ok=True
)


# ============================================================
# FINAL PROJECT SCOPE
# ============================================================

BASE_WHERE = """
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

FIELDS = [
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
# API REQUEST WITH AUTOMATIC RETRY
# ============================================================

def request_with_retry(params):

    for attempt in range(
        1,
        MAX_RETRIES + 1
    ):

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
                f"⚠️ API status "
                f"{response.status_code} "
                f"(attempt "
                f"{attempt}/{MAX_RETRIES})"
            )

        except requests.RequestException as error:

            print(
                f"⚠️ Network problem "
                f"(attempt "
                f"{attempt}/{MAX_RETRIES})"
            )

            print(error)

        if attempt < MAX_RETRIES:

            wait_seconds = min(
                2 ** attempt,
                30
            )

            print(
                f"Waiting "
                f"{wait_seconds} seconds "
                f"before retry..."
            )

            time.sleep(
                wait_seconds
            )

    return None


# ============================================================
# GET EXPECTED ROW COUNT FROM API
# ============================================================

def get_total_count():

    response = request_with_retry(
        {
            "$select": "count(*) as total",
            "$where": BASE_WHERE
        }
    )

    if response is None:
        return None

    return int(
        response.json()[0]["total"]
    )


# ============================================================
# FIND EXISTING PART FILES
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

last_year = None
last_month = None
last_unique_key = None


print("=" * 75)
print(
    "CIVICPULSE — "
    "RESOLUTION SATISFACTION EXTRACTION"
)
print("=" * 75)


# ============================================================
# EXPECTED TOTAL
# ============================================================

expected_total = get_total_count()

if expected_total is not None:

    print(
        f"\nExpected rows from API: "
        f"{expected_total:,}"
    )


# ============================================================
# RESUME FROM EXISTING FILES
# ============================================================

if part_files:

    print(
        f"\nFound "
        f"{len(part_files)} "
        f"completed part files."
    )

    # Count rows already saved
    for file_path in part_files:

        temp = pd.read_csv(
            file_path,
            usecols=[
                "unique_key",
                "year",
                "month"
            ],
            dtype=str
        )

        total_saved += len(temp)

    # Read the final completed part
    last_file = part_files[-1]

    last_part = pd.read_csv(
        last_file,
        usecols=[
            "unique_key",
            "year",
            "month"
        ],
        dtype=str
    )

    last_row = last_part.iloc[-1]

    last_year = int(
        float(
            last_row["year"]
        )
    )

    last_month = int(
        float(
            last_row["month"]
        )
    )

    last_unique_key = str(
        last_row["unique_key"]
    )

    print(
        f"Existing rows: "
        f"{total_saved:,}"
    )

    print(
        f"Last completed file: "
        f"{os.path.basename(last_file)}"
    )

    print(
        f"Resume after Year: "
        f"{last_year}"
    )

    print(
        f"Resume after Month: "
        f"{last_month}"
    )

    print(
        f"Resume after Unique Key: "
        f"{last_unique_key}"
    )

else:

    print(
        "\nNo existing parts found."
    )

    print(
        "Starting from the beginning."
    )


# ============================================================
# KEYSET PAGINATION
# ============================================================

while True:

    where = BASE_WHERE

    # If data already exists,
    # continue AFTER the last saved row
    if (
        last_year is not None
        and last_month is not None
        and last_unique_key is not None
    ):

        safe_key = (
            str(last_unique_key)
            .replace(
                "'",
                "''"
            )
        )

        where += f"""
        AND (
            year > {last_year}
            OR (
                year = {last_year}
                AND month > {last_month}
            )
            OR (
                year = {last_year}
                AND month = {last_month}
                AND unique_key > '{safe_key}'
            )
        )
        """

    print(
        f"\nRequesting next "
        f"{PAGE_SIZE:,} rows..."
    )

    params = {
        "$select": ",".join(FIELDS),
        "$where": where,
        "$limit": PAGE_SIZE,
        "$order": (
            "year ASC, "
            "month ASC, "
            "unique_key ASC"
        )
    }

    response = request_with_retry(
        params
    )

    if response is None:

        print(
            "\n❌ Could not download "
            "this batch."
        )

        print(
            "Everything already "
            "downloaded is safe."
        )

        print(
            "Run this same script "
            "again later to continue."
        )

        break


    data = response.json()


    # ========================================================
    # NO MORE ROWS
    # ========================================================

    if not data:

        print(
            "\nNo more rows returned."
        )

        print(
            "Dataset #3 extraction "
            "is complete."
        )

        break


    df = pd.DataFrame(
        data
    )

    batch_size = len(df)


    # ========================================================
    # FILE NAME
    # ========================================================

    filename = (
        f"part_"
        f"{total_saved:09d}.csv"
    )

    final_path = os.path.join(
        OUTPUT_FOLDER,
        filename
    )

    temp_path = (
        final_path + ".tmp"
    )


    # ========================================================
    # REMOVE INCOMPLETE TEMP FILE
    # ========================================================

    if os.path.exists(
        temp_path
    ):
        os.remove(
            temp_path
        )


    # ========================================================
    # SAVE SAFELY
    # ========================================================

    try:

        df.to_csv(
            temp_path,
            index=False,
            encoding="utf-8"
        )

        # Rename only after
        # the file is fully saved
        os.replace(
            temp_path,
            final_path
        )

    except OSError as error:

        print(
            "\n❌ Saving error:"
        )

        print(error)

        print(
            "\nPreviously saved files "
            "are still safe."
        )

        break


    # ========================================================
    # UPDATE CURSOR
    # ========================================================

    total_saved += batch_size

    last_row = df.iloc[-1]

    last_year = int(
        float(
            last_row["year"]
        )
    )

    last_month = int(
        float(
            last_row["month"]
        )
    )

    last_unique_key = str(
        last_row["unique_key"]
    )


    print(
        f"✅ Saved "
        f"{batch_size:,} rows"
    )

    print(
        f"File: "
        f"{filename}"
    )

    print(
        f"Total locally saved: "
        f"{total_saved:,}"
    )

    print(
        f"New cursor: "
        f"{last_year}-"
        f"{last_month} | "
        f"{last_unique_key}"
    )


    # ========================================================
    # FINAL PART
    # ========================================================

    if batch_size < PAGE_SIZE:

        print(
            "\nFinal partial batch received."
        )

        print(
            "Dataset #3 extraction "
            "is complete."
        )

        break


# ============================================================
# FINAL SUMMARY
# ============================================================

print(
    "\n" + "=" * 75
)

print(
    "RESOLUTION SATISFACTION "
    "EXTRACTION FINISHED"
)

print(
    "=" * 75
)

print(
    f"Rows currently "
    f"available locally: "
    f"{total_saved:,}"
)

if expected_total is not None:

    print(
        f"Expected rows from API: "
        f"{expected_total:,}"
    )

    if total_saved == expected_total:

        print(
            "✅ ROW COUNT MATCHES"
        )

    else:

        print(
            "⚠️ Row count does not "
            "match expected total yet."
        )

print(
    f"\nFolder:\n"
    f"{OUTPUT_FOLDER}"
)