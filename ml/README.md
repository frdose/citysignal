# CitySignal forecasting

The forecasting workflow is separate from the data-ingestion and preprocessing
pipeline. It reuses the configured prepared dataset and does not rewrite it.
Run it from the project root:

```powershell
python .\run_citysignal_forecasting_pipepline.py
python .\run_citysignal_forecasting_pipepline.py --request "Forecast monthly service requests and compare suitable methods."
python .\run_citysignal_forecasting_pipepline.py --target-column service_requests --filter agency=HPD --filter "complaint_type=HEAT/HOT WATER" --filter borough_analysis=BRONX --horizon 3
python .\run_citysignal_forecasting_pipepline.py --target-column avg_resolution_hours --filter agency=HPD --filter "complaint_type=HEAT/HOT WATER" --filter borough_analysis=BRONX --horizon 3
```

The standalone runner creates a Python 3.13 environment and installs
`ml/requirements-forecasting.txt` when needed. It fingerprints the requirements
file and checks that all model and runtime libraries import successfully before
skipping installation; it reinstalls requirements if a library is missing or
broken. On Windows, the environment is placed under the user's local app-data
folder so Prophet's deeply nested files do not exceed the path-length limit.
The agent runs locally through [Ollama](https://ollama.com); no API key is
needed. Install Ollama, then pull the default model once:

```powershell
ollama pull qwen3:8b
```

Settings (environment variables or the project-root `.env` file):

| Variable | Default |
| --- | --- |
| `CITYSIGNAL_OLLAMA_URL` | `http://localhost:11434` |
| `CITYSIGNAL_OLLAMA_MODEL` | `qwen3:8b` |
| `CITYSIGNAL_OLLAMA_REQUEST_TIMEOUT_SECONDS` | `600` (per response) |
| `CITYSIGNAL_OLLAMA_MAX_LOOP_SECONDS` | `10800` (whole tool loop; 180 minutes) |
| `CITYSIGNAL_OLLAMA_NUM_CTX` | `16384` (context window) |
| `CITYSIGNAL_OLLAMA_THINK` | `false` (Qwen3 thinking mode) |
| `CITYSIGNAL_OLLAMA_NUM_GPU` | unset (Ollama decides); `0` runs on CPU only |

`--ollama-url` and `--ollama-model` override the first two on the command line.
The model uses Ollama's `/api/chat` tool-calling loop; it is not given direct
Python or filesystem access.
Model responses are streamed to the terminal as short manager-facing updates;
the agent is prompted to explain its next action and what measured results mean.
Tool requests and actual validation metrics/errors are also summarized as they
arrive. If the model has not sent any visible update, a waiting heartbeat is
printed every 15 seconds. These are status explanations, not hidden chain-of-thought.
Progress is recorded in `ml/ml_outputs/experiments/<run-id>/agent_progress.jsonl`.
Each response has a hard total deadline; HTTP 429/503 (Ollama busy) is retried up
to three times with backoff. If the model completes a response without calling a
tool, the agent requests a corrective tool-driven response up to two times, then
stops with the response text for diagnosis. Tool calls that Qwen emits as
`<tool_call>` text instead of native calls are parsed, and malformed or batched
`finish` calls are returned to the model as tool errors so it can correct them.
Generated candidates are stored under the model name `llm_generated`; artifacts
saved under the earlier name `gemini_generated` still load.
Data loading, each candidate and validation window, final holdout evaluation,
and artifact saving also report progress in the terminal.

## Agent workflow

For every run, the trusted service loads the prepared time series once, and
the Ollama model can call tools to inspect its schema/profile, compare configured
benchmarks, run a new generated forecasting algorithm, re-evaluate an existing
candidate, and finish with a candidate and deployment decision. The model receives
the actual validation metrics or execution errors from each tool call and can
revise its code or try another method before finishing. The loop is limited to
14 tool calls and six generated experiments per run.

Generated algorithms define
`forecast(series, horizon, seasonal_period)`. The workflow validates their
Python AST and runs each evaluation in a separate worker process with time,
CPU, memory, and a two-process limit. Generated code may import approved
numerical APIs from NumPy, selected scikit-learn estimators and preprocessors,
selected statsmodels models, and XGBoost. Imports, attributes, syntax, and model
methods are allowlisted; filesystem, network, and system APIs are not exposed.
The worker runs under the current Windows user identity with Job Object resource
limits; this is not a strong operating-system security boundary or a general
purpose sandbox. Do not use it to run arbitrary user-supplied code.

## Data and validation

The default input reuses the prepared monthly aggregate configured in
`ml/forecast_config.json`. Configuration controls the source, date/target
columns, filters, aggregation, frequency, horizon, validation windows, eligible
benchmark models, quality threshold, promotion margin, and monitoring interval.
Missing periods, invalid dates, missing targets, and configured domain
violations are reported rather than silently imputed.

Incomplete months: the current month is always left out. A finished month whose
data was pulled only part-way is also left out of training, the holdout test and
scoring, with a warning and an `excluded_incomplete_period` entry in the run's
`data_quality`. It is detected when the monthly-aggregate refresh's coverage file
(`service_requests_monthly_aggregate.coverage.json`, written on every refresh
and ignored once the aggregate changes) shows the source data stopping before
month end, or when a count month falls below `incomplete_period_ratio` (default
0.2) of the median of the six months before it. On 2 Nov 2026 October held only
104 citywide and 12 DOT requests, which made Prophet's holdout look like a
72.5% miss and scored the DOT October forecast against 12. Multi-level runs
decide this once on the citywide series and end every group there.

Performance deterioration: each run scores earlier forecasts against newly
loaded actuals and averages the latest `rolling_performance_window` (6) scored
forecasts per horizon. A forecast already scored is re-scored when its month is
later reloaded with a different value, and the affected performance checks are
rebuilt (`rescored` in `forecast_monitoring`). When the rolling MAE exceeds the
alert limit for `deterioration_consecutive_windows` (3) checks in a row, the run
raises a deterioration alert and retraining signal.

The alert limit is set per scope, because each scope has its own registry and
scale: `max_rolling_mae_multiple` (2.0) × the scope's active model holdout MAE.
That gives about 3,316 for DOT (holdout 1,658, Jul–Sep 2026) and about 11,751
for citywide (holdout 5,875, Aug–Oct 2026). A fixed `max_rolling_mae` overrides
this for every scope run with the config, so leave it `null` unless one fixed
number is really wanted. The applied limit and its basis are saved as
`max_rolling_mae` / `max_rolling_mae_basis` in each run's `forecast_monitoring`.

The ML Monitoring page has a **Forecast scope** selector (citywide request volume
by default). Model selection, forecasting and model health show only that scope's
runs and registry, so a DOT or backlog run no longer replaces the citywide view.
Multi-level forecasts and trend/anomaly scans cover all groups and are not scoped.

Override a numeric target and group from the command line with `--target-column`
and repeat `--filter COLUMN=VALUE` for each dimension. For example, the first
command above selects HPD / HEAT-HOT WATER / BRONX service-request counts for
the next three months. Filtered count targets ending in `_requests` use zero for
months in which that group has no records; missing periods for averages and
rates remain errors. Count targets default to `sum`; `avg_resolution_hours`
defaults to a weighted mean using `valid_resolution_time_requests`, and
percentage rates default to a weighted mean using `service_requests`. Other
numeric targets require an explicit aggregation:

```powershell
python .\run_citysignal_forecasting_pipepline.py --target-column CUSTOM_MEASURE --aggregation weighted_mean --weight-column service_requests --filter agency=HPD
```

The agent always evaluates naive, ETS, ARIMA, SARIMA, Prophet, and XGBoost
(plus seasonal-naive) on identical chronological rolling-origin windows, with
mean and standard deviation reported across windows. A generated challenger
must beat the strongest evaluated baseline, and `finish` only accepts the
candidate with the lowest validation error across all built-in and generated
candidates (within `max_validation_mae`).

Outcome targets that depend on requests being closed (`avg_resolution_hours`,
`closure_rate_pct`, `closed_date_rate_pct`, and the closed/valid-resolution
counts) leave out the latest `exclude_recent_periods` months (default 2), because
requests still open make those months look artificially good. Set the key in the
config to override it. Group-months with zero weight are skipped in weighted means.
The final `test_horizon` is not exposed to the LLM agent or used to select a
candidate; the selected/deployed model is evaluated on that untouched period only
after the agent finishes. Deterministic checks enforce valid metrics, the naive
benchmark, configured quality limits, and the incumbent promotion margin. The agent's
deployment choice cannot override these gates. A different implementation is
compared against the current incumbent on those same windows before promotion,
including the saved source for generated incumbents; version checks prevent a
stale comparison from replacing a model promoted during the run.

Unavailable or ineligible models are reported in the agent results. The agent can
also generate a different method within the constrained Python contract. The
base forecasting requirements install Prophet so it is included in routine
comparisons.

## Outputs and lifecycle

All new generated code, inspection and experiment logs, run results, forecasts,
registry data, and promoted model artifacts are written under `ml/ml_outputs/`
(relative to the project root):

- `ml/ml_outputs/generated/` — generated Python code by run and experiment.
- `ml/ml_outputs/experiments/` — inspected data profile and validation results.
- `ml/ml_outputs/artifacts/runs/` — run JSON, comparison, historical values, and
  forecast CSV files.
- `ml/ml_outputs/artifacts/models/` — versioned promoted model artifacts.
- `ml/ml_outputs/artifacts/forecast_registry.sqlite3` — default-target run
  history, model versions, forecast scoring, monitoring state, and rollback
  events.
- `ml/ml_outputs/artifacts/registries/<scope-id>/forecast_registry.sqlite3` —
  independent run history and active model lifecycle for each non-default
  target, group, aggregation, and frequency.

Existing generated scripts inside `ml/ml_outputs/generated/` may be evaluated
as read-only candidates; new scripts are written there as well.

The registry supports incumbent/challenger promotion, performance monitoring,
and rollback. Use:

```powershell
python .\run_citysignal_forecasting_pipepline.py --status
python .\run_citysignal_forecasting_pipepline.py --rollback VERSION_ID
python .\run_citysignal_forecasting_pipepline.py --horizon 6
python .\run_citysignal_forecasting_pipepline.py --forecast-only
python .\run_citysignal_forecasting_pipepline.py --forecast-only --horizon 6
python .\run_citysignal_forecasting_pipepline.py --forecast-only --target-column service_requests --filter agency=HPD --filter "complaint_type=HEAT/HOT WATER" --filter borough_analysis=BRONX
python .\run_citysignal_best_model_forecast.py --horizon 6
python .\run_citysignal_forecasting_pipepline.py --serve
```

Scheduled monitoring runs while the `--serve` process remains active.
Run a regular agent forecast once to select and save a winner. Later,
`--forecast-only` refits that saved active winner on the latest available data,
creates a fresh forecast and chart, and records the run without calling the LLM agent
or repeating model selection. It fails clearly if no winner has been saved yet.
You can run it through the dedicated `run_citysignal_best_model_forecast.py`
entry point shown above, which automatically enables forecast-only mode. It
accepts `--horizon` and the same target/group/aggregation options.
For a non-default target/group, pass the same `--target-column`, `--filter`,
`--aggregation`, and `--weight-column` arguments to `--status`, `--rollback`,
and `--serve` so those commands address that group's independent model registry.

Each successful run also saves `forecast_chart.png` (history, forecast, and a
95% range) and `manager_summary.txt` (selected model, trend, each month's
forecast with its plausible range, holdout and rolling-validation accuracy, and
cautions) in that run's directory under `ml/ml_outputs/artifacts/runs/`. The
terminal prints the summary as well. ARIMA, SARIMA, and Prophet supply their own
intervals; for every other model, including generated ones, the range is built
from that model's own relative errors on the validation windows
(`interval_method = validation_errors` in `forecasts.csv`). With only a few
validation windows that range is approximate. Models saved before this feature
have no stored errors, so their forecast-only runs report no range until the
agent run is repeated.

New output folders are named `<date>_<time>_<kind>_<target>_<group>_<id>`, for
example `2026-10-23_180558_agent_service_requests_DOT_6e957d`; generated code is
saved as `attempt_NN_<experiment-name>.py`.

## Model study: tuning, sensitivity and selection evidence

```powershell
python .\run_citysignal_model_study.py
python .\run_citysignal_model_study.py --quick
python .\run_citysignal_model_study.py --families seasonal_ratio xgboost prophet
python .\run_citysignal_model_study.py --filter agency=DOT
```

Picking the lowest-MAE model from one ranking only shows it is the best of the
candidates tested in that setting. The study adds the evidence a reviewer needs
before trusting that choice. It does not change saved models, registries or the
agent; output goes to `ml/ml_outputs/studies/<date>_<time>_model-study_<scope>/`.

- **Candidates**: naive, seasonal naive, Seasonal Ratio Model, ETS, ARIMA,
  SARIMA, Prophet and XGBoost. `seasonal_ratio` is a built-in, tunable version of
  the deployed LLM-generated model (same month last year x a year-over-year ratio
  predicted by Ridge/Lasso/ElasticNet); at ElasticNet alpha 0.01, l1_ratio 0.5 it
  gives the same forecasts as `seasonal_ratio_trend_elasticnet_tuned`.
- **Hyperparameter tuning**: each family is run over a small, defined grid
  (`FULL_GRIDS` in `ml/model_study.py`; `--quick` uses `QUICK_GRIDS`). The
  production default is always included, so default vs tuned MAE is reported.
  New optional config keys expose settings that were previously fixed:
  `ets_trend`, `ets_damped_trend`, `ets_seasonal`, `arima_d`,
  `prophet_changepoint_prior_scale`, `prophet_seasonality_prior_scale`,
  `prophet_seasonality_mode`, `xgboost_subsample` and the `seasonal_ratio_*`
  keys. Without them the pipeline behaves exactly as before.
- **Validation**: the last `test_horizon` months are an untouched holdout. On the
  rest, rolling origins one month apart (expanding window) replace the
  pipeline's two windows, so every setting is scored on more forecast months.
- **Selection rule**: best setting per family by mean validation MAE, then best
  family; it must beat naive / seasonal naive. The holdout is scored once, after
  the choice, for default and tuned settings.
- **How firm the choice is**: head-to-head wins against the runner-up per origin,
  and a bootstrap of the validation origins (tuning repeated inside each
  resample) giving how often each family would be chosen. Below 80% the report
  says the lead is not clear-cut.
- **Sensitivity analysis**: one parameter at a time around each tuned setting
  (MAE and seconds per fit), the MAE spread over each whole grid, and the ranking
  at horizons 1, 3 and 6. Each family is labelled stable (<10% MAE swing),
  moderately sensitive (<30%) or sensitive.
- **Model evaluation table** (`model_evaluation_table.csv`, report section 3):
  data split, model, tuned hyperparameters, validation and holdout MAE, run time
  and a selection reason on every row.
- **Held-out evaluation**: month-by-month forecast vs actual for the selected
  model (tuned and deployed settings) and the seasonal-naive baseline
  (`holdout_by_month.csv`).
- **Error analysis by group**: the same held-out months scored for every
  borough, agency (one service each) and agency x borough cell, with MAE, sMAPE,
  bias and whether the model beats the baseline (`holdout_error_by_group.csv`).
  Uses the citywide-chosen settings; skip with `--no-groups`. Runs only for an
  unfiltered (citywide) study.
- **Figures**: `fig_mae_by_model.png`, `fig_sensitivity.png`, `fig_horizons.png`,
  `fig_holdout.png`, `fig_group_errors.png`, embedded in the report.
- **Report**: `study_report.md` lists the evaluation data, candidates and grids,
  default vs tuned MAE, the selection rule, the stability conclusion and the
  limitations, with a plain-English summary. CSVs hold every setting's results.
  A full run takes about 25-30 minutes on CPU (Prophet is most of it).

## Multi-level forecasts

```powershell
python .\run_citysignal_multilevel_forecast.py
python .\run_citysignal_multilevel_forecast.py --dimensions borough_analysis agency --horizon 3
```

This forecasts citywide, each borough, each agency, and each agency x borough
cell. Every group uses the engine's automatic selection (lowest rolling-validation
error with the naive check and final holdout), not the LLM agent, so all groups
finish in minutes; saved models and registries are not changed. For additive
targets the subgroup forecasts are reconciled: boroughs and agencies are scaled
to the citywide total, and agency x borough cells are fitted to both totals by
iterative proportional fitting. `multilevel_forecasts.csv` keeps each group's own
`prediction` and the `reconciled_prediction`; `reconciliation_check.csv` shows
that every level adds up. In this dataset each agency has exactly one complaint
type, so a separate complaint-type level would repeat the agency level.

