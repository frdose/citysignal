from pathlib import Path

import pandas as pd


INPUT_FILE = Path(
    r"D:\CitySignal_Data\processed\customer_satisfaction"
    r"\customer_satisfaction_2020_2025_processed.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\processed\customer_satisfaction"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION "
        "MONTHLY AGGREGATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        INPUT_FILE,
        low_memory=False,
    )

    print()
    print(
        "Input rows:",
        len(df),
    )

    # --------------------------------------------------------
    # Parse start time and create month fields
    # --------------------------------------------------------

    df["start_time_parsed"] = pd.to_datetime(
        df["start_time_parsed"],
        errors="coerce",
    )

    df["month"] = (
        df["start_time_parsed"]
        .dt.month
        .astype("Int64")
    )

    df["year_month"] = (
        df["year"]
        .astype("Int64")
        .astype(str)
        + "-"
        + df["month"]
        .astype(str)
        .str.zfill(2)
    )

    # --------------------------------------------------------
    # NPS helper flags
    # --------------------------------------------------------

    df["is_promoter"] = (
        df["nps_category"]
        .eq("Promoter")
        .astype(int)
    )

    df["is_detractor"] = (
        df["nps_category"]
        .eq("Detractor")
        .astype(int)
    )

    df["has_valid_nps"] = (
        df["nps_score"]
        .notna()
        .astype(int)
    )

    # --------------------------------------------------------
    # Monthly aggregation
    # --------------------------------------------------------

    monthly = (
        df.groupby(
            [
                "year",
                "month",
                "year_month",
            ],
            dropna=False,
        )
        .agg(
            survey_responses=(
                "year",
                "size",
            ),
            avg_overall_satisfaction=(
                "overall_satisfaction_score",
                "mean",
            ),
            avg_wait_time_rating=(
                "wait_time_score",
                "mean",
            ),
            avg_agent_customer_service=(
                "agent_customer_service_score",
                "mean",
            ),
            avg_agent_job_knowledge=(
                "agent_job_knowledge_score",
                "mean",
            ),
            avg_answer_satisfaction=(
                "answer_satisfaction_score",
                "mean",
            ),
            valid_nps_responses=(
                "has_valid_nps",
                "sum",
            ),
            avg_nps=(
                "nps_score",
                "mean",
            ),
            promoters=(
                "is_promoter",
                "sum",
            ),
            detractors=(
                "is_detractor",
                "sum",
            ),
            avg_survey_duration_seconds=(
                "survey_duration_seconds",
                "mean",
            ),
        )
        .reset_index()
    )

    # --------------------------------------------------------
    # NPS rates
    # --------------------------------------------------------

    monthly["promoter_rate_pct"] = (
        monthly["promoters"]
        / monthly["valid_nps_responses"]
        * 100
    ).round(2)

    monthly["detractor_rate_pct"] = (
        monthly["detractors"]
        / monthly["valid_nps_responses"]
        * 100
    ).round(2)

    monthly["nps_score"] = (
        monthly["promoter_rate_pct"]
        - monthly["detractor_rate_pct"]
    ).round(2)

    # --------------------------------------------------------
    # Round averages
    # --------------------------------------------------------

    average_columns = [
        "avg_overall_satisfaction",
        "avg_wait_time_rating",
        "avg_agent_customer_service",
        "avg_agent_job_knowledge",
        "avg_answer_satisfaction",
        "avg_nps",
        "avg_survey_duration_seconds",
    ]

    for column in average_columns:

        monthly[column] = (
            monthly[column]
            .round(3)
        )

    # --------------------------------------------------------
    # CitySignal core-period flag
    # --------------------------------------------------------

    monthly["is_citysignal_core_period"] = (
        monthly["year"]
        .isin(
            [
                2024,
                2025,
            ]
        )
        .astype(int)
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    output_file = (
        OUTPUT_FOLDER
        / "customer_satisfaction_monthly_aggregate.csv"
    )

    monthly.to_csv(
        output_file,
        index=False,
        encoding="utf-8",
    )

    print()
    print(
        "Aggregate rows:",
        len(monthly),
    )

    print(
        "Survey responses represented:",
        int(
            monthly[
                "survey_responses"
            ].sum()
        ),
    )

    print(
        "Year range:",
        monthly["year"].min(),
        "-",
        monthly["year"].max(),
    )

    print(
        "2024-2025 monthly rows:",
        int(
            monthly[
                "is_citysignal_core_period"
            ].sum()
        ),
    )

    print()
    print(
        "Output file:",
        output_file,
    )

    print()
    print("=" * 70)
    print(
        "CUSTOMER SATISFACTION "
        "MONTHLY AGGREGATION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()