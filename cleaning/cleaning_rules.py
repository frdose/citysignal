import pandas as pd


# ============================================================
# NYC 311 CLEANING RULES
# ============================================================
#
# ORDER OF OPERATIONS
#
# 1. Standardize missing-value representations
# 2. Convert columns to correct data types
# 3. Calculate missing percentages
# 4. Drop columns with >50% missing
# 5. Impute remaining missing values
#       - Continuous numeric -> mean
#       - Numeric code/category -> mode
#       - Categorical/text -> mode
#       - Dates -> remain missing
#       - unique_key -> never fill
#       - Geographic coordinates -> remain missing
# 6. Remove duplicate unique_key records
# 7. Trim whitespace
# 8. Validate geographic values
# 9. Validate date consistency
# 10. Flag numeric outliers
#
# ============================================================


# ============================================================
# 1. COLUMN DEFINITIONS
# ============================================================

DATE_COLUMNS = [
    "created_date",
    "closed_date",
    "due_date",
    "resolution_action_updated_date"
]


# Numeric columns that represent actual measurements/coordinates
CONTINUOUS_NUMERIC_COLUMNS = [
    "latitude",
    "longitude",
    "x_coordinate_state_plane",
    "y_coordinate_state_plane"
]


# Numeric columns that are actually codes/identifiers/categories.
# These should NOT receive mean imputation.
NUMERIC_CODE_COLUMNS = [
    "incident_zip",
    "community_board",
    "council_district",
    "police_precinct",
    "bbl"
]


# Columns that must never be artificially filled.
NEVER_IMPUTE_COLUMNS = [
    "unique_key"
]


# ============================================================
# 2. STANDARDIZE MISSING VALUES
# ============================================================

def standardize_missing_values(df):

    missing_values = [
        "",
        " ",
        "NA",
        "N/A",
        "NULL",
        "null",
        "None",
        "none",
        "NaN",
        "nan"
    ]

    for column in df.columns:

        if df[column].dtype == "object":

            df[column] = df[column].replace(
                missing_values,
                pd.NA
            )

            # Also treat whitespace-only strings as missing
            df[column] = df[column].apply(
                lambda x: pd.NA
                if isinstance(x, str) and x.strip() == ""
                else x
            )

    return df


# ============================================================
# 3. CONVERT DATE COLUMNS
# ============================================================

def convert_date_columns(df):

    for column in DATE_COLUMNS:

        if column not in df.columns:
            continue

        df[column] = pd.to_datetime(
            df[column],
            errors="coerce"
        )

    return df


# ============================================================
# 4. CONVERT NUMERIC COLUMNS
# ============================================================

def convert_numeric_columns(df):

    numeric_columns = (
        CONTINUOUS_NUMERIC_COLUMNS
        + NUMERIC_CODE_COLUMNS
    )

    for column in numeric_columns:

        if column not in df.columns:
            continue

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    return df


# ============================================================
# 5. CONVERT ALL DATATYPES
# ============================================================

def convert_data_types(df):

    # Dates first
    df = convert_date_columns(df)

    # Numeric columns
    df = convert_numeric_columns(df)

    return df


# ============================================================
# 6. CALCULATE MISSING PERCENTAGE
# ============================================================

def calculate_missing_percentages(df):

    missing_percentages = (
        df.isna()
        .mean()
        * 100
    )

    return missing_percentages


# ============================================================
# 7. DROP COLUMNS WITH MORE THAN 50% MISSING
# ============================================================
def drop_high_missing_columns(df, missing_percentages):
    """
    CitySignal stable-schema policy:

    - Do not drop columns automatically per batch.
    - High missingness is treated as a data-quality signal.
    - The same schema should be preserved across batches.
    - Columns may only be removed later through a documented
      project-level decision based on the full dataset.
    """

    high_missing_columns = []

    for column in df.columns:
        missing_percentage = missing_percentages[column]

        if missing_percentage > 50:
            high_missing_columns.append(column)

    if high_missing_columns:
        print()
        print(
            "HIGH-MISSING COLUMNS DETECTED "
            "(kept to preserve schema):"
        )

        for column in high_missing_columns:
            print(
                f" - {column}: "
                f"{missing_percentages[column]:.2f}% missing"
            )

    return df, []


# ============================================================
# 8. IMPUTE CONTINUOUS NUMERIC COLUMNS WITH MEAN
# ============================================================

