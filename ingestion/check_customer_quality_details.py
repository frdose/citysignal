from pathlib import Path

import pandas as pd


RAW_FILE = Path(
    r"D:\CitySignal_Data\raw\customer_satisfaction"
    r"\customer_satisfaction_2020_2025.csv"
)


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL CUSTOMER SATISFACTION "
        "SEMANTIC QUALITY CHECK"
    )
    print("=" * 70)

    df = pd.read_csv(
        RAW_FILE,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )

    # --------------------------------------------------------
    # 1. Invalid agent customer service values
    # --------------------------------------------------------

    valid_ratings = {
        "Strongly Disagree",
        "Disagree",
        "Neutral",
        "Agree",
        "Strongly Agree",
    }

    invalid_customer_service = df[
        ~df["agent_customer_service"].isin(
            valid_ratings
        )
    ]

    print()
    print(
        "--- INVALID AGENT CUSTOMER SERVICE VALUES ---"
    )

    print(
        invalid_customer_service[
            [
                "year",
                "campaign",
                "survey_language",
                "agent_customer_service",
                "agent_job_knowledge",
                "overall_satisfaction",
                "answer_satisfaction",
                "nps",
            ]
        ].to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # 2. Invalid / blank agent job knowledge values
    # --------------------------------------------------------

    invalid_job_knowledge = df[
        ~df["agent_job_knowledge"].isin(
            valid_ratings
        )
    ]

    print()
    print(
        "--- INVALID AGENT JOB KNOWLEDGE VALUES ---"
    )

    print(
        invalid_job_knowledge[
            [
                "year",
                "campaign",
                "survey_language",
                "agent_customer_service",
                "agent_job_knowledge",
                "overall_satisfaction",
                "answer_satisfaction",
                "nps",
            ]
        ].to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # 3. Missing NPS
    # --------------------------------------------------------

    missing_nps = df[
        df["nps"]
        .astype(str)
        .str.strip()
        .eq("")
    ]

    print()
    print("--- MISSING NPS ---")

    print(
        "Count:",
        len(missing_nps),
    )

    print()
    print("Missing NPS by year:")

    print(
        missing_nps["year"]
        .value_counts()
        .sort_index()
    )

    print()
    print("Missing NPS by campaign:")

    print(
        missing_nps["campaign"]
        .value_counts()
    )

    print()
    print("Missing NPS by language:")

    print(
        missing_nps["survey_language"]
        .value_counts()
    )

    # --------------------------------------------------------
    # 4. Check year/campaign relationship
    # --------------------------------------------------------

    print()
    print("--- YEAR / CAMPAIGN DISTRIBUTION ---")

    year_campaign = (
        df.groupby(
            [
                "year",
                "campaign",
            ]
        )
        .size()
        .reset_index(
            name="count"
        )
    )

    print(
        year_campaign.to_string(
            index=False
        )
    )

    print()
    print("=" * 70)
    print(
        "CUSTOMER SATISFACTION "
        "SEMANTIC QUALITY CHECK COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()