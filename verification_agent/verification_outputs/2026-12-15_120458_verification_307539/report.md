# CitySignal verification: WARN

Run `2026-12-15_120458_verification_307539`.

## Stages

| Stage | Responsible | Verdict | Passed | Failed | Warnings | Skipped |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Processed data (Stage 1) | all | **WARN** | 15 | 0 | 1 | 0 |
| Forecasting agent (Stage 3) | forecasting_agent | **WARN** | 87 | 0 | 5 | 0 |
| Trend & anomaly / Monitoring agent (Stage 3) | monitoring_agent | **WARN** | 13 | 0 | 1 | 0 |
| Problem Detection agent (Phase 4) | problem_detection_agent | **WARN** | 11 | 0 | 1 | 0 |
| Decision agent (Phase 5) | decision_agent | **PASS** | 12 | 0 | 0 | 0 |
| Action agent and human review (Phase 5b) | action_agent | **WARN** | 16 | 0 | 1 | 0 |
| Agent message board | all | **PASS** | 5 | 0 | 0 | 0 |
| Cross-stage lineage and freshness | all | **PASS** | 9 | 0 | 0 | 0 |

## Warnings

- **warning** `data.backlog_matches_aggregate` - Backlog 'opened' counts match the monthly aggregate (within 1%): 1 of 34 months differ
- **warning** `forecasting.holdout_vs_validation.2026-12-03_215332_agent_service_requests_e55f65` - [citywide] holdout error in line with validation (<= 2x): holdout 8,350 = 2.8x validation 2,941
- **warning** `forecasting.holdout_vs_validation.2026-12-04_152606_agent_service_requests_HPD_a4d98d` - [agency=HPD] holdout error in line with validation (<= 2x): holdout 8,064 = 13.5x validation 598
- **warning** `forecasting.holdout_vs_validation.2026-12-04_163434_agent_service_requests_NYPD_654d97` - [agency=NYPD] holdout error in line with validation (<= 2x): holdout 5,165 = 3.1x validation 1,669
- **warning** `forecasting.holdout_actuals.2026-12-04_183343_agent_open_backlog_month_end_435857` - [citywide] holdout actuals equal the source data: 2026-08: saved 49,271, source now 72,987
- **warning** `action.overdue_escalated` - Overdue HIGH / P1 reviews are escalated: 4 overdue, 4 not escalated (run the escalations command)
- **info** `forecasting.model_study_clear_winner` - Model study winner is clear-cut: seasonal_ratio chosen in 55% of resamples
- **info** `monitoring.portable_paths` - Scan output paths point to this machine: paths recorded on another computer were re-anchored
- **info** `pd.portable_paths` - Source paths recorded for this machine: 29 source path(s) belong to another computer; outputs were copied, rerun Phase 4 here

## All checks

