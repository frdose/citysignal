from pathlib import Path

import pandas as pd


CUSTOMER_FILE = Path(
    r"D:\CitySignal_Data\processed\customer_satisfaction"
    r"\customer_satisfaction_2020_2025_processed.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

YEARLY_FILE = (
    OUTPUT_FOLDER
    / "customer_satisfaction_yearly_summary.csv"
)

CORE_FILE = (
    OUTPUT_FOLDER
    / "customer_satisfaction_core_2024_2025_summary.csv"
)

LANGUAGE_FILE = (
    OUTPUT_FOLDER
    / "customer_satisfaction_language_context_2024_2025.csv"
)

CAMPAIGN_FILE = (
    OUTPUT_FOLDER
    / "customer_satisfaction_campaign_context.csv"
)

DIMENSION_FILE = (
    OUTPUT_FOLDER
    / "customer_satisfaction_core_dimension_summary.csv"
)


CORE_START_YEAR = 2024
CORE_END_YEAR = 2025

MIN_LANGUAGE_RESPONSES = 100


RATING_COLUMNS = {
    "overall_satisfaction_score":
        "Overall Satisfaction",

    "wait_time_score":
        "Wait Time Rating",

    "agent_customer_service_score":
        "Agent Customer Service",

    "agent_job_knowledge_score":
        "Agent Job Knowledge",

    "answer_satisfaction_score":
        "Answer Satisfaction",
}


def prepare_data(df):

    df = df.copy()

    df["year"] = pd.to_numeric(
        df["year"],
        errors="coerce",
    ).astype("Int64")

    df["survey_language_analysis"] = (
        df["survey_language"]
        .fillna("MISSING")
        .astype(str)
        .str.strip()
    )

    df["nps_category_analysis"] = (
        df["nps_category"]
        .fillna("MISSING")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["is_promoter"] = (
        df["nps_category_analysis"]
        .eq("PROMOTER")
        .astype(int)
    )

    df["is_passive"] = (
        df["nps_category_analysis"]
        .eq("PASSIVE")
        .astype(int)
    )

    df["is_detractor"] = (
        df["nps_category_analysis"]
        .eq("DETRACTOR")
        .astype(int)
    )

    return df


def add_nps_metrics(summary):

    summary = summary.copy()

    summary["nps_coverage_pct"] = (
        summary["valid_nps_responses"]
        / summary["survey_responses"]
        * 100
    ).round(2)

    summary["official_nps"] = (
        (
            summary["promoters"]
            - summary["detractors"]
        )
        / summary["valid_nps_responses"]
        * 100
    ).round(2)

    return summary


def build_yearly_summary(df):

    yearly = (
        df.groupby(
            "year"
        )
        .agg(
            survey_responses=(
                "year",
                "size",
            ),

            overall_satisfaction_avg=(
                "overall_satisfaction_score",
                "mean",
            ),

            wait_time_rating_avg=(
                "wait_time_score",
                "mean",
            ),

            agent_customer_service_avg=(
                "agent_customer_service_score",
                "mean",
            ),

            agent_job_knowledge_avg=(
                "agent_job_knowledge_score",
                "mean",
            ),

            answer_satisfaction_avg=(
                "answer_satisfaction_score",
                "mean",
            ),

            valid_nps_responses=(
                "has_nps",
                "sum",
            ),

            avg_nps_score=(
                "nps_score",
                "mean",
            ),

            promoters=(
                "is_promoter",
                "sum",
            ),

            passives=(
                "is_passive",
                "sum",
            ),

            detractors=(
                "is_detractor",
                "sum",
            ),

            nonstandard_rating_rows=(
                "has_nonstandard_rating",
                "sum",
            ),
        )
        .reset_index()
    )

    yearly = add_nps_metrics(
        yearly
    )

    numeric_to_round = [
        "overall_satisfaction_avg",
        "wait_time_rating_avg",
        "agent_customer_service_avg",
        "agent_job_knowledge_avg",
        "answer_satisfaction_avg",
        "avg_nps_score",
    ]

    yearly[
        numeric_to_round
    ] = (
        yearly[
            numeric_to_round
        ]
        .round(3)
    )

    return yearly


def build_core_summary(core):

    summary = pd.DataFrame(
        {
            "period": [
                "2024-2025"
            ],

            "survey_responses": [
                len(core)
            ],

            "overall_satisfaction_avg": [
                core[
                    "overall_satisfaction_score"
                ].mean()
            ],

            "wait_time_rating_avg": [
                core[
                    "wait_time_score"
                ].mean()
            ],

            "agent_customer_service_avg": [
                core[
                    "agent_customer_service_score"
                ].mean()
            ],

            "agent_job_knowledge_avg": [
                core[
                    "agent_job_knowledge_score"
                ].mean()
            ],

            "answer_satisfaction_avg": [
                core[
                    "answer_satisfaction_score"
                ].mean()
            ],

            "valid_nps_responses": [
                int(
                    core[
                        "has_nps"
                    ].sum()
                )
            ],

            "avg_nps_score": [
                core[
                    "nps_score"
                ].mean()
            ],

            "promoters": [
                int(
                    core[
                        "is_promoter"
                    ].sum()
                )
            ],

            "passives": [
                int(
                    core[
                        "is_passive"
                    ].sum()
                )
            ],

            "detractors": [
                int(
                    core[
                        "is_detractor"
                    ].sum()
                )
            ],

            "nonstandard_rating_rows": [
                int(
                    core[
                        "has_nonstandard_rating"
                    ].sum()
                )
            ],
        }
    )

    summary = add_nps_metrics(
        summary
    )

    numeric_to_round = [
        "overall_satisfaction_avg",
        "wait_time_rating_avg",
        "agent_customer_service_avg",
        "agent_job_knowledge_avg",
        "answer_satisfaction_avg",
        "avg_nps_score",
    ]

    summary[
        numeric_to_round
    ] = (
        summary[
            numeric_to_round
        ]
        .round(3)
    )

    return summary


def build_dimension_summary(core):

    rows = []

    for column, label in (
        RATING_COLUMNS.items()
    ):

        valid = (
            core[column]
            .dropna()
        )

        rows.append(
            {
                "dimension": label,
                "valid_responses": len(valid),
                "average_score": round(
                    valid.mean(),
                    3,
                ),
                "minimum_score": valid.min(),
                "maximum_score": valid.max(),
            }
        )

    summary = pd.DataFrame(
        rows
    )

    summary["rank_best"] = (
        summary[
            "average_score"
        ]
        .rank(
            method="dense",
            ascending=False,
        )
        .astype(int)
    )

    summary = (
        summary.sort_values(
            "rank_best"
        )
        .reset_index(
            drop=True
        )
    )

    return summary


def build_language_context(core):

    language = (
        core.groupby(
            "survey_language_analysis"
        )
        .agg(
            survey_responses=(
                "year",
                "size",
            ),

            overall_satisfaction_avg=(
                "overall_satisfaction_score",
                "mean",
            ),

            wait_time_rating_avg=(
                "wait_time_score",
                "mean",
            ),

            agent_customer_service_avg=(
                "agent_customer_service_score",
                "mean",
            ),

            answer_satisfaction_avg=(
                "answer_satisfaction_score",
                "mean",
            ),

            valid_nps_responses=(
                "has_nps",
                "sum",
            ),

            promoters=(
                "is_promoter",
                "sum",
            ),

            detractors=(
                "is_detractor",
                "sum",
            ),
        )
        .reset_index()
    )

    total = (
        language[
            "survey_responses"
        ].sum()
    )

    language["response_share_pct"] = (
        language["survey_responses"]
        / total
        * 100
    ).round(2)

    language["official_nps"] = (
        (
            language["promoters"]
            - language["detractors"]
        )
        / language["valid_nps_responses"]
        * 100
    ).round(2)

    rating_columns = [
        "overall_satisfaction_avg",
        "wait_time_rating_avg",
        "agent_customer_service_avg",
        "answer_satisfaction_avg",
    ]

    language[
        rating_columns
    ] = (
        language[
            rating_columns
        ]
        .round(3)
    )

    language = (
        language.sort_values(
            "survey_responses",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return language


def build_campaign_context(df):

    campaign = (
        df.groupby(
            [
                "year",
                "campaign",
            ],
            dropna=False,
        )
        .size()
        .reset_index(
            name="survey_responses"
        )
    )

    campaign = (
        campaign.sort_values(
            [
                "year",
                "survey_responses",
            ],
            ascending=[
                True,
                False,
            ],
        )
        .reset_index(
            drop=True
        )
    )

    return campaign


def main():

    print()
    print("=" * 80)
    print(
        "CITYSIGNAL STAGE 2 - "
        "CUSTOMER SATISFACTION SURVEY EDA"
    )
    print("=" * 80)

    df = pd.read_csv(
        CUSTOMER_FILE,
        low_memory=False,
    )

    df = prepare_data(
        df
    )

    core = df[
        df["year"].between(
            CORE_START_YEAR,
            CORE_END_YEAR,
        )
    ].copy()

    # --------------------------------------------------------
    # Validation / context
    # --------------------------------------------------------

    print()
    print(
        "Total survey responses:",
        len(df),
    )

    print(
        "Years:",
        sorted(
            df["year"]
            .dropna()
            .astype(int)
            .unique()
            .tolist()
        ),
    )

    print(
        "Core 2024-2025 responses:",
        len(core),
    )

    print()
    print(
        "Channel values:",
        df["channel"]
        .dropna()
        .unique()
        .tolist(),
    )

    print(
        "Survey type values:",
        df["survey_type"]
        .dropna()
        .unique()
        .tolist(),
    )

    print()
    print(
        "Valid NPS responses:",
        int(
            df["has_nps"]
            .sum()
        ),
    )

    print(
        "Missing NPS responses:",
        int(
            (
                df["has_nps"]
                == 0
            ).sum()
        ),
    )

    # --------------------------------------------------------
    # Build outputs
    # --------------------------------------------------------

    yearly = build_yearly_summary(
        df.copy()
    )

    core_summary = build_core_summary(
        core.copy()
    )

    dimension_summary = (
        build_dimension_summary(
            core.copy()
        )
    )

    language_context = (
        build_language_context(
            core.copy()
        )
    )

    campaign_context = (
        build_campaign_context(
            df.copy()
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    yearly.to_csv(
        YEARLY_FILE,
        index=False,
    )

    core_summary.to_csv(
        CORE_FILE,
        index=False,
    )

    dimension_summary.to_csv(
        DIMENSION_FILE,
        index=False,
    )

    language_context.to_csv(
        LANGUAGE_FILE,
        index=False,
    )

    campaign_context.to_csv(
        CAMPAIGN_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Output
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print(
        "YEARLY CUSTOMER EXPERIENCE SUMMARY"
    )
    print("=" * 80)

    display_columns = [
        "year",
        "survey_responses",
        "overall_satisfaction_avg",
        "wait_time_rating_avg",
        "agent_customer_service_avg",
        "agent_job_knowledge_avg",
        "answer_satisfaction_avg",
        "official_nps",
        "nps_coverage_pct",
    ]

    print(
        yearly[
            display_columns
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "CITYSIGNAL CORE PERIOD: 2024-2025"
    )
    print("=" * 80)

    print(
        core_summary.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "CUSTOMER EXPERIENCE DIMENSIONS "
        "- CORE PERIOD"
    )
    print("=" * 80)

    print(
        dimension_summary.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "2024 -> 2025 CHANGE"
    )
    print("=" * 80)

    row_2024 = (
        yearly[
            yearly["year"] == 2024
        ].iloc[0]
    )

    row_2025 = (
        yearly[
            yearly["year"] == 2025
        ].iloc[0]
    )

    change_metrics = {
        "Overall satisfaction score":
            (
                row_2025[
                    "overall_satisfaction_avg"
                ]
                -
                row_2024[
                    "overall_satisfaction_avg"
                ]
            ),

        "Wait time rating":
            (
                row_2025[
                    "wait_time_rating_avg"
                ]
                -
                row_2024[
                    "wait_time_rating_avg"
                ]
            ),

        "Agent customer service":
            (
                row_2025[
                    "agent_customer_service_avg"
                ]
                -
                row_2024[
                    "agent_customer_service_avg"
                ]
            ),

        "Agent job knowledge":
            (
                row_2025[
                    "agent_job_knowledge_avg"
                ]
                -
                row_2024[
                    "agent_job_knowledge_avg"
                ]
            ),

        "Answer satisfaction":
            (
                row_2025[
                    "answer_satisfaction_avg"
                ]
                -
                row_2024[
                    "answer_satisfaction_avg"
                ]
            ),

        "Official NPS":
            (
                row_2025[
                    "official_nps"
                ]
                -
                row_2024[
                    "official_nps"
                ]
            ),
    }

    for metric, change in (
        change_metrics.items()
    ):

        print(
            metric,
            ":",
            round(
                change,
                3,
            ),
        )

    print()
    print("=" * 80)
    print(
        "LANGUAGE CONTEXT "
        f"(MIN {MIN_LANGUAGE_RESPONSES} RESPONSES)"
    )
    print("=" * 80)

    reliable_languages = (
        language_context[
            language_context[
                "survey_responses"
            ]
            >= MIN_LANGUAGE_RESPONSES
        ]
    )

    print(
        reliable_languages[
            [
                "survey_language_analysis",
                "survey_responses",
                "response_share_pct",
                "overall_satisfaction_avg",
                "wait_time_rating_avg",
                "agent_customer_service_avg",
                "answer_satisfaction_avg",
                "official_nps",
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
        "wait_time_rating_avg is a customer perception "
        "rating from 1 to 5, not actual waiting time."
    )

    print(
        "Language results are descriptive context only "
        "and are not treated as causal evidence."
    )

    print(
        "The Customer Satisfaction Survey is an independent "
        "citywide NYC311 Call Center dataset and is not joined "
        "to individual services, agencies, or boroughs."
    )

    print()
    print(
        "Yearly summary saved to:",
        YEARLY_FILE,
    )

    print(
        "Core summary saved to:",
        CORE_FILE,
    )

    print(
        "Dimension summary saved to:",
        DIMENSION_FILE,
    )

    print(
        "Language context saved to:",
        LANGUAGE_FILE,
    )

    print(
        "Campaign context saved to:",
        CAMPAIGN_FILE,
    )

    print()
    print("=" * 80)
    print(
        "CUSTOMER SATISFACTION SURVEY EDA COMPLETE"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()