## Trend and anomaly detection (separate agent)

```powershell
python .\run_citysignal_trend_anomaly_detection.py
python .\run_citysignal_trend_anomaly_detection.py --no-agent
python .\run_citysignal_trend_anomaly_detection.py --analysis trend --metrics resolution_time resolution_satisfaction
```

A separate process from forecasting with two independent modules:

- `ml/trend_detection.py` — persistent changes over several months.
- `ml/anomaly_detection.py` — a single unusual latest month after normal months.

Both use `ml/monitoring_metrics.py` for data loading and baselines, so they
compare each metric with the same baseline. Each metric has its own method and
thresholds (all listed in `RULES` in each module and saved in `findings.json`):

| Metric | Method | Trend findings | Anomaly findings |
| --- | --- | --- | --- |
| Request volume (Essential) | Same month last year x normal growth; robust z-score | sustained increase / decrease (3 months, >=10%), emerging (2 months) | one-month spike / drop (z >= 3 after normal months) |
| Resolution time (High) | Same seasonal method on average hours, wider noise floor; newest 2 months excluded as immature | worsening delay (3 months, >=15%), emerging delay | unusually long (z >= 3, >=25% over expectation) |
| Resolution satisfaction (High) | Satisfied share vs 12-month baseline; standard error from each month's response count; latest month excluded | sustained decline (3 months, >=5 points), gradual decline (last 6 months vs same 6 a year earlier, >=3 points) | unexpected drop (z <= -3 and >=10 points) |
| Customer satisfaction (High) | Citywide monthly average score; standard error from the spread of individual scores and the month's responses | gradual deterioration / improvement (last 6 vs previous 6 assessable months, >=0.10 points) | sudden drop / rise (z >= 3 and >=0.20 points) |

