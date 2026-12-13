"""Anomaly detection: one-off unusual months in each monitored metric.

An anomaly is a single month far outside the baseline while the months before
it were normal: a spike or drop in requests, unusually long resolution times,
or a sudden fall in satisfaction. Persistent changes are handled separately by
ml.trend_detection. Baselines and data loading come from ml.monitoring_metrics.
"""

from __future__ import annotations

from typing import Any

from ml.monitoring_metrics import METRICS, NOT_ASSESSED, describe, iter_groups


# Metric-specific rules: how far outside the baseline a single month must be.
RULES: dict[str, dict[str, Any]] = {
    "request_volume": {
        "anomaly_z": 3.0,
        "prior_normal_z": 1.5,
        "required": ("one_month_spike", "one_month_drop"),
        "meanings": {
            "one_month_spike": "Only the latest month far above the seasonal expectation, after normal months.",
            "one_month_drop": "Only the latest month far below the seasonal expectation, after normal months.",
        },
    },
    "resolution_time": {
        "anomaly_z": 3.0,
        "anomaly_deviation": 0.25,
        "prior_normal_z": 1.5,
        "required": ("unusually_long",),
        "meanings": {
            "unusually_long": "The latest mature month's resolution times were unusually long (at least 25% over expectation), after normal months.",
        },
    },
    "resolution_satisfaction": {
        "anomaly_z": 3.0,
        "drop_pp": 10.0,
        "prior_normal_z": 1.5,
        "required": ("unexpected_drop",),
        "meanings": {
            "unexpected_drop": "The latest month's satisfied share fell at least 10 points below its baseline, more than its sample size explains, after normal months.",
        },
    },
    "customer_satisfaction": {
        "anomaly_z": 3.0,
        "sudden_points": 0.20,
        "required": ("sudden_drop",),
        "meanings": {
            "sudden_drop": "The latest assessable month's average score fell at least 0.20 points below baseline, more than its sample size explains.",
            "sudden_rise": "The latest assessable month's average score rose at least 0.20 points above baseline, more than its sample size explains.",
        },
    },
}


def classify(spec, measured: dict[str, Any]) -> str:
    rules = RULES[spec.key]
    if spec.method == "mean_score":
        z, change = measured["latest_z"], measured["latest_change_points"]
        if z <= -rules["anomaly_z"] and change <= -rules["sudden_points"]:
            return "sudden_drop"
        if z >= rules["anomaly_z"] and change >= rules["sudden_points"]:
            return "sudden_rise"
        return "normal"
    z = [float("nan") if v is None else v for v in measured["recent_z_scores"]]
    latest, previous, earlier = z[-1], z[-2], z[-3]
    prior = rules["prior_normal_z"]
    if spec.method == "proportion":
        normal_before = not (previous <= -prior) and not (earlier <= -prior)
        if latest <= -rules["anomaly_z"] and measured["recent_change_pp"][-1] <= -rules["drop_pp"] and normal_before:
            return "unexpected_drop"
        return "normal"
    normal_before_up = previous < prior and earlier < prior
    if spec.method == "seasonal_delay":
        deviation = measured["recent_deviation_pct"][-1] / 100
        if latest >= rules["anomaly_z"] and deviation >= rules["anomaly_deviation"] and normal_before_up:
            return "unusually_long"
        return "normal"
    if latest >= rules["anomaly_z"] and normal_before_up:
        return "one_month_spike"
    if latest <= -rules["anomaly_z"] and previous > -prior and earlier > -prior:
        return "one_month_drop"
    return "normal"


def scan(metrics: tuple[str, ...] = tuple(METRICS)) -> dict[str, Any]:
    """Classify the latest month of every group of every requested metric."""

    rows, profiles = [], {}
    for spec, level, gid, profile, measured, readiness in iter_groups(metrics):
        classification = readiness or classify(spec, measured)
        row = {"analysis": "anomaly", "metric": spec.key, "metric_label": spec.label, "priority": spec.priority,
               "group_id": gid, "level": level, "classification": classification, **measured}
        if classification in RULES[spec.key]["meanings"]:
            row["measured"] = describe(spec, row)
        rows.append(row)
        if profile is not None:
            profiles[(spec.key, gid)] = profile
    return {"analysis": "anomaly", "rows": rows, "profiles": profiles}


def meanings(metric: str) -> dict[str, str]:
    return {**RULES[metric]["meanings"], **NOT_ASSESSED}


def flagged(row: dict[str, Any]) -> bool:
    return row["classification"] in RULES[row["metric"]]["meanings"]


def required(row: dict[str, Any]) -> bool:
    return row["classification"] in RULES[row["metric"]]["required"]
