import json
import ollama


MODEL_NAME = "qwen2.5:7b"


# ============================================================
# CITYSIGNAL SAFE AGENT ACTIONS
# ============================================================

ALLOWED_ACTIONS = {
    "remove_duplicates",
    "flag_invalid_values",
    "flag_outliers",
    "no_action",
}


def validate_agent_decisions(decisions):
    """
    Validate AI recommendations before any Python tool
    is allowed to execute them.

    Unsupported or unsafe actions are rejected.
    """

    safe_actions = []

    for item in decisions.get("actions", []):

        action = item.get("action", "no_action")
        confidence = item.get("confidence", 0)

        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0

        if action not in ALLOWED_ACTIONS:
            continue

        safe_actions.append(
            {
                "column": item.get("column"),
                "action": action,
                "reason": item.get(
                    "reason",
                    "No reason provided."
                ),
                "confidence": confidence,
                "requires_human_review": (
                    confidence < 0.80
                ),
            }
        )

    return {
        "dataset": decisions.get(
            "dataset",
            "NYC 311"
        ),
        "summary": decisions.get(
            "summary",
            ""
        ),
        "actions": safe_actions,
    }


def analyze_quality_report(quality_report):
    """
    CitySignal Data Quality Agent.

    The agent analyzes a deterministic Python quality report
    and selects only approved safe actions.

    The agent does not directly modify the dataset.
    """

    prompt = f"""
You are the CitySignal Data Quality Agent.

You are analyzing NYC 311 government service data.

Python has already profiled the current data batch and produced
the following deterministic quality report:

{json.dumps(quality_report, indent=2, default=str)}

Your task is to identify data-quality issues and recommend
safe actions from the approved tool list.

APPROVED ACTIONS:

- remove_duplicates
- flag_invalid_values
- flag_outliers
- no_action

IMPORTANT CITYSIGNAL RULES:

- Never invent missing values.
- Never use mean or mode imputation.
- Never invent ZIP codes, boroughs, districts, precincts,
  coordinates, dates, categories, or text values.
- Never delete an entire column.
- Never automatically delete an outlier.
- Never change a valid value just because it is unusual.
- Use flags when a value is suspicious but uncertain.
- Recommend remove_duplicates ONLY when exact_duplicate_row_count is greater than 0.
- Repeated unique_key values alone are NOT exact duplicates and may represent updated versions of the same NYC 311 request.
- Never recommend remove_duplicates only because repeated_identifier_row_count, repeated_identifier_value_count, repeated_unique_key_row_count, or repeated_unique_key_value_count is greater than 0.
- Missing closed_date is expected for Open, Pending, or In Progress requests and must not be treated as invalid unless Python reports closed_without_closed_date greater than 0.
- A created_date is not invalid merely because the minimum and maximum dates are the same.
- Never claim a date is invalid when invalid_created_date and invalid_closed_date are both 0.
- Recommend flag_invalid_values only when the deterministic quality checks report evidence for that specific column.
- Deterministic Python quality checks override assumptions made from percentages, ranges, or summaries.
- If evidence is insufficient, use no_action.
- Confidence must be between 0 and 1.

Return ONLY valid JSON in exactly this structure:

{{
    "dataset": "NYC 311",
    "summary": "short explanation",
    "actions": [
        {{
            "column": "column name",
            "action": "approved action",
            "reason": "reason supported by the quality report",
            "confidence": 0.95
        }}
    ]
}}
"""

    print()
    print("=" * 60)
    print("CITYSIGNAL DATA QUALITY AGENT")
    print("=" * 60)

    print("Model:", MODEL_NAME)
    print("Analyzing quality report...")

    response = ollama.chat(
        model=MODEL_NAME,
        messages=[
            {
                "role": "user",
                "content": prompt,
            }
        ],
        format="json",
    )

    result_text = (
        response["message"]["content"]
        .strip()
    )

    # ========================================================
    # PARSE AI RESPONSE
    # ========================================================

    try:
        decisions = json.loads(
            result_text
        )

    except json.JSONDecodeError:
        raise ValueError(
            "Data Quality Agent returned invalid JSON."
        )

    # ========================================================
    # DETERMINISTIC DUPLICATE SAFETY GUARD
    # ========================================================

    quality_checks = quality_report.get(
        "quality_checks",
        {}
    )

    profile_report = quality_report.get(
        "profile",
        {}
    )

    exact_duplicate_count = (
        quality_checks.get(
            "exact_duplicate_row_count"
        )
    )

    if exact_duplicate_count is None:
        exact_duplicate_count = (
            profile_report.get(
                "exact_duplicate_row_count",
                0
            )
        )

    # The AI must never remove records only because
    # the same unique_key appears more than once.
    if exact_duplicate_count == 0:

        decisions["actions"] = [
            item
            for item in decisions.get(
                "actions",
                []
            )
            if item.get("action")
            != "remove_duplicates"
        ]
        # ========================================================
    # EVIDENCE-GROUNDED INVALID-VALUE SAFETY GUARD
    # ========================================================

    def has_invalid_value_evidence(column):
        """
        Allow flag_invalid_values only when deterministic
        Python quality checks provide evidence for that column.
        """

        if column == "latitude":
            return (
                quality_checks.get(
                    "invalid_latitude_format",
                    0
                ) > 0
                or quality_checks.get(
                    "invalid_latitude_range",
                    0
                ) > 0
            )

        if column == "longitude":
            return (
                quality_checks.get(
                    "invalid_longitude_format",
                    0
                ) > 0
                or quality_checks.get(
                    "invalid_longitude_range",
                    0
                ) > 0
            )

        if column == "created_date":
            return (
                quality_checks.get(
                    "invalid_created_date",
                    0
                ) > 0
                or quality_checks.get(
                    "closed_before_created",
                    0
                ) > 0
            )

        if column == "closed_date":
            return (
                quality_checks.get(
                    "invalid_closed_date",
                    0
                ) > 0
                or quality_checks.get(
                    "closed_before_created",
                    0
                ) > 0
                or quality_checks.get(
                    "closed_without_closed_date",
                    0
                ) > 0
                or quality_checks.get(
                    "non_closed_with_closed_date",
                    0
                ) > 0
            )

        if column == "status":
            return (
                quality_checks.get(
                    "closed_without_closed_date",
                    0
                ) > 0
                or quality_checks.get(
                    "non_closed_with_closed_date",
                    0
                ) > 0
            )

        return False


    filtered_actions = []

    for item in decisions.get(
        "actions",
        []
    ):

        if (
            item.get("action")
            == "flag_invalid_values"
        ):

            column = item.get("column")

            if not has_invalid_value_evidence(
                column
            ):
                continue

        filtered_actions.append(
            item
        )

    decisions["actions"] = filtered_actions

    # ========================================================
    # FINAL SAFETY VALIDATION
    # ========================================================

    safe_decisions = validate_agent_decisions(
        decisions
    )

    return safe_decisions