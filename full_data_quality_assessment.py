from pathlib import Path
from collections import Counter
import sqlite3
import pandas as pd


# ============================================================
# PATHS
# ============================================================

SERVICE_FOLDER = Path(
    r"D:\CitySignal_Data\raw\service_requests_2024_2026"
)

SURVEY_FOLDER = Path(
    r"D:\CitySignal_Data\raw\resolution_satisfaction_2024_2026"
)

REPORT_FOLDER = Path(
    r"D:\CitySignal_Data\quality_reports"
)

REPORT_FOLDER.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# EXPECTED COLUMNS
# ============================================================

SERVICE_COLUMNS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "location_type",
    "incident_zip",
    "status",
    "due_date",
    "resolution_description",
    "resolution_action_updated_date",
    "borough",
    "open_data_channel_type",
    "latitude",
    "longitude"
]

SURVEY_COLUMNS = [
    "unique_key",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "borough",
    "resolution_description",
    "year",
    "month",
    "overall_satisfaction",
    "dissatisfaction_reason"
]


# ============================================================
# VALID PROJECT SCOPE
# ============================================================

VALID_SERVICE_PAIRS = {
    ("NYPD", "Illegal Parking"),
    ("HPD", "HEAT/HOT WATER"),
    ("DSNY", "Missed Collection"),
    ("DOT", "Street Condition"),
    ("DPR", "Damaged Tree"),
}

VALID_SURVEY_PAIRS = {
    ("NYPD", "Illegal Parking"),
    ("HPD", "Heat/Hot Water"),
    ("DSNY", "Missed Collection"),
    ("DOT", "Street Condition"),
    ("DPR", "Damaged Tree"),
}


VALID_SATISFACTION_VALUES = {
    "Strongly Disagree",
    "Disagree",
    "Neutral",
    "Agree",
    "Strongly Agree",
}


# ============================================================
# TEMP DATABASE FOR GLOBAL DUPLICATE CHECK
# ============================================================

DB_PATH = (
    REPORT_FOLDER /
    "_dq_duplicate_check.sqlite"
)

if DB_PATH.exists():
    DB_PATH.unlink()

conn = sqlite3.connect(DB_PATH)

conn.execute("PRAGMA journal_mode=OFF")
conn.execute("PRAGMA synchronous=OFF")
conn.execute("PRAGMA temp_store=MEMORY")

conn.execute(
    """
    CREATE TABLE service_keys (
        unique_key TEXT PRIMARY KEY
    )
    """
)

conn.execute(
    """
    CREATE TABLE survey_keys (
        unique_key TEXT PRIMARY KEY
    )
    """
)

conn.commit()


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def missing_mask(series):

    s = series.astype("string")

    return (
        s.isna()
        |
        s.str.strip().eq("")
    )


def add_counter(counter, series):

    values = (
        series
        .astype("string")
        .fillna("<MISSING>")
    )

    counter.update(
        values.tolist()
    )


def insert_keys(table_name, series):

    s = series.astype("string")

    valid = (
        s.notna()
        &
        s.str.strip().ne("")
    )

    keys = [
        (x,)
        for x in s[valid].tolist()
    ]

    before = conn.total_changes

    conn.executemany(
        f"""
        INSERT OR IGNORE INTO
        {table_name}(unique_key)
        VALUES (?)
        """,
        keys
    )

    conn.commit()

    inserted = (
        conn.total_changes
        -
        before
    )

    duplicates = (
        len(keys)
        -
        inserted
    )

    return duplicates


def save_counter(
    counter,
    filename,
    value_name="value"
):

    df = pd.DataFrame(
        counter.items(),
        columns=[
            value_name,
            "count"
        ]
    )

    if not df.empty:

        df = df.sort_values(
            "count",
            ascending=False
        )

    df.to_csv(
        REPORT_FOLDER / filename,
        index=False,
        encoding="utf-8-sig"
    )


# ============================================================
# DATASET #1
# ============================================================

