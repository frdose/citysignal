# Phase 5b Action Agent - Proposed Actions

Run: `2026-12-15_112513_phase5b_baca6c33`

Status: **completed** | Decisions: **15** | Actions: **29** | Acceptance: **pass**

**All actions are proposals awaiting manager review. Approval records a management decision only; no action is executed automatically.**

## Review queue

| Rank | Priority | Scope | Action | Risk | Decision | Approver |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | P2 | DOT (all core complaint types) | Compare capacity plans with forecast demand for DOT service requests citywide, Dec 2026 – Feb 2027 | MEDIUM | INVESTIGATE | operational_manager |
| 2 | P2 | DOT (all core complaint types) | Assign an accountable owner for DOT service requests citywide | MEDIUM | INVESTIGATE | operational_manager |
| 3 | P2 | DOT (all core complaint types) | Re-check request volume for DOT service requests citywide on 14 Jan 2027 | MEDIUM | INVESTIGATE | operational_manager |
| 4 | P2 | NYPD Illegal Parking citywide | Refresh resolution time data for Illegal Parking requests citywide | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 5 | P2 | NYPD Illegal Parking citywide | Refresh resolution satisfaction data for Illegal Parking requests citywide | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 6 | P2 | NYPD Illegal Parking citywide | Re-run the decision for Illegal Parking requests citywide after the data refresh | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 7 | P2 | NYPD Illegal Parking in Bronx | Refresh resolution time data for Illegal Parking requests in the Bronx | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 8 | P2 | NYPD Illegal Parking in Bronx | Refresh resolution satisfaction data for Illegal Parking requests in the Bronx | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 9 | P2 | NYPD Illegal Parking in Bronx | Re-run the decision for Illegal Parking requests in the Bronx after the data refresh | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 10 | P2 | DSNY Missed Collection citywide | Refresh resolution time data for Missed Collection requests citywide | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 11 | P2 | DSNY Missed Collection citywide | Re-run the decision for Missed Collection requests citywide after the data refresh | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 12 | P2 | NYPD Illegal Parking in Manhattan | Refresh resolution time data for Illegal Parking requests in Manhattan | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 13 | P2 | NYPD Illegal Parking in Manhattan | Refresh resolution satisfaction data for Illegal Parking requests in Manhattan | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 14 | P2 | NYPD Illegal Parking in Manhattan | Re-run the decision for Illegal Parking requests in Manhattan after the data refresh | HIGH | REFRESH_EVIDENCE | strategic_manager |
| 15 | P3 | All core services in Manhattan | Refresh resolution satisfaction data for requests for all core services in Manhattan | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 16 | P3 | All core services in Manhattan | Re-run the decision for requests for all core services in Manhattan after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 17 | P3 | NYPD Illegal Parking in Queens | Refresh resolution time data for Illegal Parking requests in Queens | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 18 | P3 | NYPD Illegal Parking in Queens | Re-run the decision for Illegal Parking requests in Queens after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 19 | P3 | HPD Heat/Hot Water in Manhattan | Refresh resolution time data for Heat/Hot Water requests in Manhattan | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 20 | P3 | HPD Heat/Hot Water in Manhattan | Re-run the decision for Heat/Hot Water requests in Manhattan after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 21 | P3 | HPD Heat/Hot Water in Queens | Refresh resolution time data for Heat/Hot Water requests in Queens | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 22 | P3 | HPD Heat/Hot Water in Queens | Re-run the decision for Heat/Hot Water requests in Queens after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 23 | P3 | DSNY Missed Collection in Bronx | Refresh resolution time data for Missed Collection requests in the Bronx | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 24 | P3 | DSNY Missed Collection in Bronx | Re-run the decision for Missed Collection requests in the Bronx after the data refresh | MEDIUM | REFRESH_EVIDENCE | operational_manager |
| 25 | P4 | NYPD Illegal Parking in Staten Island | Keep Illegal Parking requests in Staten Island on the watch list | LOW | MONITOR | operational_manager |
| 26 | P4 | NYPD Illegal Parking in Brooklyn | Keep Illegal Parking requests in Brooklyn on the watch list | LOW | MONITOR | operational_manager |
| 27 | P4 | DSNY Missed Collection in Staten Island | Keep Missed Collection requests in Staten Island on the watch list | LOW | MONITOR | operational_manager |
| 28 | P4 | DSNY Missed Collection in Queens | Keep Missed Collection requests in Queens on the watch list | LOW | MONITOR | operational_manager |
| 29 | P4 | DPR (all core complaint types) | Keep DPR service requests citywide on the watch list | LOW | MONITOR | operational_manager |

