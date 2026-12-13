"""Forecast citywide and subgroup levels together and reconcile them to add up.

This path does not call the LLM agent: each group uses the engine's deterministic
selection (lowest rolling-validation error, naive-benchmark check) so dozens of
groups can be forecast in minutes. Registries and saved models are not changed.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml.forecast_engine import (
    evaluate_candidates,
    forecast_with_model,
    load_time_series,
    resolve_data_path,
)
from ml.forecast_service import (
    DEFAULT_CONFIG,
    RUNS_DIR,
    _load_scoped_config,
    _output_id,
    _prepare_output_directories,
    _slug,
    _write_json,
)


DEFAULT_DIMENSIONS = ("borough_analysis", "agency")
MAX_RAKING_ITERATIONS = 200


def _groups(config: dict[str, Any], dimensions: tuple[str, ...]) -> list[tuple[str, dict[str, str]]]:
    columns = list(dimensions)
    # read_csv(usecols=...) keeps file order, so reorder to match `columns`.
    frame = pd.read_csv(resolve_data_path(config["data_file"]), usecols=columns)[columns]
    frame = frame.dropna().astype(str)
    groups: list[tuple[str, dict[str, str]]] = [("citywide", {})]
    for column in columns:
        groups += [(column, {column: value}) for value in sorted(frame[column].unique())]
    if len(columns) == 2:
        pairs = frame.drop_duplicates().sort_values(columns)
        level = f"{columns[0]} x {columns[1]}"
        groups += [
            (level, {columns[0]: row[0], columns[1]: row[1]})
            for row in pairs.itertuples(index=False)
        ]
    return groups


def _forecast_group(
    config: dict[str, Any],
    level: str,
    filters: dict[str, str],
) -> dict[str, Any]:
    group_config = {**config, "filters": filters}
    label = ", ".join(f"{key}={value}" for key, value in filters.items()) or "citywide"
    record: dict[str, Any] = {"level": level, "group": label, "filters": filters}
    try:
        series = load_time_series(group_config)
        evaluation = evaluate_candidates(series, group_config, evaluate_final_test=True)
        model = evaluation["selected_model"]
        if model is None:
            raise ValueError(evaluation["rationale"])
        validation = evaluation["models"][model]["validation"]
        forecast, _ = forecast_with_model(
            model,
            series,
            group_config,
            validation_metrics=validation,
        )
    except Exception as error:
        return record | {"status": "skipped", "error": f"{type(error).__name__}: {error}"}
    test = evaluation.get("test_metrics") or {}
    return record | {
        "status": "forecast",
        "observations": len(series),
        "model": model,
        "validation_mae": validation["mae"]["mean"],
        "validation_smape": validation["smape"]["mean"],
        "test_mae": test.get("mae"),
        "test_smape": test.get("smape"),
        "forecast": forecast,
    }


def _rake(cells: np.ndarray, row_targets: np.ndarray, column_targets: np.ndarray) -> np.ndarray:
    """Iterative proportional fitting so cells match both sets of margins."""

    fitted = cells.astype(float).copy()
    for _ in range(MAX_RAKING_ITERATIONS):
        rows = fitted.sum(axis=1)
        fitted *= np.divide(row_targets, rows, out=np.ones_like(rows), where=rows > 0)[:, None]
        columns = fitted.sum(axis=0)
        fitted *= np.divide(column_targets, columns, out=np.ones_like(columns), where=columns > 0)[None, :]
        if np.allclose(fitted.sum(axis=1), row_targets, rtol=1e-9, atol=1e-6):
            break
    return fitted


def _reconcile(results: list[dict[str, Any]], dimensions: tuple[str, ...]) -> None:
    """Scale each level so subgroups add up to the citywide forecast."""

    city = next(r for r in results if r["level"] == "citywide" and r["status"] == "forecast")
    timestamps = list(city["forecast"]["timestamp"])
    for record in results:
        if record["status"] != "forecast":
            continue
        frame = record["forecast"]
        record["reconciled"] = list(frame["timestamp"]) == timestamps
        frame["base_prediction"] = frame["prediction"]
    city["forecast"]["reconciled_prediction"] = city["forecast"]["prediction"]
    totals = city["forecast"]["prediction"].to_numpy(dtype=float)

    margins: dict[str, dict[str, np.ndarray]] = {}
    for column in dimensions:
        members = [r for r in results if r["level"] == column and r.get("reconciled")]
        base = np.array([m["forecast"]["prediction"].to_numpy(dtype=float) for m in members])
        if not len(members):
            continue
        sums = base.sum(axis=0)
        scale = np.divide(totals, sums, out=np.ones_like(sums), where=sums > 0)
        margins[column] = {}
        for member, values in zip(members, base * scale):
            member["forecast"]["reconciled_prediction"] = values
            margins[column][member["filters"][column]] = values

    if len(dimensions) == 2 and all(column in margins for column in dimensions):
        first, second = dimensions
        level = f"{first} x {second}"
        members = [r for r in results if r["level"] == level and r.get("reconciled")]
        rows = sorted(margins[first])
        columns = sorted(margins[second])
        for step in range(len(timestamps)):
            cells = np.zeros((len(rows), len(columns)))
            for member in members:
                cells[rows.index(member["filters"][first]), columns.index(member["filters"][second])] = (
                    member["forecast"]["prediction"].iloc[step]
                )
            fitted = _rake(
                cells,
                np.array([margins[first][key][step] for key in rows]),
                np.array([margins[second][key][step] for key in columns]),
            )
            for member in members:
                value = fitted[rows.index(member["filters"][first]), columns.index(member["filters"][second])]
                member["forecast"].loc[step, "reconciled_prediction"] = value

    for record in results:
        if record["status"] != "forecast":
            continue
        frame = record["forecast"]
        if "reconciled_prediction" not in frame:
            frame["reconciled_prediction"] = np.nan
            continue
        # Keep each range the same relative width around the adjusted value.
        ratio = np.divide(
            frame["reconciled_prediction"].to_numpy(dtype=float),
            frame["base_prediction"].to_numpy(dtype=float),
            out=np.ones(len(frame)),
            where=frame["base_prediction"].to_numpy(dtype=float) != 0,
        )
        frame["lower_95"] = frame["lower_95"] * ratio
        frame["upper_95"] = frame["upper_95"] * ratio


def run_multilevel_forecast(
    config_path: Path = DEFAULT_CONFIG,
    *,
    dimensions: tuple[str, ...] = DEFAULT_DIMENSIONS,
    horizon: int | None = None,
    target_column: str | None = None,
    aggregation: str | None = None,
    weight_column: str | None = None,
) -> dict[str, Any]:
    """Forecast every level, reconcile additive targets, and save one report folder."""

    _prepare_output_directories()
    config = _load_scoped_config(
        config_path,
        target_column=target_column,
        group_filters=None,
        aggregation=aggregation,
        weight_column=weight_column,
    )
    if config.get("filters"):
        raise ValueError("Multi-level forecasting starts from citywide; remove --filter.")
    if horizon is not None:
        config["horizon"] = int(horizon)
    dimensions = tuple(dimensions)
    additive = config.get("aggregation", "sum") == "sum"
    started = time.monotonic()
    groups = _groups(config, dimensions)
    # Decide once, on the citywide series, whether the newest period is incomplete,
    # and end every group there, so all groups forecast the same months and can
    # be reconciled. Small groups are too noisy for their own completeness check.
    citywide_end = load_time_series({**config, "filters": {}}).index[-1]
    config = {**config, "series_end": citywide_end.isoformat(), "incomplete_period_ratio": 0}
    print(
        f"[forecasting] Multi-level forecast of {config['target_column']} for "
        f"{len(groups)} groups across citywide, {', '.join(dimensions)}"
        + (f" and {' x '.join(dimensions)}" if len(dimensions) == 2 else "")
        + ". The LLM agent is not used.",
        flush=True,
    )
    results = []
    for number, (level, filters) in enumerate(groups, start=1):
        label = ", ".join(f"{k}={v}" for k, v in filters.items()) or "citywide"
        print(f"[forecasting] Group {number}/{len(groups)}: {label}", flush=True)
        results.append(_forecast_group(config, level, filters))
    if not any(r["level"] == "citywide" and r["status"] == "forecast" for r in results):
        raise RuntimeError("The citywide series could not be forecast; nothing to reconcile.")
    if additive:
        _reconcile(results, dimensions)

    run_id = _output_id("multilevel", _slug(config["target_column"], 30))
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    rows, selection = [], []
    for record in results:
        selection.append({key: record.get(key) for key in (
            "level", "group", "status", "observations", "model", "validation_mae",
            "validation_smape", "test_mae", "test_smape", "error",
        )})
        if record["status"] != "forecast":
            continue
        for row in record["forecast"].to_dict(orient="records"):
            rows.append({
                "level": record["level"],
                "group": record["group"],
                "model": record["model"],
                "timestamp": pd.Timestamp(row["timestamp"]).date().isoformat(),
                "prediction": row.get("base_prediction", row["prediction"]),
                "reconciled_prediction": row.get("reconciled_prediction") if additive else None,
                "lower_95": row["lower_95"],
                "upper_95": row["upper_95"],
                "interval_method": row["interval_method"],
            })
    forecasts = pd.DataFrame(rows)
    forecasts.to_csv(run_dir / "multilevel_forecasts.csv", index=False)
    pd.DataFrame(selection).to_csv(run_dir / "model_selection.csv", index=False)

    check = None
    if additive:
        pivot = forecasts.pivot_table(
            index="timestamp", columns="level", values="reconciled_prediction", aggfunc="sum"
        )
        pivot.to_csv(run_dir / "reconciliation_check.csv")
        check = {
            level: float(np.max(np.abs(pivot[level] - pivot["citywide"])))
            for level in pivot.columns
            if level != "citywide"
        }

    skipped = [r for r in selection if r["status"] != "forecast"]
    city_rows = forecasts[forecasts["level"] == "citywide"]
    value_column = "reconciled_prediction" if additive else "prediction"
    lines = [
        f"Multi-level forecast: {config['target_column'].replace('_', ' ')}",
        f"Groups forecast: {len(results) - len(skipped)} of {len(results)} "
        f"(levels: citywide, {', '.join(dimensions)}"
        + (f", {' x '.join(dimensions)}" if len(dimensions) == 2 else "") + ").",
        "Each group's model was chosen automatically by lowest rolling-validation "
        "error; the LLM agent was not used and no saved models were changed.",
        "Citywide: " + "; ".join(
            f"{pd.Timestamp(r['timestamp']):%b %Y} {r[value_column]:,.0f}"
            + (f" (range {r['lower_95']:,.0f} to {r['upper_95']:,.0f})"
               if pd.notna(r["lower_95"]) else "")
            for r in city_rows.to_dict(orient="records")
        ) + ".",
    ]
    if additive:
        lines.append(
            "Subgroup forecasts were scaled so every level adds up to the citywide "
            "forecast (agency x borough cells by iterative proportional fitting). "
            "`prediction` is each group's own forecast; `reconciled_prediction` is "
            "the adjusted value to use when totals must match."
        )
    else:
        lines.append(
            "This target is an average or rate, which does not add up across groups, "
            "so forecasts were not reconciled."
        )
    if skipped:
        lines.append(
            "Skipped groups: " + "; ".join(f"{r['group']} ({r['error']})" for r in skipped) + "."
        )
    summary = "\n".join(lines)
    (run_dir / "summary.txt").write_text(summary, encoding="utf-8")
    result = {
        "run_id": run_id,
        "output_directory": str(run_dir),
        "target_column": config["target_column"],
        "dimensions": list(dimensions),
        "groups": len(results),
        "groups_forecast": len(results) - len(skipped),
        "reconciled": additive,
        "max_reconciliation_gap": check,
        "elapsed_seconds": round(time.monotonic() - started, 1),
        "summary": summary,
    }
    _write_json(run_dir / "results.json", result | {"model_selection": selection})
    print(f"[forecasting] Multi-level outputs saved to {run_dir}.", flush=True)
    return result


if __name__ == "__main__":
    raise SystemExit(
        "Run `python .\\run_citysignal_multilevel_forecast.py` from the project root."
    )
