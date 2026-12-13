import os
import requests
from dotenv import load_dotenv

load_dotenv()

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

headers = {
    "X-App-Token": APP_TOKEN
}

DATASETS = {
    "DATASET #1 — 311 Service Requests": "erm2-nwe9",
    "DATASET #3 — Resolution Satisfaction Survey": "5ijn-vbdv"
}

print("=" * 70)
print("CHECKING OFFICIAL DATASET SCHEMA / ALL AVAILABLE FIELDS")
print("=" * 70)

for dataset_name, dataset_id in DATASETS.items():

    print(f"\n{dataset_name}")
    print("-" * 70)

    metadata_url = f"https://data.cityofnewyork.us/api/views/{dataset_id}"

    response = requests.get(
        metadata_url,
        headers=headers
    )

    print("Status:", response.status_code)

    if response.status_code == 200:

        metadata = response.json()

        columns = metadata.get("columns", [])

        for col in columns:
            print(
                f"{col.get('fieldName')} | "
                f"{col.get('name')} | "
                f"{col.get('dataTypeName')}"
            )

        print("\nTotal columns:", len(columns))

    else:
        print(response.text)