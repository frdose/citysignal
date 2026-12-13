from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\customer_satisfaction"
    r"\customer_satisfaction_2020_2025.csv"
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION PROFILING"
    )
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

    print()
    print("--- COLUMN NAMES ---")
    print(df.columns.tolist())

    # --------------------------------------------------------
    # Exact duplicates
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    print()
    print("--- EXACT DUPLICATE ROWS ---")
    print(exact_duplicates)

    # --------------------------------------------------------
    # Missing / blank values
    # --------------------------------------------------------

    print()
    print("--- MISSING / BLANK VALUES ---")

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

        print(
            f"{column}: "
            f"{blank_count:,} "
            f"({percentage:.2f}%)"
        )

    # --------------------------------------------------------
    # Years
    # --------------------------------------------------------

    print()
    print("--- YEARS ---")

    print(
        df["year"]
        .value_counts(dropna=False)
        .sort_index()
    )

    # --------------------------------------------------------
    # Campaigns
    # --------------------------------------------------------

    print()
    print("--- CAMPAIGNS ---")

    print(
        df["campaign"]
        .value_counts(dropna=False)
    )

    # --------------------------------------------------------
    # Channel
    # --------------------------------------------------------

    print()
    print("--- CHANNEL ---")

    print(
        df["channel"]
        .value_counts(dropna=False)
    )

    # --------------------------------------------------------
    # Survey type
    # --------------------------------------------------------

    print()
    print("--- SURVEY TYPE ---")

    print(
        df["survey_type"]
        .value_counts(dropna=False)
    )

    # --------------------------------------------------------
    # Languages
    # --------------------------------------------------------

    print()
    print("--- SURVEY LANGUAGES ---")

    print(
        df["survey_language"]
        .value_counts(dropna=False)
    )

    # --------------------------------------------------------
    # Rating fields
    # --------------------------------------------------------

    rating_columns = [
        "overall_satisfaction",
        "wait_time",
        "agent_customer_service",
        "agent_job_knowledge",
        "answer_satisfaction",
    ]

    for column in rating_columns:

        print()
        print(
            f"--- {column.upper()} VALUES ---"
        )

        print(
            df[column]
            .value_counts(dropna=False)
        )

    # --------------------------------------------------------
    # NPS
    # --------------------------------------------------------

    print()
    print("--- NPS CHECK ---")

    nps_numeric = pd.to_numeric(
        df["nps"],
        errors="coerce",
    )

    print(
        "Non-numeric NPS rows:",
        int(
            nps_numeric
            .isna()
            .sum()
        ),
    )

    print(
        "NPS minimum:",
        nps_numeric.min(),
    )

    print(
        "NPS maximum:",
        nps_numeric.max(),
    )

    invalid_nps = int(
        (
            (~nps_numeric.between(0, 10))
            & nps_numeric.notna()
        ).sum()
    )

    print(
        "NPS outside 0-10:",
        invalid_nps,
    )

    # --------------------------------------------------------
    # Date/time parsing
    # --------------------------------------------------------

    print()
    print("--- START / COMPLETION TIME CHECK ---")

    start_time = pd.to_datetime(
        df["start_time"],
        errors="coerce",
    )

    completion_time = pd.to_datetime(
        df["completion_time"],
        errors="coerce",
    )

    print(
        "Invalid start_time rows:",
        int(start_time.isna().sum()),
    )

    print(
        "Invalid completion_time rows:",
        int(completion_time.isna().sum()),
    )

    completion_before_start = int(
        (
            completion_time
            < start_time
        ).sum()
    )

    print(
        "Completion before start:",
        completion_before_start,
    )

    print()
    print("=" * 70)
    print(
        "CUSTOMER SATISFACTION PROFILING COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()