## DOT (all core complaint types)

Decision: **INVESTIGATE** | Risk: **MEDIUM** | Evidence: **sufficient for review** | Problem: `p_a5d0eaed5a3cac42`

- The saved forecast for Dec 2026 – Feb 2027 is 57.4%, 78.0% and 93.6% above the same months last year.
- Month-end open requests were 14,792 (Aug 2026), 14,607 (Sep 2026) and 14,021 (Oct 2026).

### P2 - Compare capacity plans with forecast demand for DOT service requests citywide, Dec 2026 – Feb 2027

**Summary:** For DOT service requests citywide, CitySignal observed forecast demand for Dec 2026 – Feb 2027 93.6% above the same months last year. Department of Transportation (DOT) should check whether the capacity already planned for these months is sufficient, bearing in mind that the forecast is uncertain.

The saved forecast for Dec 2026 – Feb 2027 is 57.4%, 78.0% and 93.6% above the same months last year. Compare the capacity already planned for these months with the forecast and record any gap. Forecasts are model estimates, not observed demand.

*Why:* The Decision Agent recorded INVESTIGATE for DOT (all core complaint types) at MEDIUM risk (evidence rated sufficient for review). Forecast demand pressure signal for Dec 2026.

*Success measure:* Capacity comparison recorded; forecast compared with actual requests at the re-check on 2027-01-14.

*Approver:* operational_manager | *Review by:* 2026-12-20 | *Evidence:* e87, e88, e89, e90, e91, e92

### P2 - Assign an accountable owner for DOT service requests citywide

**Summary:** For DOT service requests citywide, CitySignal observed forecast demand for Dec 2026 – Feb 2027 93.6% above the same months last year. This action names an accountable owner in Department of Transportation (DOT) for the follow-up, so the decision is acted on and reviewed by 14 Jan 2027.

Name an accountable owner in DOT for the follow-up on request volume (forecast demand pressure through Dec 2026), and confirm the review date of 2027-01-14.

*Why:* The Decision Agent recorded INVESTIGATE for DOT (all core complaint types) at MEDIUM risk (evidence rated sufficient for review). Makes one person responsible for the follow-up so the decision is acted on and reviewed.

*Success measure:* Owner and review date recorded in the action tracker.

*Approver:* operational_manager | *Review by:* 2026-12-20 | *Evidence:* e89, e90, e91

### P2 - Re-check request volume for DOT service requests citywide on 14 Jan 2027

**Summary:** For DOT service requests citywide, CitySignal observed forecast demand for Dec 2026 – Feb 2027 93.6% above the same months last year. This action re-checks the signal after the next monthly data refresh, by 14 Jan 2027, to confirm whether it persists.

After the next monthly data refresh, re-run Phase 4 and Phase 5 for this scope and compare request volume with the current position. Current position: Sep 2026: 8,027 requests, 88.1 average resolution hours; Oct 2026: 7,506 requests, 81.1 average resolution hours; Nov 2026: 5,535 requests, 68.7 average resolution hours.

*Why:* The Decision Agent recorded INVESTIGATE for DOT (all core complaint types) at MEDIUM risk (evidence rated sufficient for review). Confirms whether the signal persists after follow-up, closing the decision loop.

*Success measure:* Updated Phase 5 decision recorded for this scope by 2027-01-14.

*Approver:* operational_manager | *Review by:* 2026-12-20 | *Evidence:* e89, e90, e91

