# Phase 5b Action Agent - Proposed Actions

Run: `2026-10-31_201008_phase5b_f2c73691`

Status: **completed** | Decisions: **11** | Actions: **29** | Acceptance: **pass**

**All actions are proposals awaiting manager review. Approval records a management decision only; no action is executed automatically.**

## Review queue

| Rank | Priority | Scope | Action | Risk | Decision | Approver |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | P2 | DPR Damaged Tree in Queens | Investigate the September spike in Damaged Tree requests in Queens | MEDIUM | INVESTIGATE | operational_manager |
| 2 | P2 | DPR Damaged Tree in Queens | Review the rising open workload for Damaged Tree requests in Queens | MEDIUM | INVESTIGATE | operational_manager |
| 3 | P2 | DSNY Missed Collection in Staten Island | Investigate the September spike in Missed Collection requests in Staten Island | MEDIUM | INVESTIGATE | operational_manager |
| 4 | P2 | All core services in Manhattan | Review declining satisfaction with requests for all core services in Manhattan | MEDIUM | INVESTIGATE | operational_manager |
| 5 | P2 | DPR Damaged Tree in Bronx | Investigate the sustained increase in Damaged Tree requests in the Bronx | MEDIUM | INVESTIGATE | operational_manager |
| 6 | P2 | DPR Damaged Tree in Bronx | Review the rising open workload for Damaged Tree requests in the Bronx | MEDIUM | INVESTIGATE | operational_manager |
| 7 | P2 | NYPD Illegal Parking citywide | Review declining satisfaction with Illegal Parking requests citywide | MEDIUM | INVESTIGATE | operational_manager |
| 8 | P2 | DOT (all core complaint types) | Compare capacity plans with forecast demand for DOT service requests citywide, Oct – Dec 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 9 | P2 | DPR Damaged Tree in Queens | Assign an accountable owner for Damaged Tree requests in Queens | MEDIUM | INVESTIGATE | operational_manager |
| 10 | P2 | DSNY Missed Collection in Staten Island | Assign an accountable owner for Missed Collection requests in Staten Island | MEDIUM | INVESTIGATE | operational_manager |
| 11 | P2 | All core services in Manhattan | Assign an accountable owner for requests for all core services in Manhattan | MEDIUM | INVESTIGATE | operational_manager |
| 12 | P2 | DPR Damaged Tree in Bronx | Assign an accountable owner for Damaged Tree requests in the Bronx | MEDIUM | INVESTIGATE | operational_manager |
| 13 | P2 | NYPD Illegal Parking citywide | Assign an accountable owner for Illegal Parking requests citywide | MEDIUM | INVESTIGATE | operational_manager |
| 14 | P2 | DOT (all core complaint types) | Assign an accountable owner for DOT service requests citywide | MEDIUM | INVESTIGATE | operational_manager |
| 15 | P2 | DPR Damaged Tree in Queens | Re-check request volume for Damaged Tree requests in Queens on 30 Nov 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 16 | P2 | DSNY Missed Collection in Staten Island | Re-check request volume for Missed Collection requests in Staten Island on 30 Nov 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 17 | P2 | All core services in Manhattan | Re-check resolution satisfaction for requests for all core services in Manhattan on 30 Nov 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 18 | P2 | DPR Damaged Tree in Bronx | Re-check request volume for Damaged Tree requests in the Bronx on 30 Nov 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 19 | P2 | NYPD Illegal Parking citywide | Re-check resolution satisfaction for Illegal Parking requests citywide on 30 Nov 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 20 | P2 | DOT (all core complaint types) | Re-check request volume for DOT service requests citywide on 30 Nov 2026 | MEDIUM | INVESTIGATE | operational_manager |
| 21 | P2 | NYPD Illegal Parking in Bronx | Refresh resolution time data for Illegal Parking requests in the Bronx | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 22 | P2 | NYPD Illegal Parking in Bronx | Re-run the decision for Illegal Parking requests in the Bronx after the data refresh | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 23 | P2 | NYPD Illegal Parking in Manhattan | Refresh resolution time data for Illegal Parking requests in Manhattan | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 24 | P2 | NYPD Illegal Parking in Manhattan | Re-run the decision for Illegal Parking requests in Manhattan after the data refresh | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 25 | P3 | HPD Heat/Hot Water in Staten Island | Refresh resolution time data for Heat/Hot Water requests in Staten Island | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 26 | P3 | HPD Heat/Hot Water in Staten Island | Re-run the decision for Heat/Hot Water requests in Staten Island after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 27 | P3 | NYPD Illegal Parking in Queens | Refresh resolution time data for Illegal Parking requests in Queens | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 28 | P3 | NYPD Illegal Parking in Queens | Re-run the decision for Illegal Parking requests in Queens after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 29 | P4 | DSNY Missed Collection in Brooklyn | Keep Missed Collection requests in Brooklyn on the watch list | LOW | MONITOR | operational_manager |

