"""Bring the Resolution Satisfaction survey data up to date from NYC Open Data.

    python -m ingestion.refresh_resolution_satisfaction --check   # compare with NYC, change nothing
    python -m ingestion.refresh_resolution_satisfaction           # download changed months and rebuild

Compares the number of in-scope responses per month with the public dataset (5ijn-vbdv), downloads only the
months that differ, applies the same rules as process_resolution_satisfaction.py and
build_resolution_monthly_aggregate.py, and replaces both processed files once every check has passed. Months that
did not change keep their rows exactly. No API token is needed; NYC_APP_TOKEN is used when it is set.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from config.data_paths import DATA_ROOT

URL = "https://data.cityofnewyork.us/resource/5ijn-vbdv.json"
FIRST_YEAR = 2024
PAGE_SIZE = 25_000
SCOPE = {"NYPD": "Illegal Parking", "HPD": "Heat/Hot Water", "DSNY": "Missed Collection",
         "DOT": "Street Condition", "DPR": "Damaged Tree"}
FIELDS = ["unique_key", "agency", "agency_name", "complaint_type", "descriptor", "borough", "resolution_description",
          "year", "month", "overall_satisfaction", "dissatisfaction_reason"]
AGENCY_NAMES = {"NYPD": "New York City Police Department",
                "HPD": "Department of Housing Preservation and Development", "DSNY": "Department of Sanitation",
                "DOT": "Department of Transportation", "DPR": "Department of Parks and Recreation"}
SCORES = {"Strongly Disagree": 1, "Disagree": 2, "Neutral": 3, "Agree": 4, "Strongly Agree": 5}
GROUPS = {"Strongly Disagree": "Dissatisfied", "Disagree": "Dissatisfied", "Neutral": "Neutral",
          "Agree": "Satisfied", "Strongly Agree": "Satisfied"}
PROCESSED = "processed/resolution_satisfaction/resolution_satisfaction_2024_2026_processed.csv"
AGGREGATE = "processed/resolution_satisfaction/resolution_satisfaction_monthly_aggregate.csv"
REPORT = "quality_reports/resolution_satisfaction/resolution_satisfaction_refresh_report.json"


def scope_filter() -> str:
    return "(" + " OR ".join(f"(agency = '{a}' AND complaint_type = '{c}')" for a, c in SCOPE.items()) + ")"


def request(params: dict) -> list[dict]:
    headers = {"X-App-Token": os.environ["NYC_APP_TOKEN"]} if os.getenv("NYC_APP_TOKEN") else {}
    for attempt in range(1, 6):
        try:
            response = requests.get(URL, headers=headers, params=params, timeout=(30, 300))
            if response.status_code == 200:
                return response.json()
            problem = f"status {response.status_code}"
        except requests.RequestException as error:
            problem = type(error).__name__
        if attempt < 5:
            time.sleep(min(2 ** attempt, 30))
    raise RuntimeError(f"NYC Open Data did not answer ({problem})")


def published_counts() -> dict[str, int]:
    rows = request({"$select": "year,month,count(unique_key) as n", "$group": "year,month", "$limit": 5000,
                    "$where": f"year >= {FIRST_YEAR} AND {scope_filter()}"})
    return {f"{int(r['year'])}-{int(r['month']):02d}": int(r["n"]) for r in rows}


def download_month(month: str) -> pd.DataFrame:
    year, number = month.split("-")
    rows, last = [], ""
    while True:
        page = request({"$select": ",".join(FIELDS), "$order": "unique_key", "$limit": PAGE_SIZE,
                        "$where": f"year = {int(year)} AND month = {int(number)} AND {scope_filter()}"
                                  + (f" AND unique_key > '{last}'" if last else "")})
        rows += page
        if len(page) < PAGE_SIZE:
            return pd.DataFrame(rows, columns=FIELDS)
        last = page[-1]["unique_key"]


def process(raw: pd.DataFrame) -> pd.DataFrame:
    """The steps of process_resolution_satisfaction.py; every value as text, like the saved file."""
    df = raw.fillna("").astype(str).apply(lambda column: column.str.strip()).drop_duplicates().copy()
    answer = df["overall_satisfaction"]
    unknown = sorted(set(answer) - set(SCORES))
    if unknown:
        raise RuntimeError(f"Unknown survey answers: {unknown[:5]}")
    df["agency_name_original"] = df["agency_name"]
    df["agency_name_standardized"] = df["agency"].map(AGENCY_NAMES).fillna(df["agency_name"])
    df["year"], df["month"] = df["year"].astype(int).astype(str), df["month"].astype(int).astype(str)
    df["satisfaction_score"] = answer.map(SCORES).astype(str)
    df["satisfaction_group"] = answer.map(GROUPS)
    df["is_dissatisfied"] = df["satisfaction_group"].eq("Dissatisfied").astype(int).astype(str)
    df["is_satisfied"] = df["satisfaction_group"].eq("Satisfied").astype(int).astype(str)
    df["has_dissatisfaction_reason"] = df["dissatisfaction_reason"].ne("").astype(int).astype(str)
    df["year_month"] = df["year"] + "-" + df["month"].str.zfill(2)
    return df


def aggregate(processed: pd.DataFrame) -> pd.DataFrame:
    """The steps of build_resolution_monthly_aggregate.py."""
    df = processed.copy()
    numbers = ["year", "month", "satisfaction_score", "is_satisfied", "is_dissatisfied", "has_dissatisfaction_reason"]
    df[numbers] = df[numbers].apply(pd.to_numeric)
    df["borough_analysis"] = df["borough"].replace("", "Unknown")
    monthly = df.groupby(["year", "month", "year_month", "agency", "complaint_type", "borough_analysis"]).agg(
        survey_responses=("unique_key", "count"), avg_satisfaction_score=("satisfaction_score", "mean"),
        satisfied_responses=("is_satisfied", "sum"), dissatisfied_responses=("is_dissatisfied", "sum"),
        responses_with_dissatisfaction_reason=("has_dissatisfaction_reason", "sum")).reset_index()
    for name in ("satisfaction", "dissatisfaction"):
        count = monthly["satisfied_responses" if name == "satisfaction" else "dissatisfied_responses"]
        monthly[name + "_rate_pct"] = (count / monthly["survey_responses"] * 100).round(2)
    monthly["avg_satisfaction_score"] = monthly["avg_satisfaction_score"].round(3)
    return monthly


def refresh(data_root: Path | None = None, check_only: bool = False) -> dict:
    root = Path(data_root or DATA_ROOT)
    current = pd.read_csv(root / PROCESSED, dtype=str, keep_default_na=False)
    saved = {str(k): int(v) for k, v in current.groupby("year_month").size().items()}
    published = published_counts()
    gone = sorted(m for m in saved if published.get(m, 0) < saved[m] * 0.9)
    if gone:
        raise RuntimeError(f"NYC now publishes far fewer responses than saved for {gone}; nothing was changed")
    changed = sorted(m for m in published if published[m] != saved.get(m, 0))
    report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": URL,
              "months": {m: {"before": saved.get(m, 0), "after": published[m]} for m in changed}}
    if check_only or not changed:
        return {"status": "up_to_date" if not changed else "update_available", **report}

    frames = []
    for month in changed:
        raw = download_month(month)
        if len(raw) != published[month]:
            raise RuntimeError(f"{month}: expected {published[month]} responses, received {len(raw)}")
        frames.append(process(raw))
    updated = pd.concat([current[~current["year_month"].isin(changed)], *frames], ignore_index=True)[current.columns]
    if updated["unique_key"].duplicated().any():
        raise RuntimeError("Duplicate survey keys after the update; nothing was changed")
    monthly = aggregate(updated)
    old = pd.read_csv(root / AGGREGATE)
    keep = ~old["year_month"].isin(changed)
    same = monthly[~monthly["year_month"].isin(changed)].reset_index(drop=True)
    pd.testing.assert_frame_equal(same, old[keep].reset_index(drop=True), check_dtype=False)

    for relative, frame in ((PROCESSED, updated), (AGGREGATE, monthly)):
        temporary = (root / relative).with_suffix(".tmp")
        frame.to_csv(temporary, index=False, encoding="utf-8")
        temporary.replace(root / relative)
    report.update(rows_before=len(current), rows_after=len(updated), aggregate_rows=len(monthly))
    (root / REPORT).parent.mkdir(parents=True, exist_ok=True)
    (root / REPORT).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return {"status": "refreshed", **report}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="Compare with NYC Open Data only; change nothing")
    report = refresh(check_only=parser.parse_args().check)
    print("Resolution Satisfaction data:", report["status"])
    for month, counts in report["months"].items():
        print(f"  {month}: {counts['before']:,} -> {counts['after']:,} responses")


if __name__ == "__main__":
    main()