**Limitations**

- Forecast pressure threshold (20.0% year-on-year) is screening policy, not a production alert.
- Forecast uncertainty and model validation quality must be reviewed by Phase 5.
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Staten Island

Decision: **MONITOR** | Risk: **LOW** | Evidence: **sufficient for review** | Problem: `p_5e939f0a4861c505`

- Requests were 1,473, 1,681 and 1,453 from September to November 2026, −2.9%, +18.1% and +13.7% against the expected level (z-scores -0.34, 2.13 and 1.62).
- Month-end open requests were 27 (Aug 2026), 15 (Sep 2026) and 10 (Oct 2026).

### P4 - Keep Illegal Parking requests in Staten Island on the watch list

**Summary:** For Illegal Parking requests in Staten Island: requests were 1,473, 1,681 and 1,453 from September to November 2026, −2.9%, +18.1% and +13.7% against the expected level (z-scores -0.34, 2.13 and 1.62). The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on the watch list for a re-check on 14 Jan 2027.

Requests were 1,473, 1,681 and 1,453 from September to November 2026, −2.9%, +18.1% and +13.7% against the expected level (z-scores -0.34, 2.13 and 1.62). No intervention is proposed at LOW risk. Re-check request volume on 2027-01-14; if a later Phase 5 run rates this scope MEDIUM or higher, investigation actions will be proposed.

*Why:* The Decision Agent recorded MONITOR for NYPD Illegal Parking in Staten Island at LOW risk (evidence rated sufficient for review). Decision MONITOR at LOW risk: keep the signal visible without committing resources.

*Success measure:* Watch-list review completed on 2027-01-14.

*Approver:* operational_manager | *Review by:* 2027-01-04 | *Evidence:* e13, e14, e15

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Survey responses for this scope were below 30 (19 in Sep 2026); satisfaction for those months is not reliable on its own.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Brooklyn

Decision: **MONITOR** | Risk: **LOW** | Evidence: **sufficient for review** | Problem: `p_875d4c2a52cc491c`

- Requests were 20,788, 24,278 and 24,263 from September to November 2026, −5.0%, +20.6% and +27.8% against the expected level (z-scores -0.81, 3.33 and 4.49).
- Month-end open requests were 164 (Aug 2026), 138 (Sep 2026) and 30 (Oct 2026).

### P4 - Keep Illegal Parking requests in Brooklyn on the watch list

**Summary:** For Illegal Parking requests in Brooklyn: requests were 20,788, 24,278 and 24,263 from September to November 2026, −5.0%, +20.6% and +27.8% against the expected level (z-scores -0.81, 3.33 and 4.49). The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on the watch list for a re-check on 14 Jan 2027.

Requests were 20,788, 24,278 and 24,263 from September to November 2026, −5.0%, +20.6% and +27.8% against the expected level (z-scores -0.81, 3.33 and 4.49). No intervention is proposed at LOW risk. Re-check request volume on 2027-01-14; if a later Phase 5 run rates this scope MEDIUM or higher, investigation actions will be proposed.

*Why:* The Decision Agent recorded MONITOR for NYPD Illegal Parking in Brooklyn at LOW risk (evidence rated sufficient for review). Decision MONITOR at LOW risk: keep the signal visible without committing resources.

*Success measure:* Watch-list review completed on 2027-01-14.

*Approver:* operational_manager | *Review by:* 2027-01-04 | *Evidence:* e9, e10, e11

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DSNY Missed Collection in Staten Island

Decision: **MONITOR** | Risk: **LOW** | Evidence: **sufficient for review** | Problem: `p_a74c4052e9e9b424`

- Requests were 507, 426 and 273 from September to November 2026, 42.9%, 33.2% and 19.4% above the expected level (z-scores 7.18, 5.56 and 3.25).
- Month-end open requests were 43 (Aug 2026), 34 (Sep 2026) and 0 (Oct 2026).

### P4 - Keep Missed Collection requests in Staten Island on the watch list