def impute_numeric_with_mean(df):

    for column in CONTINUOUS_NUMERIC_COLUMNS:

        if column not in df.columns:
            continue

        # Geographic coordinates are NOT mean-filled.
        #
        # A mean latitude/longitude creates an artificial
        # location that may not represent the actual record.
        if column in [
            "latitude",
            "longitude",
            "x_coordinate_state_plane",
            "y_coordinate_state_plane"
        ]:

            continue

        if df[column].isna().any():

            mean_value = df[column].mean()

            if pd.notna(mean_value):

                df[column] = df[column].fillna(
                    mean_value
                )

    return df


# ============================================================
# 9. IMPUTE NUMERIC CODE/CATEGORY COLUMNS WITH MODE
# ============================================================

def impute_numeric_codes_with_mode(df):

    for column in NUMERIC_CODE_COLUMNS:

        if column not in df.columns:
            continue

        if df[column].isna().any():

            mode_values = df[column].mode(
                dropna=True
            )

            if not mode_values.empty:

                mode_value = mode_values.iloc[0]

                df[column] = df[column].fillna(
                    mode_value
                )

    return df


# ============================================================
# 10. IMPUTE CATEGORICAL COLUMNS WITH MODE
# ============================================================

def impute_categorical_with_mode(df):

    excluded_columns = (
        DATE_COLUMNS
        + CONTINUOUS_NUMERIC_COLUMNS
        + NUMERIC_CODE_COLUMNS
        + NEVER_IMPUTE_COLUMNS
    )

    for column in df.columns:

        if column in excluded_columns:
            continue

        # Only process text/categorical columns
        if (
            df[column].dtype == "object"
            or pd.api.types.is_string_dtype(
                df[column]
            )
        ):

            if df[column].isna().any():

                mode_values = df[column].mode(
                    dropna=True
                )

                if not mode_values.empty:

                    mode_value = mode_values.iloc[0]

                    df[column] = df[column].fillna(
                        mode_value
                    )

    return df


# ============================================================
# 11. HANDLE REMAINING MISSING VALUES
# ============================================================

def impute_missing_values(df):
    """
    CitySignal missing-value policy:

    - Do not invent missing values.
    - Do not mode-fill identifiers such as ZIP, district,
      precinct, community board, or BBL.
    - Do not mode-fill categorical/text fields.
    - Do not fill missing dates or geographic coordinates.
    - Preserve missing values for later analysis and flagging.
    """

    return df


# ============================================================
# 12. TRIM WHITESPACE
# ============================================================

def trim_whitespace(df):

    for column in df.columns:

        if (
            df[column].dtype == "object"
            or pd.api.types.is_string_dtype(
                df[column]
            )
        ):

            df[column] = df[column].apply(
                lambda x: x.strip()
                if isinstance(x, str)
                else x
            )

    return df


# ============================================================
# 13. REMOVE DUPLICATES
# ============================================================

def remove_duplicates(df):
    """
    CitySignal safe duplicate policy.

    Remove only rows that are completely identical.

    Repeated unique_key values are NOT automatically removed
    because they may represent updated versions of the same
    NYC 311 service request.

    Record reconciliation / upsert by unique_key will be
    handled separately in the ingestion pipeline.
    """

    before = len(df)

    # Remove only fully identical rows.
    df = df.drop_duplicates(
        keep="first"
    ).copy()

    after = len(df)

    removed = before - after

    print(
        f"Exact duplicate rows removed: {removed}"
    )

    return df
# ============================================================
# 14. FLAG INVALID LATITUDE
# ============================================================

def flag_invalid_latitude(df):

    if "latitude" not in df.columns:
        return df

    latitude = pd.to_numeric(
        df["latitude"],
        errors="coerce"
    )

    invalid = (
        df["latitude"].notna()
        & (
            latitude.isna()
            | (latitude < -90)
            | (latitude > 90)
        )
    )

    df["latitude_invalid_flag"] = (
        invalid.astype(int)
    )

    return df

# ============================================================
# 15. FLAG INVALID LONGITUDE
# ============================================================

def flag_invalid_longitude(df):

    if "longitude" not in df.columns:
        return df

    invalid = (
        df["longitude"].notna()
        & (
            (df["longitude"] < -180)
            | (df["longitude"] > 180)
        )
    )

    df["longitude_invalid_flag"] = (
        invalid.astype(int)
    )

    return df


# ============================================================
# 16. FLAG INVALID DATE ORDER
# ============================================================