## All core services in Manhattan

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_3a98eb61653ef29c`

- 30.5%, 33.5% and 23.9% of survey respondents were satisfied from June to August 2026, against a baseline of 37.9% (387, 319 and 560 responses).
- Month-end open requests were 5,266 (Jun 2026), 5,222 (Jul 2026) and 5,468 (Aug 2026).

### P2 - Review declining satisfaction with requests for all core services in Manhattan

**Summary:** For requests for all core services in Manhattan, CitySignal observed 23.9% of survey respondents satisfied in August 2026, against a 37.9% baseline. Requests still open at month end rose from 5,266 to 5,468 over the same period. The agencies responsible for these services should establish the main reasons for dissatisfaction before deciding whether a service change is needed.

30.5%, 33.5% and 23.9% of survey respondents were satisfied from June to August 2026, against a baseline of 37.9% (387, 319 and 560 responses). Review the dissatisfaction reasons given by survey respondents and compare them with how the related requests were closed.

*Why:* The Decision Agent recorded INVESTIGATE for All core services in Manhattan at MEDIUM risk (evidence rated sufficient for review). Resolution satisfaction signal: sustained decline through Aug 2026. Survey results represent respondents only.

*Success measure:* Main dissatisfaction reasons documented; satisfaction rate re-checked on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e29, e30, e31, e32

### P2 - Assign an accountable owner for requests for all core services in Manhattan

**Summary:** For requests for all core services in Manhattan, CitySignal observed 23.9% of survey respondents satisfied in August 2026, against a 37.9% baseline. Requests still open at month end rose from 5,266 to 5,468 over the same period. This action names an accountable owner for each agency responsible for these services for the follow-up, so the decision is acted on and reviewed by 30 Nov 2026.

Name an accountable owner for the follow-up on resolution satisfaction (sustained decline through Aug 2026), and confirm the review date of 2026-11-30.

*Why:* The Decision Agent recorded INVESTIGATE for All core services in Manhattan at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e29, e30, e31

### P2 - Re-check resolution satisfaction for requests for all core services in Manhattan on 30 Nov 2026

**Summary:** For requests for all core services in Manhattan, CitySignal observed 23.9% of survey respondents satisfied in August 2026, against a 37.9% baseline. Requests still open at month end rose from 5,266 to 5,468 over the same period. This action re-checks the signal after the next monthly data refresh, by 30 Nov 2026, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare resolution satisfaction with the current position. Current position: Jun 2026: 10,165 requests, 32.3 average resolution hours; Jul 2026: 9,113 requests, 23.5 average resolution hours; Aug 2026: 9,250 requests, 20.3 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for All core services in Manhattan at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e29, e30, e31

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DPR Damaged Tree in Bronx

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_3fde0b12907a3321`

- Requests were 546, 526 and 376 from July to September 2026, 67.5%, 103.6% and 78.9% above the expected level (z-scores 2.16, 3.31 and 2.52).
- Month-end open requests were 529 (Jul 2026), 633 (Aug 2026) and 640 (Sep 2026).

