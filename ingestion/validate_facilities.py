from pathlib import Path

import pandas as pd


PROCESSED_FILE = Path(
    r"D:\CitySignal_Data\processed\facilities"
    r"\facilities_processed.csv"
)

EXPECTED_ROWS = 34446
EXPECTED_VALID_GEO = 33767
EXPECTED_INVALID_GEO = 679
EXPECTED_UNKNOWN_BOROUGH = 133
EXPECTED_USABLE_CAPACITY = 1907
EXPECTED_CORE_FACILITIES = 4300

VALID_BOROUGHS = {
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
    "UNKNOWN",
}

VALID_CITYSIGNAL_AGENCIES = {
    "DPR",
    "DSNY",
    "DOT",
    "NYPD",
}


def main():

    print()
    print("=" * 70)
    print("CITYSIGNAL FACILITIES FINAL VALIDATION")
    print("=" * 70)

    df = pd.read_csv(
        PROCESSED_FILE,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # 1. Row count / UID integrity
    # --------------------------------------------------------

    row_count_match = (
        len(df) == EXPECTED_ROWS
    )

    duplicate_uid = int(
        df["uid"]
        .duplicated()
        .sum()
    )

    exact_duplicates = int(
        df.duplicated()
        .sum()
    )

    print()
    print(
        "Expected row count match:",
        row_count_match,
    )

    print(
        "Duplicate UID rows:",
        duplicate_uid,
    )

    print(
        "Exact duplicate rows:",
        exact_duplicates,
    )

    # --------------------------------------------------------
    # 2. Borough validation
    # --------------------------------------------------------

    unexpected_boroughs = set(
        df["borough_analysis"]
        .dropna()
        .unique()
    ) - VALID_BOROUGHS

    unknown_boroughs = int(
        df["is_unknown_borough"]
        .sum()
    )

    print()
    print(
        "Unexpected borough values:",
        unexpected_boroughs,
    )

    print(
        "Unknown borough rows:",
        unknown_boroughs,
    )

    # --------------------------------------------------------
    # 3. Geographic validation
    # --------------------------------------------------------

    valid_geo_rows = int(
        df["has_valid_geo"]
        .sum()
    )

    invalid_geo_rows = (
        len(df)
        - valid_geo_rows
    )

    analysis_lat_missing = int(
        df["latitude_analysis"]
        .isna()
        .sum()
    )

    analysis_lon_missing = int(
        df["longitude_analysis"]
        .isna()
        .sum()
    )

    valid_geo = df[
        df["has_valid_geo"] == 1
    ]

    invalid_analysis_geo = int(
        (
            ~valid_geo[
                "latitude_analysis"
            ].between(
                40.4,
                41.0,
            )
            |
            ~valid_geo[
                "longitude_analysis"
            ].between(
                -74.3,
                -73.6,
            )
        ).sum()
    )

    print()
    print(
        "Valid geographic rows:",
        valid_geo_rows,
    )

    print(
        "Invalid geographic rows:",
        invalid_geo_rows,
    )

    print(
        "Missing analysis latitude:",
        analysis_lat_missing,
    )

    print(
        "Missing analysis longitude:",
        analysis_lon_missing,
    )

    print(
        "Invalid coordinates among valid geo rows:",
        invalid_analysis_geo,
    )

    # --------------------------------------------------------
    # 4. Capacity validation
    # --------------------------------------------------------

    usable_capacity_rows = int(
        df["has_usable_capacity"]
        .sum()
    )

    capacity_analysis_present = int(
        df["capacity_analysis"]
        .notna()
        .sum()
    )

    invalid_analysis_capacity = int(
        (
            df["capacity_analysis"]
            .notna()
            & (
                df["capacity_analysis"]
                <= 0
            )
        ).sum()
    )

    usable = df[
        df["has_usable_capacity"] == 1
    ]

    usable_missing_captype = int(
        usable["captype"]
        .fillna("")
        .astype(str)
        .str.strip()
        .eq("")
        .sum()
    )

    print()
    print(
        "Usable capacity rows:",
        usable_capacity_rows,
    )

    print(
        "capacity_analysis present:",
        capacity_analysis_present,
    )

    print(
        "Invalid capacity_analysis values:",
        invalid_analysis_capacity,
    )

    print(
        "Usable capacity missing captype:",
        usable_missing_captype,
    )

    # --------------------------------------------------------
    # 5. Core agency validation
    # --------------------------------------------------------

    core_rows = int(
        df["is_citysignal_core_agency"]
        .sum()
    )

    unexpected_core_agencies = set(
        df["citysignal_agency"]
        .dropna()
        .unique()
    ) - VALID_CITYSIGNAL_AGENCIES

    print()
    print(
        "Core-agency facilities:",
        core_rows,
    )

    print(
        "Unexpected CitySignal agencies:",
        unexpected_core_agencies,
    )

    print()
    print(
        "Core agency distribution:"
    )

    print(
        df["citysignal_agency"]
        .dropna()
        .value_counts()
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert duplicate_uid == 0
    assert exact_duplicates == 0

    assert len(
        unexpected_boroughs
    ) == 0

    assert (
        unknown_boroughs
        == EXPECTED_UNKNOWN_BOROUGH
    )

    assert (
        valid_geo_rows
        == EXPECTED_VALID_GEO
    )

    assert (
        invalid_geo_rows
        == EXPECTED_INVALID_GEO
    )

    assert (
        analysis_lat_missing
        == EXPECTED_INVALID_GEO
    )

    assert (
        analysis_lon_missing
        == EXPECTED_INVALID_GEO
    )

    assert invalid_analysis_geo == 0

    assert (
        usable_capacity_rows
        == EXPECTED_USABLE_CAPACITY
    )

    assert (
        capacity_analysis_present
        == EXPECTED_USABLE_CAPACITY
    )

    assert invalid_analysis_capacity == 0
    assert usable_missing_captype == 0

    assert (
        core_rows
        == EXPECTED_CORE_FACILITIES
    )

    assert len(
        unexpected_core_agencies
    ) == 0

    print()
    print("=" * 70)
    print(
        "FACILITIES FINAL VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()