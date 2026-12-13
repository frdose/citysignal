# Forecasting model study: service requests (all groups)

Run `2026-11-15_194316_model-study_service_requests`. 167 model settings evaluated across 8 model families.

## Summary in plain English

- We compared 8 forecasting model families using MAE (mean absolute error, in service requests per month). After testing a small range of settings for each, the **Seasonal Ratio Model** had the lowest validation MAE (5,195).
- The next best was Prophet (MAE 5,298).
- When the validation months were resampled 2,000 times (re-tuning each time), the Seasonal Ratio Model was chosen in only 55% of cases. Its lead is **not clear-cut**; the top models should be treated as close.
- This is the best of the models and settings we tested on this data. It is **not** proof that it is the best possible model. More months of data and repeated checks on new months are still needed.
- Sensitivity: changing one setting at a time moved the Seasonal Ratio Model's MAE by up to 6% (stable; most influential setting: `seasonal_ratio_alpha`).

## 1. Evaluation data and design

- Series: monthly service requests, all groups; 34 months (Jan 2024 to Oct 2026).
- Untouched holdout (final test): Aug 2026 to Oct 2026 (3 months). Never used to choose a setting or a model; scored once after all choices were made.
- Validation: 5 rolling origins, one month apart, each forecasting 3 months ahead with an expanding training window. Forecast months covered: Jan 2026 to Jul 2026; training sizes 24 to 28 months.
- Every model and setting is scored on exactly the same origins.
- The production pipeline uses 2 non-overlapping 3-month windows (6 forecast points). This study uses more origins to reduce the influence of any single month.

## 2. Candidate models

| Family | What it does | Settings tested | Failed |
| --- | --- | ---: | ---: |
| Naive (last value) | Repeats the last month. Reference baseline. | 1 | 0 |
| Seasonal naive (same month last year) | Repeats the same month last year. Reference baseline. | 1 | 0 |
| Seasonal Ratio Model | Same month last year x a predicted year-over-year ratio (regularised linear model on the previous ratio). Matches the deployed LLM-generated model at its default setting. | 25 | 0 |
| Exponential smoothing (ETS) | Exponential smoothing with optional trend, damping and seasonality. | 9 | 0 |
| ARIMA | Non-seasonal ARIMA(p, d, q). | 27 | 0 |
| Seasonal ARIMA (SARIMA) | Seasonal ARIMA(p, d, q)(P, 1, Q)12. | 16 | 0 |
| Prophet | Additive/multiplicative trend + yearly seasonality (Meta Prophet). | 16 | 0 |
| XGBoost (lag features) | Gradient-boosted trees on lags 1-3, rolling means and month-of-year; recursive multi-step. | 72 | 0 |

Grids searched (the production default is always included):

- **seasonal_ratio**: `seasonal_ratio_regressor` in ['ridge', 'lasso', 'elasticnet']; `seasonal_ratio_alpha` in [0.001, 0.01, 0.1, 1.0, 10.0]; `seasonal_ratio_l1_ratio` in [0.2, 0.5, 0.8]
- **ets**: `ets_trend` in ['none', 'add']; `ets_damped_trend` in [False, True]; `ets_seasonal` in ['none', 'add', 'mul']
- **arima**: `arima_p` in [0, 1, 2]; `arima_d` in ['auto', 0, 1]; `arima_q` in [0, 1, 2]
- **sarima**: `arima_p` in [0, 1]; `arima_q` in [0, 1]; `sarima_seasonal_p` in [0, 1]; `sarima_seasonal_q` in [0, 1]
- **prophet**: `prophet_changepoint_prior_scale` in [0.01, 0.05, 0.2, 0.5]; `prophet_seasonality_prior_scale` in [1.0, 10.0]; `prophet_seasonality_mode` in ['additive', 'multiplicative']
- **xgboost**: `xgboost_n_estimators` in [50, 100, 200, 400]; `xgboost_max_depth` in [2, 3, 4]; `xgboost_learning_rate` in [0.03, 0.05, 0.1]; `xgboost_subsample` in [0.8, 1.0]

## 3. Model evaluation table

Data split (identical for every model):

| Part | Months | Used for |
| --- | --- | --- |
| Training | Jan 2024 up to each validation origin (24-28 months, expanding) | Fitting the model |
| Validation | Jan 2026-Jul 2026 (5 origins x 3 months) | Choosing settings and the model |
| Holdout | Aug 2026-Oct 2026 (3 months) | Final check only, after all choices |

