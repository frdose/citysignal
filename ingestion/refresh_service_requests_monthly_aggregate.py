"""Refresh the recent months of the Service Requests monthly aggregate.

build_service_requests_monthly_aggregate.py builds the full history from the raw
2024-2026 extract. New data arrives later through reconciliation into the
canonical current-state table, which the full build never reads, so the newest
months of the aggregate go stale (e.g. October 2026 stayed at 104 requests from
an early partial pull while the state held ~99k).

This step recomputes every month the canonical state fully covers (months that
start on or after its earliest created date) and replaces those months in the
aggregate, leaving older history untouched. Scope, borough and metric handling
match the full build. It runs automatically before each forecasting run and
only rebuilds when the state file is newer than the aggregate.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.data_paths import DATA_ROOT  # noqa: E402


STATE_RELATIVE = Path("state") / "service_requests" / "canonical_current_state.csv"
AGGREGATE_RELATIVE = (
    Path("processed") / "service_requests" / "service_requests_monthly_aggregate.csv"
)

CORE_SERVICES = {
    ("NYPD", "ILLEGAL PARKING"),
    ("HPD", "HEAT/HOT WATER"),
    ("DSNY", "MISSED COLLECTION"),
    ("DOT", "STREET CONDITION"),
    ("DPR", "DAMAGED TREE"),
}
USE_COLUMNS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "complaint_type",
    "status",
    "borough",
]
GROUP_COLUMNS = ["year", "month", "year_month", "agency", "complaint_type", "borough_analysis"]


def aggregate_requests(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp]:
    """Monthly aggregate of request-level rows, same rules as the full build."""

    for column in ("agency", "complaint_type"):
        frame[column] = frame[column].fillna("").astype(str).str.strip().str.upper()
    frame["borough_analysis"] = (
        frame["borough"].fillna("").astype(str).str.strip().str.upper().replace("", "UNKNOWN")
    )
    in_scope = pd.MultiIndex.from_arrays([frame["agency"], frame["complaint_type"]]).isin(
        pd.MultiIndex.from_tuples(list(CORE_SERVICES))
    )
    frame = frame.loc[in_scope].copy()
    frame["created"] = pd.to_datetime(frame["created_date"], errors="coerce")
    frame["closed"] = pd.to_datetime(frame["closed_date"], errors="coerce")
    frame = frame.loc[frame["created"].notna()].drop_duplicates("unique_key", keep="last")
    if frame.empty:
        raise RuntimeError("The canonical state holds no in-scope Service Requests.")

    frame["year"] = frame["created"].dt.year.astype(int)
    frame["month"] = frame["created"].dt.month.astype(int)
    frame["year_month"] = frame["created"].dt.to_period("M").astype(str)
    frame["is_closed_status"] = (
        frame["status"].fillna("").astype(str).str.strip().str.upper().eq("CLOSED").astype(int)
    )
    frame["has_closed_date"] = frame["closed"].notna().astype(int)
    hours = (frame["closed"] - frame["created"]).dt.total_seconds() / 3600
    valid = hours.notna() & (hours >= 0)
    frame["valid_resolution_time"] = valid.astype(int)
    frame["resolution_hours_for_sum"] = hours.where(valid, 0)

    monthly = (
        frame.groupby(GROUP_COLUMNS, dropna=False)
        .agg(
            service_requests=("unique_key", "size"),
            closed_status_requests=("is_closed_status", "sum"),
            requests_with_closed_date=("has_closed_date", "sum"),
            valid_resolution_time_requests=("valid_resolution_time", "sum"),
            resolution_hours_sum=("resolution_hours_for_sum", "sum"),
        )
        .reset_index()
    )
    monthly["closure_rate_pct"] = (
        monthly["closed_status_requests"] / monthly["service_requests"] * 100
    ).round(2)
    monthly["closed_date_rate_pct"] = (
        monthly["requests_with_closed_date"] / monthly["service_requests"] * 100
    ).round(2)
    monthly["avg_resolution_hours"] = (
        monthly["resolution_hours_sum"] / monthly["valid_resolution_time_requests"]
    ).where(monthly["valid_resolution_time_requests"] > 0).round(3)
    monthly = monthly.drop(columns=["resolution_hours_sum"])
    return monthly, frame["created"].min(), frame["created"].max()


def refresh_monthly_aggregate(data_root: Path | None = None, *, force: bool = False) -> dict[str, Any]:
    """Replace the months the canonical state fully covers; returns a short report."""

    root = Path(data_root) if data_root else DATA_ROOT
    state_file = root / STATE_RELATIVE
    aggregate_file = root / AGGREGATE_RELATIVE
    if not state_file.is_file():
        return {"status": "skipped", "reason": f"no canonical state at {state_file}"}
    if not aggregate_file.is_file():
        return {"status": "skipped", "reason": f"no monthly aggregate at {aggregate_file}"}
    if not force and aggregate_file.stat().st_mtime >= state_file.stat().st_mtime:
        return {"status": "up_to_date", "reason": "aggregate is newer than the canonical state"}

    fresh, first_created, last_created = aggregate_requests(
        pd.read_csv(state_file, usecols=USE_COLUMNS, low_memory=False)
    )
    month_start = pd.to_datetime(fresh["year_month"])
    fresh = fresh.loc[month_start >= first_created.normalize()]
    if fresh.empty:
        return {"status": "skipped", "reason": "the canonical state covers no complete month start"}
    replaced = sorted(fresh["year_month"].unique())

    existing = pd.read_csv(aggregate_file)
    before = existing.groupby("year_month")["service_requests"].sum()
    kept = existing.loc[~existing["year_month"].astype(str).isin(replaced)]
    combined = (
        pd.concat([kept, fresh[existing.columns]], ignore_index=True)
        .sort_values(GROUP_COLUMNS)
        .reset_index(drop=True)
    )
    temporary = aggregate_file.with_suffix(".csv.tmp")
    combined.to_csv(temporary, index=False, encoding="utf-8")
    temporary.replace(aggregate_file)
    # Tell the forecaster how far the source data reaches, so a month whose data
    # stops before month end is left out of training, testing and scoring
    # (ml.forecast_engine.incomplete_last_period). Tied to this exact file version.
    aggregate_file.with_name(aggregate_file.stem + ".coverage.json").write_text(
        json.dumps({
            "source": str(state_file),
            "first_record": str(first_created),
            "last_record": str(last_created),
            "data_file_mtime": aggregate_file.stat().st_mtime,
        }, indent=2),
        encoding="utf-8",
    )

    after = fresh.groupby("year_month")["service_requests"].sum()
    last_month = pd.Period(replaced[-1], freq="M")
    # A finished month whose data stops before month end would look complete to
    # the forecaster; flag it so the reconciliation pull can be rerun.
    incomplete = (
        last_month < pd.Timestamp.now().to_period("M")
        and last_created < last_month.end_time.normalize()
    )
    return {
        "status": "refreshed",
        "months": {month: {"before": int(before.get(month, 0)), "after": int(after[month])}
                   for month in replaced},
        "state_coverage": [str(first_created), str(last_created)],
        "incomplete_last_month": replaced[-1] if incomplete else None,
        "aggregate_file": str(aggregate_file),
    }


def main() -> None:
    report = refresh_monthly_aggregate(force="--force" in sys.argv[1:])
    print("Service Requests monthly aggregate refresh:", report["status"])
    if report["status"] != "refreshed":
        print(report["reason"])
        return
    print("Canonical state covers", " to ".join(report["state_coverage"]))
    for month, counts in report["months"].items():
        print(f"  {month}: {counts['before']:,} -> {counts['after']:,} requests")
    if report["incomplete_last_month"]:
        print(f"WARNING: data for {report['incomplete_last_month']} stops before month end; "
              "rerun the reconciliation pull before forecasting.")
    print("Output file:", report["aggregate_file"])


if __name__ == "__main__":
    main()