def analyze_service_requests():

    print("=" * 79)

    print(
        "DATASET #1 — "
        "FULL DATA QUALITY ASSESSMENT"
    )

    print("=" * 79)


    files = sorted(
        SERVICE_FOLDER.glob(
            "part_*.csv"
        )
    )

    if not files:

        raise FileNotFoundError(
            "No service files found."
        )


    total_rows = 0

    missing = Counter(
        {
            c: 0
            for c in SERVICE_COLUMNS
        }
    )

    omitted_columns = Counter()

    status_counts = Counter()
    borough_counts = Counter()
    year_counts = Counter()
    channel_counts = Counter()
    pair_counts = Counter()

    global_duplicates = 0

    invalid_created_date = 0
    invalid_closed_date = 0
    invalid_due_date = 0

    outside_year_scope = 0

    closed_before_created = 0

    closed_status_missing_closed_date = 0
    nonclosed_status_with_closed_date = 0

    missing_both_coordinates = 0

    invalid_latitude = 0
    invalid_longitude = 0

    out_of_range_latitude = 0
    out_of_range_longitude = 0

    unexpected_pair_rows = 0

    file_errors = []


    # ========================================================
    # LOOP THROUGH FILES
    # ========================================================

    for i, file in enumerate(
        files,
        start=1
    ):

        try:

            df = pd.read_csv(
                file,
                dtype=str,
                low_memory=False
            )

        except Exception as error:

            file_errors.append(
                f"{file.name}: {error}"
            )

            continue


        # ----------------------------------------------------
        # RECORD OMITTED API COLUMNS
        # ----------------------------------------------------

        missing_from_file = [
            c
            for c in SERVICE_COLUMNS
            if c not in df.columns
        ]

        for column in missing_from_file:

            omitted_columns[
                column
            ] += 1


        # ----------------------------------------------------
        # IMPORTANT FIX:
        # Add missing API fields as NA
        # instead of skipping the file.
        # ----------------------------------------------------

        df = df.reindex(
            columns=SERVICE_COLUMNS
        )


        rows = len(df)

        total_rows += rows


        # ----------------------------------------------------
        # MISSING VALUES
        # ----------------------------------------------------

        for column in SERVICE_COLUMNS:

            missing[column] += int(
                missing_mask(
                    df[column]
                ).sum()
            )


        # ----------------------------------------------------
        # DISTRIBUTIONS
        # ----------------------------------------------------

        add_counter(
            status_counts,
            df["status"]
        )

        add_counter(
            borough_counts,
            df["borough"]
        )

        add_counter(
            channel_counts,
            df[
                "open_data_channel_type"
            ]
        )


        # ----------------------------------------------------
        # DATES
        # ----------------------------------------------------

        created = pd.to_datetime(
            df["created_date"],
            errors="coerce"
        )

        closed = pd.to_datetime(
            df["closed_date"],
            errors="coerce"
        )

        due = pd.to_datetime(
            df["due_date"],
            errors="coerce"
        )


        created_missing = missing_mask(
            df["created_date"]
        )

        closed_missing = missing_mask(
            df["closed_date"]
        )

        due_missing = missing_mask(
            df["due_date"]
        )


        invalid_created_date += int(
            (
                ~created_missing
                &
                created.isna()
            ).sum()
        )

        invalid_closed_date += int(
            (
                ~closed_missing
                &
                closed.isna()
            ).sum()
        )

        invalid_due_date += int(
            (
                ~due_missing
                &
                due.isna()
            ).sum()
        )


        # ----------------------------------------------------
        # YEAR
        # ----------------------------------------------------

        years = (
            created
            .dt.year
            .astype("Int64")
        )

        valid_created = (
            created.notna()
        )

        year_counts.update(
            years[
                valid_created
            ]
            .astype(str)
            .tolist()
        )

        outside_year_scope += int(
            (
                valid_created
                &
                ~years.isin(
                    [
                        2024,
                        2025,
                        2026
                    ]
                )
            ).sum()
        )


        # ----------------------------------------------------
        # CLOSED BEFORE CREATED
        # ----------------------------------------------------

        both_dates = (
            created.notna()
            &
            closed.notna()
        )

        closed_before_created += int(
            (
                both_dates
                &
                (
                    closed
                    <
                    created
                )
            ).sum()
        )


        # ----------------------------------------------------
        # STATUS VS CLOSED DATE
        # ----------------------------------------------------

        status_norm = (
            df["status"]
            .astype("string")
            .str.strip()
            .str.upper()
        )

        closed_status = (
            status_norm.eq(
                "CLOSED"
            )
        )

        closed_status_missing_closed_date += int(
            (
                closed_status
                &
                closed_missing
            ).sum()
        )

        nonclosed_status_with_closed_date += int(
            (
                ~closed_status
                &
                ~closed_missing
            ).sum()
        )


        # ----------------------------------------------------
        # COORDINATES
        # ----------------------------------------------------

        latitude_missing = missing_mask(
            df["latitude"]
        )

        longitude_missing = missing_mask(
            df["longitude"]
        )


        latitude = pd.to_numeric(
            df["latitude"],
            errors="coerce"
        )

        longitude = pd.to_numeric(
            df["longitude"],
            errors="coerce"
        )


        missing_both_coordinates += int(
            (
                latitude_missing
                &
                longitude_missing
            ).sum()
        )

        invalid_latitude += int(
            (
                ~latitude_missing
                &
                latitude.isna()
            ).sum()
        )

        invalid_longitude += int(
            (
                ~longitude_missing
                &
                longitude.isna()
            ).sum()
        )

        out_of_range_latitude += int(
            (
                latitude.notna()
                &
                ~latitude.between(
                    -90,
                    90
                )
            ).sum()
        )

        out_of_range_longitude += int(
            (
                longitude.notna()
                &
                ~longitude.between(
                    -180,
                    180
                )
            ).sum()
        )


        # ----------------------------------------------------
        # SERVICE PAIRS
        # ----------------------------------------------------

        pairs = list(
            zip(
                df["agency"],
                df["complaint_type"]
            )
        )

        pair_counts.update(
            pairs
        )

        unexpected_pair_rows += sum(
            1
            for pair in pairs
            if pair not in VALID_SERVICE_PAIRS
        )


        # ----------------------------------------------------
        # GLOBAL DUPLICATE UNIQUE KEY
        # ----------------------------------------------------

        global_duplicates += insert_keys(
            "service_keys",
            df["unique_key"]
        )


        print(
            f"Processed service file "
            f"{i}/{len(files)}: "
            f"{file.name}"
        )


    # ========================================================
    # MISSINGNESS REPORT
    # ========================================================

    missing_df = pd.DataFrame(
        {
            "column":
            SERVICE_COLUMNS,

            "missing_count":
            [
                missing[c]
                for c
                in SERVICE_COLUMNS
            ]
        }
    )


    missing_df[
        "missing_percent"
    ] = (
        missing_df[
            "missing_count"
        ]
        /
        total_rows
        *
        100
    )


    missing_df.to_csv(
        REPORT_FOLDER /
        "service_requests_missingness.csv",
        index=False,
        encoding="utf-8-sig"
    )


    # ========================================================
    # OMITTED API COLUMNS REPORT
    # ========================================================

    omitted_df = pd.DataFrame(
        omitted_columns.items(),
        columns=[
            "column",
            "number_of_part_files_where_column_was_absent"
        ]
    )

    omitted_df.to_csv(
        REPORT_FOLDER /
        "service_requests_omitted_columns.csv",
        index=False,
        encoding="utf-8-sig"
    )


    # ========================================================
    # DISTRIBUTIONS
    # ========================================================

    save_counter(
        status_counts,
        "service_requests_status_distribution.csv",
        "status"
    )

    save_counter(
        borough_counts,
        "service_requests_borough_distribution.csv",
        "borough"
    )

    save_counter(
        year_counts,
        "service_requests_year_distribution.csv",
        "year"
    )

    save_counter(
        channel_counts,
        "service_requests_channel_distribution.csv",
        "channel"
    )


    pair_df = pd.DataFrame(
        [
            (
                agency,
                complaint,
                count
            )
            for (
                agency,
                complaint
            ), count
            in pair_counts.items()
        ],
        columns=[
            "agency",
            "complaint_type",
            "count"
        ]
    )

    pair_df.to_csv(
        REPORT_FOLDER /
        "service_requests_pair_distribution.csv",
        index=False,
        encoding="utf-8-sig"
    )


    summary = {

        "files":
        len(files),

        "rows":
        total_rows,

        "global_duplicate_unique_key":
        global_duplicates,

        "invalid_created_date":
        invalid_created_date,

        "invalid_closed_date":
        invalid_closed_date,

        "invalid_due_date":
        invalid_due_date,

        "outside_2024_2026":
        outside_year_scope,

        "closed_before_created":
        closed_before_created,

        "closed_status_missing_closed_date":
        closed_status_missing_closed_date,

        "nonclosed_status_with_closed_date":
        nonclosed_status_with_closed_date,

        "missing_both_coordinates":
        missing_both_coordinates,

        "invalid_latitude":
        invalid_latitude,

        "invalid_longitude":
        invalid_longitude,

        "out_of_range_latitude":
        out_of_range_latitude,

        "out_of_range_longitude":
        out_of_range_longitude,

        "unexpected_service_pair_rows":
        unexpected_pair_rows,

        "file_errors":
        file_errors
    }


    return (
        summary,
        missing_df,
        omitted_df
    )