**Summary:** For Missed Collection requests in Staten Island: requests were 507, 426 and 273 from September to November 2026, 42.9%, 33.2% and 19.4% above the expected level (z-scores 7.18, 5.56 and 3.25). The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on the watch list for a re-check on 14 Jan 2027.

Requests were 507, 426 and 273 from September to November 2026, 42.9%, 33.2% and 19.4% above the expected level (z-scores 7.18, 5.56 and 3.25). No intervention is proposed at LOW risk. Re-check request volume on 2027-01-14; if a later Phase 5 run rates this scope MEDIUM or higher, investigation actions will be proposed.

*Why:* The Decision Agent recorded MONITOR for DSNY Missed Collection in Staten Island at LOW risk (evidence rated sufficient for review). Decision MONITOR at LOW risk: keep the signal visible without committing resources.

*Success measure:* Watch-list review completed on 2027-01-14.

*Approver:* operational_manager | *Review by:* 2027-01-04 | *Evidence:* e21, e22, e23

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DSNY Missed Collection in Queens

Decision: **MONITOR** | Risk: **LOW** | Evidence: **sufficient for review** | Problem: `p_d3bdb6b375d95edb`

- Requests were 973, 991 and 662 from September to November 2026, 25.8%, 39.2% and 39.7% above the expected level (z-scores 1.75, 2.66 and 2.68).
- Month-end open requests were 67 (Aug 2026), 69 (Sep 2026) and 0 (Oct 2026).

### P4 - Keep Missed Collection requests in Queens on the watch list

**Summary:** For Missed Collection requests in Queens: requests were 973, 991 and 662 from September to November 2026, 25.8%, 39.2% and 39.7% above the expected level (z-scores 1.75, 2.66 and 2.68). The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on the watch list for a re-check on 14 Jan 2027.

Requests were 973, 991 and 662 from September to November 2026, 25.8%, 39.2% and 39.7% above the expected level (z-scores 1.75, 2.66 and 2.68). No intervention is proposed at LOW risk. Re-check request volume on 2027-01-14; if a later Phase 5 run rates this scope MEDIUM or higher, investigation actions will be proposed.

*Why:* The Decision Agent recorded MONITOR for DSNY Missed Collection in Queens at LOW risk (evidence rated sufficient for review). Decision MONITOR at LOW risk: keep the signal visible without committing resources.

*Success measure:* Watch-list review completed on 2027-01-14.

*Approver:* operational_manager | *Review by:* 2027-01-04 | *Evidence:* e17, e18, e19

**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DPR (all core complaint types)

Decision: **MONITOR** | Risk: **LOW** | Evidence: **sufficient for review** | Problem: `p_e8bf410d2ce520f7`

- The saved forecast for Dec 2026 – Feb 2027 is 30.2% above the same months last year.
- Month-end open requests were 17,346 (Aug 2026), 18,963 (Sep 2026) and 18,062 (Oct 2026).

### P4 - Keep DPR service requests citywide on the watch list

**Summary:** For DPR service requests citywide, CitySignal observed forecast demand for Dec 2026 – Feb 2027 30.2% above the same months last year. Requests still open at month end rose from 17,346 to 18,062 over the same period. The Decision Agent rated this LOW risk, so no intervention is proposed. The scope stays on the watch list for a re-check on 14 Jan 2027.

The saved forecast for Dec 2026 – Feb 2027 is 30.2% above the same months last year. No intervention is proposed at LOW risk. Re-check request volume on 2027-01-14; if a later Phase 5 run rates this scope MEDIUM or higher, investigation actions will be proposed.

*Why:* The Decision Agent recorded MONITOR for DPR (all core complaint types) at LOW risk (evidence rated sufficient for review). Decision MONITOR at LOW risk: keep the signal visible without committing resources.

*Success measure:* Watch-list review completed on 2027-01-14.

*Approver:* operational_manager | *Review by:* 2027-01-04 | *Evidence:* e83, e84, e85

**Limitations**

- Forecast pressure threshold (20.0% year-on-year) is screening policy, not a production alert.
- Forecast uncertainty and model validation quality must be reviewed by Phase 5.
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Bronx

