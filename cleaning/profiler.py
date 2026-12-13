import pandas as pd


def profile_data(df):

    report = {}

    # ========================================================
    # BASIC INFORMATION
    # ========================================================

    report["row_count"] = int(
        len(df)
    )

    report["column_count"] = int(
        len(df.columns)
    )

    report["columns"] = (
        df.columns.tolist()
    )

    # ========================================================
    # MISSING VALUES
    # ========================================================

    missing_count = (
        df.isna()
        .sum()
    )

    missing_percentage = (
        df.isna()
        .mean()
        * 100
    )

    report["missing_values"] = {}

    for column in df.columns:

        count = int(
            missing_count[column]
        )

        percentage = float(
            missing_percentage[column]
        )

        if count > 0:

            report["missing_values"][
                column
            ] = {

                "count": count,

                "percentage":
                    round(
                        percentage,
                        2
                    )
            }

        # ========================================================
    # DUPLICATE / REPEATED IDENTIFIER INFORMATION
    # ========================================================

    report["exact_duplicate_row_count"] = int(
        df.duplicated().sum()
    )

    if "unique_key" in df.columns:

        repeated_mask = (
            df["unique_key"]
            .notna()
            & df["unique_key"]
            .duplicated(
                keep=False
            )
        )

        report["repeated_unique_key_row_count"] = int(
            repeated_mask.sum()
        )

        report["repeated_unique_key_value_count"] = int(
            df.loc[
                repeated_mask,
                "unique_key"
            ]
            .nunique()
        )

    else:

        report["repeated_unique_key_row_count"] = None
        report["repeated_unique_key_value_count"] = None

    # ========================================================
    # DATA TYPES
    # ========================================================

    report["data_types"] = {}

    for column in df.columns:

        report[
            "data_types"
        ][column] = str(
            df[column].dtype
        )

    # ========================================================
    # CATEGORICAL COLUMNS
    # ========================================================

    report[
        "categorical_columns"
    ] = {}

    for column in df.columns:

        if (
            df[column].dtype == "object"
        ):

            values = (
                df[column]
                .dropna()
                .astype(str)
                .value_counts()
                .head(20)
                .to_dict()
            )

            report[
                "categorical_columns"
            ][column] = values

    # ========================================================
    # NUMERIC SUMMARY
    # ========================================================

    numeric_columns = (
        df.select_dtypes(
            include="number"
        ).columns
    )

    report[
        "numeric_summary"
    ] = {}

    for column in numeric_columns:

        series = df[column]

        if series.dropna().empty:

            continue

        report[
            "numeric_summary"
        ][column] = {

            "min": float(
                series.min()
            ),

            "max": float(
                series.max()
            ),

            "mean": float(
                series.mean()
            ),

            "median": float(
                series.median()
            )
        }

    # ========================================================
    # DATE RANGE
    # ========================================================

    if "created_date" in df.columns:

        created_dates = pd.to_datetime(
            df["created_date"],
            errors="coerce"
        )

        if created_dates.notna().any():

            report[
                "created_date_range"
            ] = {

                "min":
                    str(
                        created_dates.min()
                    ),

                "max":
                    str(
                        created_dates.max()
                    )
            }

    return report