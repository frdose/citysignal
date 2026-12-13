"""Shared metric definitions, data loading, and baselines for monitoring.

Used by ml.trend_detection (sustained / gradual changes) and
ml.anomaly_detection (one-off unusual months) so both compare each metric with
the same baseline. Each metric has its own method:

request_volume           Counts with strong seasonality (heat complaints swing ~20x).
                         Expected = same month last year x the group's normal
                         year-over-year growth; deviations are scored against how
                         much that growth normally varies (robust z-score).
resolution_time          Average hours to close. Same seasonal comparison with a
                         wider minimum spread because the average is noisier. The
                         newest months are left out because still-open requests
                         make them look artificially fast.
resolution_satisfaction  Share of surveyed residents satisfied with the resolution.
                         A proportion tested against its 12-month baseline with a
                         standard error from that month's number of responses.
customer_satisfaction    Citywide average 311 survey score. Only monthly averages are
                         analysed, never individual customers; each month is tested
                         against its baseline using the spread of individual scores
                         and the month's response count. Months with few responses
                         are not judged.

For both satisfaction metrics the number of survey responses is tracked next to
the score, and a sharp change in responses is reported as a caution because an
apparent change can come from the sample rather than residents' views.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from config.data_paths import DATA_ROOT
from ml.forecast_engine import resolve_data_path


RECENT_MONTHS = 3
BASELINE_MONTHS_SEASONAL = 6
BASELINE_MONTHS_LEVEL = 12
SEASONAL_LAG = 12


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    priority: str
    method: str
    data_file: str
    dimensions: tuple[str, ...]
    count_column: str
    value_column: str | None = None
    success_column: str | None = None
    maturity_months: int = 0
    min_sample: int = 30
    min_scale: float = 0.05
    notes: tuple[str, ...] = field(default_factory=tuple)


METRICS: dict[str, MetricSpec] = {
    "request_volume": MetricSpec(
        key="request_volume",
        label="Service request volume",
        priority="Essential",
        method="seasonal_volume",
        data_file="processed/service_requests/service_requests_monthly_aggregate.csv",
        dimensions=("complaint_type", "borough_analysis"),
        count_column="service_requests",
        value_column="service_requests",
        min_sample=50,
        min_scale=0.05,
    ),
    "resolution_time": MetricSpec(
        key="resolution_time",
        label="Resolution time",
        priority="High",
        method="seasonal_delay",
        data_file="processed/service_requests/service_requests_monthly_aggregate.csv",
        dimensions=("complaint_type", "borough_analysis"),
        count_column="valid_resolution_time_requests",
        value_column="avg_resolution_hours",
        maturity_months=2,
        min_sample=30,
        min_scale=0.10,
        notes=("The latest two months are excluded because many of those requests are still open.",),
    ),
    "resolution_satisfaction": MetricSpec(
        key="resolution_satisfaction",
        label="Resolution satisfaction",
        priority="High",
        method="proportion",
        data_file="processed/resolution_satisfaction/resolution_satisfaction_monthly_aggregate.csv",
        dimensions=("complaint_type", "borough_analysis"),
        count_column="survey_responses",
        success_column="satisfied_responses",
        maturity_months=1,
        min_sample=30,
        notes=(
            "Based only on residents who completed the survey.",
            "The latest month is excluded because surveys are still arriving for recently closed requests.",
        ),
    ),
    "customer_satisfaction": MetricSpec(
        key="customer_satisfaction",
        label="Customer satisfaction (311 survey)",
        priority="High",
        method="mean_score",
        data_file="processed/customer_satisfaction/customer_satisfaction_monthly_aggregate.csv",
        dimensions=(),
        count_column="survey_responses",
        value_column="avg_overall_satisfaction",
        min_sample=30,
        notes=(
            "Citywide only: the survey has no agency or borough breakdown.",
            "Monthly average scores are analysed, not individual customers.",
            "Based only on residents who completed the survey; response counts vary a lot month to month.",
        ),
    ),
}
NOT_ASSESSED = {
    "normal": "Within the usual range for this metric.",
    "small_sample": "Too few requests or survey responses in the latest month to judge.",
    "insufficient_history": "Not enough history for a baseline.",
}


# --------------------------------------------------------------------------
# Data loading
# --------------------------------------------------------------------------

# The service-request extract defines which months are complete. A trailing month whose request total is
# under this share of the median of the three months before it was only partly extracted and is left out
# of every metric (e.g. October 2026, extracted only to its first hours).
INCOMPLETE_MONTH_SHARE = 0.5
EXTRACT_FILE = "processed/service_requests/service_requests_monthly_aggregate.csv"


def incomplete_trailing_months(totals: pd.Series) -> list[pd.Timestamp]:
    """Trailing months whose total is under INCOMPLETE_MONTH_SHARE of the usual level."""
    totals = totals.sort_index()
    months, dropped = list(totals.index), []
    while len(months) > 3:
        usual = float(np.median([totals[m] for m in months[-4:-1]]))
        if usual > 0 and float(totals[months[-1]]) < INCOMPLETE_MONTH_SHARE * usual:
            dropped.insert(0, months.pop())
        else:
            break
    return dropped


def incomplete_extract_months() -> list[pd.Timestamp]:
    """Months the service-request extract holds only in part (judged on total service requests).

    Before this check only the calendar month in progress was excluded, so a scan re-run after a month
    ended treated a partly extracted month as complete. Survey files keep their own maturity rules.
    """
    path = resolve_data_path(EXTRACT_FILE)
    frame = pd.read_csv(path, usecols=["year_month", "service_requests"], low_memory=False)
    frame["_month"] = pd.to_datetime(frame["year_month"]).dt.to_period("M").dt.to_timestamp()
    return incomplete_trailing_months(frame.groupby("_month")["service_requests"].sum())


def load_frame(spec: MetricSpec) -> pd.DataFrame:
    frame = pd.read_csv(resolve_data_path(spec.data_file), low_memory=False)
    frame["_month"] = pd.to_datetime(frame["year_month"]).dt.to_period("M").dt.to_timestamp()
    frame = frame.loc[frame["_month"] < pd.Timestamp.now().to_period("M").start_time]
    frame = frame.loc[~frame["_month"].isin(incomplete_extract_months())]
    for column in spec.dimensions:
        # Survey files use title case and "Unknown"; align with the request data.
        frame[column] = frame[column].astype(str).str.strip().str.upper()
    return frame


def group_series(spec: MetricSpec, frame: pd.DataFrame, filters: dict[str, str]) -> pd.DataFrame:
    for column, value in filters.items():
        frame = frame.loc[frame[column] == value]
    months = pd.date_range(frame["_month"].min(), frame["_month"].max(), freq="MS")
    out = pd.DataFrame(index=months)
    if spec.method in ("seasonal_volume", "proportion"):
        columns = [spec.count_column] + ([spec.success_column] if spec.success_column else [])
        data = frame.groupby("_month")[columns].sum().reindex(months, fill_value=0)
        out["count"] = data[spec.count_column].astype(float)
        if spec.method == "proportion":
            out["successes"] = data[spec.success_column].astype(float)
            out["value"] = np.where(out["count"] > 0, out["successes"] / out["count"], np.nan)
        else:
            out["value"] = out["count"]
    else:
        weighted = frame.loc[frame[spec.count_column] > 0]
        weighted = weighted.assign(_weighted=weighted[spec.value_column] * weighted[spec.count_column])
        data = weighted.groupby("_month")[["_weighted", spec.count_column]].sum().reindex(months, fill_value=0)
        out["count"] = data[spec.count_column].astype(float)
        out["value"] = np.where(out["count"] > 0, data["_weighted"] / out["count"], np.nan)
    if spec.maturity_months:
        out = out.iloc[: -spec.maturity_months]
    return out


def list_groups(spec: MetricSpec, frame: pd.DataFrame) -> list[tuple[str, dict[str, str]]]:
    columns = [c for c in spec.dimensions if c in frame.columns]
    groups: list[tuple[str, dict[str, str]]] = [("citywide", {})]
    for column in columns:
        groups += [(column, {column: value}) for value in sorted(frame[column].dropna().unique())]
    if len(columns) == 2:
        level = f"{columns[0]} x {columns[1]}"
        pairs = frame[columns].dropna().drop_duplicates().sort_values(columns)
        groups += [(level, {columns[0]: a, columns[1]: b}) for a, b in pairs.itertuples(index=False)]
    return groups


def group_id(filters: dict[str, str]) -> str:
    return " | ".join(f"{column}={value}" for column, value in filters.items()) or "citywide"


def rounded(value: Any, digits: int = 1) -> float | None:
    return None if value is None or not np.isfinite(value) else round(float(value), digits)


# --------------------------------------------------------------------------
# Baselines (one per method) -> (profile, measured numbers, readiness)
# --------------------------------------------------------------------------

def _sample_caution(counts: pd.Series, baseline_counts: pd.Series) -> str | None:
    positive = baseline_counts[baseline_counts > 0]
    if positive.empty:
        return None
    typical, latest = float(positive.median()), float(counts.iloc[-1])
    if typical and not 0.5 <= latest / typical <= 2:
        return (
            f"Survey responses in the latest month ({latest:,.0f}) differ sharply from the usual "
            f"{typical:,.0f}; part of any change may reflect who responded rather than a real shift."
        )
    return None


def _seasonal(spec: MetricSpec, data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any], str | None]:
    profile = data.copy()
    profile["same_month_last_year"] = profile["value"].shift(SEASONAL_LAG)
    last = profile["same_month_last_year"]
    profile["yoy_growth"] = np.where(last > 0, profile["value"] / last - 1, np.nan)
    window = profile["yoy_growth"].iloc[-(RECENT_MONTHS + BASELINE_MONTHS_SEASONAL):-RECENT_MONTHS].dropna()
    baseline = float(window.median()) if len(window) >= 3 else np.nan
    spread = float(1.4826 * np.median(np.abs(window - baseline))) if len(window) >= 3 else np.nan
    scale = max(spread, spec.min_scale) if np.isfinite(spread) else np.nan
    profile["expected"] = last * (1 + baseline)
    profile["deviation"] = np.where(profile["expected"] > 0, profile["value"] / profile["expected"] - 1, np.nan)
    profile["z_score"] = profile["deviation"] / scale
    recent = profile.iloc[-RECENT_MONTHS:]
    measured = {
        "latest_month": recent.index[-1].date().isoformat(),
        "recent_values": [rounded(v) for v in recent["value"]],
        "recent_counts": [int(v) for v in recent["count"]],
        "baseline_yoy_growth_pct": rounded(baseline * 100),
        "recent_yoy_growth_pct": [rounded(v * 100) for v in recent["yoy_growth"]],
        "recent_deviation_pct": [rounded(v * 100) for v in recent["deviation"]],
        "recent_z_scores": [rounded(v, 2) for v in recent["z_score"]],
    }
    if spec.method == "seasonal_volume":
        measured["excess_vs_expected_last_3_months"] = rounded((recent["value"] - recent["expected"]).sum(), 0)
    if not np.isfinite(recent["z_score"].to_numpy(dtype=float)).all() or not np.isfinite(baseline):
        return profile, measured, "insufficient_history"
    if recent["count"].min() < spec.min_sample:
        return profile, measured, "small_sample"
    return profile, measured, None


def _proportion(spec: MetricSpec, data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any], str | None]:
    profile = data.copy()
    base = profile.iloc[-(RECENT_MONTHS + BASELINE_MONTHS_LEVEL):-RECENT_MONTHS]
    base = base.loc[base["count"] > 0]
    n0, s0 = base["count"].sum(), base["successes"].sum()
    p0 = s0 / n0 if n0 > 0 else np.nan
    profile["baseline"] = p0
    profile["z_score"] = (profile["value"] - p0) / np.sqrt(p0 * (1 - p0) / profile["count"].where(profile["count"] > 0))
    recent = profile.iloc[-RECENT_MONTHS:]
    # Satisfaction is seasonal (e.g. lower in winter), so the gradual comparison
    # is against the same six months a year earlier, not the six months before.
    last6, prev6 = profile.iloc[-6:], profile.iloc[-(6 + SEASONAL_LAG):-SEASONAL_LAG]
    n1, n2 = last6["count"].sum(), prev6["count"].sum()
    p1 = last6["successes"].sum() / n1 if n1 else np.nan
    p2 = prev6["successes"].sum() / n2 if n2 else np.nan
    pooled = (last6["successes"].sum() + prev6["successes"].sum()) / (n1 + n2) if n1 + n2 else np.nan
    gradual_z = (
        (p1 - p2) / np.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2)) if n1 and n2 and 0 < pooled < 1 else np.nan
    )
    measured = {
        "latest_month": recent.index[-1].date().isoformat(),
        "baseline_satisfied_pct": rounded(p0 * 100),
        "baseline_responses": int(n0),
        "recent_satisfied_pct": [rounded(v * 100) for v in recent["value"]],
        "recent_responses": [int(v) for v in recent["count"]],
        "recent_change_pp": [rounded((v - p0) * 100) for v in recent["value"]],
        "recent_pooled_change_pp": rounded(
            (recent["successes"].sum() / recent["count"].sum() - p0) * 100 if recent["count"].sum() else np.nan
        ),
        "recent_z_scores": [rounded(v, 2) for v in recent["z_score"]],
        "last_6_vs_year_earlier_pp": rounded((p1 - p2) * 100),
        "last_6_vs_year_earlier_z": rounded(gradual_z, 2),
        "sample_caution": _sample_caution(recent["count"], base["count"]),
    }
    if not np.isfinite(p0) or n0 < 200 or len(base) < 6:
        return profile, measured, "insufficient_history"
    if recent["count"].iloc[-1] < spec.min_sample:
        return profile, measured, "small_sample"
    return profile, measured, None


_SCORE_SD: dict[str, float] = {}


def individual_score_sd() -> float:
    """Spread of individual 1-5 scores; only used to size each month's standard error."""

    if "sd" not in _SCORE_SD:
        path = DATA_ROOT / "processed/customer_satisfaction/customer_satisfaction_2020_2025_processed.csv"
        try:
            scores = pd.to_numeric(pd.read_csv(path, usecols=["overall_satisfaction"])["overall_satisfaction"],
                                   errors="coerce")
            sd = float(scores.dropna().std())
        except (OSError, ValueError, KeyError):
            sd = float("nan")
        _SCORE_SD["sd"] = sd if np.isfinite(sd) and sd > 0 else 1.0
    return _SCORE_SD["sd"]


