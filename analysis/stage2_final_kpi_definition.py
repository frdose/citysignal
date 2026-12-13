from pathlib import Path

import pandas as pd


OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)

KPI_FILE = (
    OUTPUT_FOLDER
    / "final_management_kpi_dictionary.csv"
)

GUARDRAIL_FILE = (
    OUTPUT_FOLDER
    / "final_kpi_guardrails_and_exclusions.csv"
)

SUMMARY_FILE = (
    OUTPUT_FOLDER
    / "stage2_final_kpi_summary.txt"
)


# ============================================================
# FINAL MANAGEMENT KPI DICTIONARY
# ============================================================

KPI_DEFINITIONS = [

    # --------------------------------------------------------
    # OPERATIONAL PERFORMANCE
    # --------------------------------------------------------

    {
        "kpi_id": "OP01",
        "category": "Operational Performance",
        "kpi_name": "Complaint Volume",
        "source": "NYC311 Service Requests",
        "metric_or_formula": "service_requests",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Shows service demand and workload volume.",
        "direction":
            "Context dependent",
        "priority": "CORE",
        "reliability_rule":
            "Use the validated monthly Service Requests aggregate.",
        "important_caution":
            "High volume does not automatically mean poor performance.",
    },

    {
        "kpi_id": "OP02",
        "category": "Operational Performance",
        "kpi_name": "Month-over-Month Request Volume Change",
        "source": "NYC311 Service Requests",
        "metric_or_formula":
            "(Current month requests / Previous month requests - 1) * 100",
        "primary_grain": "Month + Agency + Service",
        "management_use":
            "Highlights short-term changes in service demand.",
        "direction":
            "Large increases may require attention",
        "priority": "SUPPORTING",
        "reliability_rule":
            "Interpret together with historical and seasonal context.",
        "important_caution":
            "A monthly increase may reflect normal seasonal variation.",
    },

    {
        "kpi_id": "OP03",
        "category": "Operational Performance",
        "kpi_name": "Demand Pressure vs 6-Month Baseline",
        "source": "NYC311 Service Requests",
        "metric_or_formula":
            "(Current requests / Previous 6-month median - 1) * 100",
        "primary_grain": "Month + Agency + Service",
        "management_use":
            "Detects unusual demand pressure relative to recent history.",
        "direction":
            "Higher positive values indicate higher demand pressure",
        "priority": "CORE",
        "reliability_rule":
            "Requires six previous operational months.",
        "important_caution":
            "Currently an analytical monitoring feature, not a final alert rule.",
    },

    {
        "kpi_id": "OP04",
        "category": "Operational Performance",
        "kpi_name": "Closure Rate",
        "source": "NYC311 Service Requests",
        "metric_or_formula":
            "closed_status_requests / service_requests * 100",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Shows the share of requests recorded as Closed.",
        "direction":
            "Higher is operationally preferable",
        "priority": "CORE",
        "reliability_rule":
            "Use with resolution time and customer-experience KPIs.",
        "important_caution":
            "Closure does not prove that the customer's problem was satisfactorily resolved.",
    },

    {
        "kpi_id": "OP05",
        "category": "Operational Performance",
        "kpi_name": "Average Resolution Time",
        "source": "NYC311 Service Requests",
        "metric_or_formula":
            "Weighted average of valid non-negative resolution hours",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Measures how long closed requests take to resolve.",
        "direction":
            "Lower is generally preferable",
        "priority": "CORE",
        "reliability_rule":
            "Calculated only from requests with valid resolution duration.",
        "important_caution":
            "The mean can be influenced by long-duration cases and should later be complemented by robust distribution metrics if needed.",
    },

    {
        "kpi_id": "OP06",
        "category": "Operational Performance",
        "kpi_name": "Resolution Time vs 6-Month Baseline",
        "source": "NYC311 Service Requests",
        "metric_or_formula":
            "(Current resolution hours / Previous 6-month median - 1) * 100",
        "primary_grain": "Month + Agency + Service",
        "management_use":
            "Identifies deterioration in operational resolution speed.",
        "direction":
            "Higher positive values indicate slower performance",
        "priority": "CORE",
        "reliability_rule":
            "Requires six previous operational months.",
        "important_caution":
            "Currently used for analytical screening, not as a validated production alert threshold.",
    },

    {
        "kpi_id": "OP07",
        "category": "Operational Performance",
        "kpi_name": "Unresolved Request Rate",
        "source": "NYC311 Service Requests",
        "metric_or_formula":
            "(service_requests - closed_status_requests) / service_requests * 100",
        "primary_grain": "Agency + Service + Borough / Created-month cohort",
        "management_use":
            "Shows the unresolved load among requests in each analytical cohort.",
        "direction":
            "Lower is generally preferable",
        "priority": "SUPPORTING",
        "reliability_rule":
            "Interpret recent request cohorts with data-maturity caution.",
        "important_caution":
            "This is NOT a historical month-end backlog measure.",
    },

    # --------------------------------------------------------
    # RESOLUTION CUSTOMER EXPERIENCE
    # --------------------------------------------------------

    {
        "kpi_id": "CX01",
        "category": "Resolution Customer Experience",
        "kpi_name": "Average Resolution Satisfaction Score",
        "source": "311 Resolution Satisfaction Survey",
        "metric_or_formula":
            "Weighted mean of satisfaction_score on the 1-5 scale",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Summarizes respondents' satisfaction with resolution outcomes.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "Always display with survey response count.",
        "important_caution":
            "Survey respondents are not equivalent to all Service Request users.",
    },

    {
        "kpi_id": "CX02",
        "category": "Resolution Customer Experience",
        "kpi_name": "Satisfaction Rate",
        "source": "311 Resolution Satisfaction Survey",
        "metric_or_formula":
            "satisfied_responses / survey_responses * 100",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Shows the share of survey responses classified as satisfied.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "For monthly comparisons, use at least 100 responses where possible.",
        "important_caution":
            "Do not interpret as the satisfaction rate of every Service Request user.",
    },

    {
        "kpi_id": "CX03",
        "category": "Resolution Customer Experience",
        "kpi_name": "Dissatisfaction Rate",
        "source": "311 Resolution Satisfaction Survey",
        "metric_or_formula":
            "dissatisfied_responses / survey_responses * 100",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Highlights customer-experience deterioration and problematic service outcomes.",
        "direction":
            "Lower is preferable",
        "priority": "CORE",
        "reliability_rule":
            "For monthly comparisons, use at least 100 responses where possible.",
        "important_caution":
            "Use together with survey response count and dissatisfaction reasons.",
    },

    {
        "kpi_id": "CX04",
        "category": "Resolution Customer Experience",
        "kpi_name": "Survey Response Count",
        "source": "311 Resolution Satisfaction Survey",
        "metric_or_formula":
            "survey_responses",
        "primary_grain": "Month + Agency + Service + Borough",
        "management_use":
            "Provides a reliability context for satisfaction percentages.",
        "direction":
            "Higher generally provides more stable descriptive rates",
        "priority": "QUALITY_GUARDRAIL",
        "reliability_rule":
            "Monthly EDA comparisons use a 100-response screening threshold where possible.",
        "important_caution":
            "This is not a Service Request survey response rate because row-level eligibility is not established.",
    },

    {
        "kpi_id": "CX05",
        "category": "Resolution Customer Experience",
        "kpi_name": "Dominant Dissatisfaction Theme",
        "source": "311 Resolution Satisfaction Survey",
        "metric_or_formula":
            "Most frequent normalized dissatisfaction reason theme",
        "primary_grain": "Agency + Service / Borough",
        "management_use":
            "Explains the most common identifiable reason behind dissatisfaction.",
        "direction":
            "Diagnostic indicator",
        "priority": "CORE",
        "reliability_rule":
            "Preserve original reasons and use normalized themes only for analysis.",
        "important_caution":
            "'Other' represents a large share of responses and limits detailed root-cause interpretation.",
    },

    # --------------------------------------------------------
    # NYC311 CALL CENTER CUSTOMER EXPERIENCE
    # --------------------------------------------------------

    {
        "kpi_id": "CC01",
        "category": "NYC311 Call Center Experience",
        "kpi_name": "Overall Call Center Satisfaction",
        "source": "311 Customer Satisfaction Survey",
        "metric_or_formula":
            "Average overall_satisfaction_score on the 1-5 scale",
        "primary_grain": "Citywide + Year / Month",
        "management_use":
            "Tracks overall NYC311 Call Center customer experience.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "Use independently from agency/service-level Resolution Satisfaction.",
        "important_caution":
            "This dataset has no Agency, Complaint Type, or Borough dimensions.",
    },

    {
        "kpi_id": "CC02",
        "category": "NYC311 Call Center Experience",
        "kpi_name": "Wait Time Rating",
        "source": "311 Customer Satisfaction Survey",
        "metric_or_formula":
            "Average wait_time_score on the 1-5 scale",
        "primary_grain": "Citywide + Year / Month",
        "management_use":
            "Measures customer perception of call waiting experience.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "Use normalized valid survey ratings.",
        "important_caution":
            "This is a perception rating, NOT actual waiting time in seconds or minutes.",
    },

    {
        "kpi_id": "CC03",
        "category": "NYC311 Call Center Experience",
        "kpi_name": "Agent Customer Service Rating",
        "source": "311 Customer Satisfaction Survey",
        "metric_or_formula":
            "Average agent_customer_service_score on the 1-5 scale",
        "primary_grain": "Citywide + Year / Month",
        "management_use":
            "Tracks perceived quality of agent interaction.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "Use valid normalized responses.",
        "important_caution":
            "Does not directly measure agency resolution quality.",
    },

    {
        "kpi_id": "CC04",
        "category": "NYC311 Call Center Experience",
        "kpi_name": "Agent Job Knowledge Rating",
        "source": "311 Customer Satisfaction Survey",
        "metric_or_formula":
            "Average agent_job_knowledge_score on the 1-5 scale",
        "primary_grain": "Citywide + Year / Month",
        "management_use":
            "Measures perceived agent knowledge.",
        "direction":
            "Higher is preferable",
        "priority": "SUPPORTING",
        "reliability_rule":
            "Use valid normalized responses.",
        "important_caution":
            "Independent from agency operational performance.",
    },

    {
        "kpi_id": "CC05",
        "category": "NYC311 Call Center Experience",
        "kpi_name": "Answer Satisfaction",
        "source": "311 Customer Satisfaction Survey",
        "metric_or_formula":
            "Average answer_satisfaction_score on the 1-5 scale",
        "primary_grain": "Citywide + Year / Month",
        "management_use":
            "Tracks satisfaction with the answer or information received.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "Use valid normalized responses.",
        "important_caution":
            "Measures the Call Center interaction, not final agency resolution.",
    },

    {
        "kpi_id": "CC06",
        "category": "NYC311 Call Center Experience",
        "kpi_name": "Net Promoter Score",
        "source": "311 Customer Satisfaction Survey",
        "metric_or_formula":
            "(Promoters - Detractors) / Valid NPS responses * 100",
        "primary_grain": "Citywide + Year / Month",
        "management_use":
            "Provides a high-level measure of customer advocacy.",
        "direction":
            "Higher is preferable",
        "priority": "CORE",
        "reliability_rule":
            "Use only valid NPS responses on the 0-10 scale.",
        "important_caution":
            "NPS is citywide Call Center context and cannot be assigned to a specific agency or service.",
    },

    # --------------------------------------------------------
    # CONTEXTUAL EVIDENCE
    # --------------------------------------------------------

    {
        "kpi_id": "CT01",
        "category": "Contextual Evidence",
        "kpi_name": "Facility Count",
        "source": "NYC Facilities Database",
        "metric_or_formula":
            "facility_count",
        "primary_grain": "Agency + Borough",
        "management_use":
            "Provides physical service-infrastructure context.",
        "direction":
            "Context only",
        "priority": "CONTEXT",
        "reliability_rule":
            "Use only mapped agencies with reliable facility records.",
        "important_caution":
            "HPD has no reliable mapped facilities and facility count is not causal evidence of performance.",
    },

    {
        "kpi_id": "CT02",
        "category": "Contextual Evidence",
        "kpi_name": "Current Modified Budget",
        "source": "NYC Expense Budget Details",
        "metric_or_formula":
            "current_modified_budget_amount",
        "primary_grain": "Agency + Fiscal Year",
        "management_use":
            "Provides current financial-plan context for management review.",
        "direction":
            "Context only",
        "priority": "CONTEXT",
        "reliability_rule":
            "Use latest selected publication snapshot for each Fiscal Year.",
        "important_caution":
            "Budget amount is not actual expenditure and does not prove resource availability or service causality.",
    },

    {
        "kpi_id": "CT03",
        "category": "Contextual Evidence",
        "kpi_name": "Budget Change Percentage",
        "source": "NYC Expense Budget Details",
        "metric_or_formula":
            "(Current Modified Budget - Adopted Budget) / Adopted Budget * 100",
        "primary_grain": "Agency + Fiscal Year",
        "management_use":
            "Shows how the modified budget differs from the adopted budget.",
        "direction":
            "Context only",
        "priority": "CONTEXT",
        "reliability_rule":
            "Interpret within fiscal-year semantics.",
        "important_caution":
            "Fiscal Year is not assumed to be identical to Calendar Year.",
    },

    {
        "kpi_id": "CT04",
        "category": "Contextual Evidence",
        "kpi_name": "Current Modified Budget Positions",
        "source": "NYC Expense Budget Details",
        "metric_or_formula":
            "current_modified_budget_positions",
        "primary_grain": "Agency + Fiscal Year",
        "management_use":
            "Provides staffing-position context from the budget dataset.",
        "direction":
            "Context only",
        "priority": "CONTEXT",
        "reliability_rule":
            "Use only as financial-plan staffing context.",
        "important_caution":
            "Budgeted positions are not equivalent to actual filled staffing levels.",
    },
]


