from pathlib import Path

import pandas as pd


INPUT_FILE = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
    r"\resolution_satisfaction_2024_2026_processed.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL RESOLUTION SATISFACTION "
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

    # Keep blank borough as explicit source category
    df["borough_analysis"] = (
        df["borough"]
        .fillna("")
        .replace(
            "",
            "Unknown",
        )
    )

    monthly = (
        df.groupby(
            [
                "year",
                "month",
                "year_month",
                "agency",
                "complaint_type",
                "borough_analysis",
            ],
            dropna=False,
        )
        .agg(
            survey_responses=(
                "unique_key",
                "count",
            ),
            avg_satisfaction_score=(
                "satisfaction_score",
                "mean",
            ),
            satisfied_responses=(
                "is_satisfied",
                "sum",
            ),
            dissatisfied_responses=(
                "is_dissatisfied",
                "sum",
            ),
            responses_with_dissatisfaction_reason=(
                "has_dissatisfaction_reason",
                "sum",
            ),
        )
        .reset_index()
    )

    monthly["satisfaction_rate_pct"] = (
        monthly["satisfied_responses"]
        / monthly["survey_responses"]
        * 100
    ).round(2)

    monthly["dissatisfaction_rate_pct"] = (
        monthly["dissatisfied_responses"]
        / monthly["survey_responses"]
        * 100
    ).round(2)

    monthly["avg_satisfaction_score"] = (
        monthly["avg_satisfaction_score"]
        .round(3)
    )

    output_file = (
        OUTPUT_FOLDER
        / "resolution_satisfaction_monthly_aggregate.csv"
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

    print()
    print(
        "Year range:",
        monthly["year"].min(),
        "-",
        monthly["year"].max(),
    )

    print(
        "Services:",
        monthly[
            [
                "agency",
                "complaint_type",
            ]
        ]
        .drop_duplicates()
        .shape[0],
    )

    print(
        "Borough values:",
        sorted(
            monthly[
                "borough_analysis"
            ]
            .unique()
            .tolist()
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
        "MONTHLY AGGREGATION COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()
    