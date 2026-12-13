import pandas as pd

from config.project_scope import (
    START_DATE,
    END_DATE,
    CORE_SERVICES,
    CORE_BOROUGHS,
)


def add_issue(issues, issue_name, count):
    """
    Add an issue only when at least one problematic record exists.
    This prevents zero-count checks from being reported as errors.
    """

    count = int(count)

    if count > 0:
        issues[issue_name] = count


def validate_data(df):
    """
    CitySignal post-cleaning validation.

    Validation does not modify the data.
    It only checks the cleaned batch and reports problems.
    """

    issues = {}

    # --------------------------------------------------------
    # 1. Required columns
    # --------------------------------------------------------

    required_columns = [
        "unique_key",
        "created_date",
        "agency",
        "complaint_type",
        "status",
        "borough",
    ]

    missing_required_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_required_columns:
        issues["missing_required_columns"] = (
            missing_required_columns
        )

#    # --------------------------------------------------------
    # 2. Exact duplicate rows
    # --------------------------------------------------------

    exact_duplicate_count = int(
        df.duplicated().sum()
    )

    add_issue(
        issues,
        "exact_duplicate_rows",
        exact_duplicate_count
    )

    # --------------------------------------------------------
    # 3. Missing critical values
    # --------------------------------------------------------

    critical_columns = [
        "unique_key",
        "created_date",
        "agency",
        "complaint_type",
        "borough",
    ]

    for column in critical_columns:

        if column not in df.columns:
            continue

        missing_count = (
            df[column]
            .isna()
            .sum()
        )

        add_issue(
            issues,
            f"missing_{column}",
            missing_count
        )

    # --------------------------------------------------------
    # 4. Invalid latitude
    # --------------------------------------------------------

    if "latitude" in df.columns:

        latitude = pd.to_numeric(
            df["latitude"],
            errors="coerce"
        )

        invalid_latitude = (
            latitude.notna()
            & (
                (latitude < -90)
                | (latitude > 90)
            )
        ).sum()

        add_issue(
            issues,
            "invalid_latitude",
            invalid_latitude
        )

    # --------------------------------------------------------
    # 5. Invalid longitude
    # --------------------------------------------------------

    if "longitude" in df.columns:

        longitude = pd.to_numeric(
            df["longitude"],
            errors="coerce"
        )

        invalid_longitude = (
            longitude.notna()
            & (
                (longitude < -180)
                | (longitude > 180)
            )
        ).sum()

        add_issue(
            issues,
            "invalid_longitude",
            invalid_longitude
        )

    # --------------------------------------------------------
    # 6. Date consistency
    # --------------------------------------------------------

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

        add_issue(
            issues,
            "closed_before_created",
            closed_before_created
        )

    # --------------------------------------------------------
    # 7. Closed status without closed_date
    # --------------------------------------------------------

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

        closed_without_date = (
            status.eq("closed")
            & df["closed_date"].isna()
        ).sum()

        add_issue(
            issues,
            "closed_without_closed_date",
            closed_without_date
        )

        # ----------------------------------------------------
        # 8. Non-closed status with closed_date
        # ----------------------------------------------------

        non_closed_with_date = (
            status.notna()
            & ~status.eq("closed")
            & df["closed_date"].notna()
        ).sum()

        add_issue(
            issues,
            "non_closed_with_closed_date",
            non_closed_with_date
        )

    return issues

def validate_core_analysis_scope(df):
    """
    Validate the CitySignal core analytical scope.

    The monitoring layer may contain wider NYC 311 data,
    while the core analysis focuses on the five selected
    services for 2024-2026.
    """

    issues = {}

    # --------------------------------------------------------
    # 1. Date scope
    # --------------------------------------------------------

    if "created_date" in df.columns:

        created_date = pd.to_datetime(
            df["created_date"],
            errors="coerce"
        )

        start_date = pd.Timestamp(START_DATE)
        end_date = pd.Timestamp(END_DATE)

        outside_date_scope = (
            created_date.notna()
            & (
                (created_date < start_date)
                | (created_date >= end_date)
            )
        ).sum()

        add_issue(
            issues,
            "outside_core_date_scope",
            outside_date_scope
        )

    # --------------------------------------------------------
    # 2. Borough scope
    # --------------------------------------------------------

    if "borough" in df.columns:

        borough = (
            df["borough"]
            .astype("string")
            .str.strip()
            .str.upper()
        )

        valid_boroughs = {
            value.upper()
            for value in CORE_BOROUGHS
        }

        outside_borough_scope = (
            borough.notna()
            & ~borough.isin(valid_boroughs)
        ).sum()

        add_issue(
            issues,
            "outside_core_borough_scope",
            outside_borough_scope
        )

    # --------------------------------------------------------
    # 3. Core service scope
    # --------------------------------------------------------

    if (
        "agency" in df.columns
        and "complaint_type" in df.columns
    ):

        agency = (
            df["agency"]
            .astype("string")
            .str.strip()
            .str.upper()
        )

        complaint_type = (
            df["complaint_type"]
            .astype("string")
            .str.strip()
            .str.upper()
        )

        service_key = (
            agency.fillna("")
            + "||"
            + complaint_type.fillna("")
        )

        valid_service_keys = {
            f"{agency_name.upper()}||{complaint.upper()}"
            for agency_name, complaint in CORE_SERVICES
        }

        outside_service_scope = (
            agency.notna()
            & complaint_type.notna()
            & ~service_key.isin(valid_service_keys)
        ).sum()

        add_issue(
            issues,
            "outside_core_service_scope",
            outside_service_scope
        )

    return issues