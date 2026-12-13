from pathlib import Path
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


# Expected totals from our extraction
EXPECTED_SERVICE_ROWS = 2_799_178
EXPECTED_SURVEY_ROWS = 160_701


# ============================================================
# VALID FINAL SCOPE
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


# ============================================================
# DATASET #1 CHECK
# ============================================================

def check_service_requests():

    print("=" * 75)
    print("DATASET #1 — SERVICE REQUESTS INTEGRITY CHECK")
    print("=" * 75)

    files = sorted(
        SERVICE_FOLDER.glob("part_*.csv")
    )

    print(f"\nPart files found: {len(files)}")

    total_rows = 0
    expected_file_start = 0

    years = set()
    pairs = set()

    duplicate_ids_inside_parts = 0
    sequence_problems = []

    first_date = None
    last_date = None

    previous_last_sort_key = None

    for file in files:

        file_start = int(
            file.stem.split("_")[1]
        )

        if file_start != expected_file_start:
            sequence_problems.append(
                f"{file.name}: expected start "
                f"{expected_file_start:,}, "
                f"found {file_start:,}"
            )

        df = pd.read_csv(
            file,
            usecols=[
                "unique_key",
                "created_date",
                "agency",
                "complaint_type"
            ],
            dtype=str
        )

        rows = len(df)
        total_rows += rows

        expected_file_start += rows

        # --------------------------
        # Duplicate IDs inside part
        # --------------------------

        duplicate_ids_inside_parts += (
            df["unique_key"]
            .duplicated()
            .sum()
        )

        # --------------------------
        # Years
        # --------------------------

        year_values = (
            df["created_date"]
            .str[:4]
            .dropna()
            .unique()
        )

        years.update(year_values)

        # --------------------------
        # Agency + Complaint Type
        # --------------------------

        pairs.update(
            zip(
                df["agency"],
                df["complaint_type"]
            )
        )

        # --------------------------
        # Date range
        # --------------------------

        current_first_date = (
            df.iloc[0]["created_date"]
        )

        current_last_date = (
            df.iloc[-1]["created_date"]
        )

        if first_date is None:
            first_date = current_first_date

        last_date = current_last_date

        # --------------------------
        # Check ordering between parts
        # --------------------------

        current_first_sort_key = (
            str(df.iloc[0]["created_date"]),
            str(df.iloc[0]["unique_key"])
        )

        current_last_sort_key = (
            str(df.iloc[-1]["created_date"]),
            str(df.iloc[-1]["unique_key"])
        )

        if (
            previous_last_sort_key is not None
            and current_first_sort_key
            <= previous_last_sort_key
        ):
            sequence_problems.append(
                f"Ordering problem before {file.name}"
            )

        previous_last_sort_key = (
            current_last_sort_key
        )


    # ========================================================
    # OUTPUT
    # ========================================================

    print(
        f"\nRows found: "
        f"{total_rows:,}"
    )

    print(
        f"Expected rows: "
        f"{EXPECTED_SERVICE_ROWS:,}"
    )

    if total_rows == EXPECTED_SERVICE_ROWS:
        print("✅ Row count matches")
    else:
        print("❌ Row count does NOT match")

    print(
        f"\nDate range: "
        f"{first_date} → {last_date}"
    )

    print(
        "\nYears found:",
        sorted(years)
    )

    if years == {"2024", "2025", "2026"}:
        print("✅ Year scope correct")
    else:
        print("⚠️ Unexpected year values found")

    print("\nAgency + Complaint Type pairs:")

    for pair in sorted(pairs):
        print(" ", pair)

    unexpected_pairs = (
        pairs - VALID_SERVICE_PAIRS
    )

    if not unexpected_pairs:
        print("✅ All service pairs match final scope")
    else:
        print(
            "❌ Unexpected pairs:",
            unexpected_pairs
        )

    print(
        "\nDuplicate unique_key values "
        "inside individual parts:",
        duplicate_ids_inside_parts
    )

    if duplicate_ids_inside_parts == 0:
        print("✅ No within-part duplicate IDs found")

    if not sequence_problems:
        print(
            "✅ Part sequence and ordering look correct"
        )
    else:
        print(
            "\n⚠️ Sequence/order problems:"
        )

        for problem in sequence_problems:
            print(" ", problem)