def _mean_score(spec: MetricSpec, data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any], str | None]:
    sd = individual_score_sd()
    profile = data.loc[data["count"] > 0].copy()
    usable = profile.loc[profile["count"] >= spec.min_sample]
    measured: dict[str, Any] = {
        "data_through": profile.index[-1].date().isoformat() if len(profile) else None,
        "individual_score_sd": rounded(sd, 3),
        "months_skipped_small_sample": [d.date().isoformat()
                                        for d in profile.index[profile["count"] < spec.min_sample][-6:]],
    }
    if len(usable) < RECENT_MONTHS + 6:
        return profile, measured, "insufficient_history"
    base = usable.iloc[-(RECENT_MONTHS + BASELINE_MONTHS_LEVEL):-RECENT_MONTHS]
    m0 = float(np.average(base["value"], weights=base["count"]))
    profile["baseline"] = m0
    profile["z_score"] = (profile["value"] - m0) / (sd / np.sqrt(profile["count"]))
    last6, prev6 = usable.iloc[-6:], usable.iloc[-12:-6]
    m1 = float(np.average(last6["value"], weights=last6["count"]))
    m2 = float(np.average(prev6["value"], weights=prev6["count"])) if len(prev6) else np.nan
    gradual_z = (m1 - m2) / (sd * np.sqrt(1 / last6["count"].sum() + 1 / prev6["count"].sum())) if len(prev6) else np.nan
    latest = usable.index[-1]
    recent = profile.iloc[-RECENT_MONTHS:]
    measured |= {
        "latest_month": latest.date().isoformat(),
        "baseline_score": rounded(m0, 2),
        "latest_score": rounded(profile.loc[latest, "value"], 2),
        "latest_change_points": rounded(profile.loc[latest, "value"] - m0, 2),
        "latest_responses": int(profile.loc[latest, "count"]),
        "latest_z": rounded(profile.loc[latest, "z_score"], 2),
        "recent_scores": [rounded(v, 2) for v in recent["value"]],
        "recent_responses": [int(v) for v in recent["count"]],
        "last_6_vs_previous_6_points": rounded(m1 - m2, 2),
        "last_6_vs_previous_6_z": rounded(gradual_z, 2),
        "sample_caution": _sample_caution(recent["count"], base["count"]),
    }
    return profile, measured, None


