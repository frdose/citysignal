# CitySignal verification: FAIL

Run `2026-11-15_161113_verification_e7596c`.

## Stages

| Stage | Responsible | Verdict | Passed | Failed | Warnings | Skipped |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Processed data (Stage 1) | all | **WARN** | 14 | 0 | 1 | 1 |
| Forecasting agent (Stage 3) | forecasting_agent | **WARN** | 25 | 0 | 2 | 0 |
| Trend & anomaly / Monitoring agent (Stage 3) | monitoring_agent | **WARN** | 12 | 0 | 4 | 0 |
| Problem Detection agent (Phase 4) | problem_detection_agent | **FAIL** | 9 | 1 | 2 | 0 |
| Decision agent (Phase 5) | decision_agent | **FAIL** | 9 | 1 | 0 | 0 |
| Action agent and human review (Phase 5b) | action_agent | **FAIL** | 15 | 1 | 1 | 0 |
| Agent message board | all | **PASS** | 5 | 0 | 0 | 0 |
| Cross-stage lineage and freshness | all | **WARN** | 7 | 0 | 2 | 0 |

## Failures

- **critical** `decision.input_hash` - Phase 4 input file unchanged since the decision run: 2026-10-27_154310_phase4_9da09515: content differs from what the stage read - its outputs no longer match this input; rerun it
- **critical** `action.input_hash` - Phase 5 input unchanged since the action run: 2026-10-27_160256_phase5_a2d05802: content differs from what the stage read - its outputs no longer match this input; rerun it
- **error** `pd.sources_found` - Every cited source file exists on this machine: 9 missing: ['s1', 's2', 's3', 's7', 's8', 's9', 's10', 's11']

## Warnings

- **warning** `data.backlog_matches_aggregate` - Backlog 'opened' counts match the monthly aggregate (within 1%): 1 of 34 months differ
- **warning** `forecasting.history_matches_source.2026-11-02_080655_forecast-only_service_requests_DOT_d715db` - [agency=DOT] training history equals the source data (recomputed): 2 of 34 months differ
- **warning** `monitoring.no_failed_newer_runs` - No newer scan run failed part-way: incomplete newer folder(s): ['2026-10-28_213138_trends-anomalies_trend-anomaly_7a491a', '2026-10-28_213223_trends-anomalies_trend-anomaly_84c339']
- **warning** `monitoring.trend.fresh` - trend scan is up to date with the data: 80 group(s) have a newer month than the saved scan; rerun the scan
- **warning** `monitoring.anomaly.fresh` - anomaly scan is up to date with the data: 80 group(s) have a newer month than the saved scan; rerun the scan
- **warning** `pd.sources_unchanged` - Cited sources unchanged since the run (SHA-256): 2 changed: ['s4 service_requests_monthly_aggregate.csv', 's13 results.json'] - rerun Phase 4 for current evidence
- **warning** `action.overdue_escalated` - Overdue HIGH / P1 reviews are escalated: 4 overdue, 4 not escalated (run the escalations command)
- **warning** `lineage.newest_forecast->Phase_4` - Phase 4 ran after the newest forecast: newest forecast 2026-11-03 16:33; Phase 4 2026-10-27 15:43 - Phase 4 does not include the newer newest forecast; rerun it
- **warning** `lineage.newest_scan->Phase_4` - Phase 4 ran after the newest scan: newest scan 2026-10-28 21:31; Phase 4 2026-10-27 15:43 - Phase 4 does not include the newer newest scan; rerun it
- **info** `forecasting.model_study_clear_winner` - Model study winner is clear-cut: seasonal_ratio chosen in 55% of resamples
- **info** `monitoring.portable_paths` - Scan output paths point to this machine: paths recorded on another computer were re-anchored
- **info** `pd.portable_paths` - Source paths recorded for this machine: 5 source path(s) belong to another computer; outputs were copied, rerun Phase 4 here

## All checks