# ============================================================
# DATASET #3
# ============================================================

def analyze_survey():

    print(
        "\n" + "=" * 79
    )

    print(
        "DATASET #3 — "
        "FULL DATA QUALITY ASSESSMENT"
    )

    print("=" * 79)


    files = sorted(
        SURVEY_FOLDER.glob(
            "part_*.csv"
        )
    )

    if not files:

        raise FileNotFoundError(
            "No survey files found."
        )


    total_rows = 0

    missing = Counter(
        {
            c: 0
            for c in SURVEY_COLUMNS
        }
    )

    omitted_columns = Counter()

    borough_counts = Counter()
    year_counts = Counter()
    month_counts = Counter()

    satisfaction_counts = Counter()

    dissatisfaction_counts = Counter()

    pair_counts = Counter()

    global_duplicates = 0

    invalid_year = 0
    invalid_month = 0

    unexpected_satisfaction_values = 0

    unexpected_pair_rows = 0

    file_errors = []


    # ========================================================
    # LOOP
    # ========================================================

    for i, file in enumerate(
        files,
        start=1
    ):

        try:

            df = pd.read_csv(
                file,
                dtype=str,
                low_memory=False
            )

        except Exception as error:

            file_errors.append(
                f"{file.name}: {error}"
            )

            continue


        missing_from_file = [
            c
            for c in SURVEY_COLUMNS
            if c not in df.columns
        ]

        for column in missing_from_file:

            omitted_columns[
                column
            ] += 1


        df = df.reindex(
            columns=SURVEY_COLUMNS
        )


        rows = len(df)

        total_rows += rows


        # ----------------------------------------------------
        # MISSINGNESS
        # ----------------------------------------------------

        for column in SURVEY_COLUMNS:

            missing[column] += int(
                missing_mask(
                    df[column]
                ).sum()
            )


        # ----------------------------------------------------
        # DISTRIBUTIONS
        # ----------------------------------------------------

        add_counter(
            borough_counts,
            df["borough"]
        )

        add_counter(
            year_counts,
            df["year"]
        )

        add_counter(
            month_counts,
            df["month"]
        )

        add_counter(
            satisfaction_counts,
            df[
                "overall_satisfaction"
            ]
        )

        add_counter(
            dissatisfaction_counts,
            df[
                "dissatisfaction_reason"
            ]
        )


        # ----------------------------------------------------
        # YEAR AND MONTH
        # ----------------------------------------------------

        year_num = pd.to_numeric(
            df["year"],
            errors="coerce"
        )

        month_num = pd.to_numeric(
            df["month"],
            errors="coerce"
        )


        year_missing = missing_mask(
            df["year"]
        )

        month_missing = missing_mask(
            df["month"]
        )


        invalid_year += int(
            (
                ~year_missing
                &
                ~year_num.isin(
                    [
                        2024,
                        2025,
                        2026
                    ]
                )
            ).sum()
        )


        invalid_month += int(
            (
                ~month_missing
                &
                ~month_num.between(
                    1,
                    12
                )
            ).sum()
        )


        # ----------------------------------------------------
        # SATISFACTION CATEGORY VALIDATION
        # ----------------------------------------------------

        satisfaction = (
            df[
                "overall_satisfaction"
            ]
            .astype("string")
            .str.strip()
        )

        satisfaction_present = (
            satisfaction.notna()
            &
            satisfaction.ne("")
        )


        unexpected_satisfaction_values += int(
            (
                satisfaction_present
                &
                ~satisfaction.isin(
                    VALID_SATISFACTION_VALUES
                )
            ).sum()
        )


        # ----------------------------------------------------
        # SERVICE PAIRS
        # ----------------------------------------------------

        pairs = list(
            zip(
                df["agency"],
                df["complaint_type"]
            )
        )

        pair_counts.update(
            pairs
        )

        unexpected_pair_rows += sum(
            1
            for pair in pairs
            if pair not in VALID_SURVEY_PAIRS
        )


        # ----------------------------------------------------
        # DUPLICATES ACROSS ALL PARTS
        # ----------------------------------------------------

        global_duplicates += insert_keys(
            "survey_keys",
            df["unique_key"]
        )


        print(
            f"Processed survey file "
            f"{i}/{len(files)}: "
            f"{file.name}"
        )


    # ========================================================
    # REPORTS
    # ========================================================

    missing_df = pd.DataFrame(
        {
            "column":
            SURVEY_COLUMNS,

            "missing_count":
            [
                missing[c]
                for c
                in SURVEY_COLUMNS
            ]
        }
    )


    missing_df[
        "missing_percent"
    ] = (
        missing_df[
            "missing_count"
        ]
        /
        total_rows
        *
        100
    )


    missing_df.to_csv(
        REPORT_FOLDER /
        "resolution_satisfaction_missingness.csv",
        index=False,
        encoding="utf-8-sig"
    )


    omitted_df = pd.DataFrame(
        omitted_columns.items(),
        columns=[
            "column",
            "number_of_part_files_where_column_was_absent"
        ]
    )

    omitted_df.to_csv(
        REPORT_FOLDER /
        "resolution_satisfaction_omitted_columns.csv",
        index=False,
        encoding="utf-8-sig"
    )


    save_counter(
        borough_counts,
        "resolution_satisfaction_borough_distribution.csv",
        "borough"
    )

    save_counter(
        year_counts,
        "resolution_satisfaction_year_distribution.csv",
        "year"
    )

    save_counter(
        month_counts,
        "resolution_satisfaction_month_distribution.csv",
        "month"
    )

    save_counter(
        satisfaction_counts,
        "resolution_satisfaction_score_distribution.csv",
        "overall_satisfaction"
    )

    save_counter(
        dissatisfaction_counts,
        "resolution_satisfaction_reason_distribution.csv",
        "dissatisfaction_reason"
    )


    pair_df = pd.DataFrame(
        [
            (
                agency,
                complaint,
                count
            )
            for (
                agency,
                complaint
            ), count
            in pair_counts.items()
        ],
        columns=[
            "agency",
            "complaint_type",
            "count"
        ]
    )

    pair_df.to_csv(
        REPORT_FOLDER /
        "resolution_satisfaction_pair_distribution.csv",
        index=False,
        encoding="utf-8-sig"
    )


    summary = {

        "files":
        len(files),

        "rows":
        total_rows,

        "global_duplicate_unique_key":
        global_duplicates,

        "invalid_year":
        invalid_year,

        "invalid_month":
        invalid_month,

        "unexpected_satisfaction_values":
        unexpected_satisfaction_values,

        "unexpected_service_pair_rows":
        unexpected_pair_rows,

        "file_errors":
        file_errors
    }


    return (
        summary,
        missing_df,
        omitted_df
    )