Decision: **REFRESH_EVIDENCE** | Risk: **HIGH** | Evidence: **historical only** | Problem: `p_3a760624c4f9ab89`

- Average resolution time was 3.7, 3.4 and 3.0 hours from July to September 2026, 73.4%, 72.2% and 139.0% above the expected level.
- 26.1%, 32.7% and 28.6% of survey respondents were satisfied from June to August 2026, against a baseline of 42.9% (180, 168 and 301 responses).
- Month-end open requests were 56 (Jul 2026), 44 (Aug 2026) and 61 (Sep 2026).

### P2 - Refresh resolution time data for Illegal Parking requests in the Bronx

**Summary:** For Illegal Parking requests in the Bronx, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Bronx at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e37, e38, e39, e40

### P2 - Refresh resolution satisfaction data for Illegal Parking requests in the Bronx

**Summary:** For Illegal Parking requests in the Bronx, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution satisfaction signal was last observed for Aug 2026, 136 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Bronx at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e61, e62, e63, e64

### P2 - Re-run the decision for Illegal Parking requests in the Bronx after the data refresh

**Summary:** For Illegal Parking requests in the Bronx, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope. The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on historical evidence; escalation can only follow a current decision.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Bronx at HIGH risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e37, e61, e38, e39

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Observation is 136 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking citywide

Decision: **REFRESH_EVIDENCE** | Risk: **HIGH** | Evidence: **historical only** | Problem: `p_87cc9ab62d49066d`

- Requests were 53,276, 59,708 and 57,299 from September to November 2026, −9.6%, +7.7% and +11.5% against the expected level (z-scores -1.92, 1.55 and 2.29).
- Average resolution time was 2.9, 3.4 and 3.3 hours from July to September 2026, 8.1%, 41.5% and 51.8% above the expected level.
- 12.6%, 15.3% and 10.6% of survey respondents were satisfied from June to August 2026, against a baseline of 17.4% (3,142, 2,793 and 5,443 responses).
- Month-end open requests were 457 (Aug 2026), 364 (Sep 2026) and 118 (Oct 2026).

### P2 - Refresh resolution time data for Illegal Parking requests citywide

**Summary:** For Illegal Parking requests citywide, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking citywide at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e25, e26, e27, e28

### P2 - Refresh resolution satisfaction data for Illegal Parking requests citywide

**Summary:** For Illegal Parking requests citywide, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution satisfaction signal was last observed for Aug 2026, 136 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking citywide at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e53, e54, e55, e56

### P2 - Re-run the decision for Illegal Parking requests citywide after the data refresh

**Summary:** For Illegal Parking requests citywide, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope. The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on historical evidence; escalation can only follow a current decision.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking citywide at HIGH risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e1, e25, e53, e2, e3

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Observation is 136 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Signals are more than one calendar month apart; temporal corroboration is weak
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DSNY Missed Collection citywide

Decision: **REFRESH_EVIDENCE** | Risk: **HIGH** | Evidence: **historical only** | Problem: `p_9f5acba4523d329f`

- Requests were 3,330, 3,189 and 1,941 from September to November 2026, 20.8%, 27.3% and 17.7% above the expected level (z-scores 2.07, 2.71 and 1.76).
- Average resolution time was 70.1, 47.2 and 50.1 hours from July to September 2026, −10.7%, ±0.0% and +53.1% against the expected level.
- Month-end open requests were 231 (Aug 2026), 237 (Sep 2026) and 0 (Oct 2026).

### P2 - Refresh resolution time data for Missed Collection requests citywide

**Summary:** For Missed Collection requests citywide, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for DSNY Missed Collection citywide at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e69, e70, e71, e72

### P2 - Re-run the decision for Missed Collection requests citywide after the data refresh

**Summary:** For Missed Collection requests citywide, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope. The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on historical evidence; escalation can only follow a current decision.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for DSNY Missed Collection citywide at HIGH risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e5, e69, e6, e7

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Signals are more than one calendar month apart; temporal corroboration is weak
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Manhattan