# ============================================================
# DATASET #3 CHECK
# ============================================================

def check_resolution_satisfaction():

    print("\n\n" + "=" * 75)
    print("DATASET #3 — RESOLUTION SATISFACTION INTEGRITY CHECK")
    print("=" * 75)

    files = sorted(
        SURVEY_FOLDER.glob("part_*.csv")
    )

    print(f"\nPart files found: {len(files)}")

    total_rows = 0
    expected_file_start = 0

    years = set()
    pairs = set()

    duplicate_ids_inside_parts = 0
    sequence_problems = []

    previous_last_sort_key = None

    min_year_month = None
    max_year_month = None

    for file in files:

        file_start = int(
            file.stem.split("_")[1]
        )

        if file_start != expected_file_start:
            sequence_problems.append(
                f"{file.name}: expected start "
                f"{expected_file_start:,}, "
                f"found {file_start:,}"
            )

        df = pd.read_csv(
            file,
            usecols=[
                "unique_key",
                "agency",
                "complaint_type",
                "year",
                "month"
            ],
            dtype=str
        )

        rows = len(df)
        total_rows += rows

        expected_file_start += rows

        duplicate_ids_inside_parts += (
            df["unique_key"]
            .duplicated()
            .sum()
        )

        years.update(
            df["year"]
            .dropna()
            .unique()
        )

        pairs.update(
            zip(
                df["agency"],
                df["complaint_type"]
            )
        )

        first = df.iloc[0]
        last = df.iloc[-1]

        current_first_sort_key = (
            int(float(first["year"])),
            int(float(first["month"])),
            str(first["unique_key"])
        )

        current_last_sort_key = (
            int(float(last["year"])),
            int(float(last["month"])),
            str(last["unique_key"])
        )

        if min_year_month is None:
            min_year_month = (
                current_first_sort_key[:2]
            )

        max_year_month = (
            current_last_sort_key[:2]
        )

        if (
            previous_last_sort_key is not None
            and current_first_sort_key
            <= previous_last_sort_key
        ):
            sequence_problems.append(
                f"Ordering problem before {file.name}"
            )

        previous_last_sort_key = (
            current_last_sort_key
        )


    # ========================================================
    # OUTPUT
    # ========================================================

    print(
        f"\nRows found: "
        f"{total_rows:,}"
    )

    print(
        f"Expected rows: "
        f"{EXPECTED_SURVEY_ROWS:,}"
    )

    if total_rows == EXPECTED_SURVEY_ROWS:
        print("✅ Row count matches")
    else:
        print("❌ Row count does NOT match")

    print(
        f"\nSurvey period: "
        f"{min_year_month} → {max_year_month}"
    )

    print(
        "\nYears found:",
        sorted(years)
    )

    if years == {"2024", "2025", "2026"}:
        print("✅ Year scope correct")
    else:
        print("⚠️ Unexpected year values found")

    print("\nAgency + Complaint Type pairs:")

    for pair in sorted(pairs):
        print(" ", pair)

    unexpected_pairs = (
        pairs - VALID_SURVEY_PAIRS
    )

    if not unexpected_pairs:
        print("✅ All survey pairs match final scope")
    else:
        print(
            "❌ Unexpected pairs:",
            unexpected_pairs
        )

    print(
        "\nDuplicate unique_key values "
        "inside individual parts:",
        duplicate_ids_inside_parts
    )

    if duplicate_ids_inside_parts == 0:
        print("✅ No within-part duplicate IDs found")

    if not sequence_problems:
        print(
            "✅ Part sequence and ordering look correct"
        )
    else:

        print(
            "\n⚠️ Sequence/order problems:"
        )

        for problem in sequence_problems:
            print(" ", problem)


# ============================================================
# RUN BOTH CHECKS
# ============================================================

check_service_requests()

check_resolution_satisfaction()

print("\n\n" + "=" * 75)
print("FINAL EXTRACTION INTEGRITY CHECK FINISHED")
print("=" * 75)