| Rank | Model | Hyperparameters (tuned) | Validation MAE (std) | Holdout MAE | Run time (s/fit) | Selection reason |
| ---: | --- | --- | ---: | ---: | ---: | --- |
| 1 | Seasonal Ratio Model | regressor=ridge, alpha=1.0 | 5,195 (3,182) | 5,873 | 0.003 | Selected: lowest tuned validation MAE (5,195); 70% better than the best baseline; chosen in 55% of resamples. |
| 2 | Prophet | changepoint_prior_scale=0.01, seasonality_prior_scale=10.0, seasonality_mode=multiplicative | 5,298 (1,627) | 8,172 | 0.725 | Not selected: tuned MAE 2% higher than the selected model; chosen in 39% of resamples. |
| 3 | Exponential smoothing (ETS) | trend=none, damped_trend=False, seasonal=mul | 5,840 (3,402) | 3,528 | 0.152 | Not selected: tuned MAE 12% higher than the selected model; chosen in 3% of resamples. |
| 4 | Seasonal ARIMA (SARIMA) | p=0, q=1, seasonal_p=1, seasonal_q=0 | 7,804 (4,388) | 10,015 | 0.075 | Not selected: tuned MAE 50% higher than the selected model; chosen in 0% of resamples. |
| 5 | XGBoost (lag features) | n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8 | 10,298 (7,010) | 2,542 | 0.293 | Not selected: tuned MAE 98% higher than the selected model; chosen in 1% of resamples. |
| 6 | ARIMA | p=0, d=auto, q=0 | 11,047 (9,026) | 12,063 | 0.025 | Not selected: tuned MAE 113% higher than the selected model; chosen in 2% of resamples. |
| 7 | Seasonal naive (same month last year) | (no parameters) | 17,522 (4,137) | 6,744 | 0.000 | Reference baseline (no settings): MAE 237% higher than the selected model. |
| 8 | Naive (last value) | (no parameters) | 19,064 (9,586) | 8,823 | 0.000 | Reference baseline (no settings): MAE 267% higher than the selected model. |

![Validation MAE by model](fig_mae_by_model.png)

## 4. Hyperparameter tuning: default vs tuned settings

Validation MAE is the mean over the rolling origins. Holdout MAE is on the untouched final months (lower is better for both).

| Rank | Family | Default setting | Default val. MAE | Tuned setting | Tuned val. MAE (std) | Tuning gain | Default holdout MAE | Tuned holdout MAE | Sec/fit |
| ---: | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Seasonal Ratio Model | regressor=elasticnet, alpha=0.01, l1_ratio=0.5 | 5,233 | regressor=ridge, alpha=1.0 | 5,195 (3,182) | 0.7% | 5,875 | 5,873 | 0.003 |
| 2 | Prophet | changepoint_prior_scale=0.05, seasonality_prior_scale=10.0, seasonality_mode=additive | 11,797 | changepoint_prior_scale=0.01, seasonality_prior_scale=10.0, seasonality_mode=multiplicative | 5,298 (1,627) | 55.1% | 11,225 | 8,172 | 0.725 |
| 3 | Exponential smoothing (ETS) | trend=add, damped_trend=False, seasonal=add | 11,783 | trend=none, damped_trend=False, seasonal=mul | 5,840 (3,402) | 50.4% | 5,834 | 3,528 | 0.152 |
| 4 | Seasonal ARIMA (SARIMA) | p=1, q=1, seasonal_p=1, seasonal_q=1 | 10,545 | p=0, q=1, seasonal_p=1, seasonal_q=0 | 7,804 (4,388) | 26.0% | 1,064 | 10,015 | 0.075 |
| 5 | XGBoost (lag features) | n_estimators=100, max_depth=3, learning_rate=0.05, subsample=1.0 | 13,139 | n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8 | 10,298 (7,010) | 21.6% | 10,020 | 2,542 | 0.293 |
| 6 | ARIMA | p=1, d=auto, q=1 | 17,903 | p=0, d=auto, q=0 | 11,047 (9,026) | 38.3% | 8,314 | 12,063 | 0.025 |
| 7 | Seasonal naive (same month last year) | (no parameters) | 17,522 | (no parameters) | 17,522 (4,137) | 0.0% | 6,744 | 6,744 | 0.000 |
| 8 | Naive (last value) | (no parameters) | 19,064 | (no parameters) | 19,064 (9,586) | 0.0% | 8,823 | 8,823 | 0.000 |