| Stage | Check | Status | Detail |
| --- | --- | --- | --- |
| data | Monthly service-request aggregate exists | pass | C:\Users\frdos\Desktop\college\capstone\CitySignal_Mid\CitySignal\CitySignal_Data\processed\service_requests\service_requests_monthly_aggregate.csv |
| data | Aggregate has every required column | pass | 946 rows, all columns present |
| data | One row per month x agency x complaint type x borough | pass | 0 duplicate key(s) |
| data | Request counts are non-negative whole numbers | pass | 0 invalid |
| data | Closed / valid-resolution counts never exceed requests | pass | 0 violation(s) |
| data | Rates lie between 0 and 100% | pass | 0 out of range |
| data | Average resolution hours are non-negative | pass | 0 negative |
| data | Closure rate equals closed / requests (recomputed) | pass | 0 mismatch(es) |
| data | Each agency maps to exactly one complaint type | pass | 5 agencies, one complaint type each |
| data | No missing months citywide | pass | 2024-01 to 2026-11, continuous |
| data | No months after the current month | pass | Latest month 2026-11, current 2026-11 |
| data | Latest finished month looks completely loaded | pass | 2026-10: 99,258 requests = 125% of the prior six-month median (79,264); below 20% means a partial pull |
| data | Coverage file belongs to the current aggregate | skip | No coverage sidecar (written by the monthly refresh). |
| data | Backlog 'opened' counts match the monthly aggregate (within 1%) | warn | 1 of 34 months differ |
| data | resolution_satisfaction_monthly_aggregate.csv exists | pass | C:\Users\frdos\Desktop\college\capstone\CitySignal_Mid\CitySignal\CitySignal_Data\processed\resolution_satisfaction\resolution_satisfaction_monthly_aggregate.cs |
| data | customer_satisfaction_monthly_aggregate.csv exists | pass | C:\Users\frdos\Desktop\college\capstone\CitySignal_Mid\CitySignal\CitySignal_Data\processed\customer_satisfaction\customer_satisfaction_monthly_aggregate.csv |
| forecasting | At least one saved forecast run | pass | 4 forecast run(s) |
| forecasting | [agency=DOT] forecast files present | pass | 2026-11-02_080655_forecast-only_service_requests_DOT_d715db |
| forecasting | [agency=DOT] forecast covers the right months | pass | 2026-11-2027-01 after actuals to 2026-10 |
| forecasting | [agency=DOT] predictions finite and non-negative | pass | 3 valid |
| forecasting | [agency=DOT] every prediction inside its 95% range | pass | consistent |
| forecasting | [agency=DOT] training history equals the source data (recomputed) | warn | 2 of 34 months differ |
| forecasting | [agency=DOT] forecast still covers future months | pass | forecast ends 2027-01; current month 2026-11 |
| forecasting | [agency=DOT] LLM-written model is saved with a model version | pass | version 2026-10-28_230208_llm-generated_service_requests_DOT_56f70a |
| forecasting | [citywide] forecast files present | pass | 2026-11-03_194220_agent_service_requests_1ed163 |
| forecasting | [citywide] forecast covers the right months | pass | 2026-11-2027-01 after actuals to 2026-10 |
| forecasting | [citywide] predictions finite and non-negative | pass | 3 valid |
| forecasting | [citywide] every prediction inside its 95% range | pass | consistent |
| forecasting | [citywide] training history equals the source data (recomputed) | pass | all 34 months match |
| forecasting | [citywide] selected model has the lowest validation MAE | pass | selected llm_generated (5,589.4 MAE); lowest llm_generated (5,589.4) |
| forecasting | [citywide] selected model beats the naive baselines | pass | 5,589 vs baseline 17,198 |
| forecasting | [citywide] holdout MAE recomputes exactly | pass | stored 5,875.378, recomputed 5,875.378 |
| forecasting | [citywide] holdout error in line with validation (<= 2x) | pass | holdout 5,875 = 1.1x validation 5,589 |
| forecasting | [citywide] forecast still covers future months | pass | forecast ends 2027-01; current month 2026-11 |
| forecasting | [citywide] LLM-written model is saved with a model version | pass | version 2026-11-03_203348_llm-generated_service_requests_8c4d02 |
| forecasting | Model registries present | pass | 2 registries |
| forecasting | [citywide] exactly one active model | pass | 1 active version(s) |
| forecasting | [citywide] active model artifact exists | pass | llm_generated 2026-11-03_2: found (path relocated) |
| forecasting | [service_requests_DOT_fc3168ca6dda] exactly one active model | pass | 1 active version(s) |
| forecasting | [service_requests_DOT_fc3168ca6dda] active model artifact exists | pass | llm_generated 2026-10-28_2: found (path relocated) |
| forecasting | Multi-level forecasts add up to citywide (recomputed, within 0.5%) | pass | 2026-10-23_194357_multilevel_service_requests_d2fa5c: all levels add up |
| forecasting | Multi-level forecast still covers future months | pass | 2026-10-23_194357_multilevel_service_requests_d2fa5c ends 2026-12 |
| forecasting | Model study winner is clear-cut | warn | seasonal_ratio chosen in 55% of resamples |
| monitoring | A complete trend & anomaly scan exists | pass | 1 complete of 4 scan folder(s) |
| monitoring | No newer scan run failed part-way | warn | incomplete newer folder(s): ['2026-10-28_213138_trends-anomalies_trend-anomaly_7a491a', '2026-10-28_213223_trends-anomalies_trend-anomaly_84c339'] |
| monitoring | Scan output paths point to this machine | warn | paths recorded on another computer were re-anchored |
| monitoring | trend scan table saved | pass | trend_scan.csv |
| monitoring | Every flagged trend group is in the findings report | pass | 0 flagged group(s) missing from findings |
| monitoring | No trend finding for a group the scan did not flag | pass | 0 unflagged finding(s) |
| monitoring | No trend judged from a survey month under 30 responses | pass | 0 group(s) |
| monitoring | trend scan replays identically where the data period is unchanged | pass | 0 of 41 same-period groups differ; 80 group(s) now have newer data (rescan advised) |
| monitoring | trend scan is up to date with the data | warn | 80 group(s) have a newer month than the saved scan; rerun the scan |
| monitoring | anomaly scan table saved | pass | anomaly_scan.csv |
| monitoring | Every flagged anomaly group is in the findings report | pass | 0 flagged group(s) missing from findings |
| monitoring | No anomaly finding for a group the scan did not flag | pass | 0 unflagged finding(s) |
| monitoring | No anomaly judged from a survey month under 30 responses | pass | 0 group(s) |
| monitoring | anomaly scan replays identically where the data period is unchanged | pass | 0 of 41 same-period groups differ; 80 group(s) now have newer data (rescan advised) |
| monitoring | anomaly scan is up to date with the data | warn | 80 group(s) have a newer month than the saved scan; rerun the scan |
| monitoring | Every number in the agent's summary is in the scan | pass | all grounded |
| problem_detection | A Problem Detection report exists | pass | 2026-10-27_154310_phase4_9da09515 |
| problem_detection | Report passes the Phase 5 input contract | pass | schema 1.0 valid |
| problem_detection | Report status is completed | pass | status completed; agent completed |
| problem_detection | Own acceptance checks pass | pass | 7 failing: ['Saved trend/anomaly coverage', 'Saved forecast coverage', 'Evidence references resolve', 'Selected source files unchanged', 'Operational and custom |
| problem_detection | Every cited source file exists on this machine | fail | 9 missing: ['s1', 's2', 's3', 's7', 's8', 's9', 's10', 's11'] |
| problem_detection | Cited sources unchanged since the run (SHA-256) | warn | 2 changed: ['s4 service_requests_monthly_aggregate.csv', 's13 results.json'] - rerun Phase 4 for current evidence |
| problem_detection | Source paths recorded for this machine | warn | 5 source path(s) belong to another computer; outputs were copied, rerun Phase 4 here |
| problem_detection | Every cited CSV row matches the source file (re-read) | pass | all 162 cited rows match |
| problem_detection | Every case rests on ML trend/anomaly/forecast evidence | pass | 0 case(s) without: [] |
| problem_detection | Every case has operational evidence or says it is missing | pass | 0 case(s): [] |
| problem_detection | Every number in the Qwen interpretations is in the case evidence | pass | 11 interpretations checked |
| problem_detection | Phase 4 reproduces from the current ML outputs | pass | same cases |
| decision | A Decision report exists | pass | 2026-10-27_160256_phase5_a2d05802 |
| decision | Report status is completed and acceptance passes | pass | status completed; acceptance pass; agent completed |
| decision | Phase 4 input file unchanged since the decision run | fail | 2026-10-27_154310_phase4_9da09515: content differs from what the stage read - its outputs no longer match this input; rerun it |
| decision | Decisions are based on the newest Phase 4 report | pass | used 2026-10-27_154310_phase4_9da09515; newest 2026-10-27_154310_phase4_9da09515 |
| decision | Risk, quality and allowed decisions replay exactly | pass | 11 assessments reproduce |
| decision | Every decision is one the policy allows | pass | forbidden: [] |
| decision | Every decision cites all required evidence | pass | 0 decision(s): [] |
| decision | Every cited evidence ID exists in the input | pass | 0 decision(s): [] |
| decision | No action was executed | pass | executed: [] |
| decision | Every number in agent rationales is in the evidence | pass | all rationales grounded |
| action | Report status is completed and acceptance passes | pass | status completed; acceptance pass |
| action | Phase 5 input unchanged since the action run | fail | 2026-10-27_160256_phase5_a2d05802: content differs from what the stage read - its outputs no longer match this input; rerun it |
| action | Actions are based on the newest Decision report | pass | used 2026-10-27_160256_phase5_a2d05802; newest 2026-10-27_160256_phase5_a2d05802 |
| action | Every action links to a Phase 5 decision | pass | 0 orphan(s): [] |
| action | Action risk and decision equal the Phase 5 decision | pass | 0: [] |
| action | Required approval role replays from the policy | pass | 29 actions |
| action | No action executes automatically | pass | [] |
| action | Every action requires human approval | pass | [] |
| action | Every cited evidence ID exists | pass | [] |
| action | Every number in action texts is in the evidence | pass | all grounded |
| action | Latest proposed actions are in the tracking database | pass | 0 not imported |
| action | Every approval was made by a sufficiently senior role | pass | 0: [] |
| action | Every approved action has an audit-trail review | pass | 0 without review rows |
| action | Only approved actions carry an implementation status | pass | 0 unapproved with a status |
| action | Every status change follows the allowed transitions | pass | 0: [] |
| action | Overdue HIGH / P1 reviews are escalated | warn | 4 overdue, 4 not escalated (run the escalations command) |
| action | Proposed actions are being reviewed | pass | 29 awaiting review, 4 overdue |
| message_board | Message board readable | pass | 0 message(s) |
| message_board | No request open longer than 7 days | pass | 0 stale: [] - run run_citysignal_agent_requests.py |
| message_board | Every reply links to a request about the same case | pass | [] |
| message_board | No request failed | pass | [] |
| message_board | Outputs named in replies exist | pass | [] |
| lineage | Phase 4 ran after the newest forecast | warn | newest forecast 2026-11-03 16:33; Phase 4 2026-10-27 15:43 - Phase 4 does not include the newer newest forecast; rerun it |
| lineage | Phase 4 ran after the newest scan | warn | newest scan 2026-10-28 21:31; Phase 4 2026-10-27 15:43 - Phase 4 does not include the newer newest scan; rerun it |
| lineage | Phase 5 ran after the Phase 4 | pass | Phase 4 2026-10-27 15:43; Phase 5 2026-10-27 16:02 |
| lineage | Phase 5b ran after the Phase 5 | pass | Phase 5 2026-10-27 16:02; Phase 5b 2026-11-01 19:01 |
| lineage | newest forecast is recent (<= 31 days) | pass | 11 days old |
| lineage | newest scan is recent (<= 31 days) | pass | 17 days old |
| lineage | Phase 4 is recent (<= 31 days) | pass | 19 days old |
| lineage | Phase 5 is recent (<= 31 days) | pass | 19 days old |
| lineage | Phase 5b is recent (<= 31 days) | pass | 13 days old |

Every check is deterministic Python. Replays rebuild a stage from the current inputs; differences on changed inputs are reported as out-of-date, not as errors.
