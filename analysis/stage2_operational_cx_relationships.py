from pathlib import Path

import pandas as pd


MONTHLY_FILE = Path(
    r"D:\CitySignal_Data\analysis\stage2"
    r"\service_monthly_trends.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OVERALL_FILE = (
    OUTPUT_FOLDER
    / "operational_cx_correlations_overall.csv"
)

SERVICE_FILE = (
    OUTPUT_FOLDER
    / "operational_cx_correlations_by_service.csv"
)

EXTREME_MONTHS_FILE = (
    OUTPUT_FOLDER
    / "operational_cx_extreme_months.csv"
)


MIN_SURVEY_RESPONSES = 100


RELATIONSHIPS = [
    (
        "service_requests",
        "satisfaction_rate_pct",
        "Request Volume vs Satisfaction",
    ),
    (
        "service_requests",
        "dissatisfaction_rate_pct",
        "Request Volume vs Dissatisfaction",
    ),
    (
        "avg_resolution_hours",
        "satisfaction_rate_pct",
        "Resolution Time vs Satisfaction",
    ),
    (
        "avg_resolution_hours",
        "dissatisfaction_rate_pct",
        "Resolution Time vs Dissatisfaction",
    ),
    (
        "closure_rate_pct",
        "satisfaction_rate_pct",
        "Closure Rate vs Satisfaction",
    ),
    (
        "closure_rate_pct",
        "dissatisfaction_rate_pct",
        "Closure Rate vs Dissatisfaction",
    ),
]


def interpret_strength(value):

    if pd.isna(value):
        return "NOT_AVAILABLE"

    absolute = abs(value)

    if absolute < 0.20:
        return "VERY_WEAK"

    if absolute < 0.40:
        return "WEAK"

    if absolute < 0.60:
        return "MODERATE"

    if absolute < 0.80:
        return "STRONG"

    return "VERY_STRONG"


def interpret_direction(value):

    if pd.isna(value):
        return "NOT_AVAILABLE"

    if value > 0:
        return "POSITIVE"

    if value < 0:
        return "NEGATIVE"

    return "NONE"


def calculate_correlations(df):

    rows = []

    for x_column, y_column, label in RELATIONSHIPS:

        pair = (
            df[
                [
                    x_column,
                    y_column,
                ]
            ]
            .dropna()
        )

        if len(pair) < 3:

            correlation = float("nan")

        else:

            # Spearman correlation is equivalent to
            # Pearson correlation calculated on ranked values.
            # This implementation avoids requiring scipy.

            x_rank = (
                pair[x_column]
                .rank(
                    method="average"
                )
            )

            y_rank = (
                pair[y_column]
                .rank(
                    method="average"
                )
            )

            correlation = (
                x_rank.corr(
                    y_rank
                )
            )

        rows.append(
            {
                "relationship": label,
                "x_metric": x_column,
                "y_metric": y_column,
                "observations": len(pair),

                "spearman_correlation": (
                    round(
                        correlation,
                        3,
                    )
                    if pd.notna(correlation)
                    else float("nan")
                ),

                "direction": (
                    interpret_direction(
                        correlation
                    )
                ),

                "strength": (
                    interpret_strength(
                        correlation
                    )
                ),
            }
        )

    return pd.DataFrame(
        rows
    )


def build_service_correlations(df):

    outputs = []

    for (
        agency,
        complaint_type
    ), group in df.groupby(
        [
            "agency",
            "complaint_type",
        ]
    ):

        result = calculate_correlations(
            group
        )

        result.insert(
            0,
            "complaint_type",
            complaint_type,
        )

        result.insert(
            0,
            "agency",
            agency,
        )

        outputs.append(
            result
        )

    return pd.concat(
        outputs,
        ignore_index=True,
    )


