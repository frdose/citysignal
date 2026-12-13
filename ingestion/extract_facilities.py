import os
from pathlib import Path

import pandas as pd
from sodapy import Socrata
from dotenv import load_dotenv


load_dotenv()

DOMAIN = "data.cityofnewyork.us"
DATASET_ID = "ji82-xba5"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

if not APP_TOKEN:
    raise ValueError(
        "NYC_APP_TOKEN was not found in the .env file."
    )


OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\raw\facilities"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_FILE = (
    OUTPUT_FOLDER
    / "facilities_database.csv"
)

PAGE_SIZE = 10000


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL FACILITIES FULL EXTRACTION"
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
            limit=PAGE_SIZE,
            offset=offset,
            order="uid ASC",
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
            "No Facilities rows were downloaded."
        )

    df = pd.concat(
        all_frames,
        ignore_index=True,
    )

    downloaded_rows = len(df)

    unique_uid = (
        df["uid"]
        .nunique(dropna=True)
    )

    duplicate_uid = int(
        df["uid"]
        .duplicated()
        .sum()
    )

    print()
    print(
        "Rows downloaded:",
        downloaded_rows,
    )

    print(
        "Columns:",
        len(df.columns),
    )

    print(
        "Unique UID values:",
        unique_uid,
    )

    print(
        "Duplicate UID rows:",
        duplicate_uid,
    )

    print(
        "Row count match:",
        downloaded_rows == expected_rows,
    )

    if downloaded_rows != expected_rows:
        raise AssertionError(
            "Downloaded row count does not match API count."
        )

    if unique_uid != expected_rows:
        raise AssertionError(
            "UID uniqueness check failed."
        )

    if duplicate_uid != 0:
        raise AssertionError(
            "Duplicate UID values were found."
        )

    temp_file = OUTPUT_FILE.with_suffix(
        ".tmp"
    )

    df.to_csv(
        temp_file,
        index=False,
        encoding="utf-8",
    )

    temp_file.replace(
        OUTPUT_FILE
    )

    print()
    print(
        "Raw file:",
        OUTPUT_FILE,
    )

    print()
    print("=" * 70)
    print(
        "FACILITIES FULL EXTRACTION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()