A tuned setting is chosen on the validation origins, so its validation MAE is slightly optimistic. The holdout column shows whether the gain carries over to months the tuning never saw.

## 5. Selection rule and how firm the choice is

Rule (fixed before looking at the holdout):

1. Within each family, keep the setting with the lowest mean validation MAE (ties: lower variation across origins, then the production default).
2. Across families, choose the lowest tuned validation MAE.
3. The choice must beat the best simple baseline (naive / seasonal naive); otherwise the baseline is kept.
4. Score the holdout once, for reporting only.

Result: **Seasonal Ratio Model** with regressor=ridge, alpha=1.0 (validation MAE 5,195, holdout MAE 5,873).
It beats the best baseline (seasonal_naive, MAE 17,522) by 70%.

Checks on the choice:

- Head-to-head with the runner-up (prophet): lower MAE on 2 of 5 validation origins; average advantage 103 per month.
- Bootstrap of the validation origins (2,000 resamples, tuning repeated inside each). Share of resamples in which each family is chosen:

| Family | Chosen in |
| --- | ---: |
| Seasonal Ratio Model | 55% |
| Prophet | 39% |
| Exponential smoothing (ETS) | 3% |
| ARIMA | 2% |
| XGBoost (lag features) | 1% |
| Seasonal ARIMA (SARIMA) | 0% |
| Seasonal naive (same month last year) | 0% |
| Naive (last value) | 0% |

- The choice is not clear-cut (< 80% of resamples); treat the leading families as close and keep monitoring them.

## 6. Sensitivity analysis

Each tuned setting was changed **one parameter at a time** across its tested values while the others stayed fixed. The table shows the MAE range and run-time range that parameter produced. Spread = (max - min) / tuned MAE. Labels: stable < 10%, moderately sensitive < 30%, otherwise sensitive.

| Family | Parameter | MAE min | MAE max | Spread | Sec/fit min-max |
| --- | --- | ---: | ---: | ---: | --- |
| seasonal_ratio | `seasonal_ratio_alpha` | 5,195 | 5,504 | 6.0% | 0.002-0.003 |
| seasonal_ratio | `seasonal_ratio_regressor` | 5,195 | 5,233 | 0.7% | 0.003-0.004 |
| ets | `ets_seasonal` | 5,840 | 11,783 | 101.8% | 0.152-0.220 |
| ets | `ets_trend` | 5,840 | 5,840 | 0.0% | 0.120-0.152 |
| arima | `arima_d` | 11,047 | 19,064 | 72.6% | 0.024-0.040 |
| arima | `arima_p` | 11,047 | 17,975 | 62.7% | 0.025-0.048 |
| arima | `arima_q` | 11,047 | 14,960 | 35.4% | 0.025-0.053 |
| sarima | `sarima_seasonal_p` | 7,804 | 12,070 | 54.7% | 0.036-0.075 |
| sarima | `sarima_seasonal_q` | 7,804 | 9,819 | 25.8% | 0.075-0.118 |
| sarima | `arima_p` | 7,804 | 9,031 | 15.7% | 0.075-0.133 |
| sarima | `arima_q` | 7,804 | 8,325 | 6.7% | 0.021-0.075 |
| prophet | `prophet_changepoint_prior_scale` | 5,298 | 20,353 | 284.2% | 0.725-25.265 |
| prophet | `prophet_seasonality_mode` | 5,298 | 7,105 | 34.1% | 0.725-0.952 |
| prophet | `prophet_seasonality_prior_scale` | 5,298 | 5,346 | 0.9% | 0.529-0.725 |
| xgboost | `xgboost_max_depth` | 10,298 | 14,317 | 39.0% | 0.213-0.401 |
| xgboost | `xgboost_subsample` | 10,298 | 12,605 | 22.4% | 0.248-0.293 |
| xgboost | `xgboost_n_estimators` | 10,298 | 12,332 | 19.8% | 0.066-0.593 |
| xgboost | `xgboost_learning_rate` | 10,298 | 11,810 | 14.7% | 0.221-0.293 |

![One-at-a-time sensitivity](fig_sensitivity.png)

Spread of validation MAE over each family's whole grid:

