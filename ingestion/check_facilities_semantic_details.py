from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\facilities"
    r"\facilities_database.csv"
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL FACILITIES "
        "DETAILED SEMANTIC CHECK"
    )
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    latitude = pd.to_numeric(
        df["latitude"],
        errors="coerce",
    )

    longitude = pd.to_numeric(
        df["longitude"],
        errors="coerce",
    )

    capacity = pd.to_numeric(
        df["capacity"],
        errors="coerce",
    )

    # --------------------------------------------------
    # 1. Zero coordinates
    # --------------------------------------------------

    print()
    print("--- ZERO COORDINATES ---")

    zero_lat = int(
        (latitude == 0).sum()
    )

    zero_lon = int(
        (longitude == 0).sum()
    )

    zero_pair = int(
        (
            (latitude == 0)
            & (longitude == 0)
        ).sum()
    )

    print(
        "Latitude = 0:",
        zero_lat,
    )

    print(
        "Longitude = 0:",
        zero_lon,
    )

    print(
        "Both latitude and longitude = 0:",
        zero_pair,
    )

    # --------------------------------------------------
    # 2. Plausible NYC coordinate range
    # Approximate QA bounds only
    # --------------------------------------------------

    print()
    print("--- NYC PLAUSIBILITY CHECK ---")

    plausible_nyc = (
        latitude.between(
            40.4,
            41.0,
        )
        & longitude.between(
            -74.3,
            -73.6,
        )
    )

    print(
        "Rows inside approximate NYC bounds:",
        int(plausible_nyc.sum()),
    )

    print(
        "Rows outside approximate NYC bounds:",
        int((~plausible_nyc).sum()),
    )

    # --------------------------------------------------
    # 3. Zero coordinates by borough
    # --------------------------------------------------

    print()
    print("--- ZERO COORDINATES BY BOROUGH ---")

    zero_df = df[
        (latitude == 0)
        | (longitude == 0)
    ].copy()

    print(
        zero_df["boro"]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------
    # 4. Missing borough with coordinate availability
    # --------------------------------------------------

    print()
    print("--- MISSING BOROUGH DETAILS ---")

    missing_borough = df[
        df["boro"]
        .astype(str)
        .str.strip()
        .eq("")
    ].copy()

    print(
        "Missing borough rows:",
        len(missing_borough),
    )

    missing_boro_valid_geo = (
        pd.to_numeric(
            missing_borough["latitude"],
            errors="coerce",
        ).between(40.4, 41.0)
        &
        pd.to_numeric(
            missing_borough["longitude"],
            errors="coerce",
        ).between(-74.3, -73.6)
    )

    print(
        "Missing borough but plausible coordinates:",
        int(missing_boro_valid_geo.sum()),
    )

    # --------------------------------------------------
    # 5. Capacity and capacity-type relationship
    # --------------------------------------------------

    print()
    print("--- CAPACITY / CAPTYPE CONSISTENCY ---")

    has_captype = (
        df["captype"]
        .astype(str)
        .str.strip()
        .ne("")
    )

    print(
        "capacity > 0 and captype present:",
        int(
            (
                (capacity > 0)
                & has_captype
            ).sum()
        ),
    )

    print(
        "capacity > 0 but captype missing:",
        int(
            (
                (capacity > 0)
                & ~has_captype
            ).sum()
        ),
    )

    print(
        "capacity = 0 but captype present:",
        int(
            (
                (capacity == 0)
                & has_captype
            ).sum()
        ),
    )

    print()
    print(
        "Positive capacity by captype:"
    )

    positive_capacity = df[
        capacity > 0
    ].copy()

    print(
        positive_capacity["captype"]
        .replace("", "Unknown")
        .value_counts()
    )

    # --------------------------------------------------
    # 6. Core agencies by borough
    # --------------------------------------------------

    print()
    print("--- CORE AGENCIES BY BOROUGH ---")

    core_agencies = {
        "NYCDPR",
        "NYCDSNY",
        "NYCDOT",
        "NYPD",
    }

    core = df[
        df["overabbrev"]
        .isin(core_agencies)
    ].copy()

    table = pd.crosstab(
        core["overabbrev"],
        core["boro"].replace(
            "",
            "Unknown",
        ),
    )

    print(table)

    print()
    print("=" * 70)
    print(
        "FACILITIES DETAILED "
        "SEMANTIC CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()