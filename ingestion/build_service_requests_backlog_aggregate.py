"""Build month-end open backlog (unresolved workload) from request-level data.

For every month and agency / complaint type / borough group this reports:
  opened_requests          requests created in the month
  closed_requests          requests whose close date falls in the month
  open_backlog_month_end   requests created on or before month end and not yet
                           closed at month end

Scope and borough handling match build_service_requests_monthly_aggregate.py.
Closed dates come from the raw 2024-2026 extract, refreshed with the newer
statuses in the canonical current-state table where a request appears there.

Caveat: requests created before 2024 are not in the extract, so backlog in the
first months of 2024 is understated until those older requests would have closed.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.data_paths import DATA_ROOT  # noqa: E402


RAW_FOLDER = DATA_ROOT / "raw" / "service_requests_2024_2026"
STATE_FILE = DATA_ROOT / "state" / "service_requests" / "canonical_current_state.csv"
MONTHLY_AGGREGATE = (
    DATA_ROOT / "processed" / "service_requests" / "service_requests_monthly_aggregate.csv"
)
OUTPUT_FILE = (
    DATA_ROOT / "processed" / "service_requests" / "service_requests_backlog_monthly.csv"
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
GROUP_COLUMNS = ["agency", "complaint_type", "borough_analysis"]


def normalize(frame: pd.DataFrame) -> pd.DataFrame:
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
    frame["is_closed_status"] = (
        frame["status"].fillna("").astype(str).str.strip().str.upper().eq("CLOSED")
    )
    frame = frame.loc[frame["created"].notna() & frame["created"].dt.year.isin([2024, 2025, 2026])]
    return frame[["unique_key", *GROUP_COLUMNS, "created", "closed", "is_closed_status"]]


def main() -> None:
    print("=" * 70)
    print("CITYSIGNAL SERVICE REQUESTS MONTH-END BACKLOG AGGREGATION")
    print("=" * 70)
    files = sorted(RAW_FOLDER.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No raw Service Requests files found in {RAW_FOLDER}")

    parts = []
    for index, path in enumerate(files, start=1):
        print(f"Reading {index}/{len(files)}: {path.name}", flush=True)
        parts.append(normalize(pd.read_csv(path, usecols=USE_COLUMNS, low_memory=False)))
    requests = pd.concat(parts, ignore_index=True)
    duplicates = int(requests["unique_key"].duplicated(keep="last").sum())
    requests = requests.drop_duplicates("unique_key", keep="last")

    refreshed = 0
    if STATE_FILE.is_file():
        state = normalize(pd.read_csv(STATE_FILE, usecols=USE_COLUMNS, low_memory=False))
        state = state.drop_duplicates("unique_key", keep="last").set_index("unique_key")
        requests = requests.set_index("unique_key")
        common = requests.index.intersection(state.index)
        refreshed = len(common)
        requests.loc[common, ["closed", "is_closed_status"]] = state.loc[
            common, ["closed", "is_closed_status"]
        ]
        requests = requests.reset_index()

    # Closed with no date: closing time unknown, so it cannot be placed in any
    # month; treat it as closed when created rather than open forever.
    undated_closed = requests["is_closed_status"] & requests["closed"].isna()
    invalid_order = requests["closed"].notna() & (requests["closed"] < requests["created"])
    effective_close = requests["closed"].where(~invalid_order, requests["created"])
    effective_close = effective_close.where(~undated_closed, requests["created"])

    requests["opened_month"] = requests["created"].dt.to_period("M")
    requests["closed_month"] = effective_close.dt.to_period("M")
    months = pd.period_range(requests["opened_month"].min(), requests["opened_month"].max(), freq="M")
    opened = requests.groupby([*GROUP_COLUMNS, "opened_month"]).size().rename("opened_requests")
    closed = (
        requests.dropna(subset=["closed_month"])
        .loc[lambda frame: frame["closed_month"] <= months[-1]]
        .groupby([*GROUP_COLUMNS, "closed_month"])
        .size()
        .rename("closed_requests")
    )
    opened.index = opened.index.set_names([*GROUP_COLUMNS, "period"])
    closed.index = closed.index.set_names([*GROUP_COLUMNS, "period"])
    groups = requests[GROUP_COLUMNS].drop_duplicates()
    grid = pd.MultiIndex.from_frame(groups.merge(pd.DataFrame({"period": months}), how="cross"))
    monthly = (
        pd.concat([opened, closed], axis=1)
        .reindex(grid, fill_value=0)
        .fillna(0)
        .astype(int)
        .sort_index()
    )
    monthly["open_backlog_month_end"] = (
        monthly["opened_requests"].groupby(level=GROUP_COLUMNS).cumsum()
        - monthly["closed_requests"].groupby(level=GROUP_COLUMNS).cumsum()
    )
    monthly = monthly.reset_index()
    monthly["year"] = monthly["period"].dt.year
    monthly["month"] = monthly["period"].dt.month
    monthly["year_month"] = monthly["period"].astype(str)
    monthly = monthly[
        ["year", "month", "year_month", *GROUP_COLUMNS,
         "opened_requests", "closed_requests", "open_backlog_month_end"]
    ]
    if (monthly["open_backlog_month_end"] < 0).any():
        raise RuntimeError("Negative backlog found; check close-date handling.")
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    monthly.to_csv(OUTPUT_FILE, index=False, encoding="utf-8")

    print()
    print("Scoped requests:", len(requests), "| duplicate keys dropped:", duplicates)
    print("Close dates refreshed from current state:", refreshed)
    print("Closed without a date (treated as closed when created):", int(undated_closed.sum()))
    print("Closed before created (treated as closed when created):", int(invalid_order.sum()))
    if MONTHLY_AGGREGATE.is_file():
        reference = pd.read_csv(MONTHLY_AGGREGATE).groupby("year_month")["service_requests"].sum()
        built = monthly.groupby("year_month")["opened_requests"].sum()
        gap = (built - reference.reindex(built.index)).abs()
        print("Check vs monthly aggregate: months with a different opened count:",
              int((gap > 0).sum()), "of", len(gap), "| largest gap:", int(gap.max()))
    citywide = monthly.groupby("year_month")["open_backlog_month_end"].sum()
    print("Citywide open backlog at month end (last 6):")
    print(citywide.tail(6).to_string())
    print("Output file:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
