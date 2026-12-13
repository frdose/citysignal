import pandas as pd

from agent.data_quality_agent import validate_agent_decisions
from cleaning.cleaning_rules import apply_cleaning_actions


# ============================================================
# TEST DATA
# ============================================================

test_df = pd.DataFrame(
    {
        "unique_key": [1, 1, 2],
        "created_date": [
            "2026-01-01",
            "2026-01-01",
            "2026-01-02",
        ],
        "status": [
            "Closed",
            "Closed",
            "Open",
        ],
        "closed_date": [
            "2026-01-02",
            "2026-01-02",
            None,
        ],
        "agency": [
            " NYPD ",
            " NYPD ",
            "DOT",
        ],
        "complaint_type": [
            "Illegal Parking",
            "Illegal Parking",
            "Street Condition",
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
# RAW AI DECISIONS
# ============================================================

raw_decisions = {
    "dataset": "NYC 311",
    "summary": "Final CitySignal safe-agent test.",
    "actions": [
        {
            "column": "unique_key",
            "action": "remove_duplicates",
            "reason": "Duplicate records detected.",
            "confidence": 0.99,
        },
        {
            "column": "latitude",
            "action": "flag_invalid_values",
            "reason": "Invalid latitude detected.",
            "confidence": 0.98,
        },
        {
            "column": "latitude",
            "action": "flag_outliers",
            "reason": "Possible unusual geographic value.",
            "confidence": 0.60,
        },
        {
            "column": "created_date",
            "action": "convert_date",
            "reason": "This action should be rejected.",
            "confidence": 0.99,
        },
    ],
}


# ============================================================
# SAFETY LAYER
# ============================================================

safe_decisions = validate_agent_decisions(
    raw_decisions
)

print()
print("SAFE AGENT DECISIONS:")

for action in safe_decisions["actions"]:
    print(
        action["action"],
        "|",
        action["column"],
        "| confidence:",
        action["confidence"],
        "| human review:",
        action["requires_human_review"],
    )


# ============================================================
# TOOL EXECUTION
# ============================================================

result = apply_cleaning_actions(
    test_df,
    safe_decisions
)


print()
print("FINAL TEST DATA:")
print(result)

print()
print("FINAL ROW COUNT:", len(result))