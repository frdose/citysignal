"""Orchestrate the forecasting tools and preserve auditable run artifacts."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.forecast_agent import (
    AGENT_MODEL,
    ensure_agent_available,
)
from ml.forecast_engine import (
    GENERATED_MODEL,
    is_generated_model,
    calculate_metrics,
    detect_possible_level_shift,
    evaluate_candidates,
    forecast_with_model,
    load_time_series,
)
from ml.forecast_tool_agent import run_ollama_tool_loop
from ml.forecast_store import ForecastStore, utc_now


ML_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ML_DIR / "ml_outputs"
ARTIFACT_DIR = OUTPUT_DIR / "artifacts"
RUNS_DIR = ARTIFACT_DIR / "runs"
MODELS_DIR = ARTIFACT_DIR / "models"
GENERATED_DIR = OUTPUT_DIR / "generated"
EXPERIMENTS_DIR = OUTPUT_DIR / "experiments"
DATABASE_PATH = ARTIFACT_DIR / "forecast_registry.sqlite3"
DEFAULT_CONFIG = ML_DIR / "forecast_config.json"
LOGGER = logging.getLogger("citysignal.forecasting")
MAX_EXPERIMENTS_PER_RUN = 6
# Targets that depend on requests being closed. Their newest months are biased
# (e.g. Aug/Sep 2026 average resolution looked 27h/15h vs ~40h) until requests
# mature, so those months are left out unless the config says otherwise.
OUTCOME_TARGETS = {
    "avg_resolution_hours",
    "closure_rate_pct",
    "closed_date_rate_pct",
    "closed_status_requests",
    "requests_with_closed_date",
    "valid_resolution_time_requests",
}
DEFAULT_OUTCOME_MATURITY_PERIODS = 2
REQUIRED_BASELINE_MODELS = (
    "naive",
    "ets",
    "arima",
    "sarima",
    "prophet",
    "xgboost",
)


def _prepare_output_directories() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for directory in (RUNS_DIR, MODELS_DIR, GENERATED_DIR, EXPERIMENTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _slug(value: Any, max_length: int = 40) -> str:
    text = re.sub(r"[^A-Za-z0-9_]+", "-", str(value)).strip("-_")
    return text[:max_length].rstrip("-_") or "unnamed"


def _scope_label(config: dict[str, Any]) -> str:
    """Readable target/group label, e.g. ``service_requests_DOT``."""

    parts = [_slug(config.get("target_column", "target"), 30)]
    parts += [_slug(value, 24) for value in (config.get("filters") or {}).values()]
    return "_".join(parts)


def _output_id(*labels: str) -> str:
    """Date-time first so folders sort chronologically; short suffix keeps it unique."""

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return "_".join([stamp, *labels, uuid.uuid4().hex[:6]])


def _model_label(model_name: str) -> str:
    return "llm-generated" if is_generated_model(model_name) else model_name


def _canonical_model(model_name: str | None) -> str | None:
    """Map the legacy generated-model name onto the current one."""
    return GENERATED_MODEL if is_generated_model(model_name) else model_name


def _best_builtin_model(evaluation: dict[str, Any]) -> str | None:
    model_name = evaluation.get("selected_model")
    outcome = evaluation.get("models", {}).get(model_name, {})
    if (
        not isinstance(model_name, str)
        or is_generated_model(model_name)
        or outcome.get("status") != "evaluated"
    ):
        return None
    return model_name


def _holdout_to_validation_gate(
    test_metrics: dict[str, Any],
    validation_metrics: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    limit = config.get("max_holdout_to_validation_mae_ratio")
    if limit is None:
        return {"status": "not_configured", "limit": None}
    limit = float(limit)
    if not math.isfinite(limit) or limit <= 0:
        raise ValueError("max_holdout_to_validation_mae_ratio must be positive.")
    test_mae = test_metrics.get("mae")
    validation_mae = (validation_metrics.get("mae") or {}).get("mean")
    if test_mae is None or validation_mae is None:
        return {
            "status": "not_evaluated",
            "limit": limit,
            "reason": "Holdout and validation MAE are both required for the gate.",
        }
    test_mae = float(test_mae)
    validation_mae = float(validation_mae)
    ratio = test_mae / validation_mae if validation_mae > 0 else None
    blocked = (
        test_mae > 0
        if validation_mae == 0
        else ratio > limit
    )
    return {
        "status": "blocked" if blocked else "passed",
        "holdout_mae": test_mae,
        "validation_mae": validation_mae,
        "ratio": ratio,
        "limit": limit,
    }


def _registry_path(config: dict[str, Any]) -> Path:
    scope = {
        key: config.get(key)
        for key in (
            "data_file",
            "date_column",
            "target_column",
            "filters",
            "aggregation",
            "weight_column",
            "frequency",
        )
    }
    default_config = load_config(DEFAULT_CONFIG)
    default_scope = {
        key: default_config.get(key)
        for key in scope
    }
    if scope == default_scope:
        return DATABASE_PATH
    scope_key = hashlib.sha256(
        json.dumps(scope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    legacy_path = ARTIFACT_DIR / "registries" / scope_key / "forecast_registry.sqlite3"
    if legacy_path.is_file():
        return legacy_path
    return (
        ARTIFACT_DIR
        / "registries"
        / f"{_scope_label(config)}_{scope_key[:12]}"
        / "forecast_registry.sqlite3"
    )


def load_config(config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with Path(config_path).open(encoding="utf-8") as file:
        config = json.load(file)
    required = ("data_file", "date_column", "target_column")
    missing = [key for key in required if not config.get(key)]
    if missing:
        raise ValueError(f"Forecast configuration is missing: {', '.join(missing)}")
    return config


def _configure_target(
    config: dict[str, Any],
    *,
    target_column: str | None,
    group_filters: dict[str, str] | None,
    aggregation: str | None,
    weight_column: str | None,
) -> dict[str, Any]:
    if target_column:
        configured_target = config["target_column"]
        config["target_column"] = target_column
    if group_filters:
        filters = dict(config.get("filters", {}))
        filters.update(group_filters)
        config["filters"] = filters
    if aggregation:
        config["aggregation"] = aggregation
    elif target_column and target_column != "service_requests":
        if target_column in {"closure_rate_pct", "closed_date_rate_pct"}:
            config["aggregation"] = "weighted_mean"
            config["weight_column"] = weight_column or "service_requests"
        elif target_column == "avg_resolution_hours":
            config["aggregation"] = "weighted_mean"
            config["weight_column"] = (
                weight_column or "valid_resolution_time_requests"
            )
        elif target_column.endswith("_requests"):
            config["aggregation"] = "sum"
        elif target_column != configured_target:
            raise ValueError(
                f"Select --aggregation for numeric target {target_column!r}; "
                "use sum, mean, or weighted_mean."
            )
    if weight_column:
        config["weight_column"] = weight_column
    if (
        config["target_column"] in OUTCOME_TARGETS
        and "exclude_recent_periods" not in config
    ):
        config["exclude_recent_periods"] = DEFAULT_OUTCOME_MATURITY_PERIODS
    if config.get("aggregation") == "weighted_mean" and not config.get(
        "weight_column"
    ):
        raise ValueError(
            "weighted_mean aggregation requires --weight-column."
        )
    return config


def _build_manager_summary(
    series: pd.Series,
    result: dict[str, Any],
    config: dict[str, Any],
) -> str:
    target = str(config["target_column"]).replace("_", " ")
    filters = config.get("filters", {})
    group_description = ", ".join(
        f"{column.replace('_', ' ')}: {value}"
        for column, value in filters.items()
    ) or "all groups"
    lines = [
        f"Forecast summary: {target.title()} ({group_description})",
        (
            f"Coverage: {series.index[0]:%b %Y} to {series.index[-1]:%b %Y}; "
            f"{len(series)} observations."
        ),
    ]
    forecasts = result.get("forecasts", [])
    if forecasts:
        lines.append(
            f"Forecast model: {result.get('forecast_model') or result.get('deployed_model')}."
        )
        if result.get("fallback_used"):
            lines.append(
                "The LLM selection failed; this built-in forecast is flagged as a "
                "fallback and was saved for scoring without changing the active model."
            )
        windows = result.get("validation_windows")
        lines.append(
            "Selection basis: lowest average validation error (MAE) among the "
            "candidates tested"
            + (f" on {windows} validation window(s)" if windows else "")
            + ". This makes it the best of the tested candidates, not proof that it "
            "is the best possible model; see run_citysignal_model_study.py for "
            "tuning and sensitivity results."
        )
        direction = "increased"
        warnings: list[str] = []
        if len(series) >= 6:
            recent_mean = float(series.iloc[-3:].mean())
            previous_mean = float(series.iloc[-6:-3].mean())
            if previous_mean:
                change_pct = (recent_mean - previous_mean) / abs(previous_mean) * 100
                if change_pct > 5:
                    direction = "increased"
                elif change_pct < -5:
                    direction = "decreased"
                else:
                    direction = "was broadly stable"
                if direction == "was broadly stable":
                    lines.append(
                        "Recent trend: the latest three-period average was broadly "
                        f"stable versus the prior three periods ({change_pct:+.1f}%)."
                    )
                else:
                    lines.append(
                        f"Recent trend: the latest three-period average {direction} "
                        f"{abs(change_pct):.1f}% versus the prior three periods."
                    )
        metrics = result.get("test_metrics") or {}
        if metrics.get("mae") is not None:
            lines.append(
                f"Recent holdout accuracy: average absolute error "
                f"{metrics['mae']:,.2f} {target} per period "
                f"({metrics.get('smape', 0):.1f}% sMAPE)."
            )
            if metrics.get("smape", 0) >= 50:
                warnings.append(
                    "Holdout sMAPE is at least 50%, indicating poor recent "
                    "forecast accuracy; review the forecast before acting."
                )
            selected = result.get("deployed_validation_metrics", {}).get("mae", {})
            validation_mean = selected.get("mean")
            validation_std = selected.get("std", 0)
            if (
                validation_mean is not None
                and metrics["mae"] > validation_mean + 2 * validation_std
            ):
                warnings.append(
                    "Final-test error was substantially higher than rolling "
                    "validation error; treat this forecast cautiously."
                )
        validation = result.get("deployed_validation_metrics", {}).get("mae", {})
        if validation:
            lines.append(
                "Rolling-validation MAE across "
                f"{len(validation.get('windows', [])) or config.get('validation_windows', 2)} "
                f"windows: mean {validation.get('mean', 0):,.2f}, "
                f"variation (standard deviation) {validation.get('std', 0):,.2f}."
            )
        interval = result.get("deployed_validation_metrics", {}).get(
            "interval_coverage", {}
        )
        if interval.get("mean") is not None:
            lines.append(
                f"Validation interval coverage: {interval['mean']:.1%} across "
                f"{interval.get('observations', 0)} observations; mean interval "
                f"width {interval.get('mean_width', 0):,.2f}."
            )
        guard = result.get("holdout_validation_guard", {})
        if guard.get("status") == "blocked":
            lines.append(
                "Deployment withheld: holdout MAE exceeded the configured "
                f"{guard.get('limit'):g}x validation-MAE limit "
                f"({guard.get('ratio'):.2f}x)."
            )
        validation_smape = (
            result.get("deployed_validation_metrics", {})
            .get("smape", {})
            .get("mean")
        )
        if validation_smape is not None and validation_smape >= 50:
            warnings.append(
                "Rolling-validation sMAPE is at least 50%, indicating poor "
                "forecast accuracy; review the forecast before acting."
            )
        if len(series) < 2 * int(config.get("seasonal_period", 12)):
            warnings.append(
                "There is less than two full seasonal cycles of history, so "
                "seasonal patterns are uncertain."
            )
        shift = result.get("possible_level_shift", {})
        if shift.get("possible_shift"):
            warnings.append(
                "Recent values may reflect a level shift; investigate operational "
                "or reporting changes before acting on the forecast."
            )
        excluded = int(config.get("exclude_recent_periods", 0) or 0)
        if excluded:
            warnings.append(
                f"The latest {excluded} period(s) were left out because many of "
                "those requests are still open, which makes their values look "
                "artificially low; the forecast starts after the last mature period."
            )
        if warnings:
            lines.append("Caution: " + " ".join(warnings))

        def describe(row: dict[str, Any]) -> str:
            text = f"{pd.Timestamp(row['timestamp']):%b %Y}: {float(row['prediction']):,.2f}"
            lower, upper = row.get("lower_95"), row.get("upper_95")
            if lower is not None and upper is not None and pd.notna(lower) and pd.notna(upper):
                text += f" (plausible range {float(lower):,.2f} to {float(upper):,.2f})"
            return text

        lines.append(
            "Forecast by period: " + "; ".join(describe(row) for row in forecasts) + "."
        )
        method = forecasts[0].get("interval_method")
        if method == "validation_errors":
            lines.append(
                "Ranges are approximate 95% bands built from this model's own errors "
                "on the rolling-validation windows; with few windows they are a "
                "rough guide, not a guarantee."
            )
        elif method == "model":
            lines.append("Ranges are the model's own 95% prediction intervals.")
        else:
            lines.append(
                "No prediction range is available for this model, so treat the "
                "single values as central estimates only."
            )
    else:
        lines.append(
            "No reliable forecast was produced; the active model was not replaced."
        )
        if result.get("possible_level_shift", {}).get("possible_shift"):
            lines.append(
                "Caution: recent values may reflect a level shift; review the data "
                "and operating context."
            )
    return "\n".join(lines)


def _write_forecast_chart(
    series: pd.Series,
    forecast: pd.DataFrame,
    path: Path,
    config: dict[str, Any],
) -> None:
    os.environ.setdefault(
        "MPLCONFIGDIR",
        str(OUTPUT_DIR / ".matplotlib"),
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    history = series.iloc[-36:]
    figure, axis = plt.subplots(figsize=(11, 5.5))
    axis.plot(history.index, history.to_numpy(), label="Historical", marker="o")
    axis.plot(
        forecast["timestamp"],
        forecast["prediction"],
        label=f"Forecast ({config['target_column'].replace('_', ' ')})",
        marker="o",
        color="#d97706",
    )
    if forecast["lower_95"].notna().any() and forecast["upper_95"].notna().any():
        axis.fill_between(
            forecast["timestamp"],
            forecast["lower_95"].to_numpy(dtype=float),
            forecast["upper_95"].to_numpy(dtype=float),
            color="#f59e0b",
            alpha=0.2,
            label=(
                "Approximate 95% range (from validation errors)"
                if "interval_method" in forecast
                and forecast["interval_method"].iloc[0] == "validation_errors"
                else "95% prediction interval"
            ),
        )
    groups = config.get("filters", {})
    group_label = ", ".join(
        f"{column.replace('_', ' ')}={value}" for column, value in groups.items()
    )
    axis.set_title(
        f"{config['target_column'].replace('_', ' ').title()} forecast"
        + (f" - {group_label}" if group_label else "")
    )
    axis.set_xlabel("Month")
    axis.set_ylabel(config["target_column"].replace("_", " ").title())
    axis.grid(True, alpha=0.25)
    axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=160)
    plt.close(figure)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (pd.Timestamp, Path)):
        return value.isoformat() if isinstance(value, pd.Timestamp) else str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(_json_safe(value), indent=2, allow_nan=False),
        encoding="utf-8",
    )


def _validation_summary(evaluation: dict[str, Any]) -> dict[str, Any]:
    return {
        "selection_metric": evaluation["selection_metric"],
        "validation_windows": evaluation["validation_windows"],
        "validation_origins": evaluation["validation_origins"],
        "models": {
            name: {
                "status": outcome["status"],
                "validation": outcome.get("validation", {}),
                "error": outcome.get("error") or outcome.get("reason"),
            }
            for name, outcome in evaluation["models"].items()
        },
    }


def _metric_value(
    evaluation: dict[str, Any], model_name: str, metric: str
) -> float | None:
    outcome = evaluation["models"].get(model_name, {})
    if outcome.get("status") != "evaluated":
        return None
    value = outcome.get("validation", {}).get(metric, {}).get("mean")
    return float(value) if isinstance(value, (int, float)) else None


def _make_agent_tools(
    *,
    series: pd.Series,
    config: dict[str, Any],
    run_id: str,
    store: ForecastStore,
    request: str,
    precomputed_baseline: dict[str, Any] | None = None,
) -> tuple[
    dict[str, Any],
    dict[str, dict[str, Any]],
]:
    from ml.forecast_agent import validate_generated_forecaster
    from ml.forecast_engine import _validation_layout

    experiment_dir = EXPERIMENTS_DIR / run_id
    experiment_dir.mkdir(parents=True, exist_ok=True)
    generated_run_dir = GENERATED_DIR / run_id
    generated_run_dir.mkdir(parents=True, exist_ok=True)
    # Offer only earlier scripts that completed validation; listing failed or
    # rejected attempts led the agent to spend its budget re-running them.
    validated_sources: set[tuple[str, str]] = set()
    for record_path in EXPERIMENTS_DIR.glob("*/generated_*.json"):
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        outcome = (record.get("evaluation") or {}).get("models", {}).get(record.get("model_name"), {})
        source = record.get("source")
        if outcome.get("status") == "evaluated" and isinstance(source, str):
            parts = source.replace("\\", "/").split("/")
            validated_sources.add((parts[-2], parts[-1]))
    existing_candidates = {
        f"generated:{path.parent.name}:{path.name}": path
        for path in GENERATED_DIR.glob("*/*.py")
        if path.is_file() and (path.parent.name, path.name) in validated_sources
    }
    state: dict[str, Any] = {
        "inspected": False,
        "baseline_evaluation": precomputed_baseline,
        "experiment_count": 0,
        "code_attempt_count": 0,
        "evaluations": {},
        "incumbent_evaluation": None,
        "incumbent_source": None,
        "incumbent_source_version_id": None,
        "schema_columns": None,
        "existing_candidates": existing_candidates,
    }
    metric = str(config.get("selection_metric", "mae")).lower()

    def load_incumbent_source(active: dict[str, Any]) -> str | None:
        if not is_generated_model(active["model_name"]):
            return None
        if (
            state["incumbent_source_version_id"] == active["version_id"]
            and state["incumbent_source"]
        ):
            return state["incumbent_source"]
        artifact = joblib.load(active["artifact_path"])
        source = artifact.parameters.get("generated_source")
        if not isinstance(source, str) or not source:
            raise ValueError(
                "The active generated forecasting model has no saved source code."
            )
        state["incumbent_source"] = source
        state["incumbent_source_version_id"] = active["version_id"]
        return source

    def inspect_prepared_data(_: dict[str, Any]) -> dict[str, Any]:
        if not state["inspected"]:
            state["schema_columns"] = pd.read_csv(
                load_data_path(config), nrows=0
            ).columns.tolist()
            horizon, test_horizon, windows, development_end, origins = _validation_layout(
                series, config
            )
            development_series = series.iloc[:development_end]
            state["inspected"] = True
            state["validation_layout"] = {
                "forecast_horizon": horizon,
                "final_test_horizon": test_horizon,
                "validation_windows": windows,
                "validation_origins": [
                    series.index[origin].isoformat() for origin in origins
                ],
            }
            state["data_profile"] = {
                "observations": len(development_series),
                "start": development_series.index[0].isoformat(),
                "end": development_series.index[-1].isoformat(),
                "frequency": config.get("frequency", "MS"),
                "minimum": float(development_series.min()),
                "maximum": float(development_series.max()),
                "mean": float(development_series.mean()),
                "recent_observations": [
                    {
                        "timestamp": timestamp.isoformat(),
                        "value": float(value),
                    }
                    for timestamp, value in development_series.iloc[-240:].items()
                ],
            }
        active = store.active_model()
        inspection = {
            "manager_request": request,
            "data_file": config["data_file"],
            "schema_columns": state["schema_columns"],
            "date_column": config["date_column"],
            "target_column": config["target_column"],
            "filters": config.get("filters", {}),
            "aggregation": config.get("aggregation", "sum"),
            "data_profile": state["data_profile"],
            "validation": state["validation_layout"],
            "available_existing_candidates": sorted(
                state["existing_candidates"]
            ),
            "active_model": (
                {
                    "version_id": active["version_id"],
                    "model_name": active["model_name"],
                }
                if active
                else None
            ),
        }
        _write_json(experiment_dir / "inspection.json", inspection)
        return inspection

    def record_evaluation(
        experiment_id: str,
        model_name: str,
        evaluation: dict[str, Any],
        source: str | None,
        label: str | None = None,
    ) -> dict[str, Any]:
        state["evaluations"][experiment_id] = {
            "model_name": model_name,
            "evaluation": evaluation,
            "source": source,
        }
        file_stem = experiment_id.replace(":", "_") + (f"_{label}" if label else "")
        result_path = experiment_dir / f"{file_stem}_results.json"
        record = {
            "experiment_id": experiment_id,
            "model_name": model_name,
            "evaluation": _validation_summary(evaluation),
            "source": source,
        }
        _write_json(result_path, record)
        return {
            "experiment_id": experiment_id,
            "model_name": model_name,
            "results_file": str(result_path),
            **_validation_summary(evaluation),
        }

    def run_experiment(arguments: dict[str, Any]) -> dict[str, Any]:
        if not state["inspected"]:
            raise RuntimeError("Call inspect_prepared_data before experiments.")
        if state["experiment_count"] >= MAX_EXPERIMENTS_PER_RUN:
            raise RuntimeError(
                f"The run is limited to {MAX_EXPERIMENTS_PER_RUN} generated experiments."
            )
        name = arguments.get("name")
        source = arguments.get("code")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Experiment name must be a non-empty string.")
        if not isinstance(source, str):
            raise ValueError("Experiment code must be a string.")
        state["code_attempt_count"] += 1
        attempt_label = f"attempt_{state['code_attempt_count']:02d}_{_slug(name, 40)}"
        code_path = generated_run_dir / f"{attempt_label}.py"
        code_path.write_text(source, encoding="utf-8")
        try:
            validate_generated_forecaster(source)
        except (SyntaxError, ValueError) as error:
            _write_json(
                experiment_dir / f"{attempt_label}_rejected.json",
                {
                    "attempt": state["code_attempt_count"],
                    "name": name,
                    "status": "rejected",
                    "error": f"{type(error).__name__}: {error}",
                    "source": str(code_path),
                },
            )
            raise
        state["experiment_count"] += 1
        experiment_id = f"generated:{state['experiment_count']}"
        evaluation = evaluate_candidates(
            series,
            {
                **config,
                "candidate_models": ["naive", "seasonal_naive"],
            },
            generated_source=source,
            evaluate_final_test=False,
        )
        return record_evaluation(
            experiment_id,
            GENERATED_MODEL,
            evaluation,
            str(code_path),
            label=_slug(name, 40),
        ) | {"name": name}

    def evaluate_baselines(_: dict[str, Any]) -> dict[str, Any]:
        if not state["inspected"]:
            raise RuntimeError("Call inspect_prepared_data before experiments.")
        if state["baseline_evaluation"] is None:
            state["baseline_evaluation"] = evaluate_candidates(
                series,
                {
                    **config,
                    "candidate_models": [
                        *REQUIRED_BASELINE_MODELS,
                        "seasonal_naive",
                    ],
                },
                evaluate_final_test=False,
            )
        evaluation = state["baseline_evaluation"]
        results = {}
        for model_name, outcome in evaluation["models"].items():
            experiment_id = f"builtin:{model_name}"
            state["evaluations"][experiment_id] = {
                "model_name": model_name,
                "evaluation": evaluation,
                "source": None,
            }
            results[experiment_id] = {
                "status": outcome["status"],
                "validation": outcome.get("validation", {}),
                "error": outcome.get("error") or outcome.get("reason"),
            }
        _write_json(
            experiment_dir / "baseline_models.json",
            _validation_summary(evaluation),
        )
        return {
            "selection_metric": metric,
            "validation_windows": evaluation["validation_windows"],
            "validation_origins": evaluation["validation_origins"],
            "models": results,
            "final_test_evaluated": False,
        }

    def evaluate_incumbent(_: dict[str, Any]) -> dict[str, Any]:
        active = store.active_model()
        if active is None:
            raise ValueError("There is no active incumbent model to evaluate.")
        cached = state["incumbent_evaluation"]
        if cached and cached["version_id"] != active["version_id"]:
            state["incumbent_evaluation"] = None
        if state["incumbent_evaluation"] is None:
            incumbent_name = _canonical_model(active["model_name"])
            incumbent_source = load_incumbent_source(active)
            evaluation = evaluate_candidates(
                series,
                {
                    **config,
                    "candidate_models": (
                        ["naive", "seasonal_naive"]
                        if is_generated_model(incumbent_name)
                        else [incumbent_name]
                    ),
                },
                generated_source=incumbent_source,
                evaluate_final_test=False,
            )
            state["incumbent_evaluation"] = {
                "model_name": incumbent_name,
                "version_id": active["version_id"],
                "evaluation": evaluation,
            }
            _write_json(
                experiment_dir / "incumbent_validation.json",
                {
                    "model_name": incumbent_name,
                    "version_id": active["version_id"],
                    "evaluation": _validation_summary(evaluation),
                },
            )
        incumbent_name = _canonical_model(active["model_name"])
        outcome = state["incumbent_evaluation"]["evaluation"]["models"].get(
            incumbent_name, {}
        )
        return {
            "model_name": incumbent_name,
            "version_id": active["version_id"],
            "status": outcome.get("status"),
            "validation": outcome.get("validation", {}),
            "error": outcome.get("error") or outcome.get("reason"),
            "final_test_evaluated": False,
        }

    def evaluate_existing_candidate(arguments: dict[str, Any]) -> dict[str, Any]:
        candidate_id = arguments.get("candidate_id")
        source_path = state["existing_candidates"].get(candidate_id)
        if source_path is None:
            raise ValueError(
                f"Unknown existing candidate {candidate_id!r}. Available: "
                f"{sorted(state['existing_candidates']) or 'none'}. Otherwise write new code "
                "with run_experiment."
            )
        source = source_path.read_text(encoding="utf-8")
        return run_experiment({"name": candidate_id, "code": source})

    def finish(arguments: dict[str, Any]) -> dict[str, Any]:
        if not state["inspected"]:
            raise RuntimeError("Inspect prepared data before finishing.")
        if state["baseline_evaluation"] is None:
            raise RuntimeError(
                "Evaluate the required baseline models before finishing."
            )
        experiment_id = arguments.get("experiment_id")
        candidate = state["evaluations"].get(experiment_id)
        # List the valid IDs so smaller local models can correct the call.
        evaluated_ids = sorted(
            key
            for key, value in state["evaluations"].items()
            if value["evaluation"]["models"]
            .get(value["model_name"], {})
            .get("status")
            == "evaluated"
        )
        if candidate is None:
            raise ValueError(
                f"Unknown experiment_id {experiment_id!r}. Select only an "
                "experiment ID returned by a successful evaluation; evaluated "
                f"IDs are {evaluated_ids}."
            )
        outcome = candidate["evaluation"]["models"].get(candidate["model_name"], {})
        if outcome.get("status") != "evaluated":
            raise ValueError(
                f"Candidate {experiment_id!r} did not complete validation "
                f"(status {outcome.get('status')!r}). Successfully evaluated IDs "
                f"are {evaluated_ids}; select the one with the lowest validation "
                f"{metric}."
            )
        selected_score = _metric_value(
            candidate["evaluation"], candidate["model_name"], metric
        )
        selected_mae = _metric_value(
            candidate["evaluation"], candidate["model_name"], "mae"
        )
        if selected_score is None or selected_mae is None:
            raise ValueError("Selected candidate has no valid validation metrics.")
        maximum_mae = config.get("max_validation_mae")
        if maximum_mae is not None and selected_mae > float(maximum_mae):
            raise ValueError(
                f"Candidate MAE {selected_mae:.6g} exceeds configured maximum "
                f"{float(maximum_mae):.6g}."
            )
        baseline_evaluation = state["baseline_evaluation"]
        benchmark_scores = {
            name: _metric_value(baseline_evaluation, name, metric)
            for name in ("naive", "seasonal_naive")
        }
        benchmark_scores.update(
            {
                name: _metric_value(baseline_evaluation, name, metric)
                for name in REQUIRED_BASELINE_MODELS
                if name != "naive"
            }
        )
        evaluated_benchmarks = {
            name: score
            for name, score in benchmark_scores.items()
            if score is not None
        }
        if candidate["model_name"] in {
            *REQUIRED_BASELINE_MODELS,
            "seasonal_naive",
        }:
            best_benchmark = (
                min(evaluated_benchmarks, key=evaluated_benchmarks.get)
                if evaluated_benchmarks
                else None
            )
            if (
                best_benchmark is None
                or selected_score > evaluated_benchmarks[best_benchmark]
            ):
                raise ValueError(
                    "Select the strongest evaluated built-in benchmark"
                    + (
                        f" (builtin:{best_benchmark}, validation {metric} "
                        f"{evaluated_benchmarks[best_benchmark]:.6g})"
                        if best_benchmark
                        else ""
                    )
                    + ", or run a generated experiment that beats it."
                )
        else:
            best_benchmark = (
                min(evaluated_benchmarks, key=evaluated_benchmarks.get)
                if evaluated_benchmarks
                else None
            )
            if (
                best_benchmark is None
                or selected_score >= evaluated_benchmarks[best_benchmark]
            ):
                raise ValueError(
                    f"Candidate {experiment_id!r} (validation {metric} {selected_score:.6g}) "
                    "must beat the strongest evaluated benchmark before deployment"
                    + (
                        f": builtin:{best_benchmark} has {evaluated_benchmarks[best_benchmark]:.6g}. "
                        f"Select builtin:{best_benchmark} instead"
                        if best_benchmark
                        else ""
                    )
                    + "."
                )

        # The agent may only choose the validation winner across every built-in
        # and generated candidate that passed the configured quality limit.
        eligible_scores = {}
        for other_id, other in state["evaluations"].items():
            other_score = _metric_value(other["evaluation"], other["model_name"], metric)
            other_mae = _metric_value(other["evaluation"], other["model_name"], "mae")
            if other_score is None or (
                maximum_mae is not None and other_mae > float(maximum_mae)
            ):
                continue
            eligible_scores[other_id] = other_score
        best_id = min(eligible_scores, key=eligible_scores.get)
        if selected_score > eligible_scores[best_id]:
            raise ValueError(
                f"Candidate {experiment_id!r} is not the validation winner: "
                f"{best_id!r} has a lower validation {metric} "
                f"({eligible_scores[best_id]:.6g} vs {selected_score:.6g}). "
                f"Select {best_id!r}, or run an experiment that beats it."
            )

        action = arguments.get("deployment_action")
        active = store.active_model()
        incumbent = _canonical_model(active.get("model_name")) if active else None
        incumbent_evaluation = state["incumbent_evaluation"]
        if (
            active
            and incumbent_evaluation
            and incumbent_evaluation["version_id"] != active["version_id"]
        ):
            incumbent_evaluation = None
            state["incumbent_evaluation"] = None
        allowed_actions = ["no_deployment"]
        if incumbent is None:
            allowed_actions.insert(0, "deploy_initial")
        elif action != "no_deployment":
            candidate_source_path = candidate["source"]
            candidate_source = (
                Path(candidate_source_path).read_text(encoding="utf-8")
                if candidate_source_path
                else None
            )
            same_implementation = incumbent == candidate["model_name"]
            if is_generated_model(incumbent):
                incumbent_source = (
                    state["incumbent_source"] or load_incumbent_source(active)
                )
                same_implementation = candidate_source == incumbent_source

            if same_implementation:
                allowed_actions.insert(0, "retrain_incumbent")
            else:
                incumbent_score = (
                    _metric_value(
                        incumbent_evaluation["evaluation"], incumbent, metric
                    )
                    if incumbent_evaluation
                    else None
                )
                if incumbent_score is not None:
                    allowed_actions.insert(0, "retain_incumbent")
                    margin = float(config.get("promotion_improvement_margin", 0.02))
                    if selected_score < incumbent_score * (1 - margin):
                        allowed_actions.insert(0, "promote_challenger")
                elif arguments.get("deployment_action") != "no_deployment":
                    raise ValueError(
                        "Evaluate the active incumbent with evaluate_incumbent_model "
                        "before choosing a deployment action."
                    )

        rationale = arguments.get("rationale")
        if action not in allowed_actions:
            raise ValueError(
                f"Deployment action {action!r} is not allowed by validation and "
                f"incumbent safeguards; allowed actions are {allowed_actions}."
            )
        if not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("Explain the action using measured evidence.")
        return {
            "experiment_id": experiment_id,
            "model_name": candidate["model_name"],
            "deployment_action": action,
            "allowed_actions": allowed_actions,
            "rationale": rationale.strip(),
            "validation": outcome["validation"],
            "incumbent_version_id": active["version_id"] if active else None,
            "incumbent_validation": (
                _validation_summary(
                    incumbent_evaluation["evaluation"]
                )
                if incumbent_evaluation
                else None
            ),
        }

    return (
        {
            "inspect_prepared_data": inspect_prepared_data,
            "evaluate_baseline_models": evaluate_baselines,
            "evaluate_incumbent_model": evaluate_incumbent,
            "run_experiment": run_experiment,
            "evaluate_existing_candidate": evaluate_existing_candidate,
            "finish": finish,
        },
        state["evaluations"],
    )


def load_data_path(config: dict[str, Any]) -> Path:
    from ml.forecast_engine import resolve_data_path

    return resolve_data_path(config["data_file"])


def _refresh_source_data(config: dict[str, Any]) -> None:
    """Bring the Service Requests aggregate up to date with the canonical state.

    Runs before every forecast (including scheduled ones), so a new month's
    data is picked up automatically; it is a no-op when nothing new arrived.
    """

    from ingestion.refresh_service_requests_monthly_aggregate import (
        AGGREGATE_RELATIVE,
        refresh_monthly_aggregate,
    )

    data_path = load_data_path(config)
    if not data_path.as_posix().endswith(AGGREGATE_RELATIVE.as_posix()):
        return
    data_root = data_path.parents[len(AGGREGATE_RELATIVE.parts) - 1]
    try:
        report = refresh_monthly_aggregate(data_root)
    except Exception:
        LOGGER.exception("Refreshing the Service Requests monthly aggregate failed.")
        return
    if report["status"] == "refreshed":
        changes = ", ".join(
            f"{month} {counts['before']:,}->{counts['after']:,}"
            for month, counts in report["months"].items()
        )
        print(f"[forecasting] Refreshed monthly aggregate from canonical state: {changes}.", flush=True)
        if report["incomplete_last_month"]:
            print(
                f"[forecasting] WARNING: data for {report['incomplete_last_month']} stops before "
                "month end; rerun the reconciliation pull.",
                flush=True,
            )


def run_forecast_workflow(
    config_path: Path = DEFAULT_CONFIG,
    *,
    horizon: int | None = None,
    request: str | None = None,
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> dict[str, Any]:
    """Validate, compare, test, deploy, forecast, and persist one auditable run."""

    _prepare_output_directories()
    config_path = Path(config_path)
    config = load_config(config_path)
    agent_model = AGENT_MODEL
    config = _configure_target(
        config,
        target_column=target_column,
        group_filters=group_filters,
        aggregation=aggregation,
        weight_column=weight_column,
    )
    if horizon is not None:
        config["horizon"] = int(horizon)

    run_id = _output_id("agent", _scope_label(config))
    started_at = utc_now()
    registry_path = _registry_path(config)
    store = ForecastStore(registry_path)
    lock_key = str(registry_path.resolve())
    if not store.acquire_run_lock(lock_key, run_id):
        raise RuntimeError(
            f"A forecasting run for configuration '{config_path}' is already active."
        )
    run_dir = RUNS_DIR / run_id

    try:
        run_dir.mkdir(parents=True, exist_ok=False)
        print(
            f"[forecasting] Run {run_id}: loading prepared time-series data.",
            flush=True,
        )
        _refresh_source_data(config)
        series = load_time_series(config)
        actual_monitoring = store.log_actuals(series, config)
        fallback_evaluation = evaluate_candidates(
            series,
            {
                **config,
                "candidate_models": [
                    *REQUIRED_BASELINE_MODELS,
                    "seasonal_naive",
                ],
            },
            evaluate_final_test=False,
        )
        active_before = store.active_model()
        active_version_id = (
            active_before["version_id"] if active_before else None
        )
        print(
            f"[forecasting] Loaded {len(series)} observations; preparing agent tools.",
            flush=True,
        )
        group_request = ", ".join(
            f"{column}={value}"
            for column, value in config.get("filters", {}).items()
        )
        user_request = (request or "").strip() or (
            f"Forecast {config['target_column']}"
            + (f" for {group_request}" if group_request else "")
            + " for the next "
            f"{config.get('horizon', 3)} {config.get('frequency', 'MS')} periods."
        )
        tool_handlers, evaluations = _make_agent_tools(
            series=series,
            config=config,
            run_id=run_id,
            store=store,
            request=user_request,
            precomputed_baseline=fallback_evaluation,
        )

        progress_path = EXPERIMENTS_DIR / run_id / "agent_progress.jsonl"

        def record_agent_progress(message: str) -> None:
            with progress_path.open("a", encoding="utf-8") as progress_file:
                json.dump(
                    {"timestamp": utc_now(), "message": message},
                    progress_file,
                    ensure_ascii=False,
                )
                progress_file.write("\n")
                progress_file.flush()

        fallback_used = False
        fallback_error = None
        try:
            ensure_agent_available(agent_model)
            agent_session = run_ollama_tool_loop(
                user_request=user_request,
                model=agent_model,
                tool_handlers=tool_handlers,
                progress_callback=record_agent_progress,
            )
            finish = agent_session.get("finish")
            if not isinstance(finish, dict):
                raise ValueError("The LLM agent did not return a valid finish result.")
            selected_experiment_id = finish["experiment_id"]
            selected_candidate = evaluations[selected_experiment_id]
            selected_model = selected_candidate["model_name"]
            selected_evaluation = selected_candidate["evaluation"]
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            selected_model = _best_builtin_model(fallback_evaluation)
            if selected_model is None:
                raise RuntimeError(
                    "The LLM agent failed and no built-in candidate passed validation."
                ) from error
            fallback_used = True
            fallback_error = f"{type(error).__name__}: {error}"
            selected_experiment_id = f"builtin:{selected_model}"
            selected_evaluation = fallback_evaluation
            selected_candidate = {
                "model_name": selected_model,
                "evaluation": fallback_evaluation,
                "source": None,
            }
            evaluations[selected_experiment_id] = selected_candidate
            finish = {
                "experiment_id": selected_experiment_id,
                "rationale": (
                    f"The LLM agent failed ({fallback_error}); the best validated "
                    "built-in model is saved as a flagged fallback for scoring."
                ),
                "deployment_action": "fallback_save",
                "incumbent_version_id": active_version_id,
            }
            agent_session = {
                "tool_calls": 0,
                "tool_trace": [],
                "interaction_id": None,
            }
            LOGGER.warning(
                "LLM forecast selection failed for run %s; using flagged built-in "
                "fallback %s: %s",
                run_id,
                selected_model,
                fallback_error,
            )
        result = dict(selected_evaluation)
        result["selected_model"] = selected_model
        result["rationale"] = finish["rationale"]
        deployment_action = finish["deployment_action"]
        if finish.get("incumbent_version_id") != active_version_id:
            raise RuntimeError(
                "The active model changed while the agent was evaluating candidates. "
                "Rerun forecasting so the challenger comparison uses the current incumbent."
            )
        incumbent = _canonical_model(active_before.get("model_name")) if active_before else None
        if fallback_used:
            deployed_model = None
            promote = False
        elif deployment_action == "retain_incumbent":
            deployed_model = incumbent
            promote = False
        elif deployment_action == "no_deployment":
            deployed_model = None
            promote = False
        else:
            deployed_model = selected_model
            promote = True
        promotion_reason = finish["rationale"]
        source_path = selected_candidate["source"]
        generated_source = (
            Path(source_path).read_text(encoding="utf-8")
            if source_path
            else None
        )
        deployed_source = generated_source
        if (
            deployment_action == "retain_incumbent"
            and is_generated_model(deployed_model)
            and active_before
        ):
            active_artifact = joblib.load(active_before["artifact_path"])
            deployed_source = active_artifact.parameters.get("generated_source")
            if not deployed_source:
                raise ValueError(
                    "The active generated forecasting model has no saved source code."
                )
        deployed_validation_metrics: dict[str, Any] = {}
        if fallback_used:
            deployed_validation_metrics = (
                result["models"].get(selected_model, {}).get("validation", {})
            )
            if not deployed_validation_metrics:
                raise ValueError(
                    f"Fallback model {selected_model!r} has no validation metrics."
                )
            result["deployed_validation_metrics"] = deployed_validation_metrics
        elif deployed_model is not None:
            if deployment_action == "retain_incumbent":
                incumbent_evaluation = finish.get("incumbent_validation") or {}
                incumbent_outcome = incumbent_evaluation.get("models", {}).get(
                    deployed_model, {}
                )
                if incumbent_outcome.get("status") != "evaluated":
                    raise ValueError(
                        "The retained incumbent has no successful validation "
                        "results for this run."
                    )
                deployed_validation_metrics = incumbent_outcome.get("validation", {})
                result["incumbent_validation"] = incumbent_evaluation
            else:
                deployed_outcome = result["models"].get(deployed_model, {})
                deployed_validation_metrics = deployed_outcome.get("validation", {})
            if not deployed_validation_metrics:
                raise ValueError(
                    f"Deployed model {deployed_model!r} has no validation metrics."
                )
            result["deployed_validation_metrics"] = deployed_validation_metrics
        experiment_evidence = {}
        for experiment_id, candidate in evaluations.items():
            experiment_evidence[experiment_id] = _validation_summary(
                candidate["evaluation"]
            )
        result["agent_decisions"] = {
            "model": agent_model,
            "request": user_request,
            "tool_calls": agent_session["tool_calls"],
            "tool_trace": agent_session["tool_trace"],
            "interaction_id": agent_session["interaction_id"],
            "selected_experiment_id": selected_experiment_id,
            "deployment": {
                "action": deployment_action,
                "rationale": promotion_reason,
            },
            "experiments": experiment_evidence,
            "execution": {
                "worker_process": True,
                "memory_limit_bytes": 512 * 1024 * 1024,
                "cpu_time_limit_seconds": 20,
                "wall_time_limit_seconds": 30,
                "process_limit": 2,
                "code_policy": "restricted Python AST and safe builtins",
            },
        }
        result["selected_model"] = selected_model
        result["deployment_action"] = deployment_action
        result["reliable"] = selected_model is not None
        result["fallback_used"] = fallback_used
        if fallback_used:
            result["fallback"] = {
                "model": selected_model,
                "reason": fallback_error,
                "saved_for_scoring": True,
                "promoted": False,
            }
        if selected_model is None:
            result["rationale"] = (
                "The agent did not select a successfully evaluated forecasting candidate."
            )
        else:
            test_horizon = int(config.get("test_horizon", config["horizon"]))
            test_training = series.iloc[:-test_horizon]
            test_actual = series.iloc[-test_horizon:]
            test_model = deployed_model or selected_model
            test_source = (
                deployed_source if is_generated_model(test_model) else None
            )
            try:
                print(
                    f"[forecasting] Evaluating selected model {test_model} "
                    f"on the untouched {test_horizon}-period final test.",
                    flush=True,
                )
                test_forecast, _ = forecast_with_model(
                    test_model,
                    test_training,
                    config,
                    horizon=test_horizon,
                    generated_source=test_source,
                )
                test_metrics = calculate_metrics(
                    test_actual.to_numpy(),
                    test_forecast["prediction"].to_numpy(),
                )
                result["test_metrics"] = test_metrics
                result["test_forecasts"] = [
                    {
                        "timestamp": timestamp.isoformat(),
                        "actual": float(actual),
                        "prediction": float(prediction),
                    }
                    for timestamp, actual, prediction in zip(
                        test_actual.index,
                        test_actual.to_numpy(),
                        test_forecast["prediction"].to_numpy(),
                    )
                ]
                result["test_model"] = test_model
            except Exception as error:
                result["models"].setdefault(test_model, {})["test_error"] = (
                    f"{type(error).__name__}: {error}"
                )
                result["selected_model"] = None
                selected_model = None
                result["reliable"] = False
                result["rationale"] = (
                    "The agent selected a model from validation evidence, but it failed "
                    "when evaluated on the untouched final test; no model was deployed."
                )
        for row in result["comparison"]:
            row["selected"] = row["model"] == result["selected_model"]
            for metric in ("mae", "rmse", "smape"):
                row.pop(f"test_{metric}", None)
            if row["model"] == result.get("test_model") and result.get("test_metrics"):
                row.update(
                    {
                        f"test_{metric}": value
                        for metric, value in result["test_metrics"].items()
                    }
                )
        if (
            deployment_action == "retain_incumbent"
            and deployed_model
            and not any(row["model"] == deployed_model for row in result["comparison"])
        ):
            incumbent_row: dict[str, Any] = {
                "model": deployed_model,
                "status": "evaluated",
                "selected": False,
                "error": None,
            }
            for metric in ("mae", "rmse", "smape"):
                values = deployed_validation_metrics.get(metric, {})
                incumbent_row[f"validation_{metric}_mean"] = values.get("mean")
                incumbent_row[f"validation_{metric}_std"] = values.get("std")
            if result.get("test_model") == deployed_model and result.get("test_metrics"):
                incumbent_row.update(
                    {
                        f"test_{metric}": value
                        for metric, value in result["test_metrics"].items()
                    }
                )
            result["comparison"].append(incumbent_row)
        result["run_id"] = run_id
        result["created_at_utc"] = utc_now()
        result["configuration"] = config
        result["data_quality"] = {
            "observations": len(series),
            "first_timestamp": series.index[0].isoformat(),
            "last_timestamp": series.index[-1].isoformat(),
            "frequency": config.get("frequency", "MS"),
            "missing_values": int(series.isna().sum()),
            "excluded_incomplete_period": series.attrs.get("excluded_incomplete_period"),
        }
        result["forecast_monitoring"] = actual_monitoring
        result["retraining_signal"] = any(
            metric.get("deterioration_alert", False)
            for horizon_metrics in actual_monitoring[
                "rolling_performance_by_horizon"
            ].values()
            for metric in horizon_metrics
        )
        result["retraining_signal_reason"] = (
            "Configured rolling performance deterioration threshold was exceeded "
            "for consecutive forecast windows."
            if result["retraining_signal"]
            else "No sustained configured performance deterioration was detected."
        )
        result["possible_level_shift"] = detect_possible_level_shift(series)
        result["monitoring_status"] = "manual run; scheduled monitoring is separate"
        result["forecast_model"] = selected_model
        if result.get("test_metrics") and deployed_validation_metrics:
            result["holdout_validation_guard"] = _holdout_to_validation_gate(
                result["test_metrics"],
                deployed_validation_metrics,
                config,
            )
        holdout_blocked = (
            promote
            and result.get("holdout_validation_guard", {}).get("status") == "blocked"
        )
        if holdout_blocked:
            deployed_model = None
            promote = False
            result["agent_decisions"]["safeguard"] = (
                "The candidate exceeded the configured holdout-to-validation MAE "
                "limit; its forecast will be saved inactive for scoring."
            )

        if (
            result["selected_model"] is None
            or deployment_action == "no_deployment"
        ):
            result["reliable"] = False
            result["deployment_status"] = "withheld; active model preserved"
            result["manager_summary"] = _build_manager_summary(
                series, result, config
            )
            (run_dir / "manager_summary.txt").write_text(
                result["manager_summary"], encoding="utf-8"
            )
            _write_json(run_dir / "results.json", result)
            store.record_unreliable(run_id, started_at, result)
            LOGGER.error("Forecast run %s is unreliable: %s", run_id, result["rationale"])
            return result

        save_inactive = fallback_used or holdout_blocked
        if deployed_model is None and not save_inactive:
            result["reliable"] = False
            result["deployment_status"] = "blocked; active model preserved"
            result["deployment_decision"] = promotion_reason
            _write_json(run_dir / "results.json", result)
            store.record_unreliable(run_id, started_at, result)
            return result

        forecast_model = selected_model if save_inactive else deployed_model
        if forecast_model is None:
            raise RuntimeError("No model is available to produce the forecast.")
        forecast, fitted_model = forecast_with_model(
            forecast_model,
            series,
            config,
            horizon=int(config["horizon"]),
            generated_source=deployed_source,
            validation_metrics=deployed_validation_metrics,
        )
        if promote or save_inactive:
            version_id = _output_id(_model_label(forecast_model), _scope_label(config))
            model_dir = MODELS_DIR / version_id
            model_dir.mkdir(parents=True, exist_ok=False)
            print(
                f"[forecasting] Saving run results and model artifacts to {OUTPUT_DIR}.",
                flush=True,
            )
            artifact_path = model_dir / "model.joblib"
        else:
            if active_before is None:
                raise RuntimeError("Cannot retain an incumbent when none is active.")
            version_id = active_before["version_id"]
            artifact_path = Path(active_before["artifact_path"])
            model_dir = artifact_path.parent
        metadata = {
            "version_id": version_id,
            "model_name": forecast_model,
            "created_at_utc": utc_now(),
            "forecast_origin": series.index[-1].isoformat(),
            "training_observations": len(series),
            "training_start": series.index[0].isoformat(),
            "training_end": series.index[-1].isoformat(),
            "forecast_horizon": int(config["horizon"]),
            "configuration": config,
            "agent_decisions": result["agent_decisions"],
            "model_parameters": fitted_model.parameters,
            "selection_rationale": result["rationale"],
            "promotion_reason": promotion_reason,
            "deployment_event": (
                "fallback_saved"
                if fallback_used
                else (
                    "holdout_gate_blocked"
                    if holdout_blocked
                    else (
                        "incumbent_retained"
                        if deployment_action == "retain_incumbent"
                        else (
                            "retrained_incumbent"
                            if deployed_model == (active_before or {}).get("model_name")
                            else "promoted"
                        )
                    )
                )
            ),
            "fallback": result.get("fallback"),
            "validation_metrics": deployed_validation_metrics,
            "final_test_metrics": (
                result["test_metrics"]
                if result.get("test_model") == forecast_model
                else None
            ),
        }
        if promote or save_inactive:
            joblib.dump(fitted_model, artifact_path)
            _write_json(model_dir / "metadata.json", metadata)

        result["deployed_model"] = deployed_model
        result["forecast_model"] = forecast_model
        result["deployment_decision"] = promotion_reason
        if fallback_used:
            result["deployment_status"] = (
                "flagged fallback forecast saved for scoring; active model preserved"
            )
            result["promotion_status"] = "fallback saved; not promoted"
        elif holdout_blocked:
            result["deployment_status"] = (
                "holdout safeguard blocked promotion; forecast saved inactive for scoring"
            )
            result["promotion_status"] = "blocked by holdout safeguard; not promoted"
        elif promote and active_before:
            result["promotion_status"] = (
                "incumbent retrained"
                if deployed_model == active_before["model_name"]
                else "challenger promoted"
            )
        elif promote:
            result["promotion_status"] = "initial model promoted"
        else:
            result["promotion_status"] = "incumbent retained"
        result["model_version"] = version_id if promote or save_inactive else None
        result["forecast_origin"] = series.index[-1].isoformat()
        result["forecast_horizon"] = len(forecast)
        result["forecasts"] = forecast.to_dict(orient="records")
        result["monitoring_status"] = (
            f"Scheduled interval: {config.get('monitoring_interval_minutes', 1440)} "
            "minutes; start with --serve"
        )
        result["manager_summary"] = _build_manager_summary(
            series, result, config
        )
        chart_path = run_dir / "forecast_chart.png"
        _write_forecast_chart(series, forecast, chart_path, config)
        result["forecast_chart"] = str(chart_path)
        (run_dir / "manager_summary.txt").write_text(
            result["manager_summary"], encoding="utf-8"
        )

        comparison = pd.DataFrame(result["comparison"])
        comparison.to_csv(run_dir / "model_comparison.csv", index=False)
        forecast.to_csv(run_dir / "forecasts.csv", index=False)
        series.rename("actual").rename_axis("timestamp").to_csv(
            run_dir / "historical_actuals.csv"
        )
        _write_json(run_dir / "results.json", result)

        model_version = store.commit_success(
            run_id=run_id,
            started_at=started_at,
            selected_model=result["selected_model"],
            deployed_model=deployed_model,
            forecast_model=forecast_model,
            register_inactive=save_inactive,
            promote=promote,
            version_id=version_id,
            artifact_path=artifact_path,
            result=result,
            forecast=forecast,
            history=series,
            metadata=metadata,
            expected_active_version_id=active_version_id,
            check_active_version=True,
        )
        result["model_version"] = model_version
        result["artifact_directory"] = str(model_dir)
        _write_json(run_dir / "results.json", result)
        LOGGER.info(
            "Forecast run %s completed using deployed model %s (version %s).",
            run_id,
            deployed_model,
            model_version,
        )
        return result
    except Exception as error:
        store.log_failure(run_id, started_at, error)
        LOGGER.exception("Forecast run %s failed.", run_id)
        raise
    finally:
        store.release_run_lock(lock_key, run_id)


def run_saved_model_forecast(
    config_path: Path = DEFAULT_CONFIG,
    *,
    horizon: int | None = None,
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> dict[str, Any]:
    """Reuse the active winning model to create a forecast without calling the LLM agent."""

    _prepare_output_directories()
    config_path = Path(config_path)
    config = _load_scoped_config(
        config_path,
        target_column=target_column,
        group_filters=group_filters,
        aggregation=aggregation,
        weight_column=weight_column,
    )
    if horizon is not None:
        if horizon < 1:
            raise ValueError("Forecast horizon must be at least one period.")
        config["horizon"] = int(horizon)

    run_id = _output_id("forecast-only", _scope_label(config))
    started_at = utc_now()
    registry_path = _registry_path(config)
    store = ForecastStore(registry_path)
    lock_key = str(registry_path.resolve())
    if not store.acquire_run_lock(lock_key, run_id):
        raise RuntimeError(
            f"A forecasting run for configuration '{config_path}' is already active."
        )

    try:
        active = store.active_model()
        if active is None:
            raise RuntimeError(
                "No winning model is saved for this target/group yet. Run the "
                "full agent forecast once before using --forecast-only."
            )
        artifact_path = Path(active["artifact_path"])
        if not artifact_path.is_file():
            raise FileNotFoundError(
                f"The saved winning model artifact is missing: {artifact_path}"
            )

        run_dir = RUNS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        print(
            f"[forecasting] Forecast-only run {run_id}: loading the saved "
            f"{active['model_name']} winner (version {active['version_id']}).",
            flush=True,
        )
        _refresh_source_data(config)
        series = load_time_series(config)
        actual_monitoring = store.log_actuals(series, config)
        model_artifact = joblib.load(artifact_path)
        stored_metadata = json.loads(active.get("metadata_json") or "{}")
        training_config = stored_metadata.get("configuration", {})
        model_config = dict(config)
        for key in (
            "seasonal_period",
            "prediction_interval_alpha",
            "arima_p",
            "arima_q",
            "sarima_seasonal_p",
            "sarima_seasonal_q",
            "xgboost_n_estimators",
            "xgboost_max_depth",
            "xgboost_learning_rate",
            "minimum_prediction",
        ):
            if key in training_config:
                model_config[key] = training_config[key]

        generated_source = None
        if is_generated_model(active["model_name"]):
            generated_source = model_artifact.parameters.get("generated_source")
            if not isinstance(generated_source, str) or not generated_source:
                raise ValueError(
                    "The saved winning generated model has no source code."
                )

        print(
            f"[forecasting] Fitting saved winner on {len(series)} current "
            "observations; the LLM agent will not be called.",
            flush=True,
        )
        validation_metrics = json.loads(active.get("metrics_json") or "{}")
        forecast, _ = forecast_with_model(
            active["model_name"],
            series,
            model_config,
            horizon=int(config.get("horizon", 3)),
            generated_source=generated_source,
            validation_metrics=validation_metrics,
        )
        stored_rationale = stored_metadata.get("selection_rationale") or (
            "Reused the active model version saved by a previous agent run."
        )
        result: dict[str, Any] = {
            "run_id": run_id,
            "created_at_utc": utc_now(),
            "selected_model": active["model_name"],
            "deployed_model": active["model_name"],
            "model_version": active["version_id"],
            "forecast_only": True,
            "reliable": True,
            "deployment_status": "existing winning model reused; no promotion",
            "deployment_decision": (
                "Used the already selected active model; agent selection was not rerun."
            ),
            "rationale": stored_rationale,
            "configuration": config,
            "data_quality": {
                "observations": len(series),
                "first_timestamp": series.index[0].isoformat(),
                "last_timestamp": series.index[-1].isoformat(),
                "frequency": config.get("frequency", "MS"),
                "missing_values": int(series.isna().sum()),
                "excluded_incomplete_period": series.attrs.get("excluded_incomplete_period"),
            },
            "deployed_validation_metrics": validation_metrics,
            "models": {
                active["model_name"]: {
                    "status": "evaluated in the model-selection run",
                    "validation": validation_metrics,
                }
            },
            "forecast_monitoring": actual_monitoring,
            "possible_level_shift": detect_possible_level_shift(series),
            "forecast_origin": series.index[-1].isoformat(),
            "forecast_horizon": len(forecast),
            "forecasts": forecast.to_dict(orient="records"),
            "agent_decisions": {
                "mode": "forecast_only",
                "llm_called": False,
                "model_version_id": active["version_id"],
                "selection_rationale": stored_rationale,
            },
        }
        result["retraining_signal"] = any(
            metric.get("deterioration_alert", False)
            for horizon_metrics in actual_monitoring[
                "rolling_performance_by_horizon"
            ].values()
            for metric in horizon_metrics
        )
        result["retraining_signal_reason"] = (
            "Configured rolling performance deterioration threshold was exceeded "
            "for consecutive forecast windows."
            if result["retraining_signal"]
            else "No sustained configured performance deterioration was detected."
        )
        result["monitoring_status"] = (
            f"Scheduled interval: {config.get('monitoring_interval_minutes', 1440)} "
            "minutes; start with --serve"
        )
        summary = _build_manager_summary(series, result, config)
        result["manager_summary"] = (
            summary
            + "\nThis forecast reused the saved winning model. The LLM agent did not "
            "rerun model selection, and no new final holdout evaluation was run."
        )
        chart_path = run_dir / "forecast_chart.png"
        result["forecast_chart"] = str(chart_path)
        metadata = {
            "version_id": active["version_id"],
            "model_name": active["model_name"],
            "created_at_utc": utc_now(),
            "forecast_origin": series.index[-1].isoformat(),
            "training_observations": len(series),
            "forecast_horizon": len(forecast),
            "configuration": config,
            "deployment_event": "forecast_only",
            "promotion_reason": result["deployment_decision"],
            "agent_decisions": result["agent_decisions"],
            "validation_metrics": validation_metrics,
            "final_test_metrics": None,
        }
        _write_forecast_chart(series, forecast, chart_path, config)
        (run_dir / "manager_summary.txt").write_text(
            result["manager_summary"], encoding="utf-8"
        )
        forecast.to_csv(run_dir / "forecasts.csv", index=False)
        series.rename("actual").rename_axis("timestamp").to_csv(
            run_dir / "historical_actuals.csv"
        )
        _write_json(run_dir / "results.json", result)
        print(
            f"[forecasting] Saved forecast-only chart and results under {run_dir}.",
            flush=True,
        )
        store.commit_success(
            run_id=run_id,
            started_at=started_at,
            selected_model=active["model_name"],
            deployed_model=active["model_name"],
            promote=False,
            version_id=active["version_id"],
            artifact_path=artifact_path,
            result=result,
            forecast=forecast,
            history=series,
            metadata=metadata,
            expected_active_version_id=active["version_id"],
            check_active_version=True,
        )
        result["artifact_directory"] = str(run_dir)
        _write_json(run_dir / "results.json", result)
        return result
    except Exception as error:
        store.log_failure(run_id, started_at, error)
        LOGGER.exception("Forecast-only run %s failed.", run_id)
        raise
    finally:
        store.release_run_lock(lock_key, run_id)


def _load_scoped_config(
    config_path: Path,
    *,
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> dict[str, Any]:
    config = load_config(config_path)
    return _configure_target(
        config,
        target_column=target_column,
        group_filters=group_filters,
        aggregation=aggregation,
        weight_column=weight_column,
    )


def get_status(
    config_path: Path = DEFAULT_CONFIG,
    *,
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> dict[str, Any]:
    _prepare_output_directories()
    config = _load_scoped_config(
        config_path,
        target_column=target_column,
        group_filters=group_filters,
        aggregation=aggregation,
        weight_column=weight_column,
    )
    return ForecastStore(_registry_path(config)).status()


def rollback_model(
    version_id: str,
    config_path: Path = DEFAULT_CONFIG,
    *,
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> dict[str, Any]:
    _prepare_output_directories()
    config = _load_scoped_config(
        config_path,
        target_column=target_column,
        group_filters=group_filters,
        aggregation=aggregation,
        weight_column=weight_column,
    )
    store = ForecastStore(_registry_path(config))
    model = store.model_version(version_id)
    if model is None:
        raise ValueError(f"Unknown model version: {version_id}")
    artifact_path = Path(model["artifact_path"])
    if not artifact_path.is_file():
        raise FileNotFoundError(
            f"Cannot activate model version because its artifact is missing: {artifact_path}"
        )
    return store.rollback(version_id)


def scheduled_forecast_job(
    config_path: str = str(DEFAULT_CONFIG),
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> None:
    """APScheduler entry point; max_instances=1 prevents overlapping runs."""

    try:
        run_forecast_workflow(
            Path(config_path),
            target_column=target_column,
            group_filters=group_filters,
            aggregation=aggregation,
            weight_column=weight_column,
        )
        from database.importer import sync_outputs

        sync_outputs(project_dir=ML_DIR.parent)
    except Exception:
        LOGGER.exception("Scheduled CitySignal forecasting run failed.")


def monitoring_heartbeat(database_path: str, config_key: str) -> None:
    ForecastStore(Path(database_path)).monitoring_heartbeat(config_key)


def start_monitoring(
    config_path: Path = DEFAULT_CONFIG,
    *,
    target_column: str | None = None,
    group_filters: dict[str, str] | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> None:
    """Start the persistent APScheduler job store and run scheduled workflows."""

    from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
    from apscheduler.schedulers.blocking import BlockingScheduler

    config = _load_scoped_config(
        config_path,
        target_column=target_column,
        group_filters=group_filters,
        aggregation=aggregation,
        weight_column=weight_column,
    )
    interval = int(config.get("monitoring_interval_minutes", 1440))
    if interval < 1:
        raise ValueError("monitoring_interval_minutes must be at least one.")
    ensure_agent_available(AGENT_MODEL)

    _prepare_output_directories()
    registry_path = _registry_path(config)
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    database_url = f"sqlite:///{registry_path.as_posix()}"
    scheduler = BlockingScheduler(
        jobstores={"default": SQLAlchemyJobStore(url=database_url)}
    )
    config_key = str(Path(config_path).resolve())
    config_id = hashlib.sha256(config_key.encode("utf-8")).hexdigest()[:12]
    forecast_job_id = f"citysignal_forecasting_{config_id}"
    heartbeat_job_id = f"citysignal_heartbeat_{config_id}"
    scheduler.add_job(
        "ml.forecast_service:scheduled_forecast_job",
        trigger="interval",
        minutes=interval,
        id=forecast_job_id,
        args=[
            str(config_path.resolve()),
            target_column,
            group_filters,
            aggregation,
            weight_column,
        ],
        max_instances=1,
        coalesce=True,
        misfire_grace_time=interval * 60,
        replace_existing=True,
    )
    scheduler.add_job(
        "ml.forecast_service:monitoring_heartbeat",
        trigger="interval",
        seconds=30,
        id=heartbeat_job_id,
        args=[str(registry_path), config_key],
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    store = ForecastStore(registry_path)
    store.update_monitoring(config_key, interval, active=True)
    LOGGER.info(
        "Persistent CitySignal forecast monitoring started; interval=%s minute(s).",
        interval,
    )
    try:
        scheduler.start()
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        store.update_monitoring(config_key, interval, active=False)