BASELINES = {
    "seasonal_volume": _seasonal,
    "seasonal_delay": _seasonal,
    "proportion": _proportion,
    "mean_score": _mean_score,
}


def iter_groups(metrics: tuple[str, ...]):
    """Yield (spec, level, group_id, profile, measured, readiness) for every group."""

    for key in metrics:
        spec = METRICS[key]
        frame = load_frame(spec)
        for level, filters in list_groups(spec, frame):
            gid = group_id(filters)
            try:
                profile, measured, readiness = BASELINES[spec.method](spec, group_series(spec, frame, filters))
            except Exception as error:
                yield spec, level, gid, None, {"error": f"{type(error).__name__}: {error}"}, "insufficient_history"
                continue
            yield spec, level, gid, profile, measured, readiness


def describe(spec: MetricSpec, row: dict[str, Any]) -> str:
    """Deterministic, manager-readable statement of the measured numbers."""

    def joined(values, fmt):
        return ", ".join(fmt.format(v) for v in values if v is not None)

    if spec.method == "seasonal_volume":
        text = (f"Last three months vs same months last year: {joined(row['recent_yoy_growth_pct'], '{:+.0f}%')} "
                f"(normal growth {row['baseline_yoy_growth_pct']:+.0f}%); vs seasonal expectation: "
                f"{joined(row['recent_deviation_pct'], '{:+.0f}%')}.")
        excess = row.get("excess_vs_expected_last_3_months")
        if excess is not None:
            text += f" About {abs(excess):,.0f} requests {'more' if excess >= 0 else 'fewer'} than expected over three months."
        return text
    if spec.method == "seasonal_delay":
        return (f"Average resolution hours, last three mature months to {row['latest_month'][:7]}: "
                f"{joined(row['recent_values'], '{:,.1f}')}; vs seasonal expectation: "
                f"{joined(row['recent_deviation_pct'], '{:+.0f}%')} (from {joined(row['recent_counts'], '{:,}')} resolved requests).")
    if spec.method == "proportion":
        text = (f"Satisfied with resolution, last three months to {row['latest_month'][:7]}: "
                f"{joined(row['recent_satisfied_pct'], '{:.0f}%')} from {joined(row['recent_responses'], '{:,}')} "
                f"responses, vs a 12-month baseline of {row['baseline_satisfied_pct']:.0f}% "
                f"({row['baseline_responses']:,} responses). Last six months vs the same six months a "
                f"year earlier: {row['last_6_vs_year_earlier_pp']:+.1f} points.")
    else:
        text = (f"Average score {row['latest_score']:.2f} in {row['latest_month'][:7]} from "
                f"{row['latest_responses']:,} responses, vs baseline {row['baseline_score']:.2f}; last six "
                f"assessable months vs six before: {row['last_6_vs_previous_6_points']:+.2f} points. "
                f"Survey data runs to {row['data_through'][:7]}.")
    if row.get("sample_caution"):
        text += " Caution: " + row["sample_caution"]
    return text


def group_detail(spec: MetricSpec, profile: pd.DataFrame, months: int = 24) -> list[dict[str, Any]]:
    keep = {
        "seasonal_volume": ["value", "same_month_last_year", "expected", "deviation", "z_score"],
        "seasonal_delay": ["value", "count", "same_month_last_year", "expected", "deviation", "z_score"],
        "proportion": ["value", "count", "baseline", "z_score"],
        "mean_score": ["value", "count", "baseline", "z_score"],
    }[spec.method]
    names = {"value": "satisfied_share" if spec.method == "proportion" else "value",
             "count": "survey_responses" if spec.method in ("proportion", "mean_score") else "resolved_requests"}
    table = profile.iloc[-months:]
    return [
        {"month": timestamp.date().isoformat()[:7], **{names.get(c, c): rounded(v, 2) for c, v in values.items()}}
        for timestamp, values in table[[c for c in keep if c in table.columns]].iterrows()
    ]
