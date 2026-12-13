"""Read-only access to persisted CitySignal ML outputs for the ML Monitoring stage.

Only the most recent output of each kind is used:

- latest model-selection run (agent run with a model comparison)
- latest forecast (selection or forecast-only refresh, whichever is newer)
- latest multi-level forecast run
- latest trend / anomaly detection run
- the forecast registry that holds the latest forecast run

Nothing here trains models or writes to the ML outputs; every number shown in
the dashboard comes from these files.
"""

from __future__ import annotations

import ast
import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


ML_OUTPUTS_DIR = Path(os.getenv(
    "CITYSIGNAL_ML_OUTPUTS",
    Path(__file__).resolve().parents[1] / "ml" / "ml_outputs"
))

MODEL_LABELS = {
    "naive": "Naive (last month repeated)",
    "seasonal_naive": "Seasonal naive (same month last year)",
    "ets": "ETS (exponential smoothing)",
    "arima": "ARIMA",
    "sarima": "SARIMA (seasonal ARIMA)",
    "prophet": "Prophet",
    "xgboost": "XGBoost",
    "llm_generated": "LLM-generated model",
}

# Presentation threshold for calling a projected change rising / falling.
TREND_DIRECTION_PCT = 5.0

# Mirrors ml.forecast_engine.detect_possible_level_shift.
LEVEL_SHIFT_THRESHOLD = 3.0

_RUN_ID_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{6})_")
_LOCAL_TZ = datetime.now().astimezone().tzinfo


def model_label(name: Any) -> str:
    if not isinstance(name, str) or not name:
        return "—"
    return MODEL_LABELS.get(name, name.replace("_", " ").title())


# Library estimators a generated algorithm may use (most specific first).
_LIBRARY_METHODS = (
    ("ExponentialSmoothing", "Holt-Winters exponential smoothing"),
    ("ETSModel", "ETS (exponential smoothing)"),
    ("SARIMAX", "SARIMAX"),
    ("ARIMA", "ARIMA"),
    ("XGBRegressor", "XGBoost regression"),
    ("GradientBoostingRegressor", "Gradient boosting regression"),
    ("RandomForestRegressor", "Random forest regression"),
    ("ElasticNet", "Elastic net regression"),
    ("Lasso", "Lasso regression"),
    ("Ridge", "Ridge regression"),
    ("LinearRegression", "Linear regression"),
)


def describe_generated(source: str | None) -> dict[str, Any] | None:
    """Name the method implemented by an LLM-generated forecast() from its saved source.

    Only what is visible in the code is reported: library estimators it calls,
    or the seasonal growth-ratio pattern, plus its numeric settings.
    """
    if not source:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    identifiers = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    identifiers |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    parameters = {
        node.targets[0].id: node.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant) and isinstance(node.value.value, (int, float))
        and not isinstance(node.value.value, bool) and node.value.value not in (0, 0.0)
    }

    libraries = [label for name, label in _LIBRARY_METHODS if name in identifiers]
    if libraries:
        return {"name": " + ".join(dict.fromkeys(libraries)), "summary": None, "parameters": parameters}

    def lagged_subscript(node: ast.AST) -> bool:
        return (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.BinOp)
                and isinstance(node.slice.op, ast.Sub))

    seasonal_ratio = any(
        isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
        and isinstance(node.left, ast.Subscript) and lagged_subscript(node.right)
        for node in ast.walk(tree)
    )
    decaying = any(isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) for node in ast.walk(tree))
    if seasonal_ratio:
        lag = parameters.get("sp") or parameters.get("seasonal_period") or 12
        decay = next((v for k, v in parameters.items() if "decay" in k.lower()), None)
        summary = (f"Takes the value from {lag} months earlier and scales it by the average "
                   "year-over-year growth ratio")
        summary += (f", weighting recent months more (each older month counts {decay:g}× the next)."
                    if decaying and decay else ".")
        name = "Weighted year-over-year growth (seasonal)" if decaying else "Year-over-year growth (seasonal)"
        return {"name": name, "summary": summary, "parameters": parameters}
    return {"name": "Custom forecasting algorithm", "summary": None, "parameters": parameters}


