import pandas as pd

from data_quality_pipeline import run_data_quality_pipeline


test_df = pd.DataFrame(
    {
        "unique_key": [
            2001,
            2001,
        ],

        "created_date": [
            "2026-01-01",
            "2026-01-01",
        ],

        "closed_date": [
            None,
            "2026-01-03",
        ],

        "agency": [
            "NYPD",
            "NYPD",
        ],

        "complaint_type": [
            "Illegal Parking",
            "Illegal Parking",
        ],

        "status": [
            "Open",
            "Closed",
        ],

        "borough": [
            "QUEENS",
            "QUEENS",
        ],

        "latitude": [
            40.7,
            40.7,
        ],

        "longitude": [
            -73.9,
            -73.9,
        ],
    }
)


cleaned_df, result = run_data_quality_pipeline(
    test_df,
    check_core_scope=False
)


print()
print("FINAL UPDATE TEST DATA:")
print(cleaned_df)

print()
print("QUALITY CHECKS:")
print(result["quality_checks"])

print()
print("AGENT DECISIONS:")
print(result["agent_decisions"])

print()
print()
print("VALIDATION ISSUES:")
print(result["validation_issues"])
print("FINAL ROW COUNT:", len(cleaned_df))