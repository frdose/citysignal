from cleaning.profiler import profile_data
from cleaning.quality_checks import run_quality_checks
from cleaning.cleaning_rules import apply_cleaning_actions
from cleaning.validation import (
    validate_data,
    validate_core_analysis_scope,
)

from agent.data_quality_agent import analyze_quality_report


def run_data_quality_pipeline(
    df,
    check_core_scope=False
):
    """
    CitySignal End-to-End Data Quality Pipeline.

    Flow:
    Data Batch
        -> Profiling
        -> Deterministic Quality Checks
        -> AI Data Quality Agent
        -> Safety Layer
        -> Approved Cleaning Tools
        -> Post-Cleaning Validation
    """

    print()
    print("=" * 60)
    print("CITYSIGNAL END-TO-END DATA QUALITY PIPELINE")
    print("=" * 60)

    # ========================================================
    # STEP 1 - PROFILING
    # ========================================================

    print()
    print("1. Profiling data...")

    profile_report = profile_data(df)

    # ========================================================
    # STEP 2 - DETERMINISTIC QUALITY CHECKS
    # ========================================================

    print()
    print("2. Running deterministic quality checks...")

    quality_checks = run_quality_checks(df)

    # ========================================================
    # STEP 3 - COMBINE EVIDENCE FOR THE AGENT
    # ========================================================

    quality_report = {
        "profile": profile_report,
        "quality_checks": quality_checks,
    }

    # ========================================================
    # STEP 4 - AI AGENT ANALYSIS
    # ========================================================

    print()
    print("3. Data Quality Agent analyzing report...")

    agent_decisions = analyze_quality_report(
        quality_report
    )

    # ========================================================
    # STEP 5 - SAFE TOOL EXECUTION
    # ========================================================

    print()
    print("4. Executing approved cleaning tools...")

    cleaned_df = apply_cleaning_actions(
        df.copy(),
        agent_decisions
    )

    # ========================================================
    # STEP 6 - POST-CLEANING VALIDATION
    # ========================================================

    print()
    print("5. Running post-cleaning validation...")

    validation_issues = validate_data(
        cleaned_df
    )

    # ========================================================
    # STEP 7 - OPTIONAL CORE ANALYSIS SCOPE VALIDATION
    # ========================================================

    scope_issues = None

    if check_core_scope:

        print()
        print("6. Validating CitySignal core analysis scope...")

        scope_issues = validate_core_analysis_scope(
            cleaned_df
        )

    # ========================================================
    # FINAL RESULT
    # ========================================================

    result = {
        "profile_report": profile_report,
        "quality_checks": quality_checks,
        "agent_decisions": agent_decisions,
        "validation_issues": validation_issues,
        "scope_issues": scope_issues,
    }

    print()
    print("=" * 60)
    print("CITYSIGNAL DATA QUALITY PIPELINE COMPLETE")
    print("=" * 60)

    return cleaned_df, result