def active_model_name(registry: dict[str, Any] | None) -> str:
    """Readable name of the registry's active model, using its saved code when generated."""
    active = (registry or {}).get("active")
    if not active:
        return "—"
    method = active.get("method")
    return method["name"] if method else model_label(active.get("model_name"))


def version_model_name(model: str | None, version_id: str | None, registry: dict[str, Any] | None) -> str:
    """Readable name for the model behind a run, via its registry version when known."""
    version = next(
        (v for v in (registry or {}).get("versions", []) if v["version_id"] == version_id), None
    )
    if version and version.get("method"):
        return version["method"]["name"]
    return model_label(model)


# ------------------------------------------------------------
# File helpers
# ------------------------------------------------------------

def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _read_csv(path: Path) -> pd.DataFrame | None:
    if not path.is_file():
        return None
    try:
        return pd.read_csv(path)
    except (OSError, ValueError):
        return None


def parse_list(value: Any) -> list:
    """CSV cells such as "[1.2, None, -0.4]" written from Python lists."""
    if isinstance(value, list):
        return value
    if not isinstance(value, str) or not value.startswith("["):
        return []
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return []
    return parsed if isinstance(parsed, list) else []


def _output_time(run_id: str, results: dict[str, Any], path: Path) -> pd.Timestamp:
    created = pd.to_datetime(results.get("created_at_utc"), utc=True, errors="coerce")
    if pd.notna(created):
        return created
    match = _RUN_ID_TIME.match(run_id)
    if match:
        # Folder names use the producing machine's local time.
        stamp = pd.to_datetime(match[1] + match[2], format="%Y-%m-%d%H%M%S", errors="coerce")
        if pd.notna(stamp):
            return stamp.tz_localize(_LOCAL_TZ).tz_convert("UTC")
    return pd.Timestamp(path.stat().st_mtime, unit="s", tz="UTC")


def scope_label(configuration: dict[str, Any] | None) -> str:
    configuration = configuration or {}
    target = str(configuration.get("target_column") or "service_requests").replace("_", " ")
    filters = configuration.get("filters") or {}
    group = ", ".join(
        f"{str(k).replace('_analysis', '').replace('_', ' ')} {v}"
        for k, v in filters.items()
    )
    return f"{target.capitalize()} · {group or 'citywide'}"


# ------------------------------------------------------------
# Run catalogue
# ------------------------------------------------------------

def _run_kind(results: dict[str, Any]) -> str | None:
    if "model_selection" in results and "groups" in results:
        return "multilevel"
    if results.get("forecast_only"):
        return "forecast_only"
    if "models" in results or "comparison" in results:
        return "selection"
    return None


def list_runs(root: Path = ML_OUTPUTS_DIR) -> list[dict[str, Any]]:
    runs = []
    runs_dir = root / "artifacts" / "runs"
    if not runs_dir.is_dir():
        return runs
    for run_dir in runs_dir.iterdir():
        results = _read_json(run_dir / "results.json")
        if results is None:
            continue
        kind = _run_kind(results)
        if kind is None:
            continue
        run_id = str(results.get("run_id") or run_dir.name)
        runs.append({
            "run_id": run_id,
            "kind": kind,
            "time": _output_time(run_id, results, run_dir / "results.json"),
            "dir": run_dir,
            "results": results,
        })
    return sorted(runs, key=lambda run: run["time"])


def latest_run(runs: list[dict[str, Any]], *kinds: str) -> dict[str, Any] | None:
    matching = [run for run in runs if run["kind"] in kinds]
    return matching[-1] if matching else None


# A forecast scope is one target/group configuration; each has its own registry,
# so a DOT or backlog run must never stand in for the citywide forecast.
SCOPE_FIELDS = ("data_file", "target_column", "filters", "aggregation", "weight_column", "frequency")
DEFAULT_SCOPE = {"target_column": "service_requests", "filters": {}}


def scope_key(configuration: dict[str, Any] | None) -> str:
    configuration = configuration or {}
    return json.dumps({field: configuration.get(field) for field in SCOPE_FIELDS},
                      sort_keys=True, default=str)


