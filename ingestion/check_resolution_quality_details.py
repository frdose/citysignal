from pathlib import Path
import pandas as pd


RAW_FOLDER = Path(
    r"D:\CitySignal_Data\raw\resolution_satisfaction_2024_2026"
)


def load_data():

    files = sorted(
        RAW_FOLDER.glob("part_*.csv")
    )

    frames = []

    for file in files:

        df = pd.read_csv(
            file,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )

        frames.append(df)

    return pd.concat(
        frames,
        ignore_index=True,
    )


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL RESOLUTION SATISFACTION "
        "SEMANTIC QUALITY CHECK"
    )
    print("=" * 70)

    df = load_data()

    # --------------------------------------------------------
    # 1. Missing dissatisfaction reason by satisfaction level
    # --------------------------------------------------------

    print()
    print(
        "--- MISSING DISSATISFACTION REASON "
        "BY SATISFACTION LEVEL ---"
    )

    df["reason_missing"] = (
        df["dissatisfaction_reason"]
        .astype(str)
        .str.strip()
        .eq("")
    )

    summary = (
        df.groupby("overall_satisfaction")
        .agg(
            total_rows=(
                "unique_key",
                "size",
            ),
            missing_reason=(
                "reason_missing",
                "sum",
            ),
        )
    )

    summary["missing_pct"] = (
        summary["missing_reason"]
        / summary["total_rows"]
        * 100
    ).round(2)

    print(summary)

    # --------------------------------------------------------
    # 2. Inspect rare missing critical/context fields
    # --------------------------------------------------------

    for column in [
        "descriptor",
        "borough",
        "resolution_description",
    ]:

        missing_rows = df[
            df[column]
            .astype(str)
            .str.strip()
            .eq("")
        ]

        print()
        print(
            f"--- BLANK {column.upper()} ---"
        )

        print(
            "Count:",
            len(missing_rows),
        )

        if not missing_rows.empty:

            print(
                missing_rows[
                    [
                        "unique_key",
                        "agency",
                        "complaint_type",
                        "borough",
                        "year",
                        "month",
                        "overall_satisfaction",
                    ]
                ].to_string(
                    index=False
                )
            )

    # --------------------------------------------------------
    # 3. Month validity
    # --------------------------------------------------------

    print()
    print("--- MONTH VALUES ---")

    print(
        sorted(
            df["month"]
            .unique()
            .tolist()
        )
    )

    invalid_months = df[
        ~df["month"].isin(
            [str(i) for i in range(1, 13)]
        )
    ]

    print(
        "Invalid month rows:",
        len(invalid_months),
    )

    # --------------------------------------------------------
    # 4. Satisfaction categories
    # --------------------------------------------------------

    print()
    print("--- SATISFACTION VALUES ---")

    print(
        df["overall_satisfaction"]
        .value_counts(
            dropna=False
        )
    )

    # --------------------------------------------------------
    # 5. Agency-name consistency
    # --------------------------------------------------------

    print()
    print("--- AGENCY NAME CONSISTENCY ---")

    agency_names = (
        df.groupby("agency")["agency_name"]
        .nunique()
        .sort_values(
            ascending=False
        )
    )

    print(agency_names)
        # --------------------------------------------------------
    # 6. Agency name variants
    # --------------------------------------------------------

    print()
    print("--- AGENCY NAME VARIANTS ---")

    agency_name_variants = (
        df.groupby(
            [
                "agency",
                "agency_name",
            ]
        )
        .size()
        .reset_index(
            name="count"
        )
        .sort_values(
            [
                "agency",
                "count",
            ],
            ascending=[
                True,
                False,
            ],
        )
    )

    print(
        agency_name_variants.to_string(
            index=False
        )
    )

    print()
    print("=" * 70)
    print(
        "SEMANTIC QUALITY CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()