# ============================================================
# GUARDRAILS / EXCLUSIONS
# ============================================================

GUARDRAILS = [

    {
        "item": "Facility Capacity",
        "decision": "EXCLUDED",
        "reason":
            "Usable capacity is zero for the mapped CitySignal agencies.",
    },

    {
        "item": "Historical Month-End Backlog",
        "decision": "NOT AVAILABLE",
        "reason":
            "The monthly Service Request table groups requests by creation month and does not contain historical month-end status snapshots.",
    },

    {
        "item": "Service Request Survey Response Rate",
        "decision": "NOT CALCULATED",
        "reason":
            "Resolution Satisfaction is not treated as a row-level response set for all Service Requests and no valid denominator is established.",
    },

    {
        "item": "Budget as Actual Spending",
        "decision": "PROHIBITED INTERPRETATION",
        "reason":
            "The dataset contains budget context rather than verified actual expenditure.",
    },

    {
        "item": "Budget / Facilities as Causal Drivers",
        "decision": "PROHIBITED INTERPRETATION",
        "reason":
            "Contextual association must not be interpreted as causation.",
    },

    {
        "item": "Closure Rate as Standalone Service Quality",
        "decision": "PROHIBITED INTERPRETATION",
        "reason":
            "EDA found closure rate had very weak association with customer satisfaction and a closed request does not prove successful customer resolution.",
    },

    {
        "item": "Recent Unresolved Request Rate",
        "decision": "USE WITH CAUTION",
        "reason":
            "Recent request cohorts have had less time to close and may show artificial maturity effects.",
    },

    {
        "item": "Monthly Satisfaction with Small Samples",
        "decision": "USE WITH CAUTION",
        "reason":
            "Stage 2 uses 100 survey responses as an exploratory screening threshold for more stable monthly CX comparisons.",
    },

    {
        "item": "2026 Full-Year Comparison",
        "decision": "PROHIBITED",
        "reason":
            "The common analytical window currently ends in September 2026, so 2026 is a partial year.",
    },

    {
        "item": "Deterioration Screening Thresholds",
        "decision": "NOT PRODUCTION RULES",
        "reason":
            "The 20% operational and 5-percentage-point CX thresholds were used only for Stage 2 exploratory screening and require later validation.",
    },

    {
        "item": "Language Differences in Customer Satisfaction",
        "decision": "DESCRIPTIVE ONLY",
        "reason":
            "Observed language differences are contextual and are not interpreted as causal effects.",
    },

    {
        "item": "Dissatisfaction Reason 'Other'",
        "decision": "LIMITATION",
        "reason":
            "A large share of dissatisfaction reasons is classified as Other, limiting detailed root-cause interpretation.",
    },
]


