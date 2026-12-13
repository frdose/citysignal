# CitySignal data provenance (v4, November 2026)

Where every figure in the CitySignal application and the Executive Intelligence Report comes from, which periods it
covers, and the rules applied to the request-level records. All files are under `CIVICPULSE_DATA_DIR`
(default `../CitySignal_Data`) and are only read. CitySignal covers **New York City only**.

Every figure below was recomputed from the files on 1 November 2026; the test file
`tests/test_intelligence_v4.py` recomputes them again from the CSV files and fails if they change.

## 1. Datasets and periods

| Dataset | File | Period | Used for |
|---|---|---|---|
| Monthly request flow (opened, closed, open at month end) | `processed/service_requests/service_requests_backlog_monthly.csv` | Jan 2024 – Sep 2026 complete; Oct 2026 partial | Trends, open workload, simulator, impact |
| Monthly service aggregate (resolution hours) | `processed/service_requests/service_requests_monthly_aggregate.csv` | Jan 2024 – Sep 2026; latest 2 months not mature | Resolution time, Stage 3 incomplete-month check |
| Resolution satisfaction (monthly) | `processed/resolution_satisfaction/resolution_satisfaction_monthly_aggregate.csv` | Jan 2024 – Sep 2026 | Satisfaction trends, impact |
| Resolution satisfaction (responses) | `processed/resolution_satisfaction/resolution_satisfaction_2024_2026_processed.csv` | 160,701 responses | Reasons given by dissatisfied respondents (City analyst) |
| Customer satisfaction (call centre) | `processed/customer_satisfaction/customer_satisfaction_monthly_aggregate.csv` | Nov 2020 – Dec 2025 | Stage 3 call-centre signals |
| Request-level extracts | `processed/service_requests_incremental/*_processed.csv` (6 overlapping files) | 30 Sep – 16 Oct 2026 | Possible repeat reports, ZIP concentrations, PDF section 5 (map module kept, not shown in the app since v4.1) |
| Stage 3 scans | `CitySignalAA/ml/ml_outputs/trends_anomalies/<run>/` | as published | Early warning (reused, not re-scored) |
| Phase 5 decisions | `CitySignalAA/decision_agent/decision_outputs/<run>/decisions.json` | as published | Decision coverage, evidence records |
| Action tracker | `CitySignalAA/action_agent/action_tracking.db` (`CITYSIGNAL_ACTION_DB`) | live | Actions, impact (opened with SQLite read-only mode) |

The latest complete month is **September 2026** (75,558 new requests). **October 2026** monthly records are
**partial** (104 new requests, 2,335 closures, 48,709 open at the time of extraction): they are shown only with
the label *partial* and are never compared with full months, used in trends, or combined with request-level
records.

### Stage 3 incomplete-month correction (approved)

`ml/monitoring_metrics.py` previously dropped only the calendar month in progress. Once November started, the
incomplete October 2026 would have entered the Stage 3 scans as if complete. `load_frame` now also drops any
trailing month whose request count in the service-request extract is under half the median of the three months
before it (`incomplete_extract_months()`), and applies this to every metric. With the correction the scans run in
November 2026 reproduce the published scans exactly (121 of 121 trend rows and 121 of 121 anomaly rows). No other
Stage 3 logic, threshold or classification was changed.

## 2. Request-level records: checks

| Check | Result |
|---|---|
| Rows read from the 6 extracts | 39,194 |
| Distinct requests (by `unique_key`) | **29,188** (9,028 requests appear in more than one file; 10,006 extra copies removed) |
| Fields that differ between copies of the same request | `incident_zip` only (3,465 requests): `11201` vs `11201.0`, i.e. format only. The copy from the latest extract is kept. |
| Earliest / latest created | 2026-09-30 00:01 / 2026-10-16 01:50 |
| Days | 17 calendar days; no records for **9–12 October** (4 days); partial days **8, 14 and 16 October** (under half the median daily count); 10 full days |
| Requests with coordinates | 28,326 (97.0%); **862 without coordinates** |
| Coordinates inside the NYC bounding box (lat 40.477–40.917, lon −74.259 to −73.700) and not flagged invalid | 28,326 of 28,326 |
| Missing coordinates by scope (largest) | Street Condition: Queens 355, Brooklyn 163, Bronx 83, Manhattan 72, Staten Island 40; Illegal Parking Brooklyn 52 |
| Requests with a valid 5-digit ZIP | 29,154 (194 distinct ZIP codes) |
| ZIP–borough consistency | 99.95% of requests fall in their ZIP's majority borough. ZIP 10463 is split Bronx 389 / Manhattan 15 (Marble Hill, legally Manhattan, has a Bronx ZIP); ZIP 11208 Brooklyn 429 / Queens 1 |
| Borough not recorded (`UNSPECIFIED`) | 15 |
| Agency-marked duplicates (resolution text contains "duplicate") | **634** (Heat/Hot Water 463, Street Condition 171) |
| Possible repeat reports | 2,128 locations, 6,214 requests (method below) |
| Requests created in October (1–16) | 26,243, against 104 in the partial October monthly file — the two sources are not reconciled and never combined |