| Family | Best | Median | Worst | Settings within 10% of best | Stability |
| --- | ---: | ---: | ---: | ---: | --- |
| Seasonal Ratio Model | 5,195 | 5,233 | 5,504 | 100% | stable |
| Prophet | 5,298 | 13,232 | 29,761 | 12% | sensitive |
| Exponential smoothing (ETS) | 5,840 | 8,693 | 11,783 | 33% | sensitive |
| Seasonal ARIMA (SARIMA) | 7,804 | 10,182 | 21,154 | 25% | sensitive |
| XGBoost (lag features) | 10,298 | 13,791 | 17,907 | 8% | sensitive |
| ARIMA | 11,047 | 17,107 | 20,364 | 4% | sensitive |
| Seasonal naive (same month last year) | 17,522 | 17,522 | 17,522 | 100% | no parameters |
| Naive (last value) | 19,064 | 19,064 | 19,064 | 100% | no parameters |

Ranking at other forecast horizons (tuned settings held fixed):

| Family | h=1 MAE (rank) | h=3 MAE (rank) | h=6 MAE (rank) |
| --- | ---: | ---: | ---: |
| Seasonal Ratio Model | 4,360 (1) | 5,195 (1) | 6,008 (2) |
| Prophet | 5,032 (3) | 5,298 (2) | 6,181 (3) |
| Exponential smoothing (ETS) | 5,001 (2) | 5,840 (3) | 5,903 (1) |
| Seasonal ARIMA (SARIMA) | 7,191 (4) | 7,804 (4) | 8,250 (4) |
| XGBoost (lag features) | 9,272 (5) | 10,298 (5) | 12,968 (5) |
| ARIMA | 12,834 (7) | 11,047 (6) | 30,215 (7) |
| Seasonal naive (same month last year) | 17,144 (8) | 17,522 (7) | 17,704 (6) |
| Naive (last value) | 11,420 (6) | 19,064 (8) | 30,215 (7) |

Validation origins per horizon: h=1: 7, h=3: 5, h=6: 2.

![Ranking at other horizons](fig_horizons.png)

### Stability conclusion

- Seasonal Ratio Model: stable. The largest one-at-a-time change in MAE was 6% (from `seasonal_ratio_alpha`).
- Across horizons 1, 3, 6 its rank was 1, 1, 2 - it is not first at every horizon, so the choice depends on the horizon.
- Exponential smoothing (ETS): sensitive (max 102%, `ets_seasonal`).
- ARIMA: sensitive (max 73%, `arima_d`).
- Seasonal ARIMA (SARIMA): sensitive (max 55%, `sarima_seasonal_p`).
- Prophet: sensitive (max 284%, `prophet_changepoint_prior_scale`).
- XGBoost (lag features): sensitive (max 39%, `xgboost_max_depth`).

## 7. Held-out time-period evaluation

Each model below was fitted on Jan 2024-Jul 2026 and asked to forecast Aug 2026-Oct 2026, months it never saw. Positive error = over-forecast.

| Model | Month | Actual | Forecast | Error | Error % |
| --- | --- | ---: | ---: | ---: | ---: |
| Seasonal Ratio Model (tuned) | 2026-08 | 72,987 | 74,067 | +1,080 | +1.5% |
| Seasonal Ratio Model (tuned) | 2026-09 | 75,584 | 81,023 | +5,439 | +7.2% |
| Seasonal Ratio Model (tuned) | 2026-10 | 99,258 | 110,358 | +11,100 | +11.2% |
| Seasonal Ratio Model (default / deployed) | 2026-08 | 72,987 | 74,069 | +1,082 | +1.5% |
| Seasonal Ratio Model (default / deployed) | 2026-09 | 75,584 | 81,025 | +5,441 | +7.2% |
| Seasonal Ratio Model (default / deployed) | 2026-10 | 99,258 | 110,361 | +11,103 | +11.2% |
| Seasonal naive (baseline) | 2026-08 | 72,987 | 63,506 | -9,481 | -13.0% |
| Seasonal naive (baseline) | 2026-09 | 75,584 | 69,470 | -6,114 | -8.1% |
| Seasonal naive (baseline) | 2026-10 | 99,258 | 94,622 | -4,636 | -4.7% |

- Seasonal Ratio Model (tuned): MAE 5,873; over-forecast in 3 of 3 months; total bias +7.1%.
- Seasonal Ratio Model (default / deployed): MAE 5,875; over-forecast in 3 of 3 months; total bias +7.1%.
- Seasonal naive (baseline): MAE 6,744; over-forecast in 0 of 3 months; total bias -8.2%.

