from pathlib import Path
import json

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\customer_satisfaction"
    r"\customer_satisfaction_2020_2025.csv"
)

PROCESSED_FOLDER = Path(
    r"D:\CitySignal_Data\processed\customer_satisfaction"
)

QUALITY_FOLDER = Path(
    r"D:\CitySignal_Data\quality_reports\customer_satisfaction"
)

PROCESSED_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

QUALITY_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


VALID_RATINGS = {
    "Strongly Disagree",
    "Disagree",
    "Neutral",
    "Agree",
    "Strongly Agree",
}


RATING_SCORE_MAP = {
    "Strongly Disagree": 1,
    "Disagree": 2,
    "Neutral": 3,
    "Agree": 4,
    "Strongly Agree": 5,
}


def normalize_rating(series):

    cleaned = (
        series
        .astype(str)
        .str.strip()
    )

    return cleaned.where(
        cleaned.isin(VALID_RATINGS),
        pd.NA,
    )


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION PROCESSING"
    )
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    raw_rows = len(df)

    print()
    print(
        "Raw rows:",
        raw_rows,
    )

    # --------------------------------------------------------
    # 1. Trim strings
    # --------------------------------------------------------

    for column in df.columns:

        df[column] = (
            df[column]
            .astype(str)
            .str.strip()
        )

    # --------------------------------------------------------
    # 2. Remove exact duplicates only
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    df = (
        df
        .drop_duplicates()
        .copy()
    )

    # --------------------------------------------------------
    # 3. Preserve original rating fields
    # --------------------------------------------------------

    rating_columns = [
        "overall_satisfaction",
        "wait_time",
        "agent_customer_service",
        "agent_job_knowledge",
        "answer_satisfaction",
    ]

    for column in rating_columns:

        df[
            f"{column}_original"
        ] = df[column]

        df[
            f"{column}_normalized"
        ] = normalize_rating(
            df[column]
        )

        df[
            f"{column}_score"
        ] = (
            df[
                f"{column}_normalized"
            ]
            .map(RATING_SCORE_MAP)
            .astype("Int64")
        )

    # --------------------------------------------------------
    # 4. Quality flag for non-standard ratings
    # --------------------------------------------------------

    df["has_nonstandard_rating"] = (
        pd.concat(
            [
                df[
                    f"{column}_normalized"
                ].isna()
                for column in rating_columns
            ],
            axis=1,
        )
        .any(axis=1)
        .astype(int)
    )

    # --------------------------------------------------------
    # 5. Convert NPS safely
    # --------------------------------------------------------

    df["nps_score"] = pd.to_numeric(
        df["nps"],
        errors="coerce",
    )

    df["has_nps"] = (
        df["nps_score"]
        .notna()
        .astype(int)
    )

    # --------------------------------------------------------
    # 6. NPS category
    # --------------------------------------------------------

    df["nps_category"] = pd.NA

    df.loc[
        df["nps_score"].between(
            0,
            6,
        ),
        "nps_category",
    ] = "Detractor"

    df.loc[
        df["nps_score"].between(
            7,
            8,
        ),
        "nps_category",
    ] = "Passive"

    df.loc[
        df["nps_score"].between(
            9,
            10,
        ),
        "nps_category",
    ] = "Promoter"

    # --------------------------------------------------------
    # 7. Convert year
    # --------------------------------------------------------

    df["year"] = pd.to_numeric(
        df["year"],
        errors="coerce",
    ).astype("Int64")

    # --------------------------------------------------------
    # 8. Core CitySignal period flag
    # --------------------------------------------------------

    df["is_citysignal_core_period"] = (
        df["year"]
        .isin(
            [
                2024,
                2025,
            ]
        )
        .astype(int)
    )

    # --------------------------------------------------------
    # 9. Parse survey timestamps
    # --------------------------------------------------------

    df["start_time_parsed"] = pd.to_datetime(
        df["start_time"],
        errors="coerce",
    )

    df["completion_time_parsed"] = pd.to_datetime(
        df["completion_time"],
        errors="coerce",
    )

    df["survey_duration_seconds"] = (
        df["completion_time_parsed"]
        - df["start_time_parsed"]
    ).dt.total_seconds()

    # --------------------------------------------------------
    # Validation values
    # --------------------------------------------------------

    processed_rows = len(df)

    invalid_nps = int(
        (
            df["nps_score"].notna()
            & ~df["nps_score"].between(
                0,
                10,
            )
        ).sum()
    )

    nonstandard_rating_rows = int(
        df["has_nonstandard_rating"].sum()
    )

    core_period_rows = int(
        df[
            "is_citysignal_core_period"
        ].sum()
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    output_file = (
        PROCESSED_FOLDER
        / "customer_satisfaction_2020_2025_processed.csv"
    )

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8",
    )

    report = {
        "raw_rows": raw_rows,
        "processed_rows": processed_rows,
        "exact_duplicates_removed": exact_duplicates,
        "nonstandard_rating_rows": nonstandard_rating_rows,
        "missing_nps": int(
            df["nps_score"]
            .isna()
            .sum()
        ),
        "invalid_nps": invalid_nps,
        "core_period_2024_2025_rows": core_period_rows,
        "output_file": str(
            output_file
        ),
    }

    report_file = (
        QUALITY_FOLDER
        / "customer_satisfaction_processing_report.json"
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

    print()
    print(
        "Processed rows:",
        processed_rows,
    )

    print(
        "Exact duplicates removed:",
        exact_duplicates,
    )

    print(
        "Rows with non-standard ratings:",
        nonstandard_rating_rows,
    )

    print(
        "Missing NPS:",
        int(
            df["nps_score"]
            .isna()
            .sum()
        ),
    )

    print(
        "Invalid NPS:",
        invalid_nps,
    )

    print(
        "2024-2025 core-period rows:",
        core_period_rows,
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
    print(
        "CUSTOMER SATISFACTION PROCESSING COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()