| Stage | Check | Status | Detail |
| --- | --- | --- | --- |
| data | Monthly service-request aggregate exists | pass | C:\Users\frdos\Desktop\college\capstone\CitySignal_Final_V2\CitySignal_Final_V\CitySignal\CitySignal_Data\processed\service_requests\service_requests_monthly_ag |
| data | Aggregate has every required column | pass | 993 rows, all columns present |
| data | One row per month x agency x complaint type x borough | pass | 0 duplicate key(s) |
| data | Request counts are non-negative whole numbers | pass | 0 invalid |
| data | Closed / valid-resolution counts never exceed requests | pass | 0 violation(s) |
| data | Rates lie between 0 and 100% | pass | 0 out of range |
| data | Average resolution hours are non-negative | pass | 0 negative |
| data | Closure rate equals closed / requests (recomputed) | pass | 0 mismatch(es) |
| data | Each agency maps to exactly one complaint type | pass | 5 agencies, one complaint type each |
| data | No missing months citywide | pass | 2024-01 to 2026-12, continuous |
| data | No months after the current month | pass | Latest month 2026-12, current 2026-12 |
| data | Latest finished month looks completely loaded | pass | 2026-11: 111,492 requests = 141% of the prior six-month median (79,264); below 20% means a partial pull |
| data | Coverage file belongs to the current aggregate | pass | last record 2026-12-02 02:05:24 |
| data | Backlog 'opened' counts match the monthly aggregate (within 1%) | warn | 1 of 34 months differ |
| data | resolution_satisfaction_monthly_aggregate.csv exists | pass | C:\Users\frdos\Desktop\college\capstone\CitySignal_Final_V2\CitySignal_Final_V\CitySignal\CitySignal_Data\processed\resolution_satisfaction\resolution_satisfact |
| data | customer_satisfaction_monthly_aggregate.csv exists | pass | C:\Users\frdos\Desktop\college\capstone\CitySignal_Final_V2\CitySignal_Final_V\CitySignal\CitySignal_Data\processed\customer_satisfaction\customer_satisfaction_ |
| forecasting | At least one saved forecast run | pass | 13 forecast run(s) |
| forecasting | [agency=DOT] forecast files present | pass | 2026-12-04_110413_agent_service_requests_DOT_2042c8 |
| forecasting | [agency=DOT] forecast covers the right months | pass | 2026-12-2027-02 after actuals to 2026-11 |
| forecasting | [agency=DOT] predictions finite and non-negative | pass | 3 valid |
| forecasting | [agency=DOT] every prediction inside its 95% range | pass | consistent |
| forecasting | [agency=DOT] training history equals the source data (recomputed) | pass | all 35 months match |
| forecasting | [agency=DOT] selected model has the lowest validation MAE | pass | selected ets (5,680.2 MAE); lowest ets (5,680.2) |
| forecasting | [agency=DOT] selected model beats the naive baselines | pass | 5,680 vs baseline 6,676 |
| forecasting | [agency=DOT] holdout MAE recomputes exactly | pass | stored 2,855.018, recomputed 2,855.018 |
| forecasting | [agency=DOT] holdout error in line with validation (<= 2x) | pass | holdout 2,855 = 0.5x validation 5,680 |
| forecasting | [agency=DOT] forecast still covers future months | pass | forecast ends 2027-02; current month 2026-12 |
| forecasting | [citywide] forecast files present | pass | 2026-12-03_215332_agent_service_requests_e55f65 |
| forecasting | [citywide] forecast covers the right months | pass | 2026-12-2027-02 after actuals to 2026-11 |
| forecasting | [citywide] predictions finite and non-negative | pass | 3 valid |
| forecasting | [citywide] every prediction inside its 95% range | pass | consistent |
| forecasting | [citywide] training history equals the source data (recomputed) | pass | all 35 months match |
| forecasting | [citywide] selected model has the lowest validation MAE | pass | selected llm_generated (2,940.8 MAE); lowest llm_generated (2,940.8) |
| forecasting | [citywide] selected model beats the naive baselines | pass | 2,941 vs baseline 14,192 |
| forecasting | [citywide] holdout MAE recomputes exactly | pass | stored 8,350.472, recomputed 8,350.472 |
| forecasting | [citywide] holdout error in line with validation (<= 2x) | warn | holdout 8,350 = 2.8x validation 2,941 |
| forecasting | [citywide] forecast still covers future months | pass | forecast ends 2027-02; current month 2026-12 |
| forecasting | [citywide] LLM-written model is saved with a model version | pass | version 2026-12-03_225334_llm-generated_service_requests_d3529d |
| forecasting | [agency=DPR] forecast files present | pass | 2026-12-04_121443_agent_service_requests_DPR_d87859 |
| forecasting | [agency=DPR] forecast covers the right months | pass | 2026-12-2027-02 after actuals to 2026-11 |
| forecasting | [agency=DPR] predictions finite and non-negative | pass | 3 valid |
| forecasting | [agency=DPR] every prediction inside its 95% range | pass | consistent |
| forecasting | [agency=DPR] training history equals the source data (recomputed) | pass | all 35 months match |
| forecasting | [agency=DPR] selected model has the lowest validation MAE | pass | selected llm_generated (1,466.5 MAE); lowest llm_generated (1,466.5) |
| forecasting | [agency=DPR] selected model beats the naive baselines | pass | 1,466 vs baseline 1,786 |
| forecasting | [agency=DPR] holdout MAE recomputes exactly | pass | stored 1,742.448, recomputed 1,742.448 |
| forecasting | [agency=DPR] holdout error in line with validation (<= 2x) | pass | holdout 1,742 = 1.2x validation 1,466 |
| forecasting | [agency=DPR] forecast still covers future months | pass | forecast ends 2027-02; current month 2026-12 |
| forecasting | [agency=DPR] LLM-written model is saved with a model version | pass | version 2026-12-04_132157_llm-generated_service_requests_DPR_e3d0a1 |
| forecasting | [agency=DSNY] forecast files present | pass | 2026-12-04_132231_agent_service_requests_DSNY_940750 |
| forecasting | [agency=DSNY] forecast covers the right months | pass | 2026-12-2027-02 after actuals to 2026-11 |
| forecasting | [agency=DSNY] predictions finite and non-negative | pass | 3 valid |
| forecasting | [agency=DSNY] every prediction inside its 95% range | pass | consistent |
| forecasting | [agency=DSNY] training history equals the source data (recomputed) | pass | all 35 months match |
| forecasting | [agency=DSNY] selected model has the lowest validation MAE | pass | selected ets (490.4 MAE); lowest ets (490.4) |
| forecasting | [agency=DSNY] selected model beats the naive baselines | pass | 490 vs baseline 1,008 |
| forecasting | [agency=DSNY] holdout MAE recomputes exactly | pass | stored 274.701, recomputed 274.701 |
| forecasting | [agency=DSNY] holdout error in line with validation (<= 2x) | pass | holdout 275 = 0.6x validation 490 |
| forecasting | [agency=DSNY] forecast still covers future months | pass | forecast ends 2027-02; current month 2026-12 |
| forecasting | [agency=HPD] forecast files present | pass | 2026-12-04_152606_agent_service_requests_HPD_a4d98d |
| forecasting | [agency=HPD] forecast covers the right months | pass | 2026-12-2027-02 after actuals to 2026-11 |
| forecasting | [agency=HPD] predictions finite and non-negative | pass | 3 valid |
| forecasting | [agency=HPD] every prediction inside its 95% range | pass | consistent |
| forecasting | [agency=HPD] training history equals the source data (recomputed) | pass | all 35 months match |
| forecasting | [agency=HPD] selected model has the lowest validation MAE | pass | selected llm_generated (597.9 MAE); lowest llm_generated (597.9) |
| forecasting | [agency=HPD] selected model beats the naive baselines | pass | 598 vs baseline 1,807 |
| forecasting | [agency=HPD] holdout MAE recomputes exactly | pass | stored 8,064.045, recomputed 8,064.045 |
| forecasting | [agency=HPD] holdout error in line with validation (<= 2x) | warn | holdout 8,064 = 13.5x validation 598 |
| forecasting | [agency=HPD] forecast still covers future months | pass | forecast ends 2027-02; current month 2026-12 |
| forecasting | [agency=HPD] LLM-written model is saved with a model version | pass | version 2026-12-04_163316_llm-generated_service_requests_HPD_6bc6b3 |
| forecasting | [agency=NYPD] forecast files present | pass | 2026-12-04_163434_agent_service_requests_NYPD_654d97 |
| forecasting | [agency=NYPD] forecast covers the right months | pass | 2026-12-2027-02 after actuals to 2026-11 |
| forecasting | [agency=NYPD] predictions finite and non-negative | pass | 3 valid |
| forecasting | [agency=NYPD] every prediction inside its 95% range | pass | consistent |
| forecasting | [agency=NYPD] training history equals the source data (recomputed) | pass | all 35 months match |
| forecasting | [agency=NYPD] selected model has the lowest validation MAE | pass | selected ets (1,668.9 MAE); lowest ets (1,668.9) |
| forecasting | [agency=NYPD] selected model beats the naive baselines | pass | 1,669 vs baseline 3,995 |
| forecasting | [agency=NYPD] holdout MAE recomputes exactly | pass | stored 5,164.612, recomputed 5,164.612 |
| forecasting | [agency=NYPD] holdout error in line with validation (<= 2x) | warn | holdout 5,165 = 3.1x validation 1,669 |
| forecasting | [agency=NYPD] forecast still covers future months | pass | forecast ends 2027-02; current month 2026-12 |
| forecasting | [citywide] forecast files present | pass | 2026-12-04_183343_agent_open_backlog_month_end_435857 |
| forecasting | [citywide] forecast covers the right months | pass | 2026-11-2027-01 after actuals to 2026-10 |
| forecasting | [citywide] predictions finite and non-negative | pass | 3 valid |
| forecasting | [citywide] every prediction inside its 95% range | pass | consistent |
| forecasting | [citywide] selected model has the lowest validation MAE | pass | selected arima (1,700.1 MAE); lowest arima (1,700.1) |
| forecasting | [citywide] selected model beats the naive baselines | pass | 1,700 vs baseline 3,494 |
| forecasting | [citywide] holdout MAE recomputes exactly | pass | stored 1,553.639, recomputed 1,553.639 |
| forecasting | [citywide] holdout error in line with validation (<= 2x) | pass | holdout 1,554 = 0.9x validation 1,700 |
| forecasting | [citywide] holdout actuals equal the source data | warn | 2026-08: saved 49,271, source now 72,987 |
| forecasting | [citywide] forecast still covers future months | pass | forecast ends 2027-01; current month 2026-12 |
| forecasting | Model registries present | pass | 7 registries |
| forecasting | [citywide] exactly one active model | pass | 1 active version(s) |
| forecasting | [citywide] active model artifact exists | pass | llm_generated 2026-12-03_2: found (path relocated) |
| forecasting | [open_backlog_month_end_52e0a827ab47] exactly one active model | pass | 1 active version(s) |
| forecasting | [open_backlog_month_end_52e0a827ab47] active model artifact exists | pass | arima 2026-12-04_1: found (path relocated) |
| forecasting | [service_requests_DOT_fc3168ca6dda] exactly one active model | pass | 1 active version(s) |
| forecasting | [service_requests_DOT_fc3168ca6dda] active model artifact exists | pass | ets 2026-12-04_1: found (path relocated) |
| forecasting | [service_requests_DPR_adcca1f077e5] exactly one active model | pass | 1 active version(s) |
| forecasting | [service_requests_DPR_adcca1f077e5] active model artifact exists | pass | llm_generated 2026-12-04_1: found (path relocated) |
| forecasting | [service_requests_DSNY_92ea0496410a] exactly one active model | pass | 1 active version(s) |
| forecasting | [service_requests_DSNY_92ea0496410a] active model artifact exists | pass | ets 2026-12-04_1: found (path relocated) |
| forecasting | [service_requests_HPD_5b4c533356bf] exactly one active model | pass | 1 active version(s) |
| forecasting | [service_requests_HPD_5b4c533356bf] active model artifact exists | pass | llm_generated 2026-12-04_1: found (path relocated) |
| forecasting | [service_requests_NYPD_72b485baf863] exactly one active model | pass | 1 active version(s) |
| forecasting | [service_requests_NYPD_72b485baf863] active model artifact exists | pass | ets 2026-12-04_1: found (path relocated) |
| forecasting | Multi-level forecasts add up to citywide (recomputed, within 0.5%) | pass | 2026-12-04_171725_multilevel_service_requests_fe9e5a: all levels add up |
| forecasting | Multi-level forecast still covers future months | pass | 2026-12-04_171725_multilevel_service_requests_fe9e5a ends 2027-02 |
| forecasting | Model study winner is clear-cut | warn | seasonal_ratio chosen in 55% of resamples |
| monitoring | A complete trend & anomaly scan exists | pass | 3 complete of 5 scan folder(s) |
| monitoring | No newer scan run failed part-way | pass | latest complete: 2026-12-04_165810_trends-anomalies_trend-anomaly_a1d4c9 |
| monitoring | Scan output paths point to this machine | warn | paths recorded on another computer were re-anchored |
| monitoring | trend scan table saved | pass | trend_scan.csv |
| monitoring | Every flagged trend group is in the findings report | pass | 0 flagged group(s) missing from findings |
| monitoring | No trend finding for a group the scan did not flag | pass | 0 unflagged finding(s) |
| monitoring | No trend judged from a survey month under 30 responses | pass | 0 group(s) |
| monitoring | trend scan replays identically where the data period is unchanged | pass | all 121 groups reproduce |
| monitoring | anomaly scan table saved | pass | anomaly_scan.csv |
| monitoring | Every flagged anomaly group is in the findings report | pass | 0 flagged group(s) missing from findings |
| monitoring | No anomaly finding for a group the scan did not flag | pass | 0 unflagged finding(s) |
| monitoring | No anomaly judged from a survey month under 30 responses | pass | 0 group(s) |
| monitoring | anomaly scan replays identically where the data period is unchanged | pass | all 121 groups reproduce |
| monitoring | Every number in the agent's summary is in the scan | pass | all grounded |
| problem_detection | A Problem Detection report exists | pass | 2026-12-15_101219_phase4_4f2bd21f |
| problem_detection | Report passes the Phase 5 input contract | pass | schema 1.0 valid |
| problem_detection | Report status is completed | pass | status completed; agent completed |
| problem_detection | Own acceptance checks pass | pass | all pass |
| problem_detection | Every cited source file exists on this machine | pass | 29 found (29 recorded on another computer and re-anchored) |
| problem_detection | Cited sources unchanged since the run (SHA-256) | pass | all hashes match |
| problem_detection | Source paths recorded for this machine | warn | 29 source path(s) belong to another computer; outputs were copied, rerun Phase 4 here |
| problem_detection | Every cited CSV row matches the source file (re-read) | pass | all 791 cited rows match |
| problem_detection | Every case rests on ML trend/anomaly/forecast evidence | pass | 0 case(s) without: [] |
| problem_detection | Every case has operational evidence or says it is missing | pass | 0 case(s): [] |
| problem_detection | Every number in the Qwen interpretations is in the case evidence | pass | 15 interpretations checked |
| problem_detection | Phase 4 reproduces from the current ML outputs | pass | 20 signals reproduce exactly |
| decision | A Decision report exists | pass | 2026-12-15_105633_phase5_09927d80 |
| decision | Report status is completed and acceptance passes | pass | status completed; acceptance pass; agent completed |
| decision | Phase 4 input file unchanged since the decision run | pass | 2026-12-15_101219_phase4_4f2bd21f: SHA-256 matches |
| decision | Decisions are based on the newest Phase 4 report | pass | used 2026-12-15_101219_phase4_4f2bd21f; newest 2026-12-15_101219_phase4_4f2bd21f |
| decision | Risk, quality and allowed decisions replay exactly | pass | 15 assessments reproduce |
| decision | Every decision is one the policy allows | pass | forbidden: [] |
| decision | Every decision cites all required evidence | pass | 0 decision(s): [] |
| decision | Every cited evidence ID exists in the input | pass | 0 decision(s): [] |
| decision | No action was executed | pass | executed: [] |
| decision | Every number in agent rationales is in the evidence | pass | all rationales grounded |
| decision | Every refresh-only case asked for fresh evidence | pass | 0 case(s) without a request: [] |
| decision | Decision policy file unchanged since the run | pass | decision_config.json |
| action | Report status is completed and acceptance passes | pass | status completed; acceptance pass |
| action | Phase 5 input unchanged since the action run | pass | 2026-12-15_105633_phase5_09927d80: SHA-256 matches |
| action | Actions are based on the newest Decision report | pass | used 2026-12-15_105633_phase5_09927d80; newest 2026-12-15_105633_phase5_09927d80 |
| action | Every action links to a Phase 5 decision | pass | 0 orphan(s): [] |
| action | Action risk and decision equal the Phase 5 decision | pass | 0: [] |
| action | Required approval role replays from the policy | pass | 29 actions |
| action | No action executes automatically | pass | [] |
| action | Every action requires human approval | pass | [] |
| action | Every cited evidence ID exists | pass | [] |
| action | Every number in action texts is in the evidence | pass | all grounded |
| action | Latest proposed actions are in the tracking database | pass | 0 not imported |
| action | Every approval was made by a sufficiently senior role or the LOW-risk policy | pass | 0: [] |
| action | Every approved action has an audit-trail record | pass | 0 without a record: []; 1 automatic approval(s) checked against the decision log |
| action | Only approved actions carry an implementation status | pass | 0 unapproved with a status |
| action | Every status change follows the allowed transitions | pass | 0: [] |
| action | Overdue HIGH / P1 reviews are escalated | warn | 4 overdue, 4 not escalated (run the escalations command) |
| action | Proposed actions are being reviewed | pass | 56 awaiting review, 4 overdue |
| message_board | Message board readable | pass | 27 message(s) |
| message_board | No request open longer than 7 days | pass | 0 stale: [] - run run_citysignal_agent_requests.py |
| message_board | Every reply links to a request about the same case | pass | [] |
| message_board | No request failed | pass | [] |
| message_board | Outputs named in replies exist | pass | [] |
| lineage | Phase 4 ran after the newest forecast | pass | newest forecast 2026-12-04 15:45; Phase 4 2026-12-15 10:12 |
| lineage | Phase 4 ran after the newest scan | pass | newest scan 2026-12-04 16:58; Phase 4 2026-12-15 10:12 |
| lineage | Phase 5 ran after the Phase 4 | pass | Phase 4 2026-12-15 10:12; Phase 5 2026-12-15 10:56 |
| lineage | Phase 5b ran after the Phase 5 | pass | Phase 5 2026-12-15 10:56; Phase 5b 2026-12-15 11:25 |
| lineage | newest forecast is recent (<= 31 days) | pass | 10 days old |
| lineage | newest scan is recent (<= 31 days) | pass | 10 days old |
| lineage | Phase 4 is recent (<= 31 days) | pass | 0 days old |
| lineage | Phase 5 is recent (<= 31 days) | pass | 0 days old |
| lineage | Phase 5b is recent (<= 31 days) | pass | 0 days old |

Every check is deterministic Python. Replays rebuild a stage from the current inputs; differences on changed inputs are reported as out-of-date, not as errors.