![Held-out months](fig_holdout.png)

## 8. Error analysis by borough and service (agency)

The same held-out months, scored separately for every borough, agency (each agency is one service / complaint type) and agency x borough cell. Each group uses the settings chosen citywide (not re-tuned per group); the seasonal-naive baseline is shown for comparison. Bias = total over(+)/under(-) forecast as a share of actual requests.

**Borough**

| Group | Avg actual / month | Selected MAE | sMAPE | Bias | Deployed MAE | Baseline MAE | Beats baseline |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| BROOKLYN | 30,387 | 1,397 | 4.5% | +3.1% | 1,398 | 3,732 | yes |
| MANHATTAN | 11,908 | 520 | 5.0% | -1.7% | 449 | 1,289 | yes |
| STATEN ISLAND | 3,164 | 298 | 8.9% | +9.4% | 298 | 235 | **no** |
| BRONX | 13,108 | 1,899 | 10.9% | +14.5% | 1,904 | 1,219 | **no** |
| QUEENS | 23,995 | 3,255 | 12.6% | +13.6% | 3,285 | 1,307 | **no** |
| UNSPECIFIED | 48 | 26 | 71.1% | -53.1% | 26 | 37 | yes |

**Agency (service)**

| Group | Avg actual / month | Selected MAE | sMAPE | Bias | Deployed MAE | Baseline MAE | Beats baseline |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| DSNY | 3,414 | 247 | 6.3% | +7.2% | 229 | 297 | yes |
| NYPD | 54,733 | 4,065 | 7.2% | +5.0% | 4,078 | 4,548 | yes |
| DOT | 8,355 | 834 | 10.3% | -10.0% | 796 | 3,078 | yes |
| HPD | 11,666 | 3,987 | 18.2% | +29.4% | 3,989 | 2,475 | **no** |
| DPR | 4,441 | 1,766 | 42.1% | -2.5% | 1,763 | 2,068 | yes |

**Agency x borough cells:** 28 evaluated; the selected model beats the baseline in 15 (54%). Median sMAPE 16.8%. Five worst by sMAPE:

| Cell | Avg actual / month | Selected MAE | sMAPE | Bias | Baseline MAE |
| --- | ---: | ---: | ---: | ---: | ---: |
| UNSPECIFIED · DPR | 36 | 32 | 152.6% | -88.9% | 34 |
| UNSPECIFIED · NYPD | 2 | 2 | 123.4% | -65.3% | 1 |
| UNSPECIFIED · DOT | 10 | 7 | 64.1% | +29.3% | 4 |
| QUEENS · DPR | 1,671 | 848 | 50.7% | -1.6% | 880 |
| BRONX · DPR | 354 | 144 | 45.6% | -21.0% | 173 |

Not evaluated: UNSPECIFIED · HPD (no recent data).

![Held-out error by group](fig_group_errors.png)

The figure leaves out groups averaging under 100 requests a month; they are in the tables above.

## 9. Limitations

- Short history: 34 months, i.e. under three full yearly cycles. Seasonal patterns are estimated from very few repeats.
- Validation origins overlap (one month apart, 3-month horizon), so their errors are correlated; the bootstrap treats them as independent and therefore overstates certainty somewhat.
- The holdout is only 3 months; one unusual month moves it a lot.
- Grids are small and were chosen around library/production defaults. A model that looks weak here might do better with settings outside these ranges.
- Tuned validation MAE is optimistic because the best of many settings is kept; the holdout and bootstrap columns are the fairer comparison.
- Run times are single-machine wall-clock measurements and are indicative only.
- Only point accuracy (MAE) drives the choice; interval quality is not compared.
- Group errors use the citywide-chosen settings; a group-specific model could do better. Small groups have few requests, so their percentage errors swing widely.

## Files

- `model_evaluation_table.csv` - data split, model, hyperparameters, MAE, run time, selection reason.
- `holdout_by_month.csv` - held-out forecasts vs actuals.
- `holdout_error_by_group.csv` - held-out error by borough, agency and cell.
- `fig_*.png` - figures embedded above.
- `tuning_results.csv` - every setting, per-origin MAE, run time.
- `family_summary.csv` - default vs tuned, holdout, stability, bootstrap share.
- `sensitivity_one_at_a_time.csv` - one-at-a-time slices.
- `horizon_sensitivity.csv` - ranking at other horizons.
- `study_results.json` - headline results.