# ============================================================
# TEXT SUMMARY
# ============================================================

def write_text_report(
    service_summary,
    survey_summary
):

    report_path = (
        REPORT_FOLDER /
        "FULL_DATA_QUALITY_SUMMARY.txt"
    )


    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "CIVICPULSE — FULL DATA QUALITY ASSESSMENT\n"
        )

        file.write(
            "=" * 79
            +
            "\n\n"
        )


        file.write(
            "DATASET #1 — SERVICE REQUESTS\n"
        )

        file.write(
            "-" * 79
            +
            "\n"
        )


        for key, value in (
            service_summary.items()
        ):

            if key == "file_errors":
                continue

            file.write(
                f"{key}: {value}\n"
            )


        if service_summary["file_errors"]:

            file.write(
                "file_errors:\n"
            )

            for error in (
                service_summary[
                    "file_errors"
                ]
            ):

                file.write(
                    f"  - {error}\n"
                )

        else:

            file.write(
                "file_errors: none\n"
            )


        file.write(
            "\nDATASET #3 — RESOLUTION SATISFACTION\n"
        )

        file.write(
            "-" * 79
            +
            "\n"
        )


        for key, value in (
            survey_summary.items()
        ):

            if key == "file_errors":
                continue

            file.write(
                f"{key}: {value}\n"
            )


        if survey_summary["file_errors"]:

            file.write(
                "file_errors:\n"
            )

            for error in (
                survey_summary[
                    "file_errors"
                ]
            ):

                file.write(
                    f"  - {error}\n"
                )

        else:

            file.write(
                "file_errors: none\n"
            )


        file.write(
            "\nNOTE:\n"
        )

        file.write(
            "This assessment did not clean, modify, "
            "delete, or overwrite the raw datasets.\n"
        )


    return report_path


