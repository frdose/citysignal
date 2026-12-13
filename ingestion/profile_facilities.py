from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\facilities"
    r"\facilities_database.csv"
)


def main():

    print()
    print("=" * 70)
    print("CITYSIGNAL FACILITIES FULL PROFILING")
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # Exact duplicates / UID
    # --------------------------------------------------------

    print()
    print("--- DUPLICATE CHECK ---")

    print(
        "Exact duplicate rows:",
        int(df.duplicated().sum()),
    )

    print(
        "Duplicate UID rows:",
        int(df["uid"].duplicated().sum()),
    )

    print(
        "Unique UID values:",
        df["uid"].nunique(),
    )

    # --------------------------------------------------------
    # Missing / blank values
    # --------------------------------------------------------

    print()
    print("--- MISSING / BLANK VALUES ---")

    missing_results = []

    for column in df.columns:

        blank_count = int(
            df[column]
            .astype(str)
            .str.strip()
            .eq("")
            .sum()
        )

        percentage = (
            blank_count
            / len(df)
            * 100
        )

        missing_results.append(
            (
                column,
                blank_count,
                percentage,
            )
        )

    missing_results.sort(
        key=lambda x: x[1],
        reverse=True,
    )

    for column, count, percentage in missing_results:

        print(
            f"{column}: "
            f"{count:,} "
            f"({percentage:.2f}%)"
        )

    # --------------------------------------------------------
    # Boroughs
    # --------------------------------------------------------

    print()
    print("--- BOROUGH DISTRIBUTION ---")

    print(
        df["boro"]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------------
    # Facility groups
    # --------------------------------------------------------

    print()
    print("--- TOP FACILITY GROUPS ---")

    print(
        df["facgroup"]
        .replace("", "Unknown")
        .value_counts()
        .head(30)
    )

    # --------------------------------------------------------
    # Facility types
    # --------------------------------------------------------

    print()
    print("--- TOP FACILITY TYPES ---")

    print(
        df["factype"]
        .replace("", "Unknown")
        .value_counts()
        .head(30)
    )

    # --------------------------------------------------------
    # Oversight agencies
    # --------------------------------------------------------

    print()
    print("--- TOP OVERSIGHT AGENCIES ---")

    print(
        df["overabbrev"]
        .replace("", "Unknown")
        .value_counts()
        .head(40)
    )

    # --------------------------------------------------------
    # Capacity
    # --------------------------------------------------------

    print()
    print("--- CAPACITY CHECK ---")

    capacity = pd.to_numeric(
        df["capacity"],
        errors="coerce",
    )

    print(
        "Non-numeric capacity rows:",
        int(capacity.isna().sum()),
    )

    print(
        "Capacity = 0:",
        int((capacity == 0).sum()),
    )

    print(
        "Capacity > 0:",
        int((capacity > 0).sum()),
    )

    print(
        "Capacity < 0:",
        int((capacity < 0).sum()),
    )

    print(
        "Minimum capacity:",
        capacity.min(),
    )

    print(
        "Maximum capacity:",
        capacity.max(),
    )

    print()
    print("Capacity types:")

    print(
        df["captype"]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------------
    # Geographic validity
    # --------------------------------------------------------

    print()
    print("--- GEOGRAPHIC CHECK ---")

    latitude = pd.to_numeric(
        df["latitude"],
        errors="coerce",
    )

    longitude = pd.to_numeric(
        df["longitude"],
        errors="coerce",
    )

    print(
        "Invalid latitude rows:",
        int(latitude.isna().sum()),
    )

    print(
        "Invalid longitude rows:",
        int(longitude.isna().sum()),
    )

    invalid_lat_range = int(
        (
            latitude.notna()
            & ~latitude.between(
                -90,
                90,
            )
        ).sum()
    )

    invalid_lon_range = int(
        (
            longitude.notna()
            & ~longitude.between(
                -180,
                180,
            )
        ).sum()
    )

    print(
        "Latitude outside valid range:",
        invalid_lat_range,
    )

    print(
        "Longitude outside valid range:",
        invalid_lon_range,
    )

    print(
        "Latitude min/max:",
        latitude.min(),
        "/",
        latitude.max(),
    )

    print(
        "Longitude min/max:",
        longitude.min(),
        "/",
        longitude.max(),
    )

    # --------------------------------------------------------
    # Core CitySignal oversight agencies
    # --------------------------------------------------------

    print()
    print("--- CITYSIGNAL CORE AGENCY FACILITIES ---")

    core_agencies = {
        "NYCDPR",
        "NYCDSNY",
        "NYCDOT",
        "NYPD",
    }

    core = df[
        df["overabbrev"].isin(
            core_agencies
        )
    ]

    print(
        core["overabbrev"]
        .value_counts()
    )

    print(
        "Total core-agency facilities:",
        len(core),
    )

    print()
    print("=" * 70)
    print("FACILITIES FULL PROFILING COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()