### P2 - Investigate the sustained increase in Damaged Tree requests in the Bronx

**Summary:** For Damaged Tree requests in the Bronx: requests were 546, 526 and 376 from July to September 2026, 67.5%, 103.6% and 78.9% above the expected level (z-scores 2.16, 3.31 and 2.52). Requests still open at month end rose from 529 to 640 over the same period. CitySignal has not established why demand changed. NYC Parks (DPR) should confirm what is driving it before any change to staffing or contractor capacity is considered.

Requests were 546, 526 and 376 from July to September 2026, 67.5%, 103.6% and 78.9% above the expected level (z-scores 2.16, 3.31 and 2.52). Check whether the increase reflects new incidents, duplicate or repeat reports, or a change in intake or routing, and identify where within the scope it is concentrated. For DPR Damaged Tree, check where requests sit in the inspection and work-order stages, and whether recent weather events coincide with the change.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Bronx at MEDIUM risk (evidence rated sufficient for review). Request volume signal: sustained increase through Sep 2026. Higher demand indicates pressure, not proven service failure.

*Success measure:* Explanation of the increase documented; request volume re-checked against the expected level on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e1, e2, e3, e4

### P2 - Review the rising open workload for Damaged Tree requests in the Bronx

**Summary:** For Damaged Tree requests in the Bronx: requests were 546, 526 and 376 from July to September 2026, 67.5%, 103.6% and 78.9% above the expected level (z-scores 2.16, 3.31 and 2.52). Requests still open at month end rose from 529 to 640 over the same period. NYC Parks (DPR) should confirm whether closures are keeping pace with new requests and which requests have been open longest.

Month-end open requests were 529 (Jul 2026), 633 (Aug 2026) and 640 (Sep 2026). Confirm whether closures are keeping pace with new requests and list the oldest open requests for follow-up.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Bronx at MEDIUM risk (evidence rated sufficient for review). Demand pressure combined with a rising month-end open-request count (a derived workload measure, not a historical backlog record).

*Success measure:* Month-end open requests stable or falling at the re-check on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e4

### P2 - Assign an accountable owner for Damaged Tree requests in the Bronx

**Summary:** For Damaged Tree requests in the Bronx: requests were 546, 526 and 376 from July to September 2026, 67.5%, 103.6% and 78.9% above the expected level (z-scores 2.16, 3.31 and 2.52). Requests still open at month end rose from 529 to 640 over the same period. This action names an accountable owner in NYC Parks (DPR) for the follow-up, so the decision is acted on and reviewed by 30 Nov 2026.

Name an accountable owner in DPR for the follow-up on request volume (sustained increase through Sep 2026), and confirm the review date of 2026-11-30.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Bronx at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e1, e2, e3

### P2 - Re-check request volume for Damaged Tree requests in the Bronx on 30 Nov 2026

