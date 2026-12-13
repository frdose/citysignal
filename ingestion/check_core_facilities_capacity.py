from pathlib import Path

import pandas as pd


PROCESSED_FILE = Path(
    r"D:\CitySignal_Data\processed\facilities"
    r"\facilities_processed.csv"
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CORE FACILITIES "
        "CAPACITY CHECK"
    )
    print("=" * 70)

    df = pd.read_csv(
        PROCESSED_FILE,
        low_memory=False,
    )

    core = df[
        df["is_citysignal_core_agency"] == 1
    ].copy()

    print()
    print(
        "Core facilities:",
        len(core),
    )

    print()
    print(
        "--- USABLE CAPACITY BY CORE AGENCY ---"
    )

    summary = (
        core.groupby(
            "citysignal_agency"
        )
        .agg(
            facilities=(
                "uid",
                "count",
            ),
            usable_capacity_facilities=(
                "has_usable_capacity",
                "sum",
            ),
        )
    )

    print(summary)

    print()
    print(
        "--- POSITIVE CAPACITY BY CORE AGENCY ---"
    )

    positive_capacity = (
        core["capacity_numeric"] > 0
    )

    print(
        core[
            positive_capacity
        ]["citysignal_agency"]
        .value_counts()
    )

    print()
    print(
        "Total core facilities with capacity > 0:",
        int(
            positive_capacity.sum()
        ),
    )

    print()
    print(
        "--- CAPTYPE VALUES IN CORE FACILITIES ---"
    )

    print(
        core["captype"]
        .fillna("Unknown")
        .replace("", "Unknown")
        .value_counts()
    )

    print()
    print(
        "--- CORE FACILITIES WITH CAPTYPE PRESENT ---"
    )

    has_captype = (
        core["captype"]
        .fillna("")
        .astype(str)
        .str.strip()
        .ne("")
    )

    print(
        "Count:",
        int(
            has_captype.sum()
        ),
    )

    if has_captype.any():

        print()

        print(
            core.loc[
                has_captype,
                [
                    "citysignal_agency",
                    "borough_analysis",
                    "facname",
                    "capacity_numeric",
                    "captype",
                ],
            ]
            .head(30)
            .to_string(
                index=False
            )
        )

    print()
    print("=" * 70)
    print(
        "CORE FACILITIES CAPACITY CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()