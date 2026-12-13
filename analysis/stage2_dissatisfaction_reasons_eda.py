from pathlib import Path

import pandas as pd


RESOLUTION_FILE = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
    r"\resolution_satisfaction_2024_2026_processed.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

OVERALL_REASON_FILE = (
    OUTPUT_FOLDER
    / "dissatisfaction_reason_overall.csv"
)

THEME_FILE = (
    OUTPUT_FOLDER
    / "dissatisfaction_theme_overall.csv"
)

SERVICE_THEME_FILE = (
    OUTPUT_FOLDER
    / "dissatisfaction_theme_by_service.csv"
)

BOROUGH_THEME_FILE = (
    OUTPUT_FOLDER
    / "dissatisfaction_theme_by_borough.csv"
)

SERVICE_TOP_REASON_FILE = (
    OUTPUT_FOLDER
    / "top_named_dissatisfaction_reason_by_service.csv"
)


COMMON_START = "2024-01"
COMMON_END = "2026-09"


CORE_BOROUGHS = [
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
]


REASON_THEME_MAP = {
    "Other":
        "OTHER",

    "The Agency did not correct the issue.":
        "ISSUE_NOT_CORRECTED",

    (
        "The Agency did not correct the issue and this "
        "Service Request should be reopened."
    ):
        "ISSUE_NOT_CORRECTED",

    (
        "Status updates were unhelpful, inaccurate, "
        "incomplete, and/or confusing."
    ):
        "STATUS_COMMUNICATION",

    "The Agency did not provide enough status updates.":
        "STATUS_COMMUNICATION",

    (
        "The Agency corrected the issue, but they took "
        "too long to respond."
    ):
        "SLOW_RESPONSE",

    (
        "The Agency said I did not provide complete or "
        "accurate information, but I did."
    ):
        "INFORMATION_DISPUTE",

    (
        "The Agency corrected the issue, but the work "
        "they did was unsatisfactory."
    ):
        "UNSATISFACTORY_WORK",
}


def normalize(df):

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

    df["borough_analysis"] = (
        df["borough"]
        .fillna("UNKNOWN")
        .astype(str)
        .str.strip()
        .str.upper()
        .replace(
            {
                "": "UNKNOWN",
                "UNSPECIFIED": "UNKNOWN",
            }
        )
    )

    df["dissatisfaction_reason_clean"] = (
        df["dissatisfaction_reason"]
        .astype("string")
        .str.strip()
    )

    return df


