from pathlib import Path
from collections import Counter, defaultdict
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

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\quality_reports\investigation"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# HELPER
# ============================================================

def missing_mask(series):
    s = series.astype("string")

    return (
        s.isna()
        |
        s.str.strip().eq("")
    )


# ============================================================
# DATASET #1 — SERVICE REQUESTS
# ============================================================

print("=" * 79)
print("DATASET #1 — QUALITY ISSUE INVESTIGATION")
print("=" * 79)

service_files = sorted(
    SERVICE_FOLDER.glob("part_*.csv")
)

status_when_closed_missing = Counter()

total_by_pair = Counter()
closed_missing_by_pair = Counter()
coords_missing_by_pair = Counter()
location_missing_by_pair = Counter()

closed_before_created_rows = []
closed_status_missing_date_rows = []
nonclosed_with_closed_date_rows = []


SERVICE_NEEDED_COLUMNS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "complaint_type",
    "descriptor",
    "location_type",
    "incident_zip",
    "status",
    "borough",
    "resolution_description",
    "latitude",
    "longitude"
]


for i, file in enumerate(service_files, start=1):

    df = pd.read_csv(
        file,
        dtype=str,
        low_memory=False
    )

    # Add any absent columns as NA
    df = df.reindex(
        columns=SERVICE_NEEDED_COLUMNS
    )

    # --------------------------------------------------------
    # BASIC MASKS
    # --------------------------------------------------------

    closed_missing = missing_mask(
        df["closed_date"]
    )

    latitude_missing = missing_mask(
        df["latitude"]
    )

    longitude_missing = missing_mask(
        df["longitude"]
    )

    location_missing = missing_mask(
        df["location_type"]
    )

    status_norm = (
        df["status"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    closed_status = (
        status_norm.eq("CLOSED")
    )


    # --------------------------------------------------------
    # STATUS OF RECORDS WITH MISSING CLOSED DATE
    # --------------------------------------------------------

    values = (
        df.loc[
            closed_missing,
            "status"
        ]
        .astype("string")
        .fillna("<MISSING>")
    )

    status_when_closed_missing.update(
        values.tolist()
    )


    # --------------------------------------------------------
    # PAIR-LEVEL COUNTS
    # --------------------------------------------------------

    for row_index in df.index:

        pair = (
            str(df.at[row_index, "agency"]),
            str(df.at[row_index, "complaint_type"])
        )

        total_by_pair[pair] += 1

        if closed_missing.at[row_index]:
            closed_missing_by_pair[pair] += 1

        if (
            latitude_missing.at[row_index]
            and
            longitude_missing.at[row_index]
        ):
            coords_missing_by_pair[pair] += 1

        if location_missing.at[row_index]:
            location_missing_by_pair[pair] += 1


    # --------------------------------------------------------
    # DATE CONSISTENCY
    # --------------------------------------------------------

    created = pd.to_datetime(
        df["created_date"],
        errors="coerce"
    )

    closed = pd.to_datetime(
        df["closed_date"],
        errors="coerce"
    )

    closed_before_created = (
        created.notna()
        &
        closed.notna()
        &
        (closed < created)
    )


    if closed_before_created.any():

        temp = df.loc[
            closed_before_created,
            [
                "unique_key",
                "created_date",
                "closed_date",
                "agency",
                "complaint_type",
                "descriptor",
                "status",
                "borough"
            ]
        ].copy()

        closed_before_created_rows.append(
            temp
        )


    # --------------------------------------------------------
    # CLOSED STATUS BUT MISSING CLOSED DATE
    # --------------------------------------------------------

    problem = (
        closed_status
        &
        closed_missing
    )

    if problem.any():

        temp = df.loc[
            problem,
            [
                "unique_key",
                "created_date",
                "closed_date",
                "agency",
                "complaint_type",
                "descriptor",
                "status",
                "borough",
                "resolution_description"
            ]
        ].copy()

        closed_status_missing_date_rows.append(
            temp
        )


    # --------------------------------------------------------
    # NON-CLOSED STATUS BUT CLOSED DATE EXISTS
    # --------------------------------------------------------

    problem = (
        ~closed_status
        &
        ~closed_missing
    )

    if problem.any():

        temp = df.loc[
            problem,
            [
                "unique_key",
                "created_date",
                "closed_date",
                "agency",
                "complaint_type",
                "descriptor",
                "status",
                "borough",
                "resolution_description"
            ]
        ].copy()

        nonclosed_with_closed_date_rows.append(
            temp
        )


    print(
        f"Processed service file "
        f"{i}/{len(service_files)}"
    )


# ============================================================
# SAVE SERVICE ANOMALY ROWS
# ============================================================

if closed_before_created_rows:

    pd.concat(
        closed_before_created_rows,
        ignore_index=True
    ).to_csv(
        OUTPUT_FOLDER /
        "closed_before_created_rows.csv",
        index=False,
        encoding="utf-8-sig"
    )


if closed_status_missing_date_rows:

    pd.concat(
        closed_status_missing_date_rows,
        ignore_index=True
    ).to_csv(
        OUTPUT_FOLDER /
        "closed_status_missing_closed_date.csv",
        index=False,
        encoding="utf-8-sig"
    )


if nonclosed_with_closed_date_rows:

    pd.concat(
        nonclosed_with_closed_date_rows,
        ignore_index=True
    ).to_csv(
        OUTPUT_FOLDER /
        "nonclosed_status_with_closed_date.csv",
        index=False,
        encoding="utf-8-sig"
    )


# ============================================================
# STATUS WHEN CLOSED DATE IS MISSING
# ============================================================

status_missing_df = pd.DataFrame(
    status_when_closed_missing.items(),
    columns=[
        "status",
        "count"
    ]
).sort_values(
    "count",
    ascending=False
)

status_missing_df.to_csv(
    OUTPUT_FOLDER /
    "missing_closed_date_by_status.csv",
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# PAIR-LEVEL SERVICE QUALITY REPORT
# ============================================================

pair_rows = []

for pair, total in total_by_pair.items():

    agency, complaint = pair

    closed_missing_count = (
        closed_missing_by_pair[pair]
    )

    coords_missing_count = (
        coords_missing_by_pair[pair]
    )

    location_missing_count = (
        location_missing_by_pair[pair]
    )

    pair_rows.append(
        {
            "agency": agency,
            "complaint_type": complaint,
            "total_rows": total,

            "missing_closed_date":
                closed_missing_count,

            "missing_closed_date_percent":
                closed_missing_count
                / total
                * 100,

            "missing_coordinates":
                coords_missing_count,

            "missing_coordinates_percent":
                coords_missing_count
                / total
                * 100,

            "missing_location_type":
                location_missing_count,

            "missing_location_type_percent":
                location_missing_count
                / total
                * 100
        }
    )


pair_quality_df = pd.DataFrame(
    pair_rows
).sort_values(
    [
        "agency",
        "complaint_type"
    ]
)


pair_quality_df.to_csv(
    OUTPUT_FOLDER /
    "service_quality_by_pair.csv",
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# DATASET #3 — RESOLUTION SATISFACTION
# ============================================================

print("\n" + "=" * 79)
print("DATASET #3 — QUALITY ISSUE INVESTIGATION")
print("=" * 79)


survey_files = sorted(
    SURVEY_FOLDER.glob("part_*.csv")
)


survey_total_by_satisfaction = Counter()

survey_missing_reason_by_satisfaction = Counter()

survey_descriptor_missing_rows = []
survey_borough_missing_rows = []
survey_resolution_missing_rows = []


SURVEY_NEEDED_COLUMNS = [
    "unique_key",
    "agency",
    "complaint_type",
    "descriptor",
    "borough",
    "resolution_description",
    "year",
    "month",
    "overall_satisfaction",
    "dissatisfaction_reason"
]


for i, file in enumerate(
    survey_files,
    start=1
):

    df = pd.read_csv(
        file,
        dtype=str,
        low_memory=False
    )

    df = df.reindex(
        columns=SURVEY_NEEDED_COLUMNS
    )


    # --------------------------------------------------------
    # DISSATISFACTION REASON
    # --------------------------------------------------------

    reason_missing = missing_mask(
        df["dissatisfaction_reason"]
    )


    satisfaction = (
        df["overall_satisfaction"]
        .astype("string")
        .fillna("<MISSING>")
        .str.strip()
    )


    survey_total_by_satisfaction.update(
        satisfaction.tolist()
    )


    survey_missing_reason_by_satisfaction.update(
        satisfaction[
            reason_missing
        ].tolist()
    )


    # --------------------------------------------------------
    # TINY MISSING VALUE CASES
    # --------------------------------------------------------

    descriptor_missing = missing_mask(
        df["descriptor"]
    )

    borough_missing = missing_mask(
        df["borough"]
    )

    resolution_missing = missing_mask(
        df["resolution_description"]
    )


    if descriptor_missing.any():

        survey_descriptor_missing_rows.append(
            df.loc[
                descriptor_missing
            ].copy()
        )


    if borough_missing.any():

        survey_borough_missing_rows.append(
            df.loc[
                borough_missing
            ].copy()
        )


    if resolution_missing.any():

        survey_resolution_missing_rows.append(
            df.loc[
                resolution_missing
            ].copy()
        )


    print(
        f"Processed survey file "
        f"{i}/{len(survey_files)}"
    )


# ============================================================
# SATISFACTION / DISSATISFACTION REASON REPORT
# ============================================================

reason_rows = []

for satisfaction_value, total in (
    survey_total_by_satisfaction.items()
):

    missing_count = (
        survey_missing_reason_by_satisfaction[
            satisfaction_value
        ]
    )

    reason_rows.append(
        {
            "overall_satisfaction":
                satisfaction_value,

            "total_responses":
                total,

            "missing_dissatisfaction_reason":
                missing_count,

            "reason_present":
                total - missing_count,

            "missing_reason_percent":
                missing_count
                / total
                * 100
        }
    )


reason_df = pd.DataFrame(
    reason_rows
).sort_values(
    "total_responses",
    ascending=False
)


reason_df.to_csv(
    OUTPUT_FOLDER /
    "dissatisfaction_reason_by_satisfaction.csv",
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# SAVE SMALL SURVEY ANOMALIES
# ============================================================

if survey_descriptor_missing_rows:

    pd.concat(
        survey_descriptor_missing_rows,
        ignore_index=True
    ).to_csv(
        OUTPUT_FOLDER /
        "survey_missing_descriptor_rows.csv",
        index=False,
        encoding="utf-8-sig"
    )


if survey_borough_missing_rows:

    pd.concat(
        survey_borough_missing_rows,
        ignore_index=True
    ).to_csv(
        OUTPUT_FOLDER /
        "survey_missing_borough_rows.csv",
        index=False,
        encoding="utf-8-sig"
    )


if survey_resolution_missing_rows:

    pd.concat(
        survey_resolution_missing_rows,
        ignore_index=True
    ).to_csv(
        OUTPUT_FOLDER /
        "survey_missing_resolution_description_rows.csv",
        index=False,
        encoding="utf-8-sig"
    )


# ============================================================
# TERMINAL SUMMARY
# ============================================================

print("\n" + "=" * 79)
print("QUALITY ISSUE INVESTIGATION FINISHED")
print("=" * 79)


print(
    "\n=== MISSING CLOSED DATE BY STATUS ==="
)

print(
    status_missing_df.to_string(
        index=False
    )
)


print(
    "\n=== SERVICE QUALITY BY PAIR ==="
)

print(
    pair_quality_df.to_string(
        index=False
    )
)


print(
    "\n=== DISSATISFACTION REASON BY SATISFACTION ==="
)

print(
    reason_df.to_string(
        index=False
    )
)


print(
    f"\nReports saved in:\n"
    f"{OUTPUT_FOLDER}"
)

print(
    "\n✅ Raw data was NOT modified."
)