**Summary:** For Damaged Tree requests in the Bronx: requests were 546, 526 and 376 from July to September 2026, 67.5%, 103.6% and 78.9% above the expected level (z-scores 2.16, 3.31 and 2.52). Requests still open at month end rose from 529 to 640 over the same period. This action re-checks the signal after the next monthly data refresh, by 30 Nov 2026, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare request volume with the current position. Current position: Jul 2026: 546 requests, 155.6 average resolution hours; Aug 2026: 526 requests, 90.3 average resolution hours; Sep 2026: 376 requests, 45.5 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Bronx at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e1, e2, e3

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Survey responses for this scope were below 30 (21 in Jul 2026, 28 in Aug 2026 and 9 in Sep 2026); satisfaction for those months is not reliable on its own.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DPR Damaged Tree in Queens

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_6fdad64ae98e1ce9`

- In September 2026 there were 2,425 requests, 117.3% above the expected level of 1,116. July (12.4% above expected, z-score 0.43) and August (26.2% above expected, z-score 0.91) were within normal variation.
- Month-end open requests were 6,991 (Jul 2026), 7,407 (Aug 2026) and 8,250 (Sep 2026).

### P2 - Investigate the September spike in Damaged Tree requests in Queens

**Summary:** Damaged Tree requests in Queens reached 2,425 in September 2026, 117.3% above the expected level of 1,116 and 127.1% above the same month last year. July (12.4% above expected, z-score 0.43) and August (26.2% above expected, z-score 0.91) were within normal variation. Requests still open at month end rose from 6,991 to 8,250 over the same period. CitySignal has not established why demand changed. NYC Parks (DPR) should confirm what is driving it before any change to staffing or contractor capacity is considered.

In September 2026 there were 2,425 requests, 117.3% above the expected level of 1,116. July (12.4% above expected, z-score 0.43) and August (26.2% above expected, z-score 0.91) were within normal variation. Check whether the increase reflects new incidents, duplicate or repeat reports, or a change in intake or routing, and identify where within the scope it is concentrated. For DPR Damaged Tree, check where requests sit in the inspection and work-order stages, and whether recent weather events coincide with the change.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Queens at MEDIUM risk (evidence rated sufficient for review). Request volume signal: one month spike through Sep 2026. Higher demand indicates pressure, not proven service failure.

*Success measure:* Explanation of the increase documented; request volume re-checked against the expected level on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e41, e42, e43, e44

### P2 - Review the rising open workload for Damaged Tree requests in Queens

**Summary:** Damaged Tree requests in Queens reached 2,425 in September 2026, 117.3% above the expected level of 1,116 and 127.1% above the same month last year. July (12.4% above expected, z-score 0.43) and August (26.2% above expected, z-score 0.91) were within normal variation. Requests still open at month end rose from 6,991 to 8,250 over the same period. NYC Parks (DPR) should confirm whether closures are keeping pace with new requests and which requests have been open longest.

Month-end open requests were 6,991 (Jul 2026), 7,407 (Aug 2026) and 8,250 (Sep 2026). Confirm whether closures are keeping pace with new requests and list the oldest open requests for follow-up.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Queens at MEDIUM risk (evidence rated sufficient for review). Demand pressure combined with a rising month-end open-request count (a derived workload measure, not a historical backlog record).

*Success measure:* Month-end open requests stable or falling at the re-check on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e44

### P2 - Assign an accountable owner for Damaged Tree requests in Queens

**Summary:** Damaged Tree requests in Queens reached 2,425 in September 2026, 117.3% above the expected level of 1,116 and 127.1% above the same month last year. July (12.4% above expected, z-score 0.43) and August (26.2% above expected, z-score 0.91) were within normal variation. Requests still open at month end rose from 6,991 to 8,250 over the same period. This action names an accountable owner in NYC Parks (DPR) for the follow-up, so the decision is acted on and reviewed by 30 Nov 2026.

Name an accountable owner in DPR for the follow-up on request volume (one month spike through Sep 2026), and confirm the review date of 2026-11-30.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Queens at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e41, e42, e43

### P2 - Re-check request volume for Damaged Tree requests in Queens on 30 Nov 2026

**Summary:** Damaged Tree requests in Queens reached 2,425 in September 2026, 117.3% above the expected level of 1,116 and 127.1% above the same month last year. July (12.4% above expected, z-score 0.43) and August (26.2% above expected, z-score 0.91) were within normal variation. Requests still open at month end rose from 6,991 to 8,250 over the same period. This action re-checks the signal after the next monthly data refresh, by 30 Nov 2026, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare request volume with the current position. Current position: Jul 2026: 1,813 requests, 320.2 average resolution hours; Aug 2026: 1,656 requests, 206.3 average resolution hours; Sep 2026: 2,425 requests, 50.6 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for DPR Damaged Tree in Queens at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e41, e42, e43

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking citywide

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_87cc9ab62d49066d`

