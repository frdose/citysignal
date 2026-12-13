from pathlib import Path
import json

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\facilities"
    r"\facilities_database.csv"
)

PROCESSED_FOLDER = Path(
    r"D:\CitySignal_Data\processed\facilities"
)

QUALITY_FOLDER = Path(
    r"D:\CitySignal_Data\quality_reports\facilities"
)

PROCESSED_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

QUALITY_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


CORE_AGENCY_MAP = {
    "NYCDPR": "DPR",
    "NYCDSNY": "DSNY",
    "NYCDOT": "DOT",
    "NYPD": "NYPD",
}


def main():

    print()
    print("=" * 70)
    print("CITYSIGNAL FACILITIES PROCESSING")
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    raw_rows = len(df)

    print()
    print("Raw rows:", raw_rows)

    # --------------------------------------------------------
    # 1. Trim string fields
    # --------------------------------------------------------

    for column in df.columns:

        df[column] = (
            df[column]
            .astype(str)
            .str.strip()
        )

    # --------------------------------------------------------
    # 2. Basic integrity checks
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    duplicate_uid = int(
        df["uid"]
        .duplicated()
        .sum()
    )

    # No automatic row removal.
    # UID is the facility identifier and has already
    # been confirmed unique.

    # --------------------------------------------------------
    # 3. Borough analysis field
    # --------------------------------------------------------

    df["borough_analysis"] = (
        df["boro"]
        .replace("", "Unknown")
        .str.upper()
    )

    df["is_unknown_borough"] = (
        df["borough_analysis"]
        .eq("UNKNOWN")
        .astype(int)
    )

    # --------------------------------------------------------
    # 4. Geographic quality fields
    # --------------------------------------------------------

    latitude_numeric = pd.to_numeric(
        df["latitude"],
        errors="coerce",
    )

    longitude_numeric = pd.to_numeric(
        df["longitude"],
        errors="coerce",
    )

    valid_geo = (
        latitude_numeric.between(
            40.4,
            41.0,
        )
        &
        longitude_numeric.between(
            -74.3,
            -73.6,
        )
    )

    df["has_valid_geo"] = (
        valid_geo.astype(int)
    )

    # Preserve source latitude/longitude.
    # These analysis fields exclude (0,0) placeholders.

    df["latitude_analysis"] = (
        latitude_numeric.where(
            valid_geo,
            pd.NA,
        )
    )

    df["longitude_analysis"] = (
        longitude_numeric.where(
            valid_geo,
            pd.NA,
        )
    )

    # --------------------------------------------------------
    # 5. Capacity analysis
    # --------------------------------------------------------

    capacity_numeric = pd.to_numeric(
        df["capacity"],
        errors="coerce",
    )

    has_captype = (
        df["captype"]
        .ne("")
    )

    usable_capacity = (
        (capacity_numeric > 0)
        & has_captype
    )

    df["capacity_numeric"] = (
        capacity_numeric
    )

    df["has_usable_capacity"] = (
        usable_capacity.astype(int)
    )

    # Only positive capacity with a defined unit/type
    # is treated as analysis-ready capacity.

    df["capacity_analysis"] = (
        capacity_numeric.where(
            usable_capacity,
            pd.NA,
        )
    )

    # --------------------------------------------------------
    # 6. Core CitySignal agency mapping
    # --------------------------------------------------------

    df["citysignal_agency"] = (
        df["overabbrev"]
        .map(CORE_AGENCY_MAP)
    )

    df["is_citysignal_core_agency"] = (
        df["citysignal_agency"]
        .notna()
        .astype(int)
    )

    # --------------------------------------------------------
    # 7. Useful availability flags
    # --------------------------------------------------------

    df["has_facility_name"] = (
        df["facname"]
        .ne("")
        .astype(int)
    )

    df["has_address"] = (
        df["address"]
        .ne("")
        .astype(int)
    )

    # --------------------------------------------------------
    # 8. Quality summary
    # --------------------------------------------------------

    processed_rows = len(df)

    valid_geo_rows = int(
        df["has_valid_geo"].sum()
    )

    invalid_geo_rows = (
        processed_rows
        - valid_geo_rows
    )

    unknown_borough_rows = int(
        df["is_unknown_borough"].sum()
    )

    usable_capacity_rows = int(
        df["has_usable_capacity"].sum()
    )

    core_agency_rows = int(
        df[
            "is_citysignal_core_agency"
        ].sum()
    )

    # --------------------------------------------------------
    # 9. Save processed dataset
    # --------------------------------------------------------

    output_file = (
        PROCESSED_FOLDER
        / "facilities_processed.csv"
    )

    temp_file = output_file.with_suffix(
        ".tmp"
    )

    df.to_csv(
        temp_file,
        index=False,
        encoding="utf-8",
    )

    temp_file.replace(
        output_file
    )

    # --------------------------------------------------------
    # 10. Save quality report
    # --------------------------------------------------------

    report = {
        "raw_rows": raw_rows,
        "processed_rows": processed_rows,
        "exact_duplicate_rows": exact_duplicates,
        "duplicate_uid_rows": duplicate_uid,
        "valid_geo_rows": valid_geo_rows,
        "invalid_geo_rows": invalid_geo_rows,
        "unknown_borough_rows": unknown_borough_rows,
        "usable_capacity_rows": usable_capacity_rows,
        "core_agency_facilities": core_agency_rows,
        "output_file": str(output_file),
    }

    report_file = (
        QUALITY_FOLDER
        / "facilities_processing_report.json"
    )

    with open(
        report_file,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
        )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Processed rows:",
        processed_rows,
    )

    print(
        "Exact duplicate rows:",
        exact_duplicates,
    )

    print(
        "Duplicate UID rows:",
        duplicate_uid,
    )

    print(
        "Valid geographic rows:",
        valid_geo_rows,
    )

    print(
        "Invalid geographic rows:",
        invalid_geo_rows,
    )

    print(
        "Unknown borough rows:",
        unknown_borough_rows,
    )

    print(
        "Usable capacity rows:",
        usable_capacity_rows,
    )

    print(
        "Core-agency facilities:",
        core_agency_rows,
    )

    print()
    print(
        "Processed file:",
        output_file,
    )

    print(
        "Quality report:",
        report_file,
    )

    print()
    print("=" * 70)
    print("FACILITIES PROCESSING COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()