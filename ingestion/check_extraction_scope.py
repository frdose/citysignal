import os
from sodapy import Socrata
from dotenv import load_dotenv

load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "erm2-nwe9"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN,
    timeout=120
)

years = [2024, 2025, 2026]

# Main agencies with meaningful request volumes
agencies = [
    "NYPD",
    "HPD",
    "DSNY",
    "DOT",
    "DEP",
    "DPR",
    "DOB",
    "DOHMH",
    "DHS",
    "TLC",
    "EDC",
    "DCWP"
]

print("\n===== TOP COMPLAINT TYPES BY AGENCY AND YEAR =====")

for year in years:

    start_date = f"{year}-01-01T00:00:00"
    end_date = f"{year + 1}-01-01T00:00:00"

    print(f"\n\n========== {year} ==========")

    for agency in agencies:

        print(f"\n----- {agency} -----")

        try:

            results = client.get(
                DATASET_ID,
                select="complaint_type, count(*) as total",
                where=(
                    f"created_date >= '{start_date}' "
                    f"AND created_date < '{end_date}' "
                    f"AND agency = '{agency}'"
                ),
                group="complaint_type",
                order="total DESC",
                limit=10
            )

            if len(results) == 0:
                print("No records found.")
                continue

            for row in results:

                complaint = row.get(
                    "complaint_type",
                    "Unknown"
                )

                total = row.get(
                    "total",
                    "0"
                )

                print(
                    f"{complaint}: {total}"
                )

        except Exception as e:

            print(
                f"Could not retrieve {agency}: {e}"
            )

print("\n===== COMPLAINT TYPE CHECK COMPLETE =====")