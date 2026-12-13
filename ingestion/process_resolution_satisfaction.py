from pathlib import Path
import json

import pandas as pd


RAW_FOLDER = Path(
    r"D:\CitySignal_Data\raw\resolution_satisfaction_2024_2026"
)

PROCESSED_FOLDER = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
)

QUALITY_FOLDER = Path(
    r"D:\CitySignal_Data\quality_reports\resolution_satisfaction"
)

PROCESSED_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

QUALITY_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


AGENCY_NAME_MAP = {
    "NYPD": "New York City Police Department",
    "HPD": (
        "Department of Housing Preservation "
        "and Development"
    ),
    "DSNY": "Department of Sanitation",
    "DOT": "Department of Transportation",
    "DPR": "Department of Parks and Recreation",
}


SATISFACTION_SCORE_MAP = {
    "Strongly Disagree": 1,
    "Disagree": 2,
    "Neutral": 3,
    "Agree": 4,
    "Strongly Agree": 5,
}


def load_raw_data():

    files = sorted(
        RAW_FOLDER.glob("part_*.csv")
    )

    if not files:
        raise FileNotFoundError(
            "No Resolution Satisfaction part files found."
        )

    frames = []

    print(
        f"Loading {len(files)} raw part files..."
    )

    for file in files:

        df = pd.read_csv(
            file,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )

        frames.append(df)

    return pd.concat(
        frames,
        ignore_index=True,
    )


def main():

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL RESOLUTION SATISFACTION PROCESSING"
    )
    print("=" * 70)

    df = load_raw_data()

    raw_rows = len(df)

    print()
    print(
        "Raw rows:",
        raw_rows,
    )

    # --------------------------------------------------------
    # 1. Trim string values
    # --------------------------------------------------------

    for column in df.columns:

        df[column] = (
            df[column]
            .astype(str)
            .str.strip()
        )

    # --------------------------------------------------------
    # 2. Remove exact duplicate rows only
    # --------------------------------------------------------

    exact_duplicates = int(
        df.duplicated().sum()
    )

    df = df.drop_duplicates().copy()

    # --------------------------------------------------------
    # 3. Preserve original agency name
    # --------------------------------------------------------

    df["agency_name_original"] = (
        df["agency_name"]
    )

    # --------------------------------------------------------
    # 4. Add standardized agency name
    # --------------------------------------------------------

    df["agency_name_standardized"] = (
        df["agency"]
        .map(AGENCY_NAME_MAP)
        .fillna(df["agency_name"])
    )

    # --------------------------------------------------------
    # 5. Convert year / month
    # --------------------------------------------------------

    df["year"] = pd.to_numeric(
        df["year"],
        errors="coerce",
    ).astype("Int64")

    df["month"] = pd.to_numeric(
        df["month"],
        errors="coerce",
    ).astype("Int64")

    # --------------------------------------------------------
    # 6. Satisfaction score
    # --------------------------------------------------------

    df["satisfaction_score"] = (
        df["overall_satisfaction"]
        .map(SATISFACTION_SCORE_MAP)
        .astype("Int64")
    )

    # --------------------------------------------------------
    # 7. Satisfaction group
    # --------------------------------------------------------

    df["satisfaction_group"] = (
        df["overall_satisfaction"]
        .map(
            {
                "Strongly Disagree": "Dissatisfied",
                "Disagree": "Dissatisfied",
                "Neutral": "Neutral",
                "Agree": "Satisfied",
                "Strongly Agree": "Satisfied",
            }
        )
    )

    # --------------------------------------------------------
    # 8. Binary analysis flags
    # --------------------------------------------------------

    df["is_dissatisfied"] = (
        df["satisfaction_group"]
        .eq("Dissatisfied")
        .astype(int)
    )

    df["is_satisfied"] = (
        df["satisfaction_group"]
        .eq("Satisfied")
        .astype(int)
    )

    # --------------------------------------------------------
    # 9. Preserve meaningful missing dissatisfaction reason
    # --------------------------------------------------------

    df["has_dissatisfaction_reason"] = (
        df["dissatisfaction_reason"]
        .ne("")
        .astype(int)
    )

    # --------------------------------------------------------
    # 10. Create year-month feature
    # --------------------------------------------------------

    df["year_month"] = (
        df["year"]
        .astype(str)
        + "-"
        + df["month"]
        .astype(str)
        .str.zfill(2)
    )

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    processed_rows = len(df)

    duplicate_keys = int(
        df["unique_key"]
        .duplicated()
        .sum()
    )

    invalid_months = int(
        (
            ~df["month"]
            .between(
                1,
                12,
            )
        ).sum()
    )

    invalid_scores = int(
        df["satisfaction_score"]
        .isna()
        .sum()
    )

    agency_name_anomalies = int(
        (
            df["agency_name_original"]
            != df["agency_name_standardized"]
        ).sum()
    )

    # --------------------------------------------------------
    # Save processed dataset
    # --------------------------------------------------------

    output_path = (
        PROCESSED_FOLDER
        / "resolution_satisfaction_2024_2026_processed.csv"
    )

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Quality / processing report
    # --------------------------------------------------------

    report = {
        "raw_rows": raw_rows,
        "processed_rows": processed_rows,
        "exact_duplicates_removed": exact_duplicates,
        "duplicate_unique_keys_after_processing": duplicate_keys,
        "invalid_month_rows": invalid_months,
        "invalid_satisfaction_scores": invalid_scores,
        "agency_name_variants_standardized": (
            agency_name_anomalies
        ),
        "blank_descriptor": int(
            df["descriptor"]
            .eq("")
            .sum()
        ),
        "blank_borough": int(
            df["borough"]
            .eq("")
            .sum()
        ),
        "blank_resolution_description": int(
            df["resolution_description"]
            .eq("")
            .sum()
        ),
        "blank_dissatisfaction_reason": int(
            df["dissatisfaction_reason"]
            .eq("")
            .sum()
        ),
        "output_file": str(
            output_path
        ),
    }

    report_path = (
        QUALITY_FOLDER
        / "resolution_satisfaction_processing_report.json"
    )

    with open(
        report_path,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
        )

    # --------------------------------------------------------
    # Final summary
    # --------------------------------------------------------

    print()
    print(
        "Processed rows:",
        processed_rows,
    )

    print(
        "Exact duplicates removed:",
        exact_duplicates,
    )

    print(
        "Duplicate unique keys:",
        duplicate_keys,
    )

    print(
        "Invalid months:",
        invalid_months,
    )

    print(
        "Invalid satisfaction scores:",
        invalid_scores,
    )

    print(
        "Agency names standardized:",
        agency_name_anomalies,
    )

    print()
    print(
        "Processed file:",
        output_path,
    )

    print(
        "Quality report:",
        report_path,
    )

    print()
    print("=" * 70)
    print(
        "RESOLUTION SATISFACTION PROCESSING COMPLETE"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()