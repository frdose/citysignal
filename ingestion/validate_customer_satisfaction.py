from pathlib import Path

import pandas as pd


PROCESSED_FILE = Path(
    r"D:\CitySignal_Data\processed\customer_satisfaction"
    r"\customer_satisfaction_2020_2025_processed.csv"
)

EXPECTED_ROWS = 28816
EXPECTED_CORE_ROWS = 12491

VALID_YEARS = {
    2020,
    2021,
    2022,
    2023,
    2024,
    2025,
}

VALID_RATINGS = {
    "Strongly Disagree",
    "Disagree",
    "Neutral",
    "Agree",
    "Strongly Agree",
}

RATING_COLUMNS = [
    "overall_satisfaction",
    "wait_time",
    "agent_customer_service",
    "agent_job_knowledge",
    "answer_satisfaction",
]


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION "
        "FINAL VALIDATION"
    )
    print("=" * 70)

    if not PROCESSED_FILE.exists():
        raise FileNotFoundError(
            "Processed Customer Satisfaction file not found."
        )

    df = pd.read_csv(
        PROCESSED_FILE,
        low_memory=False,
    )

    print()
    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    # --------------------------------------------------------
    # 1. Row count
    # --------------------------------------------------------

    row_count_match = (
        len(df) == EXPECTED_ROWS
    )

    print()
    print(
        "Expected row count match:",
        row_count_match,
    )

    # --------------------------------------------------------
    # 2. Exact duplicates
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    print(
        "Exact duplicate rows:",
        exact_duplicates,
    )

    # --------------------------------------------------------
    # 3. Year validation
    # --------------------------------------------------------

    invalid_years = int(
        (
            ~df["year"]
            .isin(VALID_YEARS)
        ).sum()
    )

    print(
        "Rows with invalid year:",
        invalid_years,
    )

    # --------------------------------------------------------
    # 4. Core period flag
    # --------------------------------------------------------

    core_rows = int(
        df[
            "is_citysignal_core_period"
        ].sum()
    )

    print(
        "2024-2025 core-period rows:",
        core_rows,
    )

    print(
        "Core-period count match:",
        core_rows == EXPECTED_CORE_ROWS,
    )

    # --------------------------------------------------------
    # 5. Channel / survey type
    # --------------------------------------------------------

    unexpected_channels = set(
        df["channel"]
        .dropna()
        .unique()
    ) - {
        "NYC311 Call Center"
    }

    unexpected_survey_types = set(
        df["survey_type"]
        .dropna()
        .unique()
    ) - {
        "Customer Satisfaction (CSAT) Survey"
    }

    print()
    print(
        "Unexpected channels:",
        unexpected_channels,
    )

    print(
        "Unexpected survey types:",
        unexpected_survey_types,
    )

    # --------------------------------------------------------
    # 6. Normalized rating checks
    # --------------------------------------------------------

    print()
    print("--- NORMALIZED RATING CHECK ---")

    invalid_normalized_values = 0

    for column in RATING_COLUMNS:

        normalized_column = (
            f"{column}_normalized"
        )

        score_column = (
            f"{column}_score"
        )

        invalid_values = int(
            (
                df[normalized_column]
                .notna()
                & ~df[normalized_column]
                .isin(VALID_RATINGS)
            ).sum()
        )

        invalid_scores = int(
            (
                df[score_column]
                .notna()
                & ~df[score_column]
                .between(1, 5)
            ).sum()
        )

        invalid_normalized_values += (
            invalid_values
            + invalid_scores
        )

        print(
            column,
            "invalid values:",
            invalid_values,
            "| invalid scores:",
            invalid_scores,
        )

    # --------------------------------------------------------
    # 7. Known non-standard source rows
    # --------------------------------------------------------

    nonstandard_rows = int(
        df[
            "has_nonstandard_rating"
        ].sum()
    )

    print()
    print(
        "Rows with non-standard source ratings:",
        nonstandard_rows,
    )

    # --------------------------------------------------------
    # 8. NPS checks
    # --------------------------------------------------------

    missing_nps = int(
        df["nps_score"]
        .isna()
        .sum()
    )

    invalid_nps = int(
        (
            df["nps_score"]
            .notna()
            & ~df["nps_score"]
            .between(0, 10)
        ).sum()
    )

    missing_nps_category = int(
        df["nps_category"]
        .isna()
        .sum()
    )

    unexpected_nps_categories = set(
        df["nps_category"]
        .dropna()
        .unique()
    ) - {
        "Detractor",
        "Passive",
        "Promoter",
    }

    print()
    print("Missing NPS:", missing_nps)
    print("Invalid NPS:", invalid_nps)

    print(
        "Missing NPS category:",
        missing_nps_category,
    )

    print(
        "Unexpected NPS categories:",
        unexpected_nps_categories,
    )

    # --------------------------------------------------------
    # 9. Timestamp / duration checks
    # --------------------------------------------------------

    start_time = pd.to_datetime(
        df["start_time_parsed"],
        errors="coerce",
    )

    completion_time = pd.to_datetime(
        df["completion_time_parsed"],
        errors="coerce",
    )

    invalid_start = int(
        start_time.isna().sum()
    )

    invalid_completion = int(
        completion_time.isna().sum()
    )

    negative_duration = int(
        (
            df["survey_duration_seconds"]
            < 0
        ).sum()
    )

    print()
    print(
        "Invalid parsed start times:",
        invalid_start,
    )

    print(
        "Invalid parsed completion times:",
        invalid_completion,
    )

    print(
        "Negative survey durations:",
        negative_duration,
    )

    # --------------------------------------------------------
    # 10. Expected anomaly preservation
    # --------------------------------------------------------

    print()
    print("--- PRESERVED QUALITY CONDITIONS ---")

    print(
        "agent_customer_service normalized missing:",
        int(
            df[
                "agent_customer_service_normalized"
            ]
            .isna()
            .sum()
        ),
    )

    print(
        "agent_job_knowledge normalized missing:",
        int(
            df[
                "agent_job_knowledge_normalized"
            ]
            .isna()
            .sum()
        ),
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert row_count_match
    assert exact_duplicates == 0
    assert invalid_years == 0
    assert core_rows == EXPECTED_CORE_ROWS

    assert len(
        unexpected_channels
    ) == 0

    assert len(
        unexpected_survey_types
    ) == 0

    assert invalid_normalized_values == 0

    assert nonstandard_rows == 3

    assert missing_nps == 25
    assert invalid_nps == 0

    assert (
        missing_nps_category
        == missing_nps
    )

    assert len(
        unexpected_nps_categories
    ) == 0

    assert invalid_start == 0
    assert invalid_completion == 0
    assert negative_duration == 0

    print()
    print("=" * 70)
    print(
        "CUSTOMER SATISFACTION "
        "FINAL VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()