Decision: **REFRESH_EVIDENCE** | Risk: **HIGH** | Evidence: **historical only** | Problem: `p_e972bd9089b4c871`

- Average resolution time was 1.8, 4.5 and 2.1 hours from July to September 2026, 24.3%, 217.1% and 46.8% above the expected level.
- 24.7%, 20.2% and 17.9% of survey respondents were satisfied from June to August 2026, against a baseline of 38.8% (275, 208 and 407 responses).
- Month-end open requests were 31 (Jul 2026), 52 (Aug 2026) and 21 (Sep 2026).

### P2 - Refresh resolution time data for Illegal Parking requests in Manhattan

**Summary:** For Illegal Parking requests in Manhattan, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Manhattan at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e41, e42, e43, e44

### P2 - Refresh resolution satisfaction data for Illegal Parking requests in Manhattan

**Summary:** For Illegal Parking requests in Manhattan, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution satisfaction signal was last observed for Aug 2026, 136 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Manhattan at HIGH risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-22.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e65, e66, e67, e68

### P2 - Re-run the decision for Illegal Parking requests in Manhattan after the data refresh

**Summary:** For Illegal Parking requests in Manhattan, the resolution time signal was last observed for September 2026, 105 days before the decision and the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The provisional risk is HIGH, but the policy does not allow escalation on historical evidence; escalation can only follow a current decision. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope. The provisional risk is HIGH, but the Decision Agent policy does not allow escalation on historical evidence; escalation can only follow a current decision.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Manhattan at HIGH risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* strategic_manager | *Review by:* 2026-12-20 | *Evidence:* e41, e65, e42, e43

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Observation is 136 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## All core services in Manhattan

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_3a98eb61653ef29c`

- 30.5%, 33.5% and 23.9% of survey respondents were satisfied from June to August 2026, against a baseline of 37.9% (387, 319 and 560 responses).
- Month-end open requests were 5,266 (Jun 2026), 5,222 (Jul 2026) and 5,468 (Aug 2026).

### P3 - Refresh resolution satisfaction data for requests for all core services in Manhattan

**Summary:** For requests for all core services in Manhattan, the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution satisfaction signal was last observed for Aug 2026, 136 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for All core services in Manhattan at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e57, e58, e59, e60

### P3 - Re-run the decision for requests for all core services in Manhattan after the data refresh

**Summary:** For requests for all core services in Manhattan, the resolution satisfaction signal was last observed for August 2026, 136 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for All core services in Manhattan at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e57, e58, e59

**Limitations**

- Observation is 136 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## NYPD Illegal Parking in Queens

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_4fcbc6ce61a81b68`

- Average resolution time was 3.0, 3.3 and 3.7 hours from July to September 2026, 26.6%, 43.9% and 99.0% above the expected level.
- Month-end open requests were 112 (Jul 2026), 170 (Aug 2026) and 129 (Sep 2026).

### P3 - Refresh resolution time data for Illegal Parking requests in Queens

**Summary:** For Illegal Parking requests in Queens, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Queens at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e45, e46, e47, e48

### P3 - Re-run the decision for Illegal Parking requests in Queens after the data refresh

**Summary:** For Illegal Parking requests in Queens, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for NYPD Illegal Parking in Queens at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e45, e46, e47

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## HPD Heat/Hot Water in Manhattan

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_ce1aa7828f862e07`

- Average resolution time was 40.1, 44.2 and 39.3 hours from July to September 2026, 3.5%, 24.1% and 30.7% above the expected level.
- Month-end open requests were 3,878 (Jul 2026), 3,945 (Aug 2026) and 4,000 (Sep 2026).

### P3 - Refresh resolution time data for Heat/Hot Water requests in Manhattan

**Summary:** For Heat/Hot Water requests in Manhattan, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for HPD Heat/Hot Water in Manhattan at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e29, e30, e31, e32

### P3 - Re-run the decision for Heat/Hot Water requests in Manhattan after the data refresh

**Summary:** For Heat/Hot Water requests in Manhattan, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for HPD Heat/Hot Water in Manhattan at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e29, e30, e31

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Survey responses for this scope were below 30 (26 in Jul 2026, 28 in Aug 2026 and 26 in Sep 2026); satisfaction for those months is not reliable on its own.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## HPD Heat/Hot Water in Queens

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_e038919f4028d1ae`