def main():

    print()
    print("=" * 85)
    print(
        "CITYSIGNAL STAGE 2 - "
        "FINAL MANAGEMENT KPI DEFINITION"
    )
    print("=" * 85)

    kpi_df = pd.DataFrame(
        KPI_DEFINITIONS
    )

    guardrail_df = pd.DataFrame(
        GUARDRAILS
    )

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    duplicate_kpi_ids = int(
        kpi_df["kpi_id"]
        .duplicated()
        .sum()
    )

    missing_required = int(
        kpi_df[
            [
                "kpi_id",
                "category",
                "kpi_name",
                "source",
                "metric_or_formula",
                "priority",
            ]
        ]
        .isna()
        .any(
            axis=1
        )
        .sum()
    )

    print()
    print(
        "Defined management indicators:",
        len(kpi_df),
    )

    print(
        "Duplicate KPI IDs:",
        duplicate_kpi_ids,
    )

    print(
        "Rows missing required KPI fields:",
        missing_required,
    )

    assert duplicate_kpi_ids == 0
    assert missing_required == 0

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    kpi_df.to_csv(
        KPI_FILE,
        index=False,
        encoding="utf-8",
    )

    guardrail_df.to_csv(
        GUARDRAIL_FILE,
        index=False,
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Summary counts
    # --------------------------------------------------------

    category_summary = (
        kpi_df.groupby(
            "category"
        )
        .size()
        .reset_index(
            name="indicator_count"
        )
    )

    priority_summary = (
        kpi_df["priority"]
        .value_counts()
        .rename_axis(
            "priority"
        )
        .reset_index(
            name="indicator_count"
        )
    )

    print()
    print("=" * 85)
    print(
        "FINAL KPI / INDICATOR CATEGORIES"
    )
    print("=" * 85)

    print(
        category_summary.to_string(
            index=False
        )
    )

    print()
    print("=" * 85)
    print(
        "PRIORITY SUMMARY"
    )
    print("=" * 85)

    print(
        priority_summary.to_string(
            index=False
        )
    )

    print()
    print("=" * 85)
    print(
        "CORE MANAGEMENT KPIs"
    )
    print("=" * 85)

    core = kpi_df[
        kpi_df["priority"] == "CORE"
    ][
        [
            "kpi_id",
            "category",
            "kpi_name",
            "primary_grain",
        ]
    ]

    print(
        core.to_string(
            index=False
        )
    )

    print()
    print("=" * 85)
    print(
        "IMPORTANT EXCLUSIONS / GUARDRAILS"
    )
    print("=" * 85)

    print(
        guardrail_df.to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # Human-readable Stage 2 completion summary
    # --------------------------------------------------------

    summary_text = """
CITYSIGNAL - STAGE 2 FINAL KPI SUMMARY
======================================

Stage 2 Goal
------------
Transform the validated CitySignal data foundation into a clear
management measurement framework based on evidence discovered
during exploratory data analysis.

Final KPI Design Principles
---------------------------
1. Operational performance and customer experience are measured
   separately because Stage 2 showed that no single operational
   metric explains customer satisfaction.

2. Closure Rate is retained as an operational KPI, but it is not
   treated as a standalone measure of service quality.

3. Complaint Volume, Resolution Time, Satisfaction, and
   Dissatisfaction remain complementary management signals.

4. Survey Response Count is retained as a quality/reliability
   guardrail for customer-experience interpretation.

5. Dissatisfaction reasons are used to explain customer outcomes,
   with special attention to the ISSUE_NOT_CORRECTED theme.

6. The independent NYC311 Customer Satisfaction Survey is used
   as citywide Call Center experience evidence and is not joined
   to specific agencies, services, or boroughs.

7. Facilities and Budget are contextual evidence only.
   They are not interpreted as causal explanations.

8. Facility Capacity is excluded because usable capacity is not
   available for the mapped core agencies.

9. Unresolved Request Rate is not described as historical
   month-end backlog.

10. Deterioration screening thresholds produced during Stage 2
    remain exploratory and must be validated before becoming
    production Problem Detection or Decision Agent rules.

Stage 2 Completed Analyses
--------------------------
11A - Baseline Operational + Resolution Experience EDA
11B - Service x Borough Analysis
11C - Temporal Trends & Descriptive Seasonality
11D - Dissatisfaction Reasons Analysis
11E - Independent Customer Satisfaction Survey EDA
11F - Facilities + Budget Context EDA
11G - Operational Performance x Customer Experience Relationships
11H - Unresolved Request Load Analysis
11I - Deterioration Pattern Screening
11J - Final Management KPI Definition

Next Project Stage
------------------
Stage 3 - Machine Learning / Forecasting

The finalized KPI framework can later support:
- Power BI management dashboards
- Forecasting
- Anomaly detection
- Problem detection
- Decision & Action Agent evidence
- Management alerts and decision cases
"""

    SUMMARY_FILE.write_text(
        summary_text.strip() + "\n",
        encoding="utf-8",
    )

    print()
    print(
        "KPI dictionary saved to:",
        KPI_FILE,
    )

    print(
        "Guardrails file saved to:",
        GUARDRAIL_FILE,
    )

    print(
        "Stage 2 summary saved to:",
        SUMMARY_FILE,
    )

    print()
    print("=" * 85)
    print(
        "STAGE 2 FINAL KPI DEFINITION COMPLETE"
    )
    print("=" * 85)


if __name__ == "__main__":
    main()