- 12.6%, 15.3% and 10.6% of survey respondents were satisfied from June to August 2026, against a baseline of 17.4% (3,142, 2,793 and 5,443 responses).
- Month-end open requests were 228 (Jun 2026), 318 (Jul 2026) and 457 (Aug 2026).

### P2 - Review declining satisfaction with Illegal Parking requests citywide

**Summary:** For Illegal Parking requests citywide, CitySignal observed 10.6% of survey respondents satisfied in August 2026, against a 17.4% baseline. Requests still open at month end rose from 228 to 457 over the same period. NYPD should establish the main reasons for dissatisfaction before deciding whether a service change is needed.

12.6%, 15.3% and 10.6% of survey respondents were satisfied from June to August 2026, against a baseline of 17.4% (3,142, 2,793 and 5,443 responses). Review the dissatisfaction reasons given by survey respondents and compare them with how the related requests were closed. For NYPD Illegal Parking, compare response and closure patterns by precinct and check how requests were closed (for example, whether the condition was found on arrival).

*Why:* The Decision Agent recorded INVESTIGATE for NYPD Illegal Parking citywide at MEDIUM risk (evidence rated sufficient for review). Resolution satisfaction signal: sustained decline through Aug 2026. Survey results represent respondents only.

*Success measure:* Main dissatisfaction reasons documented; satisfaction rate re-checked on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e25, e26, e27, e28

### P2 - Assign an accountable owner for Illegal Parking requests citywide

**Summary:** For Illegal Parking requests citywide, CitySignal observed 10.6% of survey respondents satisfied in August 2026, against a 17.4% baseline. Requests still open at month end rose from 228 to 457 over the same period. This action names an accountable owner in NYPD for the follow-up, so the decision is acted on and reviewed by 30 Nov 2026.

Name an accountable owner in NYPD for the follow-up on resolution satisfaction (sustained decline through Aug 2026), and confirm the review date of 2026-11-30.

*Why:* The Decision Agent recorded INVESTIGATE for NYPD Illegal Parking citywide at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e25, e26, e27

### P2 - Re-check resolution satisfaction for Illegal Parking requests citywide on 30 Nov 2026

