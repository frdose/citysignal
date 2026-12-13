from pathlib import Path

import pandas as pd


INPUT_FILE = Path(
    r"D:\CitySignal_Data\processed\facilities"
    r"\facilities_processed.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\processed\facilities"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL FACILITIES "
        "CONTEXT AGGREGATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        INPUT_FILE,
        low_memory=False,
    )

    print()
    print(
        "Input facilities:",
        len(df),
    )

    # --------------------------------------------------------
    # Core CitySignal agencies only
    # --------------------------------------------------------

    core = df[
        df["is_citysignal_core_agency"] == 1
    ].copy()

    print(
        "Core-agency facilities:",
        len(core),
    )

    # --------------------------------------------------------
    # 1. Agency + Borough context table
    # --------------------------------------------------------

    agency_borough = (
        core.groupby(
            [
                "citysignal_agency",
                "borough_analysis",
            ],
            dropna=False,
        )
        .agg(
            facility_count=(
                "uid",
                "count",
            ),
            valid_geo_facilities=(
                "has_valid_geo",
                "sum",
            ),
            usable_capacity_facilities=(
                "has_usable_capacity",
                "sum",
            ),
            facilities_with_name=(
                "has_facility_name",
                "sum",
            ),
            facilities_with_address=(
                "has_address",
                "sum",
            ),
        )
        .reset_index()
    )

    agency_borough[
        "valid_geo_rate_pct"
    ] = (
        agency_borough[
            "valid_geo_facilities"
        ]
        / agency_borough[
            "facility_count"
        ]
        * 100
    ).round(2)

    agency_borough[
        "usable_capacity_rate_pct"
    ] = (
        agency_borough[
            "usable_capacity_facilities"
        ]
        / agency_borough[
            "facility_count"
        ]
        * 100
    ).round(2)

    context_file = (
        OUTPUT_FOLDER
        / "facilities_core_agency_borough_context.csv"
    )

    agency_borough.to_csv(
        context_file,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # 2. Capacity table by unit/type
    # --------------------------------------------------------

    usable_capacity = core[
        core["has_usable_capacity"] == 1
    ].copy()

    capacity_by_type = (
        usable_capacity.groupby(
            [
                "citysignal_agency",
                "borough_analysis",
                "captype",
            ],
            dropna=False,
        )
        .agg(
            facilities_with_capacity=(
                "uid",
                "count",
            ),
            total_capacity=(
                "capacity_analysis",
                "sum",
            ),
            avg_capacity=(
                "capacity_analysis",
                "mean",
            ),
        )
        .reset_index()
    )

    capacity_by_type[
        "avg_capacity"
    ] = (
        capacity_by_type[
            "avg_capacity"
        ]
        .round(2)
    )

    capacity_file = (
        OUTPUT_FOLDER
        / "facilities_capacity_by_type.csv"
    )

    capacity_by_type.to_csv(
        capacity_file,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Results
    # --------------------------------------------------------

    print()
    print(
        "Agency-borough aggregate rows:",
        len(agency_borough),
    )

    print(
        "Facilities represented:",
        int(
            agency_borough[
                "facility_count"
            ].sum()
        ),
    )

    print()
    print(
        "Capacity-by-type rows:",
        len(capacity_by_type),
    )

    print(
        "Usable-capacity facilities represented:",
        int(
            capacity_by_type[
                "facilities_with_capacity"
            ].sum()
        ),
    )

    print()
    print(
        "Context file:",
        context_file,
    )

    print(
        "Capacity file:",
        capacity_file,
    )

    print()
    print("=" * 70)
    print(
        "FACILITIES CONTEXT "
        "AGGREGATION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()