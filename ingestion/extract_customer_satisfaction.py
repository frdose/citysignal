import os
from pathlib import Path

import pandas as pd
from sodapy import Socrata
from dotenv import load_dotenv


load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "kizp-4dfk"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

if not APP_TOKEN:
    raise ValueError(
        "NYC_APP_TOKEN was not found in the .env file."
    )


OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\raw\customer_satisfaction"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_FILE = (
    OUTPUT_FOLDER
    / "customer_satisfaction_2020_2025.csv"
)

PAGE_SIZE = 10000


FIELDS = [
    "year",
    "campaign",
    "channel",
    "survey_type",
    "start_time",
    "completion_time",
    "survey_language",
    "overall_satisfaction",
    "wait_time",
    "agent_customer_service",
    "agent_job_knowledge",
    "answer_satisfaction",
    "nps",
]


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION EXTRACTION"
    )
    print("=" * 70)

    client = Socrata(
        DOMAIN,
        APP_TOKEN,
        timeout=120,
    )

    count_result = client.get(
        DATASET_ID,
        select="count(*) as total",
    )

    expected_rows = int(
        count_result[0]["total"]
    )

    print()
    print(
        "Expected rows from API:",
        expected_rows,
    )

    all_frames = []

    offset = 0

    while True:

        print()
        print(
            f"Fetching offset {offset}..."
        )

        results = client.get(
            DATASET_ID,
            select=",".join(FIELDS),
            limit=PAGE_SIZE,
            offset=offset,
            order="year ASC",
        )

        if not results:
            break

        batch = pd.DataFrame.from_records(
            results
        )

        print(
            "Rows fetched:",
            len(batch),
        )

        all_frames.append(batch)

        if len(batch) < PAGE_SIZE:
            break

        offset += PAGE_SIZE

    if not all_frames:
        raise RuntimeError(
            "No Customer Satisfaction rows were downloaded."
        )

    df = pd.concat(
        all_frames,
        ignore_index=True,
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8",
    )

    print()
    print(
        "Rows downloaded:",
        len(df),
    )

    print(
        "Columns:",
        len(df.columns),
    )

    print(
        "Row count match:",
        len(df) == expected_rows,
    )

    print()
    print(
        "Raw file:",
        OUTPUT_FILE,
    )

    if len(df) != expected_rows:
        raise AssertionError(
            "Downloaded row count does not match API count."
        )

    print()
    print("=" * 70)
    print(
        "CUSTOMER SATISFACTION EXTRACTION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()