def flag_invalid_dates(df):

    required_columns = [
        "created_date",
        "closed_date"
    ]

    if not all(
        column in df.columns
        for column in required_columns
    ):
        return df

    invalid = (
        df["created_date"].notna()
        & df["closed_date"].notna()
        & (
            df["closed_date"]
            < df["created_date"]
        )
    )

    df["invalid_date_order_flag"] = (
        invalid.astype(int)
    )

    return df


# ============================================================
# 17. FLAG CLOSED RECORDS WITHOUT CLOSED DATE
# ============================================================

def flag_closed_without_date(df):

    if (
        "status" not in df.columns
        or "closed_date" not in df.columns
    ):
        return df

    invalid = (
        df["status"]
        .astype("string")
        .str.lower()
        .eq("closed")
        & df["closed_date"].isna()
    )

    df["closed_without_date_flag"] = (
        invalid.astype(int)
    )

    return df


# ============================================================
# 18. FLAG NUMERIC OUTLIERS
# ============================================================

def flag_outliers(df):

    outlier_columns = [
        "latitude",
        "longitude",
        "x_coordinate_state_plane",
        "y_coordinate_state_plane"
    ]

    for column in outlier_columns:

        if column not in df.columns:
            continue

        values = df[column].dropna()

        if len(values) < 4:
            continue

        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)

        iqr = q3 - q1

        if pd.isna(iqr) or iqr == 0:
            continue

        lower_bound = (
            q1 - 1.5 * iqr
        )

        upper_bound = (
            q3 + 1.5 * iqr
        )

        df[
            f"{column}_outlier_flag"
        ] = (
            (df[column] < lower_bound)
            | (df[column] > upper_bound)
        ).astype(int)

    return df


# ============================================================
# 19. MAIN CLEANING FUNCTION
# ============================================================

def clean_data(df):

    print()
    print("=" * 60)
    print("STARTING DETERMINISTIC DATA CLEANING")
    print("=" * 60)

    original_rows = len(df)
    original_columns = len(df.columns)

    # --------------------------------------------------------
    # STEP 1
    # Standardize missing representations
    # --------------------------------------------------------

    print()
    print("1. Standardizing missing values...")

    df = standardize_missing_values(df)

    # --------------------------------------------------------
    # STEP 2
    # Convert datatypes before quality analysis
    # --------------------------------------------------------

    print()
    print("2. Converting data types...")

    df = convert_data_types(df)

    # --------------------------------------------------------
    # STEP 3
    # Calculate missing percentages
    # --------------------------------------------------------

    print()
    print("3. Calculating missing percentages...")

    missing_percentages = (
        calculate_missing_percentages(df)
    )

    # --------------------------------------------------------
    # STEP 4
    # Detect high-missing columns without dropping them
    # --------------------------------------------------------

    print()
    print(
        "4. Checking high-missing columns "
        "while preserving schema..."
    )

    df, dropped_columns = (
        drop_high_missing_columns(
            df,
            missing_percentages
        )
    )

    # --------------------------------------------------------
    # STEP 5
    # Preserve legitimate missing values
    # --------------------------------------------------------

    print()
    print(
        "5. Preserving remaining missing values "
        "without artificial imputation..."
    )

    df = impute_missing_values(df)

    # --------------------------------------------------------
    # STEP 6
    # Trim whitespace
    # --------------------------------------------------------

    print()
    print("6. Trimming text whitespace...")

    df = trim_whitespace(df)

    # --------------------------------------------------------
    # STEP 7
    # Remove duplicate records within the batch
    # --------------------------------------------------------

    print()
    print("7. Removing duplicate records...")

    df = remove_duplicates(df)

    # --------------------------------------------------------
    # STEP 8
    # Geographic validation
    # --------------------------------------------------------

    print()
    print("8. Validating geographic values...")

    df = flag_invalid_latitude(df)
    df = flag_invalid_longitude(df)

    # --------------------------------------------------------
    # STEP 9
    # Date validation
    # --------------------------------------------------------

    print()
    print("9. Validating date consistency...")

    df = flag_invalid_dates(df)
    df = flag_closed_without_date(df)

    # --------------------------------------------------------
    # STEP 10
    # Outlier detection
    # --------------------------------------------------------

    print()
    print("10. Detecting numeric outliers...")

    df = flag_outliers(df)

    # --------------------------------------------------------
    # FINAL SUMMARY
    # --------------------------------------------------------

    final_rows = len(df)
    final_columns = len(df.columns)

    print()
    print("=" * 60)
    print("CLEANING COMPLETE")
    print("=" * 60)

    print(
        f"Original rows: {original_rows}"
    )

    print(
        f"Final rows: {final_rows}"
    )

    print(
        f"Original columns: {original_columns}"
    )

    print(
        f"Final columns: {final_columns}"
    )

    print(
        "Columns dropped: 0 "
        "(CitySignal stable-schema policy)"
    )

    return df