**Summary:** For Illegal Parking requests citywide, CitySignal observed 10.6% of survey respondents satisfied in August 2026, against a 17.4% baseline. Requests still open at month end rose from 228 to 457 over the same period. This action re-checks the signal after the next monthly data refresh, by 30 Nov 2026, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare resolution satisfaction with the current position. Current position: Jun 2026: 56,689 requests, 3.2 average resolution hours; Jul 2026: 49,082 requests, 2.9 average resolution hours; Aug 2026: 51,216 requests, 3.4 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for NYPD Illegal Parking citywide at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e25, e26, e27

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DOT (all core complaint types)

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_a5d0eaed5a3cac42`

- The saved forecast for Oct – Dec 2026 is 55.5% above the same months last year.
- Month-end open requests were 13,473 (Jul 2026), 14,792 (Aug 2026) and 14,607 (Sep 2026).

### P2 - Compare capacity plans with forecast demand for DOT service requests citywide, Oct – Dec 2026

**Summary:** For DOT service requests citywide, CitySignal observed forecast demand for Oct – Dec 2026 55.5% above the same months last year. Requests still open at month end rose from 13,473 to 14,607 over the same period. The two forecasts for October 2026 disagree: the saved forecast predicts 7,510 requests, the multilevel forecast 4,829. Department of Transportation (DOT) should check whether the capacity already planned for these months is sufficient, bearing in mind that the forecast is uncertain.

The saved forecast for Oct – Dec 2026 is 55.5% above the same months last year. Compare the capacity already planned for these months with the forecast and record any gap. Forecasts are model estimates, not observed demand.

*Why:* The Decision Agent recorded INVESTIGATE for DOT (all core complaint types) at MEDIUM risk (evidence rated sufficient for review). Forecast demand pressure signal for Oct 2026.

*Success measure:* Capacity comparison recorded; forecast compared with actual requests at the re-check on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e49, e50, e51, e52, e53, e54

### P2 - Assign an accountable owner for DOT service requests citywide

**Summary:** For DOT service requests citywide, CitySignal observed forecast demand for Oct – Dec 2026 55.5% above the same months last year. Requests still open at month end rose from 13,473 to 14,607 over the same period. The two forecasts for October 2026 disagree: the saved forecast predicts 7,510 requests, the multilevel forecast 4,829. This action names an accountable owner in Department of Transportation (DOT) for the follow-up, so the decision is acted on and reviewed by 30 Nov 2026.

Name an accountable owner in DOT for the follow-up on request volume (forecast demand pressure through Oct 2026), and confirm the review date of 2026-11-30.

*Why:* The Decision Agent recorded INVESTIGATE for DOT (all core complaint types) at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e51, e52, e53

### P2 - Re-check request volume for DOT service requests citywide on 30 Nov 2026

**Summary:** For DOT service requests citywide, CitySignal observed forecast demand for Oct – Dec 2026 55.5% above the same months last year. Requests still open at month end rose from 13,473 to 14,607 over the same period. The two forecasts for October 2026 disagree: the saved forecast predicts 7,510 requests, the multilevel forecast 4,829. This action re-checks the signal after the next monthly data refresh, by 30 Nov 2026, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare request volume with the current position. Current position: Jul 2026: 10,145 requests, 90.9 average resolution hours; Aug 2026: 9,552 requests, 90.5 average resolution hours; Sep 2026: 8,001 requests, 57.3 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for DOT (all core complaint types) at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e51, e52, e53

**Limitations**

- Forecast pressure threshold (20.0% year-on-year) is screening policy, not a production alert.
- Forecast uncertainty and model validation quality must be reviewed by Phase 5.
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DSNY Missed Collection in Staten Island

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_a74c4052e9e9b424`

- In September 2026 there were 507 requests, 50.6% above the expected level of 337. July (7.8% above expected, z-score 1.02) and August (2.9% above expected, z-score 0.38) were within normal variation.
- Month-end open requests were 77 (Jul 2026), 43 (Aug 2026) and 34 (Sep 2026).

### P2 - Investigate the September spike in Missed Collection requests in Staten Island

**Summary:** Missed Collection requests in Staten Island reached 507 in September 2026, 50.6% above the expected level of 337 and 13.4% above the same month last year. July (7.8% above expected, z-score 1.02) and August (2.9% above expected, z-score 0.38) were within normal variation. CitySignal has not established why demand changed. Department of Sanitation (DSNY) should confirm what is driving it before any change to staffing or contractor capacity is considered.

In September 2026 there were 507 requests, 50.6% above the expected level of 337. July (7.8% above expected, z-score 1.02) and August (2.9% above expected, z-score 0.38) were within normal variation. Check whether the increase reflects new incidents, duplicate or repeat reports, or a change in intake or routing, and identify where within the scope it is concentrated. For DSNY Missed Collection, check whether misses repeat on the same routes or sanitation districts.

*Why:* The Decision Agent recorded INVESTIGATE for DSNY Missed Collection in Staten Island at MEDIUM risk (evidence rated sufficient for review). Request volume signal: one month spike through Sep 2026. Higher demand indicates pressure, not proven service failure.

*Success measure:* Explanation of the increase documented; request volume re-checked against the expected level on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e45, e46, e47, e48

### P2 - Assign an accountable owner for Missed Collection requests in Staten Island

**Summary:** Missed Collection requests in Staten Island reached 507 in September 2026, 50.6% above the expected level of 337 and 13.4% above the same month last year. July (7.8% above expected, z-score 1.02) and August (2.9% above expected, z-score 0.38) were within normal variation. This action names an accountable owner in Department of Sanitation (DSNY) for the follow-up, so the decision is acted on and reviewed by 30 Nov 2026.

