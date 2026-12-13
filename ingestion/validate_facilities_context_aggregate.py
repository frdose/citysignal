from pathlib import Path

import pandas as pd


CONTEXT_FILE = Path(
    r"D:\CitySignal_Data\processed\facilities"
    r"\facilities_core_agency_borough_context.csv"
)

EXPECTED_ROWS = 20
EXPECTED_FACILITIES = 4300

EXPECTED_AGENCIES = {
    "DPR",
    "DSNY",
    "DOT",
    "NYPD",
}

EXPECTED_BOROUGHS = {
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
}


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL FACILITIES "
        "CONTEXT AGGREGATE VALIDATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        CONTEXT_FILE,
        low_memory=False,
    )

    print()
    print(
        "Aggregate rows:",
        len(df),
    )

    # --------------------------------------------------------
    # 1. Expected row count
    # --------------------------------------------------------

    row_count_match = (
        len(df) == EXPECTED_ROWS
    )

    print(
        "Expected row count match:",
        row_count_match,
    )

    # --------------------------------------------------------
    # 2. Facility count represented
    # --------------------------------------------------------

    represented_facilities = int(
        df["facility_count"].sum()
    )

    print()
    print(
        "Facilities represented:",
        represented_facilities,
    )

    print(
        "Expected facilities:",
        EXPECTED_FACILITIES,
    )

    facility_count_match = (
        represented_facilities
        == EXPECTED_FACILITIES
    )

    print(
        "Facility count match:",
        facility_count_match,
    )

    # --------------------------------------------------------
    # 3. Duplicate agency-borough groups
    # --------------------------------------------------------

    duplicate_groups = int(
        df.duplicated(
            subset=[
                "citysignal_agency",
                "borough_analysis",
            ]
        ).sum()
    )

    print()
    print(
        "Duplicate agency-borough groups:",
        duplicate_groups,
    )

    # --------------------------------------------------------
    # 4. Agency validation
    # --------------------------------------------------------

    actual_agencies = set(
        df["citysignal_agency"]
        .dropna()
        .unique()
    )

    unexpected_agencies = (
        actual_agencies
        - EXPECTED_AGENCIES
    )

    missing_agencies = (
        EXPECTED_AGENCIES
        - actual_agencies
    )

    print()
    print(
        "Unexpected agencies:",
        unexpected_agencies,
    )

    print(
        "Missing agencies:",
        missing_agencies,
    )

    # --------------------------------------------------------
    # 5. Borough validation
    # --------------------------------------------------------

    actual_boroughs = set(
        df["borough_analysis"]
        .dropna()
        .unique()
    )

    unexpected_boroughs = (
        actual_boroughs
        - EXPECTED_BOROUGHS
    )

    missing_boroughs = (
        EXPECTED_BOROUGHS
        - actual_boroughs
    )

    print()
    print(
        "Unexpected boroughs:",
        unexpected_boroughs,
    )

    print(
        "Missing boroughs:",
        missing_boroughs,
    )

    # --------------------------------------------------------
    # 6. Each agency should have all 5 boroughs
    # --------------------------------------------------------

    print()
    print(
        "--- BOROUGH COVERAGE BY AGENCY ---"
    )

    borough_counts = (
        df.groupby(
            "citysignal_agency"
        )["borough_analysis"]
        .nunique()
    )

    print(
        borough_counts
    )

    invalid_borough_coverage = int(
        (
            borough_counts != 5
        ).sum()
    )

    # --------------------------------------------------------
    # 7. Internal count checks
    # --------------------------------------------------------

    valid_geo_too_large = int(
        (
            df["valid_geo_facilities"]
            > df["facility_count"]
        ).sum()
    )

    usable_capacity_too_large = int(
        (
            df["usable_capacity_facilities"]
            > df["facility_count"]
        ).sum()
    )

    name_count_too_large = int(
        (
            df["facilities_with_name"]
            > df["facility_count"]
        ).sum()
    )

    address_count_too_large = int(
        (
            df["facilities_with_address"]
            > df["facility_count"]
        ).sum()
    )

    print()
    print(
        "Valid geo count > facility count:",
        valid_geo_too_large,
    )

    print(
        "Usable capacity count > facility count:",
        usable_capacity_too_large,
    )

    print(
        "Name count > facility count:",
        name_count_too_large,
    )

    print(
        "Address count > facility count:",
        address_count_too_large,
    )

    # --------------------------------------------------------
    # 8. Rate validation
    # --------------------------------------------------------

    invalid_geo_rates = int(
        (
            ~df["valid_geo_rate_pct"]
            .between(
                0,
                100,
            )
        ).sum()
    )

    invalid_capacity_rates = int(
        (
            ~df["usable_capacity_rate_pct"]
            .between(
                0,
                100,
            )
        ).sum()
    )

    print()
    print(
        "Invalid valid-geo rates:",
        invalid_geo_rates,
    )

    print(
        "Invalid usable-capacity rates:",
        invalid_capacity_rates,
    )

    print()
    print(
        "Total usable capacity facilities:",
        int(
            df[
                "usable_capacity_facilities"
            ].sum()
        ),
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert facility_count_match
    assert duplicate_groups == 0

    assert len(
        unexpected_agencies
    ) == 0

    assert len(
        missing_agencies
    ) == 0

    assert len(
        unexpected_boroughs
    ) == 0

    assert len(
        missing_boroughs
    ) == 0

    assert invalid_borough_coverage == 0

    assert valid_geo_too_large == 0
    assert usable_capacity_too_large == 0
    assert name_count_too_large == 0
    assert address_count_too_large == 0

    assert invalid_geo_rates == 0
    assert invalid_capacity_rates == 0

    # Confirm capacity is unavailable
    # for the core agency context.
    assert (
        df[
            "usable_capacity_facilities"
        ].sum()
        == 0
    )

    print()
    print("=" * 70)
    print(
        "FACILITIES CONTEXT "
        "AGGREGATE VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()