def build_overall_reason_distribution(reason_df):

    overall = (
        reason_df.groupby(
            "dissatisfaction_reason_clean"
        )
        .size()
        .reset_index(
            name="responses"
        )
    )

    total = (
        overall["responses"]
        .sum()
    )

    overall["share_of_provided_reasons_pct"] = (
        overall["responses"]
        / total
        * 100
    ).round(2)

    overall = (
        overall.sort_values(
            "responses",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return overall


def build_theme_distribution(reason_df):

    theme = (
        reason_df.groupby(
            "reason_theme"
        )
        .size()
        .reset_index(
            name="responses"
        )
    )

    total = (
        theme["responses"]
        .sum()
    )

    theme["share_of_provided_reasons_pct"] = (
        theme["responses"]
        / total
        * 100
    ).round(2)

    theme = (
        theme.sort_values(
            "responses",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return theme


def build_service_theme_distribution(
    dissatisfied,
    reason_df,
):

    dissatisfied_by_service = (
        dissatisfied.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )
        .size()
        .reset_index(
            name="dissatisfied_responses"
        )
    )

    provided_by_service = (
        reason_df.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )
        .size()
        .reset_index(
            name="responses_with_reason"
        )
    )

    service_theme = (
        reason_df.groupby(
            [
                "agency",
                "complaint_type",
                "reason_theme",
            ]
        )
        .size()
        .reset_index(
            name="reason_responses"
        )
    )

    service_theme = service_theme.merge(
        dissatisfied_by_service,
        on=[
            "agency",
            "complaint_type",
        ],
        how="left",
        validate="many_to_one",
    )

    service_theme = service_theme.merge(
        provided_by_service,
        on=[
            "agency",
            "complaint_type",
        ],
        how="left",
        validate="many_to_one",
    )

    service_theme["reason_coverage_pct"] = (
        service_theme["responses_with_reason"]
        / service_theme["dissatisfied_responses"]
        * 100
    ).round(2)

    service_theme[
        "theme_share_of_provided_reasons_pct"
    ] = (
        service_theme["reason_responses"]
        / service_theme["responses_with_reason"]
        * 100
    ).round(2)

    service_theme = (
        service_theme.sort_values(
            [
                "agency",
                "complaint_type",
                "reason_responses",
            ],
            ascending=[
                True,
                True,
                False,
            ],
        )
        .reset_index(
            drop=True
        )
    )

    return service_theme


def build_borough_theme_distribution(
    reason_df,
):

    borough_df = reason_df[
        reason_df["borough_analysis"].isin(
            CORE_BOROUGHS
        )
    ].copy()

    borough_totals = (
        borough_df.groupby(
            "borough_analysis"
        )
        .size()
        .reset_index(
            name="responses_with_reason"
        )
    )

    borough_theme = (
        borough_df.groupby(
            [
                "borough_analysis",
                "reason_theme",
            ]
        )
        .size()
        .reset_index(
            name="reason_responses"
        )
    )

    borough_theme = borough_theme.merge(
        borough_totals,
        on="borough_analysis",
        how="left",
        validate="many_to_one",
    )

    borough_theme[
        "theme_share_of_provided_reasons_pct"
    ] = (
        borough_theme["reason_responses"]
        / borough_theme["responses_with_reason"]
        * 100
    ).round(2)

    borough_theme = (
        borough_theme.sort_values(
            [
                "borough_analysis",
                "reason_responses",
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

    return borough_theme


def build_top_named_reason_by_service(reason_df):

    # Exclude generic "Other" so we can identify
    # the most informative named reason.
    named = reason_df[
        reason_df["reason_theme"] != "OTHER"
    ].copy()

    grouped = (
        named.groupby(
            [
                "agency",
                "complaint_type",
                "dissatisfaction_reason_clean",
            ]
        )
        .size()
        .reset_index(
            name="responses"
        )
    )

    idx = (
        grouped.groupby(
            [
                "agency",
                "complaint_type",
            ]
        )["responses"]
        .idxmax()
    )

    result = (
        grouped.loc[idx]
        .sort_values(
            [
                "agency",
                "complaint_type",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    return result


def main():

    print()
    print("=" * 80)
    print(
        "CITYSIGNAL STAGE 2 - DISSATISFACTION REASONS EDA"
    )
    print("=" * 80)

    df = pd.read_csv(
        RESOLUTION_FILE,
        low_memory=False,
    )

    df = normalize(df)

    # --------------------------------------------------------
    # Common analytical window
    # --------------------------------------------------------

    df = df[
        df["year_month"].between(
            COMMON_START,
            COMMON_END,
        )
    ].copy()

    dissatisfied = df[
        df["is_dissatisfied"] == 1
    ].copy()

    reason_df = dissatisfied[
        dissatisfied[
            "has_dissatisfaction_reason"
        ] == 1
    ].copy()

    reason_df["reason_theme"] = (
        reason_df[
            "dissatisfaction_reason_clean"
        ]
        .map(REASON_THEME_MAP)
        .fillna("UNMAPPED")
    )

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    total_responses = len(df)

    dissatisfied_count = len(
        dissatisfied
    )

    reason_count = len(
        reason_df
    )

    dissatisfied_without_reason = (
        dissatisfied_count
        - reason_count
    )

    reason_coverage_pct = (
        reason_count
        / dissatisfied_count
        * 100
    )

    non_dissatisfied_with_reason = int(
        (
            (df["is_dissatisfied"] == 0)
            &
            (df["has_dissatisfaction_reason"] == 1)
        ).sum()
    )

    unmapped_reasons = int(
        (
            reason_df["reason_theme"]
            == "UNMAPPED"
        ).sum()
    )

    print()
    print(
        "Common analytical window:",
        COMMON_START,
        "to",
        COMMON_END,
    )

    print(
        "Total Resolution Satisfaction responses:",
        total_responses,
    )

    print(
        "Dissatisfied responses:",
        dissatisfied_count,
    )

    print(
        "Dissatisfied responses with reason:",
        reason_count,
    )

    print(
        "Dissatisfied responses without reason:",
        dissatisfied_without_reason,
    )

    print(
        "Reason coverage among dissatisfied:",
        round(
            reason_coverage_pct,
            2,
        ),
        "%",
    )

    print(
        "Non-dissatisfied responses with reason:",
        non_dissatisfied_with_reason,
    )

    print(
        "Unmapped reason rows:",
        unmapped_reasons,
    )

    # --------------------------------------------------------
    # Build analytical tables
    # --------------------------------------------------------

    overall = build_overall_reason_distribution(
        reason_df
    )

    theme = build_theme_distribution(
        reason_df
    )

    service_theme = (
        build_service_theme_distribution(
            dissatisfied,
            reason_df,
        )
    )

    borough_theme = (
        build_borough_theme_distribution(
            reason_df
        )
    )

    top_named_reason = (
        build_top_named_reason_by_service(
            reason_df
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    overall.to_csv(
        OVERALL_REASON_FILE,
        index=False,
    )

    theme.to_csv(
        THEME_FILE,
        index=False,
    )

    service_theme.to_csv(
        SERVICE_THEME_FILE,
        index=False,
    )

    borough_theme.to_csv(
        BOROUGH_THEME_FILE,
        index=False,
    )

    top_named_reason.to_csv(
        SERVICE_TOP_REASON_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Output
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print(
        "OVERALL DISSATISFACTION REASONS"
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
        "DISSATISFACTION THEMES"
    )
    print("=" * 80)

    print(
        theme.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "TOP NAMED REASON BY SERVICE "
        "(EXCLUDING 'OTHER')"
    )
    print("=" * 80)

    print(
        top_named_reason.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "TOP THEME BY SERVICE"
    )
    print("=" * 80)

    top_theme = (
        service_theme.loc[
            service_theme.groupby(
                [
                    "agency",
                    "complaint_type",
                ]
            )["reason_responses"]
            .idxmax()
        ]
        [
            [
                "agency",
                "complaint_type",
                "reason_theme",
                "reason_responses",
                "theme_share_of_provided_reasons_pct",
                "reason_coverage_pct",
            ]
        ]
    )

    print(
        top_theme.to_string(
            index=False
        )
    )

    print()
    print(
        "Overall reason distribution saved to:",
        OVERALL_REASON_FILE,
    )

    print(
        "Theme distribution saved to:",
        THEME_FILE,
    )

    print(
        "Service-theme distribution saved to:",
        SERVICE_THEME_FILE,
    )

    print(
        "Borough-theme distribution saved to:",
        BOROUGH_THEME_FILE,
    )

    print(
        "Top named service reason saved to:",
        SERVICE_TOP_REASON_FILE,
    )

    print()
    print("=" * 80)
    print(
        "DISSATISFACTION REASONS EDA COMPLETE"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()