# ============================================================
# COMPATIBILITY FUNCTION
# ============================================================
#
# main.py currently imports:
#
# apply_cleaning_actions(df, decisions)
#
# We keep that function so your existing main.py
# does not immediately break.
#
# The deterministic cleaning rules above are applied
# regardless of what the AI says.
#
# The AI remains responsible for quality analysis/recommendations.
# Python remains responsible for actual cleaning.
#
# ============================================================
def apply_cleaning_actions(df, decisions):
    """
    Execute approved CitySignal agent decisions using
    deterministic Python tools.

    Mandatory safe preprocessing is always applied.
    Exact duplicate rows are handled deterministically.
    Low-confidence AI decisions require human review
    and are not executed automatically.
    """

    print()
    print("=" * 60)
    print("CITYSIGNAL AGENT TOOL EXECUTION")
    print("=" * 60)

    # --------------------------------------------------------
    # Mandatory deterministic preprocessing
    # --------------------------------------------------------

    print()
    print("Running mandatory safe preprocessing...")

    df = standardize_missing_values(df)
    df = convert_data_types(df)

    missing_percentages = (
        calculate_missing_percentages(df)
    )

    df, _ = drop_high_missing_columns(
        df,
        missing_percentages
    )

    # Preserve legitimate missing values.
    df = impute_missing_values(df)

    df = trim_whitespace(df)

    # Exact duplicate rows are handled deterministically.
    # Repeated unique_key values with different content stay.
    df = remove_duplicates(df)

    executed_actions = []
    human_review_actions = []

    # --------------------------------------------------------
    # Execute AI-selected safe tools
    # --------------------------------------------------------

    for item in decisions.get("actions", []):

        action = item.get(
            "action",
            "no_action"
        )

        column = item.get("column")

        requires_human_review = item.get(
            "requires_human_review",
            False
        )

        # ----------------------------------------------------
        # HUMAN REVIEW
        # ----------------------------------------------------

        if requires_human_review:

            human_review_actions.append(
                item
            )

            continue

        # ----------------------------------------------------
        # NO ACTION
        # ----------------------------------------------------

        if action == "no_action":
            continue

        # Exact duplicate removal is already handled
        # deterministically above.
        elif action == "remove_duplicates":
            continue

        # ----------------------------------------------------
        # FLAG INVALID VALUES
        # ----------------------------------------------------

        elif action == "flag_invalid_values":

            if column == "latitude":
                df = flag_invalid_latitude(df)

            elif column == "longitude":
                df = flag_invalid_longitude(df)

            elif column in [
                "created_date",
                "closed_date",
            ]:
                df = flag_invalid_dates(df)
                df = flag_closed_without_date(df)

            elif column == "status":
                df = flag_closed_without_date(df)

            else:
                continue

        # ----------------------------------------------------
        # FLAG OUTLIERS
        # ----------------------------------------------------

        elif action == "flag_outliers":
            df = flag_outliers(df)

        # ----------------------------------------------------
        # UNSUPPORTED ACTION
        # ----------------------------------------------------

        else:
            continue

        executed_actions.append(
            {
                "column": column,
                "action": action,
            }
        )

    # --------------------------------------------------------
    # Always apply safe validation flags
    # --------------------------------------------------------

    df = flag_invalid_latitude(df)
    df = flag_invalid_longitude(df)
    df = flag_invalid_dates(df)
    df = flag_closed_without_date(df)

    # --------------------------------------------------------
    # Execution summary
    # --------------------------------------------------------

    print()
    print(
        f"Agent actions executed: "
        f"{len(executed_actions)}"
    )

    print(
        f"Actions requiring human review: "
        f"{len(human_review_actions)}"
    )

    if human_review_actions:

        print()
        print("HUMAN REVIEW REQUIRED:")

        for item in human_review_actions:

            print(
                f" - {item.get('column')}: "
                f"{item.get('action')} "
                f"(confidence="
                f"{item.get('confidence')})"
            )

    return df