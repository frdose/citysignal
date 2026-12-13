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

FULL_OUTPUT_FILE = (
    OUTPUT_FOLDER
    / "deterioration_pattern_monthly_screening.csv"
)

CANDIDATE_FILE = (
    OUTPUT_FOLDER
    / "deterioration_candidate_months.csv"
)

SERVICE_SUMMARY_FILE = (
    OUTPUT_FOLDER
    / "deterioration_candidate_summary_by_service.csv"
)


ROLLING_MONTHS = 6

MIN_OPERATIONAL_BASELINE_MONTHS = 6
MIN_CX_BASELINE_MONTHS = 3

MIN_SURVEY_RESPONSES = 100

VOLUME_INCREASE_THRESHOLD_PCT = 20.0
RESOLUTION_INCREASE_THRESHOLD_PCT = 20.0

SATISFACTION_DROP_THRESHOLD_PP = 5.0
DISSATISFACTION_INCREASE_THRESHOLD_PP = 5.0


def prepare_data(df):

    df = df.copy()

    df["agency"] = (
        df["agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["complaint_type"] = (
        df["complaint_type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df = (
        df.sort_values(
            [
                "agency",
                "complaint_type",
                "year",
                "month",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    return df


def add_rolling_baselines(df):

    df = df.copy()

    group_columns = [
        "agency",
        "complaint_type",
    ]

    # --------------------------------------------------------
    # Operational baselines
    # Previous 6 months only - current month is excluded.
    # --------------------------------------------------------

    df["request_baseline_6m"] = (
        df.groupby(
            group_columns
        )["service_requests"]
        .transform(
            lambda series:
                series.shift(1)
                .rolling(
                    window=ROLLING_MONTHS,
                    min_periods=MIN_OPERATIONAL_BASELINE_MONTHS,
                )
                .median()
        )
    )

    df["resolution_baseline_6m"] = (
        df.groupby(
            group_columns
        )["avg_resolution_hours"]
        .transform(
            lambda series:
                series.shift(1)
                .rolling(
                    window=ROLLING_MONTHS,
                    min_periods=MIN_OPERATIONAL_BASELINE_MONTHS,
                )
                .median()
        )
    )

    # --------------------------------------------------------
    # Reliable CX values only
    # --------------------------------------------------------

    reliable_cx = (
        df["survey_responses"]
        .notna()
        &
        (
            df["survey_responses"]
            >= MIN_SURVEY_RESPONSES
        )
    )

    df["reliable_satisfaction_rate"] = (
        df["satisfaction_rate_pct"]
        .where(
            reliable_cx
        )
    )

    df["reliable_dissatisfaction_rate"] = (
        df["dissatisfaction_rate_pct"]
        .where(
            reliable_cx
        )
    )

    # CX baseline uses the previous 6 calendar service-month rows.
    # At least 3 reliable survey months are required.
    df["satisfaction_baseline_6m"] = (
        df.groupby(
            group_columns
        )["reliable_satisfaction_rate"]
        .transform(
            lambda series:
                series.shift(1)
                .rolling(
                    window=ROLLING_MONTHS,
                    min_periods=MIN_CX_BASELINE_MONTHS,
                )
                .median()
        )
    )

    df["dissatisfaction_baseline_6m"] = (
        df.groupby(
            group_columns
        )["reliable_dissatisfaction_rate"]
        .transform(
            lambda series:
                series.shift(1)
                .rolling(
                    window=ROLLING_MONTHS,
                    min_periods=MIN_CX_BASELINE_MONTHS,
                )
                .median()
        )
    )

    return df


def add_change_metrics(df):

    df = df.copy()

    df["request_vs_baseline_pct"] = (
        (
            df["service_requests"]
            / df["request_baseline_6m"]
            - 1
        )
        * 100
    ).round(2)

    df["resolution_vs_baseline_pct"] = (
        (
            df["avg_resolution_hours"]
            / df["resolution_baseline_6m"]
            - 1
        )
        * 100
    ).round(2)

    df["satisfaction_vs_baseline_pp"] = (
        df["satisfaction_rate_pct"]
        - df["satisfaction_baseline_6m"]
    ).round(2)

    df["dissatisfaction_vs_baseline_pp"] = (
        df["dissatisfaction_rate_pct"]
        - df["dissatisfaction_baseline_6m"]
    ).round(2)

    return df


def add_deterioration_signals(df):

    df = df.copy()

    # --------------------------------------------------------
    # Signal 1: Demand pressure
    # --------------------------------------------------------

    df["demand_pressure_signal"] = (
        df["request_baseline_6m"]
        .notna()
        &
        (
            df["request_vs_baseline_pct"]
            >= VOLUME_INCREASE_THRESHOLD_PCT
        )
    )

    # --------------------------------------------------------
    # Signal 2: Operational delay
    # --------------------------------------------------------

    df["operational_delay_signal"] = (
        df["resolution_baseline_6m"]
        .notna()
        &
        (
            df["resolution_vs_baseline_pct"]
            >= RESOLUTION_INCREASE_THRESHOLD_PCT
        )
    )

    # --------------------------------------------------------
    # Signal 3: Customer-experience deterioration
    # Satisfaction and dissatisfaction are treated as
    # one CX signal, not counted twice.
    # --------------------------------------------------------

    current_cx_reliable = (
        df["survey_responses"]
        .notna()
        &
        (
            df["survey_responses"]
            >= MIN_SURVEY_RESPONSES
        )
    )

    satisfaction_drop = (
        current_cx_reliable
        &
        df["satisfaction_baseline_6m"]
        .notna()
        &
        (
            df["satisfaction_vs_baseline_pp"]
            <= -SATISFACTION_DROP_THRESHOLD_PP
        )
    )

    dissatisfaction_increase = (
        current_cx_reliable
        &
        df["dissatisfaction_baseline_6m"]
        .notna()
        &
        (
            df["dissatisfaction_vs_baseline_pp"]
            >= DISSATISFACTION_INCREASE_THRESHOLD_PP
        )
    )

    df["cx_deterioration_signal"] = (
        satisfaction_drop
        |
        dissatisfaction_increase
    )

    df["deterioration_signal_count"] = (
        df[
            [
                "demand_pressure_signal",
                "operational_delay_signal",
                "cx_deterioration_signal",
            ]
        ]
        .sum(
            axis=1
        )
        .astype(int)
    )

    return df


def classify_screening(signal_count):

    if signal_count == 0:
        return "NO_SCREENING_SIGNAL"

    if signal_count == 1:
        return "SINGLE_SIGNAL_WATCH"

    if signal_count == 2:
        return "MULTI_SIGNAL_CANDIDATE"

    return "STRONG_MULTI_SIGNAL_CANDIDATE"


def add_screening_classification(df):

    df = df.copy()

    df["eda_screening_class"] = (
        df["deterioration_signal_count"]
        .apply(
            classify_screening
        )
    )

    # --------------------------------------------------------
    # Recent-data maturity caution
    # Mark the latest two months dynamically.
    # --------------------------------------------------------

    unique_months = sorted(
        df["year_month"]
        .dropna()
        .unique()
        .tolist()
    )

    recent_months = set(
        unique_months[-2:]
    )

    df["recent_data_maturity_caution"] = (
        df["year_month"]
        .isin(
            recent_months
        )
    )

    return df


def build_service_summary(df):

    summary = (
        df.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )
        .agg(
            months_analyzed=(
                "year_month",
                "size",
            ),

            single_signal_months=(
                "deterioration_signal_count",
                lambda x:
                    int(
                        (x == 1).sum()
                    ),
            ),

            multi_signal_candidate_months=(
                "deterioration_signal_count",
                lambda x:
                    int(
                        (x >= 2).sum()
                    ),
            ),

            strong_multi_signal_months=(
                "deterioration_signal_count",
                lambda x:
                    int(
                        (x == 3).sum()
                    ),
            ),

            demand_pressure_months=(
                "demand_pressure_signal",
                "sum",
            ),

            operational_delay_months=(
                "operational_delay_signal",
                "sum",
            ),

            cx_deterioration_months=(
                "cx_deterioration_signal",
                "sum",
            ),
        )
        .reset_index()
    )

    return summary


def main():

    print()
    print("=" * 85)
    print(
        "CITYSIGNAL STAGE 2 - "
        "DETERIORATION PATTERN SCREENING EDA"
    )
    print("=" * 85)

    df = pd.read_csv(
        MONTHLY_FILE,
        low_memory=False,
    )

    df = prepare_data(
        df
    )

    duplicate_groups = int(
        df.duplicated(
            subset=[
                "year_month",
                "agency",
                "complaint_type",
            ]
        ).sum()
    )

    print()
    print(
        "Monthly service rows:",
        len(df),
    )

    print(
        "Duplicate service-month groups:",
        duplicate_groups,
    )

    assert duplicate_groups == 0

    df = add_rolling_baselines(
        df
    )

    df = add_change_metrics(
        df
    )

    df = add_deterioration_signals(
        df
    )

    df = add_screening_classification(
        df
    )

    candidates = df[
        df["deterioration_signal_count"]
        >= 2
    ].copy()

    service_summary = (
        build_service_summary(
            df
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    df.to_csv(
        FULL_OUTPUT_FILE,
        index=False,
    )

    candidates.to_csv(
        CANDIDATE_FILE,
        index=False,
    )

    service_summary.to_csv(
        SERVICE_SUMMARY_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Output
    # --------------------------------------------------------

    operational_baseline_ready = int(
        (
            df["request_baseline_6m"]
            .notna()
            &
            df["resolution_baseline_6m"]
            .notna()
        ).sum()
    )

    cx_baseline_ready = int(
        (
            df["satisfaction_baseline_6m"]
            .notna()
            &
            df["dissatisfaction_baseline_6m"]
            .notna()
        ).sum()
    )

    print(
        "Rows with operational 6-month baseline:",
        operational_baseline_ready,
    )

    print(
        "Rows with usable CX rolling baseline:",
        cx_baseline_ready,
    )

    print()
    print(
        "Multi-signal deterioration candidates:",
        len(candidates),
    )

    print(
        "Strong 3-signal candidates:",
        int(
            (
                candidates[
                    "deterioration_signal_count"
                ]
                == 3
            ).sum()
        ),
    )

    print()
    print("=" * 85)
    print(
        "DETERIORATION SCREENING SUMMARY BY SERVICE"
    )
    print("=" * 85)

    print(
        service_summary.to_string(
            index=False
        )
    )

    print()
    print("=" * 85)
    print(
        "TOP MULTI-SIGNAL CANDIDATE MONTHS"
    )
    print("=" * 85)

    if len(candidates) == 0:

        print(
            "No multi-signal candidates found."
        )

    else:

        display_candidates = (
            candidates.sort_values(
                [
                    "deterioration_signal_count",
                    "cx_deterioration_signal",
                    "operational_delay_signal",
                    "demand_pressure_signal",
                    "year_month",
                ],
                ascending=[
                    False,
                    False,
                    False,
                    False,
                    False,
                ],
            )
            .head(20)
        )

        columns = [
            "agency",
            "complaint_type",
            "year_month",
            "service_requests",
            "request_vs_baseline_pct",
            "avg_resolution_hours",
            "resolution_vs_baseline_pct",
            "survey_responses",
            "satisfaction_rate_pct",
            "satisfaction_vs_baseline_pp",
            "dissatisfaction_rate_pct",
            "dissatisfaction_vs_baseline_pp",
            "demand_pressure_signal",
            "operational_delay_signal",
            "cx_deterioration_signal",
            "deterioration_signal_count",
            "eda_screening_class",
            "recent_data_maturity_caution",
        ]

        print(
            display_candidates[
                columns
            ].to_string(
                index=False
            )
        )

    print()
    print("=" * 85)
    print(
        "TOP CANDIDATES WITHIN EACH SERVICE"
    )
    print("=" * 85)

    if len(candidates) == 0:

        print(
            "No candidates available."
        )

    else:

        top_by_service = (
            candidates.sort_values(
                [
                    "agency",
                    "complaint_type",
                    "deterioration_signal_count",
                    "year_month",
                ],
                ascending=[
                    True,
                    True,
                    False,
                    False,
                ],
            )
            .groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )
            .head(3)
        )

        print(
            top_by_service[
                [
                    "agency",
                    "complaint_type",
                    "year_month",
                    "deterioration_signal_count",
                    "demand_pressure_signal",
                    "operational_delay_signal",
                    "cx_deterioration_signal",
                    "recent_data_maturity_caution",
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
        "- These are EDA screening candidates, "
        "not production alerts or final risk levels."
    )

    print(
        "- Thresholds are exploratory and will not become "
        "Decision Agent rules without later validation."
    )

    print(
        "- Satisfaction and dissatisfaction are combined into "
        "one CX deterioration signal so customer experience "
        "is not double-counted."
    )

    print(
        "- Closure rate and unresolved rate are not used in "
        "this screening because recent request cohorts can "
        "have data-maturity bias."
    )

    print(
        "- The latest two months are marked with a "
        "recent-data maturity caution."
    )

    print()
    print(
        "Full screening table:",
        FULL_OUTPUT_FILE,
    )

    print(
        "Candidate months:",
        CANDIDATE_FILE,
    )

    print(
        "Service summary:",
        SERVICE_SUMMARY_FILE,
    )

    print()
    print("=" * 85)
    print(
        "DETERIORATION PATTERN SCREENING EDA COMPLETE"
    )
    print("=" * 85)


if __name__ == "__main__":
    main()