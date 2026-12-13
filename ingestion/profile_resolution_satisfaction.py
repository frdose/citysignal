from pathlib import Path
import pandas as pd


RAW_FOLDER = Path(
    r"D:\CitySignal_Data\raw\resolution_satisfaction_2024_2026"
)


def load_all_parts():

    files = sorted(
        RAW_FOLDER.glob("part_*.csv")
    )

    if not files:
        raise FileNotFoundError(
            "No Resolution Satisfaction part files found."
        )

    frames = []

    print(
        f"Found {len(files)} part files."
    )

    for file in files:

        df = pd.read_csv(
            file,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )

        frames.append(df)

    combined = pd.concat(
        frames,
        ignore_index=True,
    )

    return combined


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL RESOLUTION SATISFACTION PROFILING"
    )
    print("=" * 70)

    df = load_all_parts()

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    print()
    print("--- COLUMN NAMES ---")
    print(df.columns.tolist())

    print()
    print("--- EXACT DUPLICATE ROWS ---")
    print(
        int(df.duplicated().sum())
    )

    print()
    print("--- UNIQUE KEY CHECK ---")

    repeated_rows = int(
        df["unique_key"]
        .duplicated(keep=False)
        .sum()
    )

    repeated_values = int(
        (
            df["unique_key"]
            .value_counts()
            > 1
        ).sum()
    )

    print(
        "Repeated identifier rows:",
        repeated_rows,
    )

    print(
        "Repeated identifier values:",
        repeated_values,
    )

    print()
    print("--- MISSING / BLANK VALUES ---")

    for column in df.columns:

        blank_count = int(
            (
                df[column]
                .astype(str)
                .str.strip()
                == ""
            ).sum()
        )

        percentage = (
            blank_count
            / len(df)
            * 100
        )

        print(
            f"{column}: "
            f"{blank_count:,} "
            f"({percentage:.2f}%)"
        )

    print()
    print("--- YEARS ---")

    print(
        df["year"]
        .value_counts(dropna=False)
        .sort_index()
    )

    print()
    print("--- BOROUGHS ---")

    print(
        df["borough"]
        .value_counts(dropna=False)
    )

    print()
    print("--- SATISFACTION ---")

    print(
        df["overall_satisfaction"]
        .value_counts(dropna=False)
    )

    print()
    print("--- CORE SERVICES ---")

    print(
        df.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )
        .size()
        .sort_values(
            ascending=False
        )
    )

    print()
    print("=" * 70)
    print(
        "RESOLUTION SATISFACTION PROFILING COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()