# ============================================================
# RUN
# ============================================================

try:

    (
        service_summary,
        service_missing,
        service_omitted
    ) = analyze_service_requests()


    (
        survey_summary,
        survey_missing,
        survey_omitted
    ) = analyze_survey()


    report_path = write_text_report(
        service_summary,
        survey_summary
    )


    print(
        "\n" + "=" * 79
    )

    print(
        "FULL DATA QUALITY ASSESSMENT FINISHED"
    )

    print("=" * 79)


    print(
        "\nDATASET #1 — KEY RESULTS"
    )

    print(
        f"Rows: "
        f"{service_summary['rows']:,}"
    )

    print(
        "Global duplicate unique_key: "
        f"{service_summary['global_duplicate_unique_key']:,}"
    )

    print(
        "Invalid created_date: "
        f"{service_summary['invalid_created_date']:,}"
    )

    print(
        "Invalid closed_date: "
        f"{service_summary['invalid_closed_date']:,}"
    )

    print(
        "Invalid due_date: "
        f"{service_summary['invalid_due_date']:,}"
    )

    print(
        "Closed before created: "
        f"{service_summary['closed_before_created']:,}"
    )

    print(
        "Closed status but missing closed_date: "
        f"{service_summary['closed_status_missing_closed_date']:,}"
    )

    print(
        "Non-closed status with closed_date: "
        f"{service_summary['nonclosed_status_with_closed_date']:,}"
    )

    print(
        "Missing both coordinates: "
        f"{service_summary['missing_both_coordinates']:,}"
    )

    print(
        "Unexpected service pair rows: "
        f"{service_summary['unexpected_service_pair_rows']:,}"
    )


    print(
        "\nDATASET #3 — KEY RESULTS"
    )

    print(
        f"Rows: "
        f"{survey_summary['rows']:,}"
    )

    print(
        "Global duplicate unique_key: "
        f"{survey_summary['global_duplicate_unique_key']:,}"
    )

    print(
        "Invalid year: "
        f"{survey_summary['invalid_year']:,}"
    )

    print(
        "Invalid month: "
        f"{survey_summary['invalid_month']:,}"
    )

    print(
        "Unexpected satisfaction values: "
        f"{survey_summary['unexpected_satisfaction_values']:,}"
    )

    print(
        "Unexpected service pair rows: "
        f"{survey_summary['unexpected_service_pair_rows']:,}"
    )


    print(
        f"\nReports saved in:\n"
        f"{REPORT_FOLDER}"
    )

    print(
        f"\nMain summary:\n"
        f"{report_path}"
    )

    print(
        "\n✅ Raw data was NOT modified."
    )


finally:

    conn.close()

    if DB_PATH.exists():
        DB_PATH.unlink()