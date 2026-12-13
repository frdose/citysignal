from pathlib import Path

import pandas as pd


AGGREGATE_FILE = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
    r"\resolution_satisfaction_monthly_aggregate.csv"
)

EXPECTED_SOURCE_ROWS = 160701


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL RESOLUTION SATISFACTION "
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
    # 1. Ensure all original survey responses are represented
    # --------------------------------------------------------

    total_responses = int(
        df["survey_responses"].sum()
    )

    print(
        "Survey responses represented:",
        total_responses,
    )

    print(
        "Expected source responses:",
        EXPECTED_SOURCE_ROWS,
    )

    response_count_match = (
        total_responses
        == EXPECTED_SOURCE_ROWS
    )

    print(
        "Response count match:",
        response_count_match,
    )

    # --------------------------------------------------------
    # 2. Duplicate aggregate keys
    # --------------------------------------------------------

    key_columns = [
        "year",
        "month",
        "agency",
        "complaint_type",
        "borough_analysis",
    ]

    duplicate_groups = int(
        df.duplicated(
            subset=key_columns
        ).sum()
    )

    print()
    print(
        "Duplicate aggregate groups:",
        duplicate_groups,
    )

    # --------------------------------------------------------
    # 3. Rate validation
    # --------------------------------------------------------

    invalid_satisfaction_rates = int(
        (
            ~df["satisfaction_rate_pct"]
            .between(
                0,
                100,
            )
        ).sum()
    )

    invalid_dissatisfaction_rates = int(
        (
            ~df["dissatisfaction_rate_pct"]
            .between(
                0,
                100,
            )
        ).sum()
    )

    print(
        "Invalid satisfaction rates:",
        invalid_satisfaction_rates,
    )

    print(
        "Invalid dissatisfaction rates:",
        invalid_dissatisfaction_rates,
    )

    # --------------------------------------------------------
    # 4. Average score validation
    # --------------------------------------------------------

    invalid_average_scores = int(
        (
            ~df["avg_satisfaction_score"]
            .between(
                1,
                5,
            )
        ).sum()
    )

    print(
        "Invalid average scores:",
        invalid_average_scores,
    )

    # --------------------------------------------------------
    # 5. Internal count consistency
    # --------------------------------------------------------

    invalid_satisfied_counts = int(
        (
            df["satisfied_responses"]
            > df["survey_responses"]
        ).sum()
    )

    invalid_dissatisfied_counts = int(
        (
            df["dissatisfied_responses"]
            > df["survey_responses"]
        ).sum()
    )

    invalid_reason_counts = int(
        (
            df[
                "responses_with_dissatisfaction_reason"
            ]
            > df["survey_responses"]
        ).sum()
    )

    print()
    print(
        "Satisfied count > total:",
        invalid_satisfied_counts,
    )

    print(
        "Dissatisfied count > total:",
        invalid_dissatisfied_counts,
    )

    print(
        "Reason count > total:",
        invalid_reason_counts,
    )

    # --------------------------------------------------------
    # 6. Final assertions
    # --------------------------------------------------------

    assert response_count_match
    assert duplicate_groups == 0
    assert invalid_satisfaction_rates == 0
    assert invalid_dissatisfaction_rates == 0
    assert invalid_average_scores == 0
    assert invalid_satisfied_counts == 0
    assert invalid_dissatisfied_counts == 0
    assert invalid_reason_counts == 0

    print()
    print("=" * 70)
    print(
        "RESOLUTION SATISFACTION MONTHLY "
        "AGGREGATE VALIDATION: PASS"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()