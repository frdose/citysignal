"""SQLite persistence, model version registry, forecast scoring, and rollback."""

from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
import time
from typing import Any, Generator

import numpy as np
import pandas as pd


ML_OUTPUTS_DIR = Path(__file__).resolve().parent / "ml_outputs"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _relocate_artifact_path(stored: str) -> str:
    """Map an absolute path saved on another machine onto this project's ml_outputs."""

    if Path(stored).is_file():
        return stored
    parts = PureWindowsPath(stored).parts
    if "ml_outputs" not in parts:
        return stored
    index = len(parts) - 1 - parts[::-1].index("ml_outputs")
    local = ML_OUTPUTS_DIR.joinpath(*parts[index + 1 :])
    return str(local) if local.is_file() else stored


def _model_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    model = dict(row)
    model["artifact_path"] = _relocate_artifact_path(model["artifact_path"])
    return model


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def alert_limit(
    config: dict[str, Any], reference_mae: float | None
) -> tuple[float | None, str | None]:
    """Deterioration alert limit for one scope, and how it was set.

    A fixed `max_rolling_mae` applies to every scope run with this config, so a
    limit sized for DOT (~8,000 requests a month) would fire on normal citywide
    error (~90,000 a month). Leave it empty and set `max_rolling_mae_multiple`
    instead: the limit is then that multiple of the scope's own active model's
    holdout MAE, so each registry gets a limit that fits its scale.
    """

    fixed = config.get("max_rolling_mae")
    if fixed is not None:
        return float(fixed), "fixed max_rolling_mae"
    multiple = config.get("max_rolling_mae_multiple")
    if multiple and reference_mae:
        return float(multiple) * reference_mae, (
            f"{float(multiple):g}x the active model's holdout MAE ({reference_mae:,.0f})"
        )
    return None, None


class ForecastStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS forecast_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    status TEXT NOT NULL,
                    selected_model TEXT,
                    deployed_model TEXT,
                    version_id TEXT,
                    explanation TEXT,
                    result_json TEXT,
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS model_versions (
                    version_id TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    artifact_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 0,
                    metrics_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    version_id TEXT,
                    details_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS forecasts (
                    forecast_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    version_id TEXT NOT NULL,
                    forecast_origin TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    target_timestamp TEXT NOT NULL,
                    horizon INTEGER NOT NULL,
                    prediction REAL NOT NULL,
                    lower_95 REAL,
                    upper_95 REAL,
                    actual REAL,
                    absolute_error REAL,
                    squared_error REAL,
                    evaluated INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (run_id) REFERENCES forecast_runs(run_id),
                    FOREIGN KEY (version_id) REFERENCES model_versions(version_id),
                    UNIQUE (run_id, target_timestamp)
                );
                CREATE INDEX IF NOT EXISTS idx_forecasts_pending
                    ON forecasts(evaluated, target_timestamp);
                CREATE TABLE IF NOT EXISTS model_performance_checks (
                    model_name TEXT NOT NULL,
                    horizon INTEGER NOT NULL,
                    window_end TEXT NOT NULL,
                    mae REAL NOT NULL,
                    within_threshold INTEGER NOT NULL,
                    PRIMARY KEY (model_name, horizon, window_end)
                );
                CREATE TABLE IF NOT EXISTS forecast_run_locks (
                    config_key TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    lease_expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS monitoring_configurations (
                    config_key TEXT PRIMARY KEY,
                    interval_minutes INTEGER NOT NULL,
                    active INTEGER NOT NULL DEFAULT 0,
                    lease_expires REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def acquire_run_lock(
        self,
        config_key: str,
        owner: str,
        lease_seconds: int = 14400,
    ) -> bool:
        now = time.time()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT OR IGNORE INTO forecast_run_locks "
                "(config_key, owner, lease_expires) VALUES (?, ?, 0)",
                (config_key, owner),
            )
            updated = connection.execute(
                """
                UPDATE forecast_run_locks
                SET owner = ?, lease_expires = ?
                WHERE config_key = ? AND (lease_expires <= ? OR owner = ?)
                """,
                (owner, now + lease_seconds, config_key, now, owner),
            )
            return updated.rowcount == 1

    def release_run_lock(self, config_key: str, owner: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM forecast_run_locks WHERE config_key = ? AND owner = ?",
                (config_key, owner),
            )

    def update_monitoring(
        self,
        config_key: str,
        interval_minutes: int,
        active: bool,
        lease_seconds: int = 120,
    ) -> None:
        lease_expires = time.time() + lease_seconds if active else 0
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO monitoring_configurations
                (config_key, interval_minutes, active, lease_expires, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(config_key) DO UPDATE SET
                    interval_minutes = excluded.interval_minutes,
                    active = excluded.active,
                    lease_expires = excluded.lease_expires,
                    updated_at = excluded.updated_at
                """,
                (config_key, interval_minutes, int(active), lease_expires, utc_now()),
            )

    def monitoring_heartbeat(self, config_key: str, lease_seconds: int = 120) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE monitoring_configurations
                SET active = 1, lease_expires = ?, updated_at = ?
                WHERE config_key = ?
                """,
                (time.time() + lease_seconds, utc_now(), config_key),
            )

    def active_model(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM model_versions WHERE active = 1"
            ).fetchone()
        return _model_row(row)

    def model_version(self, version_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM model_versions WHERE version_id = ?",
                (version_id,),
            ).fetchone()
        return _model_row(row)

    def rollback(self, version_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            target = connection.execute(
                "SELECT * FROM model_versions WHERE version_id = ?",
                (version_id,),
            ).fetchone()
            if target is None:
                raise ValueError(f"Unknown model version: {version_id}")
            previous = connection.execute(
                "SELECT version_id FROM model_versions WHERE active = 1"
            ).fetchone()
            connection.execute("UPDATE model_versions SET active = 0 WHERE active = 1")
            connection.execute(
                "UPDATE model_versions SET active = 1 WHERE version_id = ?",
                (version_id,),
            )
            connection.execute(
                "INSERT INTO model_events "
                "(occurred_at, event_type, version_id, details_json) VALUES (?, ?, ?, ?)",
                (
                    utc_now(),
                    "rollback",
                    version_id,
                    json.dumps(
                        {
                            "previous_version_id": (
                                previous["version_id"] if previous else None
                            )
                        }
                    ),
                ),
            )
        return _model_row(target)

    def log_failure(self, run_id: str, started_at: str, error: Exception) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO forecast_runs
                (run_id, started_at, completed_at, status, error)
                VALUES (?, ?, ?, 'failed', ?)
                """,
                (
                    run_id,
                    started_at,
                    utc_now(),
                    f"{type(error).__name__}: {error}",
                ),
            )
            connection.execute(
                "INSERT INTO model_events "
                "(occurred_at, event_type, details_json) VALUES (?, ?, ?)",
                (
                    utc_now(),
                    "run_failed",
                    json.dumps({"run_id": run_id, "error": str(error)}),
                ),
            )

    def record_unreliable(
        self,
        run_id: str,
        started_at: str,
        result: dict[str, Any],
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO forecast_runs
                (run_id, started_at, completed_at, status, selected_model,
                 explanation, result_json)
                VALUES (?, ?, ?, 'unreliable', ?, ?, ?)
                """,
                (
                    run_id,
                    started_at,
                    utc_now(),
                    result.get("selected_model"),
                    result.get("rationale"),
                    json.dumps(_json_safe(result), allow_nan=False),
                ),
            )
            connection.execute(
                "INSERT INTO model_events "
                "(occurred_at, event_type, details_json) VALUES (?, ?, ?)",
                (
                    utc_now(),
                    "unreliable_forecast",
                    json.dumps(
                        {
                            "run_id": run_id,
                            "rationale": result.get("rationale"),
                        }
                    ),
                ),
            )

    def log_actuals(
        self,
        series: pd.Series,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        actual_by_timestamp = {
            timestamp.isoformat(): float(value)
            for timestamp, value in series.items()
        }
        evaluated = []
        rescored = []
        with self._connect() as connection:
            # Re-score forecasts whose month has since been reloaded with a different
            # value (e.g. scored against a partial pull), so no score stays stuck on
            # incomplete data. Their performance checks are rebuilt below.
            scored = connection.execute(
                "SELECT f.forecast_id, f.target_timestamp, f.prediction, f.actual, m.model_name "
                "FROM forecasts AS f LEFT JOIN model_versions AS m ON m.version_id = f.version_id "
                "WHERE f.evaluated = 1"
            ).fetchall()
            for row in scored:
                actual = actual_by_timestamp.get(row["target_timestamp"])
                if actual is None or row["actual"] is None or abs(actual - float(row["actual"])) < 0.5:
                    continue
                error = float(row["prediction"]) - actual
                connection.execute(
                    "UPDATE forecasts SET actual = ?, absolute_error = ?, squared_error = ? "
                    "WHERE forecast_id = ?",
                    (actual, abs(error), error**2, row["forecast_id"]),
                )
                connection.execute(
                    "DELETE FROM model_performance_checks WHERE model_name = ? AND window_end >= ?",
                    (row["model_name"], row["target_timestamp"]),
                )
                rescored.append(
                    {
                        "timestamp": row["target_timestamp"],
                        "previous_actual": float(row["actual"]),
                        "actual": actual,
                        "prediction": float(row["prediction"]),
                        "absolute_error": abs(error),
                    }
                )
            pending = connection.execute(
                "SELECT forecast_id, target_timestamp, prediction "
                "FROM forecasts WHERE evaluated = 0"
            ).fetchall()
            for row in pending:
                actual = actual_by_timestamp.get(row["target_timestamp"])
                if actual is None:
                    continue
                error = float(row["prediction"]) - actual
                connection.execute(
                    """
                    UPDATE forecasts
                    SET actual = ?, absolute_error = ?, squared_error = ?, evaluated = 1
                    WHERE forecast_id = ?
                    """,
                    (actual, abs(error), error**2, row["forecast_id"]),
                )
                evaluated.append(
                    {
                        "timestamp": row["target_timestamp"],
                        "actual": actual,
                        "prediction": float(row["prediction"]),
                        "absolute_error": abs(error),
                    }
                )
            recent = connection.execute(
                """
                SELECT f.version_id, m.model_name, f.horizon, f.target_timestamp,
                       f.actual, f.prediction
                FROM forecasts AS f
                JOIN model_versions AS m ON m.version_id = f.version_id
                WHERE f.evaluated = 1
                """
                "ORDER BY forecast_id DESC LIMIT 100"
            ).fetchall()
            reference_mae = self._active_holdout_mae(connection)

        threshold, threshold_basis = alert_limit(config, reference_mae)
        window_size = max(1, int(config.get("rolling_performance_window", 6)))
        consecutive_required = max(
            1,
            int(config.get("deterioration_consecutive_windows", 3)),
        )
        grouped: dict[tuple[str, int], list[sqlite3.Row]] = {}
        for row in recent:
            grouped.setdefault((row["model_name"], row["horizon"]), []).append(row)

        rolling_by_horizon: dict[str, Any] = {}
        with self._connect() as connection:
            for (model_name, horizon), rows in grouped.items():
                sample = rows[:window_size]
                actual = [float(row["actual"]) for row in sample]
                predicted = [float(row["prediction"]) for row in sample]
                absolute_errors = [
                    abs(prediction - value)
                    for value, prediction in zip(actual, predicted)
                ]
                denominators = [
                    abs(value) + abs(prediction)
                    for value, prediction in zip(actual, predicted)
                ]
                smape = [
                    (2 * error / denominator * 100 if denominator else 0.0)
                    for error, denominator in zip(absolute_errors, denominators)
                ]
                mae = sum(absolute_errors) / len(sample)
                rmse = (
                    sum((prediction - value) ** 2 for value, prediction in zip(actual, predicted))
                    / len(sample)
                ) ** 0.5
                latest_period = rows[0]["target_timestamp"]
                alert = False
                if threshold is not None and len(sample) >= window_size:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO model_performance_checks
                        (model_name, horizon, window_end, mae, within_threshold)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            model_name,
                            horizon,
                            latest_period,
                            mae,
                            int(mae <= float(threshold)),
                        ),
                    )
                    checks = connection.execute(
                        """
                        SELECT within_threshold FROM model_performance_checks
                        WHERE model_name = ? AND horizon = ?
                        ORDER BY window_end DESC LIMIT ?
                        """,
                        (model_name, horizon, consecutive_required),
                    ).fetchall()
                    alert = (
                        len(checks) == consecutive_required
                        and all(not bool(check["within_threshold"]) for check in checks)
                    )
                rolling_by_horizon.setdefault(str(horizon), []).append(
                    {
                        "model_name": model_name,
                        "matched_forecasts": len(sample),
                        "window_end": latest_period,
                        "mae": mae,
                        "rmse": rmse,
                        "smape": sum(smape) / len(smape),
                        "deterioration_alert": alert,
                    }
                )

        return {
            "newly_evaluated": evaluated,
            "rescored": rescored,
            "rolling_performance_by_horizon": rolling_by_horizon,
            "max_rolling_mae": threshold,
            "max_rolling_mae_basis": threshold_basis,
            "deterioration_consecutive_windows": consecutive_required,
        }

    @staticmethod
    def _active_holdout_mae(connection: sqlite3.Connection) -> float | None:
        """Holdout-test MAE of this registry's active model, from the run that selected it."""

        active = connection.execute(
            "SELECT version_id FROM model_versions WHERE active = 1"
        ).fetchone()
        if not active:
            return None
        rows = connection.execute(
            "SELECT result_json FROM forecast_runs WHERE status = 'complete' AND version_id = ? "
            "ORDER BY started_at DESC",
            (active["version_id"],),
        ).fetchall()
        for row in rows:
            try:
                mae = (json.loads(row["result_json"] or "{}").get("test_metrics") or {}).get("mae")
            except ValueError:
                continue
            if mae is not None and float(mae) > 0:
                return float(mae)
        return None

    def alert_limit(self, config: dict[str, Any]) -> tuple[float | None, str | None]:
        with self._connect() as connection:
            return alert_limit(config, self._active_holdout_mae(connection))

    def commit_success(
        self,
        *,
        run_id: str,
        started_at: str,
        selected_model: str,
        deployed_model: str | None,
        forecast_model: str | None = None,
        register_inactive: bool = False,
        promote: bool,
        version_id: str,
        artifact_path: Path,
        result: dict[str, Any],
        forecast: pd.DataFrame,
        history: pd.Series,
        metadata: dict[str, Any],
        expected_active_version_id: str | None = None,
        check_active_version: bool = False,
    ) -> str:
        now = utc_now()
        model_version = version_id
        model_name = forecast_model or deployed_model
        if model_name is None:
            raise ValueError("A forecast model is required to save forecast rows.")
        with self._connect() as connection:
            current = connection.execute(
                "SELECT version_id, model_name FROM model_versions WHERE active = 1"
            ).fetchone()
            if check_active_version:
                actual_version_id = current["version_id"] if current else None
                if actual_version_id != expected_active_version_id:
                    raise RuntimeError(
                        "The active model changed before this forecast run could "
                        "be committed; rerun against the current incumbent."
                    )
            if promote:
                connection.execute("UPDATE model_versions SET active = 0 WHERE active = 1")
            if promote or register_inactive:
                connection.execute(
                    """
                    INSERT INTO model_versions
                    (version_id, model_name, artifact_path, created_at, active,
                     metrics_json, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        version_id,
                        model_name,
                        str(artifact_path),
                        now,
                        int(promote),
                        json.dumps(
                            _json_safe(
                                result.get("deployed_validation_metrics")
                                or result["models"].get(model_name, {}).get(
                                    "validation", {}
                                ),
                            ),
                            allow_nan=False,
                        ),
                        json.dumps(_json_safe(metadata), allow_nan=False),
                    ),
                )
                connection.execute(
                    "INSERT INTO model_events "
                    "(occurred_at, event_type, version_id, details_json) VALUES (?, ?, ?, ?)",
                    (
                        now,
                        metadata.get(
                            "deployment_event",
                            "promoted" if promote else "fallback_saved",
                        ),
                        version_id,
                        json.dumps(
                            {
                                "model": model_name,
                                "reason": metadata["promotion_reason"],
                                "previous_version_id": (
                                    current["version_id"] if current else None
                                ),
                            }
                        ),
                    ),
                )
                model_version = version_id
            elif current:
                model_version = current["version_id"]

            stored_result = dict(result)
            stored_result["deployed_model"] = deployed_model
            stored_result["forecast_model"] = model_name
            stored_result["model_version"] = model_version
            connection.execute(
                """
                INSERT INTO forecast_runs
                (run_id, started_at, completed_at, status, selected_model,
                 deployed_model, version_id, explanation, result_json)
                VALUES (?, ?, ?, 'complete', ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    started_at,
                    now,
                    selected_model,
                    deployed_model,
                    model_version,
                    metadata["promotion_reason"],
                    json.dumps(_json_safe(stored_result), allow_nan=False),
                ),
            )
            origin = history.index[-1].isoformat()
            for step, row in enumerate(forecast.itertuples(index=False), start=1):
                lower = float(row.lower_95) if pd.notna(row.lower_95) else None
                upper = float(row.upper_95) if pd.notna(row.upper_95) else None
                connection.execute(
                    """
                    INSERT INTO forecasts
                    (run_id, version_id, forecast_origin, generated_at,
                     target_timestamp, horizon, prediction, lower_95, upper_95)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        model_version,
                        origin,
                        now,
                        row.timestamp.isoformat(),
                        step,
                        float(row.prediction),
                        lower,
                        upper,
                    ),
                )
        return model_version

    def status(self) -> dict[str, Any]:
        with self._connect() as connection:
            active = connection.execute(
                "SELECT * FROM model_versions WHERE active = 1"
            ).fetchone()
            runs = connection.execute(
                "SELECT run_id, started_at, completed_at, status, selected_model, "
                "deployed_model, version_id, error FROM forecast_runs "
                "ORDER BY started_at DESC LIMIT 20"
            ).fetchall()
            events = connection.execute(
                "SELECT occurred_at, event_type, version_id, details_json "
                "FROM model_events ORDER BY event_id DESC LIMIT 20"
            ).fetchall()
            monitoring = connection.execute(
                "SELECT * FROM monitoring_configurations"
            ).fetchall()
        return {
            "active_model": _model_row(active),
            "recent_runs": [dict(row) for row in runs],
            "recent_events": [dict(row) for row in events],
            "monitoring": [
                {
                    **dict(row),
                    "is_active": bool(row["active"])
                    and float(row["lease_expires"]) > time.time(),
                }
                for row in monitoring
            ],
        }