- Average resolution time was 57.6, 56.2 and 62.2 hours from July to September 2026, 1.2%, 17.5% and 22.2% above the expected level.
- Month-end open requests were 1,471 (Jul 2026), 1,464 (Aug 2026) and 1,507 (Sep 2026).

### P3 - Refresh resolution time data for Heat/Hot Water requests in Queens

**Summary:** For Heat/Hot Water requests in Queens, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for HPD Heat/Hot Water in Queens at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e33, e34, e35, e36

### P3 - Re-run the decision for Heat/Hot Water requests in Queens after the data refresh

**Summary:** For Heat/Hot Water requests in Queens, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for HPD Heat/Hot Water in Queens at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e33, e34, e35

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Survey responses for this scope were below 30 (12 in Jul 2026, 7 in Aug 2026 and 5 in Sep 2026); satisfaction for those months is not reliable on its own.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## DSNY Missed Collection in Bronx

Decision: **REFRESH_EVIDENCE** | Risk: **MEDIUM** | Evidence: **historical only** | Problem: `p_e6a4f9cd323c0eff`

- Average resolution time was 68.2, 47.0 and 45.8 hours from July to September 2026, −20.7%, +41.3% and +109.8% against the expected level.
- Month-end open requests were 20 (Jul 2026), 27 (Aug 2026) and 19 (Sep 2026).

### P3 - Refresh resolution time data for Missed Collection requests in the Bronx

**Summary:** For Missed Collection requests in the Bronx, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

The resolution time signal was last observed for Sep 2026, 105 days before the decision, beyond the 90-day freshness limit. Update the underlying data for this scope and re-run Phase 4 so the signal can be confirmed or cleared.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for DSNY Missed Collection in Bronx at MEDIUM risk (evidence rated historical only). Decision REFRESH_EVIDENCE: the signal is historical and its current persistence is unverified.

*Success measure:* Fresh observation available and Phase 4 re-run by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e49, e50, e51, e52

### P3 - Re-run the decision for Missed Collection requests in the Bronx after the data refresh

**Summary:** For Missed Collection requests in the Bronx, the resolution time signal was last observed for September 2026, 105 days before the decision, beyond the 90-day freshness limit. The Decision Agent therefore recorded Refresh evidence. The CitySignal data team should refresh the evidence so a current decision can be made.

Once refreshed evidence is published, re-run Phase 5 for this scope.

*Why:* The Decision Agent recorded REFRESH_EVIDENCE for DSNY Missed Collection in Bronx at MEDIUM risk (evidence rated historical only). Replaces a historical-only decision with a current one before any operational action.

*Success measure:* Current Phase 5 decision recorded by 2026-12-29.

*Approver:* operational_manager | *Review by:* 2026-12-25 | *Evidence:* e49, e50, e51

**Limitations**

- Observation is 105 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.
- Survey responses for this scope were below 30 (26 in Sep 2026); satisfaction for those months is not reliable on its own.
- Decision Agent reasoning is unverified model output; rely on the cited evidence.

## Provenance

Phase 5 input: `D:\Downloads (Temporary files, setups, mods)\Frdose\CitySignal_Final_V2\CitySignal_Final_V\CitySignal\CitySignalAA\decision_agent\decision_outputs\2026-12-15_105633_phase5_09927d80\decisions.json`

Phase 5 SHA-256: `4f4cee0b990f5f3295eebf99ac34d915809fbffcf4baac4461426cdc40164f34`

Config SHA-256: `302c5390c78cd2405c1c0831cdd8aae8c339a18fe9baee1937238f9598a56cd1`