def build_extreme_months(df):

    results = []

    for (
        agency,
        complaint_type
    ), group in df.groupby(
        [
            "agency",
            "complaint_type",
        ]
    ):

        group = group.copy()

        highest_volume = group.loc[
            group["service_requests"]
            .idxmax()
        ]

        slowest_resolution = group.loc[
            group["avg_resolution_hours"]
            .idxmax()
        ]

        lowest_satisfaction = group.loc[
            group["satisfaction_rate_pct"]
            .idxmin()
        ]

        highest_dissatisfaction = group.loc[
            group["dissatisfaction_rate_pct"]
            .idxmax()
        ]

        selections = [
            (
                "HIGHEST_REQUEST_VOLUME",
                highest_volume,
            ),
            (
                "SLOWEST_RESOLUTION",
                slowest_resolution,
            ),
            (
                "LOWEST_SATISFACTION",
                lowest_satisfaction,
            ),
            (
                "HIGHEST_DISSATISFACTION",
                highest_dissatisfaction,
            ),
        ]

        for event_type, row in selections:

            results.append(
                {
                    "agency":
                        agency,

                    "complaint_type":
                        complaint_type,

                    "event_type":
                        event_type,

                    "year_month":
                        row[
                            "year_month"
                        ],

                    "service_requests":
                        int(
                            row[
                                "service_requests"
                            ]
                        ),

                    "closure_rate_pct":
                        row[
                            "closure_rate_pct"
                        ],

                    "avg_resolution_hours":
                        row[
                            "avg_resolution_hours"
                        ],

                    "survey_responses":
                        int(
                            row[
                                "survey_responses"
                            ]
                        ),

                    "satisfaction_rate_pct":
                        row[
                            "satisfaction_rate_pct"
                        ],

                    "dissatisfaction_rate_pct":
                        row[
                            "dissatisfaction_rate_pct"
                        ],
                }
            )

    return pd.DataFrame(
        results
    )


def main():

    print()
    print("=" * 80)
    print(
        "CITYSIGNAL STAGE 2 - "
        "OPERATIONAL x CUSTOMER EXPERIENCE RELATIONSHIP EDA"
    )
    print("=" * 80)

    df = pd.read_csv(
        MONTHLY_FILE,
        low_memory=False,
    )

    print()
    print(
        "Monthly service rows:",
        len(df),
    )

    print(
        "Rows with survey data:",
        int(
            df["has_survey_data"]
            .sum()
        ),
    )

    # --------------------------------------------------------
    # Reliability screen for CX relationship analysis
    # --------------------------------------------------------

    reliable = df[
        df["survey_responses"]
        .notna()
        &
        (
            df["survey_responses"]
            >= MIN_SURVEY_RESPONSES
        )
    ].copy()

    print(
        "Rows with at least",
        MIN_SURVEY_RESPONSES,
        "survey responses:",
        len(reliable),
    )

    excluded = (
        len(df)
        - len(reliable)
    )

    print(
        "Rows excluded from relationship analysis:",
        excluded,
    )

    # --------------------------------------------------------
    # Overall exploratory correlations
    # --------------------------------------------------------

    overall = calculate_correlations(
        reliable
    )

    # --------------------------------------------------------
    # Per-service exploratory correlations
    # --------------------------------------------------------

    by_service = build_service_correlations(
        reliable
    )

    # --------------------------------------------------------
    # Extreme months
    # --------------------------------------------------------

    extreme_months = build_extreme_months(
        reliable
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    overall.to_csv(
        OVERALL_FILE,
        index=False,
    )

    by_service.to_csv(
        SERVICE_FILE,
        index=False,
    )

    extreme_months.to_csv(
        EXTREME_MONTHS_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Output
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print(
        "OVERALL EXPLORATORY SPEARMAN CORRELATIONS"
    )
    print("=" * 80)

    print(
        overall.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "CORRELATIONS BY SERVICE"
    )
    print("=" * 80)

    display_columns = [
        "agency",
        "complaint_type",
        "relationship",
        "observations",
        "spearman_correlation",
        "direction",
        "strength",
    ]

    print(
        by_service[
            display_columns
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "LOWEST SATISFACTION MONTH "
        "WITH RELIABLE SURVEY SAMPLE"
    )
    print("=" * 80)

    lowest = extreme_months[
        extreme_months["event_type"]
        == "LOWEST_SATISFACTION"
    ]

    print(
        lowest[
            [
                "agency",
                "complaint_type",
                "year_month",
                "service_requests",
                "avg_resolution_hours",
                "survey_responses",
                "satisfaction_rate_pct",
                "dissatisfaction_rate_pct",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print(
        "IMPORTANT:"
    )

    print(
        "- Correlations are exploratory associations, "
        "not causal evidence."
    )

    print(
        "- Spearman correlation is calculated using "
        "ranked values and does not require scipy."
    )

    print(
        "- Months with fewer than "
        f"{MIN_SURVEY_RESPONSES} survey responses are excluded "
        "from this relationship analysis to reduce unstable "
        "customer-experience rates."
    )

    print(
        "- A weak correlation does not mean a KPI is useless; "
        "different operational and customer metrics may capture "
        "different aspects of service performance."
    )

    print()
    print(
        "Overall correlation file:",
        OVERALL_FILE,
    )

    print(
        "Service correlation file:",
        SERVICE_FILE,
    )

    print(
        "Extreme months file:",
        EXTREME_MONTHS_FILE,
    )

    print()
    print("=" * 80)
    print(
        "OPERATIONAL x CUSTOMER EXPERIENCE "
        "RELATIONSHIP EDA COMPLETE"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()