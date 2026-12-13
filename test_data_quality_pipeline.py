import pandas as pd

from data_quality_pipeline import run_data_quality_pipeline


# ============================================================
# SAFE TEST DATA
# ============================================================

test_df = pd.DataFrame(
    {
        "unique_key": [
            1001,
            1001,
            1002,
        ],

        "created_date": [
            "2026-01-01",
            "2026-01-01",
            "2026-01-02",
        ],

        "closed_date": [
            "2026-01-02",
            "2026-01-02",
            None,
        ],

        "agency": [
            "NYPD",
            "NYPD",
            "DOT",
        ],

        "complaint_type": [
            "Illegal Parking",
            "Illegal Parking",
            "Street Condition",
        ],

        "status": [
            "Closed",
            "Closed",
            "Open",
        ],

        "borough": [
            "QUEENS",
            "QUEENS",
            "BROOKLYN",
        ],

        "latitude": [
            40.7,
            40.7,
            120.0,
        ],

        "longitude": [
            -73.9,
            -73.9,
            -73.8,
        ],
    }
)


# ============================================================
# RUN COMPLETE CITYSIGNAL PIPELINE
# ============================================================

cleaned_df, result = run_data_quality_pipeline(
    test_df,
    check_core_scope=False
)


# ============================================================
# RESULTS
# ============================================================

print()
print("FINAL CLEANED DATA:")
print(cleaned_df)

print()
print("QUALITY CHECKS:")
print(result["quality_checks"])

print()
print("AGENT DECISIONS:")
print(result["agent_decisions"])

print()
print("VALIDATION ISSUES:")
print(result["validation_issues"])

print()
print(
    "FINAL ROW COUNT:",
    len(cleaned_df)
)