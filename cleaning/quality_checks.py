import pandas as pd


def run_quality_checks(df):
    """
    Run deterministic pre-cleaning quality checks.

    This function does not modify the data.
    It returns a structured report that can be used
    by the CitySignal Data Quality Agent.
    """

    checks = {}

    # ========================================================
    # BASIC INFORMATION
    # ========================================================

    checks["row_count"] = int(len(df))
    checks["column_count"] = int(len(df.columns))

    # ========================================================
    # DUPLICATE / IDENTIFIER CHECK
    # ========================================================

    # Count rows that are completely identical.
    # These are safe candidates for removal.
    checks["exact_duplicate_row_count"] = int(
        df.duplicated().sum()
    )

    identifier_column = None

    if "unique_key" in df.columns:
        identifier_column = "unique_key"

    elif "uid" in df.columns:
        identifier_column = "uid"

    checks["identifier_column"] = identifier_column

    if identifier_column:

        repeated_mask = (
            df[identifier_column]
            .notna()
            & df[identifier_column]
            .duplicated(
                keep=False
            )
        )

        checks["repeated_identifier_row_count"] = int(
            repeated_mask.sum()
        )

        checks["repeated_identifier_value_count"] = int(
            df.loc[
                repeated_mask,
                identifier_column
            ]
            .nunique()
        )

        checks["missing_identifier_count"] = int(
            df[identifier_column]
            .isna()
            .sum()
        )

    else:

        checks["repeated_identifier_row_count"] = None
        checks["repeated_identifier_value_count"] = None
        checks["missing_identifier_count"] = None

    # ========================================================
    # CREATED DATE CHECK
    # ========================================================

    if "created_date" in df.columns:

        created_date = pd.to_datetime(
            df["created_date"],
            errors="coerce"
        )

        invalid_created_date = (
            df["created_date"].notna()
            & created_date.isna()
        ).sum()

        checks["invalid_created_date"] = int(
            invalid_created_date
        )

    # ========================================================
    # CLOSED DATE CHECK
    # ========================================================

    if "closed_date" in df.columns:

        closed_date = pd.to_datetime(
            df["closed_date"],
            errors="coerce"
        )

        invalid_closed_date = (
            df["closed_date"].notna()
            & closed_date.isna()
        ).sum()

        checks["invalid_closed_date"] = int(
            invalid_closed_date
        )

    # ========================================================
    # DATE ORDER CHECK
    # ========================================================

    if (
        "created_date" in df.columns
        and "closed_date" in df.columns
    ):

        created_date = pd.to_datetime(
            df["created_date"],
            errors="coerce"
        )

        closed_date = pd.to_datetime(
            df["closed_date"],
            errors="coerce"
        )

        closed_before_created = (
            created_date.notna()
            & closed_date.notna()
            & (
                closed_date
                < created_date
            )
        ).sum()

        checks["closed_before_created"] = int(
            closed_before_created
        )

    # ========================================================
    # STATUS / CLOSED DATE CONSISTENCY
    # ========================================================

    if (
        "status" in df.columns
        and "closed_date" in df.columns
    ):

        status = (
            df["status"]
            .astype("string")
            .str.strip()
            .str.lower()
        )

        closed_date = pd.to_datetime(
            df["closed_date"],
            errors="coerce"
        )

        closed_without_date = (
            status.eq("closed")
            & closed_date.isna()
        ).sum()

        checks["closed_without_closed_date"] = int(
            closed_without_date
        )

        non_closed_with_date = (
            status.notna()
            & ~status.eq("closed")
            & closed_date.notna()
        ).sum()

        checks["non_closed_with_closed_date"] = int(
            non_closed_with_date
        )

    # ========================================================
    # LATITUDE CHECK
    # ========================================================

    if "latitude" in df.columns:

        latitude = pd.to_numeric(
            df["latitude"],
            errors="coerce"
        )

        invalid_latitude_format = (
            df["latitude"].notna()
            & latitude.isna()
        ).sum()

        invalid_latitude_range = (
            latitude.notna()
            & (
                (latitude < -90)
                | (latitude > 90)
            )
        ).sum()

        checks["invalid_latitude_format"] = int(
            invalid_latitude_format
        )

        checks["invalid_latitude_range"] = int(
            invalid_latitude_range
        )

    # ========================================================
    # LONGITUDE CHECK
    # ========================================================

    if "longitude" in df.columns:

        longitude = pd.to_numeric(
            df["longitude"],
            errors="coerce"
        )

        invalid_longitude_format = (
            df["longitude"].notna()
            & longitude.isna()
        ).sum()

        invalid_longitude_range = (
            longitude.notna()
            & (
                (longitude < -180)
                | (longitude > 180)
            )
        ).sum()

        checks["invalid_longitude_format"] = int(
            invalid_longitude_format
        )

        checks["invalid_longitude_range"] = int(
            invalid_longitude_range
        )

    return checks