Satisfaction results come only from residents who completed a survey. Months
with fewer than 30 responses are not judged, response counts are reported next
to every score (and as bars on the charts), and a latest month whose responses
are under half or over double the usual count carries a caution that the change
may reflect who responded. Customer satisfaction is analysed as monthly
citywide averages, not individual customers; that survey currently ends in
December 2025. Satisfaction is seasonal, so gradual changes are compared with
the same months a year earlier.

The same local Qwen model as the forecasting agent (`CITYSIGNAL_OLLAMA_*`
settings, `--ollama-url`, `--ollama-model`) calls `scan_trends` and
`scan_anomalies`, inspects up to three flagged groups month by month, records
explanations for at most six of the most important findings with `add_finding`
(one short call each, so every response stays quick on a CPU; related groups may
share one), and ends with a short overall summary in `finish`. Every flagged group is listed in the
report from the scans regardless of what the model writes, so completeness does
not depend on the LLM; `finish` rejects unknown or non-flagged groups, and all
reported numbers come from the scans. `--no-agent` produces the deterministic report only. Output goes
to `ml/ml_outputs/trends_anomalies/<date>_<time>_trends-anomalies_<analyses>_<id>/`:
`summary.txt` (separate trend and anomaly sections), `findings.json`,
`trend_scan.csv` / `anomaly_scan.csv` (every group), and charts.

## Backlog (open workload)

```powershell
python .\ingestion\build_service_requests_backlog_aggregate.py
python .\run_citysignal_forecasting_pipepline.py --config .\ml\forecast_config_backlog.json
```

The builder reconstructs month-end open backlog per agency / complaint type /
borough from the raw 2024-2026 extract, refreshed with newer statuses from the
current-state table, and writes `processed/service_requests/service_requests_backlog_monthly.csv`
(`opened_requests`, `closed_requests`, `open_backlog_month_end`). Requests
created before 2024 are not in the extract, so early-2024 backlog is understated.