Name an accountable owner in DSNY for the follow-up on request volume (one month spike through Sep 2026), and confirm the review date of 2026-11-30.

*Why:* The Decision Agent recorded INVESTIGATE for DSNY Missed Collection in Staten Island at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e45, e46, e47

### P2 - Re-check request volume for Missed Collection requests in Staten Island on 30 Nov 2026

**Summary:** Missed Collection requests in Staten Island reached 507 in September 2026, 50.6% above the expected level of 337 and 13.4% above the same month last year. July (7.8% above expected, z-score 1.02) and August (2.9% above expected, z-score 0.38) were within normal variation. This action re-checks the signal after the next monthly data refresh, by 30 Nov 2026, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare request volume with the current position. Current position: Jul 2026: 531 requests, 77.7 average resolution hours; Aug 2026: 552 requests, 56.9 average resolution hours; Sep 2026: 507 requests, 57.7 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for DSNY Missed Collection in Staten Island at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-05 | *Evidence:* e45, e46, e47

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DSNY Missed Collection in Brooklyn

Decision: **MONITOR** | Risk: **LOW** | Evidence: **sufficient for review** | Problem: `p_550f23af35ebf396`

- Requests were 1,280, 1,176 and 1,235 from July to September 2026, 25.5%, 15.1% and 47.2% above the expected level (z-scores 2.84, 1.69 and 5.25).
- Month-end open requests were 80 (Jul 2026), 62 (Aug 2026) and 105 (Sep 2026).

### P4 - Keep Missed Collection requests in Brooklyn on the watch list

**Summary:** For Missed Collection requests in Brooklyn: requests were 1,280, 1,176 and 1,235 from July to September 2026, 25.5%, 15.1% and 47.2% above the expected level (z-scores 2.84, 1.69 and 5.25). Requests still open at month end rose from 80 to 105 over the same period. The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on the watch list for a re-check on 30 Nov 2026.

Requests were 1,280, 1,176 and 1,235 from July to September 2026, 25.5%, 15.1% and 47.2% above the expected level (z-scores 2.84, 1.69 and 5.25). No intervention is proposed at LOW risk. Re-check request volume on 2026-11-30; if a later Phase 5 run rates this scope MEDIUM or higher, investigation actions will be proposed.

*Why:* The Decision Agent recorded MONITOR for DSNY Missed Collection in Brooklyn at LOW risk (evidence rated sufficient for review). Decision MONITOR at LOW risk: keep the signal visible without committing resources.

*Success measure:* Watch-list review completed on 2026-11-30.

*Approver:* operational_manager | *Review by:* 2026-11-20 | *Evidence:* e5, e6, e7

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Bronx

Decision: **REFRESH_EVIDENCE** | Risk: **HIGH** | Evidence: **historical only** | Problem: `p_3a760624c4f9ab89`

- Average resolution time was 2.9, 3.3 and 3.7 hours from May to July 2026, 41.7%, 138.8% and 95.7% above the expected level.
- 26.1%, 32.7% and 28.6% of survey respondents were satisfied from June to August 2026, against a baseline of 42.9% (180, 168 and 301 responses).
- Month-end open requests were 59 (May 2026), 41 (Jun 2026) and 56 (Jul 2026).

### P2 - Refresh resolution time data for Illegal Parking requests in the Bronx

**Summary:** For Illegal Parking requests in the Bronx, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Jul 2026, 118 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Bronx at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-11-07.

*Approver:* strategic_manager | *Review by:* 2026-11-05 | *Evidence:* e13, e14, e15, e16

### P2 - Re-run the decision for Illegal Parking requests in the Bronx after the data refresh

**Summary:** For Illegal Parking requests in the Bronx, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope. The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on historical evidence; escalation can only follow a current decision.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Bronx at HIGH risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-11-14.

*Approver:* strategic_manager | *Review by:* 2026-11-05 | *Evidence:* e13, e33, e14, e15

**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Manhattan