## 3. Request-level rules (enforced in the application, charts, exports, PDF and documentation)

1. **Separate dataset.** The 29,188 deduplicated request-level records are a separate 17-day dataset. They are
   never added to monthly totals and never used to fill a monthly figure.
2. **Normalised labels, originals kept.** ZIP codes (`11201.0` → `11201`), service names and borough names are
   normalised before grouping or joining; the original values (`zip_raw`, `service_raw`, `area_raw`) are kept on
   every record for traceability.
3. **Every request counts.** All requests stay in service and borough totals, including the 862 without
   coordinates. Only requests without valid coordinates are left out of geographic analysis (map, repeat
   locations), and the page states how many were left out.
4. **Agency-marked duplicates stay in.** The 634 agency-marked duplicates remain in the dataset and in every total,
   and are excluded only from repeat-location calculations (where they are reported separately).
5. **Possible repeat reports, not duplicates.** Repeat matches are labelled *possible repeat reports*. Matching
   criteria: same service, descriptor, location rounded to 4 decimal places (about 10 m) and created date. NYC 311
   has no field that confirms a duplicate, so no match is presented as a confirmed duplicate.
6. **Gaps are gaps.** Daily charts mark the missing dates (9–12 October) as *no data* and the partial dates (8, 14,
   16 October) as partial; missing coverage is never shown or read as a drop in demand.
7. **Partial October stays separate.** October 2026 monthly records are labelled partial and are never combined with
   request-level records or used in full-month comparisons.
8. **Documented here.** Coordinate coverage, ZIP/borough checks, missing-coordinate counts and the duplicate
   methodology are recorded in this file.

### Recent activity map (module kept; not shown in the app since v4.1)

* Points and the density grid use only the 28,326 requests with valid coordinates; the page also shows the total in
  the filters and lists the requests not mapped by service and borough.
* There is no base map and no boundary file. **ZIP circles sit at the average coordinates of that ZIP's requests:
  each is an approximate average request location, not a ZIP boundary.** Borough names are placed at the average
  location of each borough's requests.
* The density grid uses 0.005° cells (about 550 m × 420 m).

## 4. Derived figures

| Figure | Method | Where |
|---|---|---|
| Signal history | Stage 3 scans re-run in memory with data up to each month (Jan 2025 – latest), same code and thresholds; written as a new file `intelligence/early_warning_outputs/history_<data version>.json`, never overwritten. Reconstructed with today's data, so it is not a record of what was flagged at the time. Request-level signals have no history. | Early warning, PDF §2 |
| Simulations | Monthly queue model with seasonal baseline and back-test band (`intelligence/scenario.py`); always labelled simulated | What-if simulator, PDF Appendix A (optional, saved scenarios only) |
| Saved scenarios | Parameters and dates only, one JSON file per reviewer in `intelligence/saved_scenarios/`; results are re-simulated from the current data whenever shown | What-if simulator, PDF Appendix A |
| Impact | Before (3 months) vs after (2–6 complete months) around the action start, against a seasonal expectation fitted only on earlier data; normal-variation band calibrated so that ~20% of past no-action periods fall outside it (requests ×2.10, open ×1.54, resolution ×1.98, satisfaction ×1.66). *A change after an action is not evidence that the action caused it.* | Impact tracking, PDF §9 |

## 5. What is not available

* Request-level records before 30 September 2026 (no history for hotspots or repeat locations).
* Population by ZIP code or borough (counts are not per resident).
* ZIP or borough boundary files (hence approximate locations only).
* Staffing, crew or inspector capacity (closures stand in for capacity).
* A confirmed-duplicate field in NYC 311.
