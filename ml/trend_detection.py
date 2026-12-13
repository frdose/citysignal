"""Trend detection: sustained or gradual changes in each monitored metric.

A trend is a change that persists: several consecutive months beyond the
baseline, or a significant shift between the last six months and the six
before. One-off unusual months are handled separately by ml.anomaly_detection.
Baselines and data loading come from ml.monitoring_metrics.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ml.monitoring_metrics import METRICS, NOT_ASSESSED, describe, iter_groups


# Metric-specific rules: what counts as a trend, and which findings must be reported.
RULES: dict[str, dict[str, Any]] = {
    "request_volume": {
        "elevated_z": 1.5,
        "sustained_deviation": 0.10,
        "required": ("sustained_increase", "sustained_decrease"),
        "meanings": {
            "sustained_increase": "Above the seasonal expectation in each of the last three months (at least 10% on average).",
            "sustained_decrease": "Below the seasonal expectation in each of the last three months (at least 10% on average).",
            "emerging_increase": "The last two months above expectation; watch whether it continues.",
            "emerging_decrease": "The last two months below expectation; watch whether it continues.",
        },
    },
    "resolution_time": {
        "elevated_z": 1.5,
        "sustained_deviation": 0.15,
        "required": ("worsening_delay",),
        "meanings": {
            "worsening_delay": "Resolution took longer than the seasonal expectation in each of the last three mature months (at least 15% on average).",
            "emerging_delay": "The last two mature months slower than expected; watch whether it continues.",
        },
    },
    "resolution_satisfaction": {
        "elevated_z": 1.5,
        "sustained_pp": 5.0,
        "gradual_z": 2.5,
        "gradual_pp": 3.0,
        "required": ("sustained_decline", "gradual_decline"),
        "meanings": {
            "sustained_decline": "Satisfied share below its 12-month baseline in each of the last three months (at least 5 points overall).",
            "gradual_decline": "The last six months significantly less satisfied than the same six months a year earlier (at least 3 points).",
            "sustained_improvement": "Satisfied share above baseline in each of the last three months.",
        },
    },
    "customer_satisfaction": {
        "gradual_z": 2.5,
        "gradual_points": 0.10,
        "required": ("gradual_deterioration",),
        "meanings": {
            "gradual_deterioration": "The last six assessable months scored significantly lower than the six before (at least 0.10 points on the 1-5 scale).",
            "gradual_improvement": "The last six assessable months scored significantly higher than the six before.",
        },
    },
}


def _seasonal(rules: dict[str, Any], measured: dict[str, Any], upward_only: bool) -> str:
    z = np.asarray(measured["recent_z_scores"], dtype=float)
    deviation = np.asarray(measured["recent_deviation_pct"], dtype=float) / 100
    elevated, sustained = rules["elevated_z"], rules["sustained_deviation"]
    if upward_only:
        if (z >= elevated).all() and deviation.mean() >= sustained:
            return "worsening_delay"
        if z[-1] >= elevated and z[-2] >= elevated:
            return "emerging_delay"
        return "normal"
    if (z >= elevated).all() and deviation.mean() >= sustained:
        return "sustained_increase"
    if (z <= -elevated).all() and deviation.mean() <= -sustained:
        return "sustained_decrease"
    if z[-1] >= elevated and z[-2] >= elevated:
        return "emerging_increase"
    if z[-1] <= -elevated and z[-2] <= -elevated:
        return "emerging_decrease"
    return "normal"


def _proportion(rules: dict[str, Any], measured: dict[str, Any], min_sample: int) -> str:
    z = np.asarray([np.nan if v is None else v for v in measured["recent_z_scores"]], dtype=float)
    assessable = (np.asarray(measured["recent_responses"]) >= min_sample).all() and np.isfinite(z).all()
    pooled = measured["recent_pooled_change_pp"]
    if assessable and (z <= -rules["elevated_z"]).all() and pooled <= -rules["sustained_pp"]:
        return "sustained_decline"
    gradual_z, gradual_pp = measured["last_6_vs_year_earlier_z"], measured["last_6_vs_year_earlier_pp"]
    if gradual_z is not None and gradual_z <= -rules["gradual_z"] and gradual_pp <= -rules["gradual_pp"]:
        return "gradual_decline"
    if assessable and (z >= rules["elevated_z"]).all() and pooled >= rules["sustained_pp"]:
        return "sustained_improvement"
    return "normal"


def _mean_score(rules: dict[str, Any], measured: dict[str, Any]) -> str:
    gradual_z, change = measured["last_6_vs_previous_6_z"], measured["last_6_vs_previous_6_points"]
    if gradual_z is None:
        return "normal"
    if gradual_z <= -rules["gradual_z"] and change <= -rules["gradual_points"]:
        return "gradual_deterioration"
    if gradual_z >= rules["gradual_z"] and change >= rules["gradual_points"]:
        return "gradual_improvement"
    return "normal"


def classify(spec, measured: dict[str, Any]) -> str:
    rules = RULES[spec.key]
    if spec.method == "seasonal_volume":
        return _seasonal(rules, measured, upward_only=False)
    if spec.method == "seasonal_delay":
        return _seasonal(rules, measured, upward_only=True)
    if spec.method == "proportion":
        return _proportion(rules, measured, spec.min_sample)
    return _mean_score(rules, measured)


def scan(metrics: tuple[str, ...] = tuple(METRICS)) -> dict[str, Any]:
    """Classify trends for every group of every requested metric."""

    rows, profiles = [], {}
    for spec, level, gid, profile, measured, readiness in iter_groups(metrics):
        classification = readiness or classify(spec, measured)
        row = {"analysis": "trend", "metric": spec.key, "metric_label": spec.label, "priority": spec.priority,
               "group_id": gid, "level": level, "classification": classification, **measured}
        if classification in RULES[spec.key]["meanings"]:
            row["measured"] = describe(spec, row)
        rows.append(row)
        if profile is not None:
            profiles[(spec.key, gid)] = profile
    return {"analysis": "trend", "rows": rows, "profiles": profiles}


def meanings(metric: str) -> dict[str, str]:
    return {**RULES[metric]["meanings"], **NOT_ASSESSED}


def flagged(row: dict[str, Any]) -> bool:
    return row["classification"] in RULES[row["metric"]]["meanings"]


def required(row: dict[str, Any]) -> bool:
    return row["classification"] in RULES[row["metric"]]["required"]
