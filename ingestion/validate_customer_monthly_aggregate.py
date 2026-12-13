from pathlib import Path

import pandas as pd


AGGREGATE_FILE = Path(
    r"D:\CitySignal_Data\processed\customer_satisfaction"
    r"\customer_satisfaction_monthly_aggregate.csv"
)

EXPECTED_RESPONSES = 28816
EXPECTED_CORE_RESPONSES = 12491


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION "
        "MONTHLY AGGREGATE VALIDATION"
    )
    print("=" * 70)

    df = pd.read_csv(
        AGGREGATE_FILE,
        low_memory=False,
    )

    print()
    print(
        "Aggregate rows:",
        len(df),
    )

    # --------------------------------------------------------
    # 1. All responses represented
    # --------------------------------------------------------

    represented_responses = int(
        df["survey_responses"].sum()
    )

    print(
        "Survey responses represented:",
        represented_responses,
    )

    print(
        "Expected responses:",
        EXPECTED_RESPONSES,
    )

    response_match = (
        represented_responses
        == EXPECTED_RESPONSES
    )

    print(
        "Response count match:",
        response_match,
    )

    # --------------------------------------------------------
    # 2. Core-period response count
    # --------------------------------------------------------

    core_responses = int(
        df.loc[
            df["is_citysignal_core_period"] == 1,
            "survey_responses",
        ].sum()
    )

    print()
    print(
        "2024-2025 responses represented:",
        core_responses,
    )

    print(
        "Expected 2024-2025 responses:",
        EXPECTED_CORE_RESPONSES,
    )

    core_match = (
        core_responses
        == EXPECTED_CORE_RESPONSES
    )

    print(
        "Core-period response match:",
        core_match,
    )

    # --------------------------------------------------------
    # 3. Duplicate year-month groups
    # --------------------------------------------------------

    duplicate_months = int(
        df.duplicated(
            subset=[
                "year",
                "month",
            ]
        ).sum()
    )

    print()
    print(
        "Duplicate year-month groups:",
        duplicate_months,
    )

    # --------------------------------------------------------
    # 4. Satisfaction averages
    # --------------------------------------------------------

    satisfaction_columns = [
        "avg_overall_satisfaction",
        "avg_wait_time_rating",
        "avg_agent_customer_service",
        "avg_agent_job_knowledge",
        "avg_answer_satisfaction",
    ]

    invalid_satisfaction_averages = 0

    print()
    print("--- SATISFACTION AVERAGE CHECK ---")

    for column in satisfaction_columns:

        invalid = int(
            (
                df[column].notna()
                & ~df[column].between(
                    1,
                    5,
                )
            ).sum()
        )

        invalid_satisfaction_averages += invalid

        print(
            column,
            ":",
            invalid,
        )

    # --------------------------------------------------------
    # 5. NPS validation
    # --------------------------------------------------------

    invalid_avg_nps = int(
        (
            df["avg_nps"].notna()
            & ~df["avg_nps"].between(
                0,
                10,
            )
        ).sum()
    )

    invalid_promoter_rates = int(
        (
            df["promoter_rate_pct"].notna()
            & ~df["promoter_rate_pct"].between(
                0,
                100,
            )
        ).sum()
    )

    invalid_detractor_rates = int(
        (
            df["detractor_rate_pct"].notna()
            & ~df["detractor_rate_pct"].between(
                0,
                100,
            )
        ).sum()
    )

    invalid_nps_scores = int(
        (
            df["nps_score"].notna()
            & ~df["nps_score"].between(
                -100,
                100,
            )
        ).sum()
    )

    print()
    print(
        "Invalid average NPS:",
        invalid_avg_nps,
    )

    print(
        "Invalid promoter rates:",
        invalid_promoter_rates,
    )

    print(
        "Invalid detractor rates:",
        invalid_detractor_rates,
    )

    print(
        "Invalid official NPS scores:",
        invalid_nps_scores,
    )

    # --------------------------------------------------------
    # 6. NPS count consistency
    # --------------------------------------------------------

    invalid_nps_counts = int(
        (
            df["valid_nps_responses"]
            > df["survey_responses"]
        ).sum()
    )

    invalid_promoter_counts = int(
        (
            df["promoters"]
            > df["valid_nps_responses"]
        ).sum()
    )

    invalid_detractor_counts = int(
        (
            df["detractors"]
            > df["valid_nps_responses"]
        ).sum()
    )

    print()
    print(
        "Valid NPS > survey responses:",
        invalid_nps_counts,
    )

    print(
        "Promoters > valid NPS:",
        invalid_promoter_counts,
    )

    print(
        "Detractors > valid NPS:",
        invalid_detractor_counts,
    )

    # --------------------------------------------------------
    # 7. Survey duration
    # --------------------------------------------------------

    negative_durations = int(
        (
            df["avg_survey_duration_seconds"]
            < 0
        ).sum()
    )

    print()
    print(
        "Negative average survey durations:",
        negative_durations,
    )

    # --------------------------------------------------------
    # Final assertions
    # --------------------------------------------------------

    assert response_match
    assert core_match
    assert duplicate_months == 0

    assert (
        invalid_satisfaction_averages
        == 0
    )

    assert invalid_avg_nps == 0
    assert invalid_promoter_rates == 0
    assert invalid_detractor_rates == 0
    assert invalid_nps_scores == 0

    assert invalid_nps_counts == 0
    assert invalid_promoter_counts == 0
    assert invalid_detractor_counts == 0

    assert negative_durations == 0

    print()
    print("=" * 70)
    print(
        "CUSTOMER SATISFACTION MONTHLY "
        "AGGREGATE VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()