def list_scopes(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Forecast scopes with a selection or forecast-only run, citywide volume first."""
    scopes: dict[str, dict[str, Any]] = {}
    for run in runs:
        if run["kind"] not in ("selection", "forecast_only"):
            continue
        configuration = run["results"].get("configuration") or {}
        key = scope_key(configuration)
        scopes[key] = {"key": key, "label": scope_label(configuration),
                       "configuration": configuration, "latest": run["time"]}
    def is_default(scope: dict[str, Any]) -> bool:
        configuration = scope["configuration"]
        return all((configuration.get(k) or ({} if k == "filters" else None)) == v
                   for k, v in DEFAULT_SCOPE.items())
    return sorted(scopes.values(), key=lambda s: (not is_default(s), s["label"]))


# ------------------------------------------------------------
# Model selection
# ------------------------------------------------------------

def _generated_label(arguments: dict[str, Any]) -> tuple[str, str]:
    """(readable name, source run) for a generated candidate."""
    if arguments.get("name"):
        return str(arguments["name"]).replace("_", " "), "this run"
    candidate = str(arguments.get("candidate_id") or "")
    parts = candidate.split(":")
    if len(parts) >= 3:
        name = re.sub(r"^attempt_\d+_?", "", parts[-1].removesuffix(".py")).replace("_", " ")
        number = re.match(r"^attempt_(\d+)", parts[-1])
        if not name and number:
            name = f"attempt {int(number[1])}"
        return name or parts[-1], parts[1]
    return candidate or "unnamed", "unknown"


def _metric(validation: dict[str, Any], key: str, stat: str = "mean") -> float | None:
    value = (validation.get(key) or {}).get(stat) if isinstance(validation.get(key), dict) else None
    return float(value) if value is not None else None


def candidate_table(results: dict[str, Any], experiments_dir: Path | None = None) -> pd.DataFrame:
    """One row per candidate evaluated in a model-selection run."""

    decisions = results.get("agent_decisions") or {}
    experiments = decisions.get("experiments") or {}
    selected_exp = decisions.get("selected_experiment_id")
    selected_model = results.get("selected_model")
    if not selected_exp and selected_model:
        selected_exp = f"builtin:{selected_model}"

    labels: dict[str, tuple[str, str]] = {}
    failures: list[dict[str, Any]] = []
    for call in decisions.get("tool_trace") or []:
        if call.get("name") not in ("run_experiment", "evaluate_existing_candidate"):
            continue
        outcome = call.get("result") or {}
        label = _generated_label(call.get("arguments") or {})
        if outcome.get("experiment_id"):
            labels[outcome["experiment_id"]] = label
        elif outcome.get("error"):
            failures.append({"label": label, "error": outcome["error"]})

    rows: list[dict[str, Any]] = []

    default_windows = int(results.get("validation_windows") or 0)
    generated_type = f"LLM-generated ({decisions['model']})" if decisions.get("model") else "LLM-generated"

    def add(candidate_id, model_name, info, kind, label, source):
        status = str(info.get("status") or "")
        validation = info.get("validation") or {}
        if status != "evaluated":
            outcome = "Failed"
        elif candidate_id == selected_exp:
            outcome = "Selected"
        else:
            outcome = "Rejected"
        rows.append({
            "candidate_id": candidate_id,
            "model": model_name,
            "candidate": label,
            "type": kind,
            "source": source,
            "status": outcome,
            "engine_status": status or "unknown",
            "validation_mae": _metric(validation, "mae"),
            "validation_mae_std": _metric(validation, "mae", "std"),
            "validation_rmse": _metric(validation, "rmse"),
            "validation_smape": _metric(validation, "smape"),
            "windows": len(info.get("windows") or []) or (default_windows if status == "evaluated" else 0),
            "error": info.get("error"),
        })

    builtin_models: dict[str, Any] = {}
    for exp_id, experiment in experiments.items():
        if exp_id.startswith("builtin:"):
            for name, info in (experiment.get("models") or {}).items():
                builtin_models.setdefault(name, info)
    if not experiments:
        builtin_models = {
            name: info for name, info in (results.get("models") or {}).items()
            if not name.endswith("_generated")
        }
    for name, info in builtin_models.items():
        add(f"builtin:{name}", name, info, "Built-in", model_label(name), "configured benchmark")

    for exp_id, experiment in experiments.items():
        if not exp_id.startswith("generated:"):
            continue
        models = experiment.get("models") or {}
        name = next((m for m in models if m not in ("naive", "seasonal_naive")), None)
        if name is None:
            continue
        readable, source = labels.get(exp_id, (exp_id, "this run"))
        add(exp_id, name, models[name], generated_type,
            f"{readable} (#{exp_id.split(':')[1]})", source)

    seen = {row["candidate"] for row in rows}
    for failure in failures:
        readable, source = failure["label"]
        rows.append({
            "candidate_id": None, "model": None, "candidate": readable,
            "type": generated_type,"source": source, "status": "Failed",
            "engine_status": "tool error", "validation_mae": None,
            "validation_mae_std": None, "validation_rmse": None,
            "validation_smape": None, "windows": 0, "error": failure["error"],
        })
        seen.add(readable)
    if experiments_dir is not None and experiments_dir.is_dir():
        for path in sorted(experiments_dir.glob("attempt_*_rejected.json")):
            record = _read_json(path) or {}
            readable = str(record.get("name") or path.stem).replace("_", " ")
            if readable in seen:
                continue
            rows.append({
                "candidate_id": None, "model": None, "candidate": readable,
                "type": generated_type,"source": "this run", "status": "Failed",
                "engine_status": "rejected by code validator",
                "validation_mae": None, "validation_mae_std": None,
                "validation_rmse": None, "validation_smape": None,
                "windows": 0, "error": record.get("error"),
            })

    table = pd.DataFrame(rows)
    if table.empty:
        return table
    order = {"Selected": 0, "Rejected": 1, "Candidate": 2, "Failed": 3}
    table["_order"] = table["status"].map(order)
    return (
        table.sort_values(["_order", "validation_mae"], na_position="last")
        .drop(columns="_order")
        .reset_index(drop=True)
    )


# ------------------------------------------------------------
# Forecast series
# ------------------------------------------------------------

def forecast_frames(run: dict[str, Any]) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    history = _read_csv(run["dir"] / "historical_actuals.csv")
    forecast = _read_csv(run["dir"] / "forecasts.csv")
    results = run["results"]
    if forecast is None and results.get("forecasts"):
        forecast = pd.DataFrame(results["forecasts"])

    if history is None:
        configuration = results.get("configuration")
        if isinstance(configuration, dict) and configuration.get("data_file"):
            try:
                from ml.forecast_engine import load_time_series

                actuals = load_time_series(configuration)
                history = actuals.rename("actual").rename_axis("timestamp").reset_index()
            except (ImportError, KeyError, OSError, TypeError, ValueError):
                history = None

    for frame in (history, forecast):
        if frame is not None and "timestamp" in frame:
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce")

    if history is not None and not history.empty and forecast is not None and not forecast.empty:
        first_forecast = forecast["timestamp"].min()
        origin = pd.to_datetime(results.get("forecast_origin"), errors="coerce")
        cutoff = min(first_forecast, origin) if pd.notna(origin) else first_forecast
        history = history.loc[history["timestamp"] <= cutoff].reset_index(drop=True)

    return history, forecast


def recent_change(history: pd.DataFrame | None) -> dict[str, Any] | None:
    """Observed movement in the actuals the latest forecast was trained on."""
    if history is None or len(history) < 6:
        return None
    values = history.sort_values("timestamp")["actual"].astype(float)
    last3, prev3 = values.iloc[-3:].mean(), values.iloc[-6:-3].mean()
    out = {
        "last3_avg": last3,
        "prev3_avg": prev3,
        "change_pct": (last3 / prev3 - 1) * 100 if prev3 else None,
        "yoy_pct": None,
    }
    if len(values) >= 15:
        year_ago = values.iloc[-15:-12].mean()
        out["yoy_pct"] = (last3 / year_ago - 1) * 100 if year_ago else None
    return out


def constant_growth_behaviour(
    results: dict[str, Any],
    history: pd.DataFrame | None,
    future: pd.DataFrame | None = None,
    tolerance: float = 0.002,
) -> dict[str, Any] | None:
    """Detect a model whose predictions are all 'same month last year x one fixed ratio'.

    Regularised regressions written by the agent (Lasso, ElasticNet) can shrink
    every input away and keep only an average year-over-year growth ratio. Their
    names suggest more than that, so the page states what the model really does.
    The holdout and the forecast come from separate fits (the forecast is refit on
    all data), so each set is checked on its own; every available set of at least
    3 predictions must share one ratio within `tolerance`.
    """
    if history is None or history.empty or "actual" not in history:
        return None
    actual = history.assign(timestamp=pd.to_datetime(history["timestamp"], errors="coerce")) \
        .set_index("timestamp")["actual"].astype(float)

    def fixed_ratio(rows: list[tuple[pd.Timestamp, float]]) -> float | None:
        ratios = []
        for timestamp, prediction in rows:
            year_ago = actual.get(timestamp - pd.DateOffset(years=1))
            if year_ago is not None and pd.notna(year_ago) and year_ago > 0:
                ratios.append(prediction / year_ago)
        if len(ratios) < 3:
            return None
        mean = sum(ratios) / len(ratios)
        return mean if (max(ratios) - min(ratios)) / mean <= tolerance else None

    sets = {"holdout": [(pd.Timestamp(row["timestamp"]), float(row["prediction"]))
                        for row in results.get("test_forecasts") or []]}
    if future is not None and not future.empty:
        sets["forecast"] = [(pd.Timestamp(t), float(p))
                            for t, p in zip(future["timestamp"], future["prediction"])]
    found = {}
    for name, rows in sets.items():
        if len(rows) < 3:
            continue
        ratio = fixed_ratio(rows)
        if ratio is None:
            return None
        found[name] = ratio
    return found or None


def holdout_frame(results: dict[str, Any]) -> pd.DataFrame | None:
    rows = results.get("test_forecasts") or []
    if not rows:
        return None
    frame = pd.DataFrame(rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce")
    frame["error"] = frame["prediction"] - frame["actual"]
    frame["abs_pct_error"] = (frame["error"].abs() / frame["actual"].where(frame["actual"] != 0)) * 100
    return frame


def backtest_frame(runs: list[dict[str, Any]]) -> pd.DataFrame | None:
    """Held-out back-test months from every saved run of one scope: each run trained on older data and then
    forecast its last 1-3 known months, which are compared with the actual values. When several runs tested
    the same month at the same horizon, the newest run is kept. These are tests on past data, not live scores."""
    rows = []
    for run in runs:
        if run.get("kind") == "multilevel":
            continue
        results = run.get("results") or {}
        tests = sorted(results.get("test_forecasts") or [], key=lambda t: t["timestamp"])
        for step, test in enumerate(tests, 1):
            if test.get("actual") is None or test.get("prediction") is None:
                continue
            rows.append({
                "target_timestamp": pd.to_datetime(test["timestamp"], errors="coerce"),
                "horizon": step, "prediction": float(test["prediction"]), "actual": float(test["actual"]),
                "absolute_error": abs(float(test["prediction"]) - float(test["actual"])),
                "model": results.get("selected_model"), "run_id": run.get("run_id"), "run_time": str(run.get("time")),
            })
    if not rows:
        return None
    frame = pd.DataFrame(rows).dropna(subset=["target_timestamp"]).sort_values("run_time")
    return frame.drop_duplicates(["target_timestamp", "horizon"], keep="last").sort_values(
        ["target_timestamp", "horizon"]).reset_index(drop=True)


# ------------------------------------------------------------
# Multi-level forecasts -> projected trends
# ------------------------------------------------------------

def group_name(group: Any) -> str:
    """'borough_analysis=BRONX, agency=DOT' -> 'BRONX · DOT'."""
    parts = re.split(r",\s*|\s*\|\s*", str(group))
    values = [part.split("=", 1)[1] for part in parts if "=" in part]
    return " · ".join(values) if values else str(group).title()


def multilevel_trends(run: dict[str, Any]) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    forecasts = _read_csv(run["dir"] / "multilevel_forecasts.csv")
    selection = _read_csv(run["dir"] / "model_selection.csv")
    if selection is None and run["results"].get("model_selection"):
        selection = pd.DataFrame(run["results"]["model_selection"])
    if forecasts is None or forecasts.empty:
        return None, selection
    forecasts["timestamp"] = pd.to_datetime(forecasts["timestamp"], errors="coerce")
    value = "reconciled_prediction" if "reconciled_prediction" in forecasts else "prediction"
    rows = []
    for (level, group), frame in forecasts.sort_values("timestamp").groupby(["level", "group"], sort=False):
        first, last = float(frame[value].iloc[0]), float(frame[value].iloc[-1])
        change = (last / first - 1) * 100 if first else None
        if change is None:
            direction = "Unknown"
        elif change >= TREND_DIRECTION_PCT:
            direction = "Rising"
        elif change <= -TREND_DIRECTION_PCT:
            direction = "Falling"
        else:
            direction = "Stable"
        rows.append({
            "level": level,
            "group": group,
            "name": group_name(group),
            "model": frame["model"].iloc[0],
            "first_month": frame["timestamp"].iloc[0],
            "last_month": frame["timestamp"].iloc[-1],
            "first_value": first,
            "last_value": last,
            "horizon_total": float(frame[value].sum()),
            "change_pct": change,
            "direction": direction,
        })
    return pd.DataFrame(rows), selection


# ------------------------------------------------------------
# Trend & anomaly detection outputs
# ------------------------------------------------------------

def latest_trend_anomaly(root: Path = ML_OUTPUTS_DIR) -> dict[str, Any] | None:
    base = root / "trends_anomalies"
    if not base.is_dir():
        return None
    candidates = []
    for run_dir in base.iterdir():
        findings = _read_json(run_dir / "findings.json")
        if findings is None:
            continue
        run_id = str(findings.get("run_id") or run_dir.name)
        candidates.append((_output_time(run_id, findings, run_dir / "findings.json"), run_id, run_dir, findings))
    if not candidates:
        return None
    time, run_id, run_dir, findings = max(candidates, key=lambda item: item[0])
    scans = {}
    for analysis in ("trend", "anomaly"):
        scan = _read_csv(run_dir / f"{analysis}_scan.csv")
        if scan is not None:
            scans[analysis] = scan
    return {
        "run_id": run_id,
        "time": time,
        "dir": run_dir,
        "findings": findings,
        "scans": scans,
        "charts": sorted(run_dir.glob("*.png")),
    }


# ------------------------------------------------------------
# Forecast registry (model versions, scoring, monitoring)
# ------------------------------------------------------------

def _query(connection: sqlite3.Connection, sql: str) -> list[dict[str, Any]]:
    try:
        return [dict(row) for row in connection.execute(sql).fetchall()]
    except sqlite3.Error:
        return []


def _loads(value: Any) -> Any:
    try:
        return json.loads(value) if value else None
    except (TypeError, ValueError):
        return None


def read_registry(path: Path) -> dict[str, Any] | None:
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return None
    connection.row_factory = sqlite3.Row
    try:
        runs = _query(connection,
            "SELECT run_id, started_at, completed_at, status, selected_model, deployed_model, "
            "version_id, error, result_json FROM forecast_runs ORDER BY started_at")
        versions = _query(connection,
            "SELECT version_id, model_name, created_at, active, metrics_json, metadata_json FROM model_versions "
            "ORDER BY created_at")
        events = _query(connection,
            "SELECT occurred_at, event_type, version_id, details_json FROM model_events ORDER BY event_id")
        forecasts = _query(connection, "SELECT * FROM forecasts ORDER BY target_timestamp, horizon")
        checks = _query(connection, "SELECT * FROM model_performance_checks ORDER BY window_end")
        monitoring = _query(connection, "SELECT * FROM monitoring_configurations")
    finally:
        connection.close()

    configuration = None
    for run in reversed(runs):
        result = _loads(run.pop("result_json", None))
        if configuration is None and isinstance(result, dict):
            configuration = result.get("configuration")
    for run in runs:
        run.pop("result_json", None)
    for version in versions:
        version["metrics"] = _loads(version.pop("metrics_json")) or {}
        metadata = _loads(version.pop("metadata_json")) or {}
        parameters = metadata.get("model_parameters") or {}
        if isinstance(parameters, str):
            parameters = _loads(parameters) or {}
        version["source"] = parameters.get("generated_source")
        version["method"] = describe_generated(version["source"])
        decisions = metadata.get("agent_decisions") or {}
        if isinstance(decisions, str):
            decisions = _loads(decisions) or {}
        # The LLM that wrote or selected this version (e.g. qwen3:8b via Ollama).
        version["generator"] = decisions.get("model")
    for event in events:
        event["details"] = _loads(event.pop("details_json")) or {}

    return {
        "path": path,
        "runs": runs,
        "versions": versions,
        "active": next((v for v in versions if v["active"]), None),
        "events": events,
        "forecasts": pd.DataFrame(forecasts),
        "checks": pd.DataFrame(checks),
        "monitoring": monitoring,
        "configuration": configuration,
        "last_activity": max((r["started_at"] for r in runs), default=None),
    }


def find_registry(root: Path, run_id: str | None) -> dict[str, Any] | None:
    artifacts = root / "artifacts"
    if not artifacts.is_dir():
        return None
    registries = [
        registry for registry in (
            read_registry(path) for path in artifacts.rglob("forecast_registry.sqlite3")
        ) if registry is not None
    ]
    if not registries:
        return None
    for registry in registries:
        if run_id and any(run["run_id"] == run_id for run in registry["runs"]):
            return registry
    return max(registries, key=lambda registry: registry["last_activity"] or "")


# ------------------------------------------------------------
# Snapshot used by the page
# ------------------------------------------------------------

def load_snapshot(root: Path = ML_OUTPUTS_DIR, scope: str | None = None) -> dict[str, Any]:
    """Latest outputs for one forecast scope (default: citywide request volume).

    Multi-level and trend/anomaly outputs cover every group and are not scoped.
    """
    root = Path(root)
    snapshot: dict[str, Any] = {"root": root, "root_exists": root.is_dir()}
    if not snapshot["root_exists"]:
        return snapshot

    runs = list_runs(root)
    scopes = list_scopes(runs)
    keys = [item["key"] for item in scopes]
    current = scope if scope in keys else (keys[0] if keys else None)
    snapshot["scopes"] = scopes
    snapshot["scope"] = current
    scoped = [run for run in runs
              if run["kind"] == "multilevel" or scope_key(run["results"].get("configuration")) == current]
    selection = latest_run(scoped, "selection")
    forecast = latest_run(scoped, "selection", "forecast_only")
    multilevel = latest_run(runs, "multilevel")

    snapshot["selection"] = selection
    snapshot["forecast"] = forecast
    snapshot["backtests"] = backtest_frame(scoped)
    snapshot["multilevel"] = multilevel

    if selection:
        experiments_dir = root / "experiments" / selection["run_id"]
        snapshot["candidates"] = candidate_table(selection["results"], experiments_dir)
        snapshot["holdout"] = holdout_frame(selection["results"])

    if forecast:
        history, future = forecast_frames(forecast)
        snapshot["history"] = history
        snapshot["future"] = future
        snapshot["recent_change"] = recent_change(history)

    if multilevel:
        snapshot["projected_trends"], snapshot["group_selection"] = multilevel_trends(multilevel)

    snapshot["trend_anomaly"] = latest_trend_anomaly(root)

    registry = find_registry(root, forecast["run_id"] if forecast else None)
    snapshot["registry"] = registry

    # Attempts that ran after the latest successful selection (e.g. failed agent runs).
    if registry and selection:
        selected_started = next(
            (r["started_at"] for r in registry["runs"] if r["run_id"] == selection["run_id"]), None
        )
        snapshot["later_failures"] = [
            r for r in registry["runs"]
            if r["status"] != "complete" and selected_started and r["started_at"] > selected_started
        ]
    return snapshot