Decision: **REFRESH_EVIDENCE** | Risk: **HIGH** | Evidence: **historical only** | Problem: `p_e972bd9089b4c871`

- Average resolution time was 2.0, 1.9 and 1.8 hours from May to July 2026, 35.7%, 64.0% and 47.9% above the expected level.
- 24.7%, 20.2% and 17.9% of survey respondents were satisfied from June to August 2026, against a baseline of 38.8% (275, 208 and 407 responses).
- Month-end open requests were 32 (May 2026), 4 (Jun 2026) and 31 (Jul 2026).

### P2 - Refresh resolution time data for Illegal Parking requests in Manhattan

**Summary:** For Illegal Parking requests in Manhattan, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Jul 2026, 118 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Manhattan at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-11-07.

*Approver:* strategic_manager | *Review by:* 2026-11-05 | *Evidence:* e17, e18, e19, e20

### P2 - Re-run the decision for Illegal Parking requests in Manhattan after the data refresh

**Summary:** For Illegal Parking requests in Manhattan, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope. The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on historical evidence; escalation can only follow a current decision.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Manhattan at HIGH risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-11-14.

*Approver:* strategic_manager | *Review by:* 2026-11-05 | *Evidence:* e17, e37, e18, e19

**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## HPD Heat/Hot Water in Staten Island

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_3f5f4f7da7312fe0`

- Average resolution time was 51.8, 51.2 and 47.9 hours from May to July 2026, 30.8%, 58.6% and 29.0% above the expected level.
- Month-end open requests were 122 (May 2026), 124 (Jun 2026) and 119 (Jul 2026).

### P3 - Refresh resolution time data for Heat/Hot Water requests in Staten Island

**Summary:** For Heat/Hot Water requests in Staten Island, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Jul 2026, 118 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for HPD Heat/Hot Water in Staten Island at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-11-14.

*Approver:* operational_manager | *Review by:* 2026-11-10 | *Evidence:* e9, e10, e11, e12

### P3 - Re-run the decision for Heat/Hot Water requests in Staten Island after the data refresh

**Summary:** For Heat/Hot Water requests in Staten Island, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for HPD Heat/Hot Water in Staten Island at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-11-14.

*Approver:* operational_manager | *Review by:* 2026-11-10 | *Evidence:* e9, e10, e11

**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Survey responses for this scope were below 30 (1 in Apr 2026, 4 in May 2026 and 5 in Jun 2026); satisfaction for those months is not reliable on its own.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Queens

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_4fcbc6ce61a81b68`

- Average resolution time was 3.2, 3.5 and 3.0 hours from May to July 2026, 57.2%, 110.0% and 32.8% above the expected level.
- Month-end open requests were 193 (May 2026), 84 (Jun 2026) and 112 (Jul 2026).

### P3 - Refresh resolution time data for Illegal Parking requests in Queens

**Summary:** For Illegal Parking requests in Queens, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Jul 2026, 118 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Queens at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-11-14.

*Approver:* operational_manager | *Review by:* 2026-11-10 | *Evidence:* e21, e22, e23, e24

### P3 - Re-run the decision for Illegal Parking requests in Queens after the data refresh

**Summary:** For Illegal Parking requests in Queens, the resolution time signal was last observed for July 2026, 118 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Queens at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-11-14.

*Approver:* operational_manager | *Review by:* 2026-11-10 | *Evidence:* e21, e22, e23

**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## Provenance

Phase 5 input: `/tmp/claude-0/-home-claude/9ae01b43-f3ac-5f2d-972b-f5f70cf028c1/scratchpad/p4p5/CitySignal/CitySignalAA/decision_agent/decision_outputs/2026-10-27_160256_phase5_a2d05802/decisions.json`

Phase 5 SHA-256: `5208d0630c48bdd78cc06bef390576f4a654f4f270adbd5a633484b352214c28`

Config SHA-256: `302c5390c78cd2405c1c0831cdd8aae8c339a18fe9baee1937238f9598a56cd1`
