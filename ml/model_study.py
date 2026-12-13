"""Model selection study: candidate comparison, hyperparameter tuning, sensitivity.

Answers three review questions about the forecasting models:

1. Is the selected model really better, or just first in one ranking?
   Every candidate family is documented with its evaluation data, MAE values,
   the selection rule, a selection-stability check and the limitations.
2. Were hyperparameters tested, or only defaults?
   Each tunable family is evaluated over a small, defined grid. Default
   (production) and tuned settings are both reported.
3. How sensitive are the results to the settings?
   One-at-a-time sensitivity around each tuned setting (MAE and run time), the
   spread of MAE across each grid, and a check of the ranking at other horizons.

The study does not change saved models, registries or the agent's choices. It
writes to ``ml/ml_outputs/studies/<run-id>/``.

Validation design
-----------------
The final ``test_horizon`` periods (default 3) are held out and are never used
to choose a setting or a family. On the remaining development data, rolling
origins advance one period at a time (expanding training window) and each
origin forecasts ``horizon`` periods ahead. Every configuration is scored on
the identical origins. The holdout is scored once per family, for its default
and tuned settings, after all choices are made.
"""

from __future__ import annotations

import itertools
import json
import math
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from ml.forecast_engine import (
    _apply_prediction_floor,
    _fit_predict,
    calculate_metrics,
    load_time_series,
)


BASELINES = ("naive", "seasonal_naive")

# Small, defined grids. Values were chosen to bracket each library default
# (or the production setting) on both sides, not to search exhaustively.
FULL_GRIDS: dict[str, dict[str, list[Any]]] = {
    "naive": {},
    "seasonal_naive": {},
    "seasonal_ratio": {
        "seasonal_ratio_regressor": ["ridge", "lasso", "elasticnet"],
        "seasonal_ratio_alpha": [0.001, 0.01, 0.1, 1.0, 10.0],
        "seasonal_ratio_l1_ratio": [0.2, 0.5, 0.8],
    },
    "ets": {
        "ets_trend": [None, "add"],
        "ets_damped_trend": [False, True],
        "ets_seasonal": [None, "add", "mul"],
    },
    "arima": {
        "arima_p": [0, 1, 2],
        "arima_d": [None, 0, 1],
        "arima_q": [0, 1, 2],
    },
    "sarima": {
        "arima_p": [0, 1],
        "arima_q": [0, 1],
        "sarima_seasonal_p": [0, 1],
        "sarima_seasonal_q": [0, 1],
    },
    "prophet": {
        "prophet_changepoint_prior_scale": [0.01, 0.05, 0.2, 0.5],
        "prophet_seasonality_prior_scale": [1.0, 10.0],
        "prophet_seasonality_mode": ["additive", "multiplicative"],
    },
    "xgboost": {
        "xgboost_n_estimators": [50, 100, 200, 400],
        "xgboost_max_depth": [2, 3, 4],
        "xgboost_learning_rate": [0.03, 0.05, 0.1],
        "xgboost_subsample": [0.8, 1.0],
    },
}

# Reduced grids for a fast check (still bracket the defaults).
QUICK_GRIDS: dict[str, dict[str, list[Any]]] = {
    "naive": {},
    "seasonal_naive": {},
    "seasonal_ratio": {
        "seasonal_ratio_regressor": ["ridge", "elasticnet"],
        "seasonal_ratio_alpha": [0.001, 0.01, 0.1, 1.0],
        "seasonal_ratio_l1_ratio": [0.5],
    },
    "ets": {
        "ets_trend": [None, "add"],
        "ets_damped_trend": [False, True],
        "ets_seasonal": ["add"],
    },
    "arima": {"arima_p": [0, 1, 2], "arima_d": [None], "arima_q": [0, 1]},
    "sarima": {
        "arima_p": [0, 1],
        "arima_q": [1],
        "sarima_seasonal_p": [0, 1],
        "sarima_seasonal_q": [1],
    },
    "prophet": {
        "prophet_changepoint_prior_scale": [0.01, 0.05, 0.5],
        "prophet_seasonality_prior_scale": [10.0],
        "prophet_seasonality_mode": ["additive", "multiplicative"],
    },
    "xgboost": {
        "xgboost_n_estimators": [50, 100, 200],
        "xgboost_max_depth": [2, 3],
        "xgboost_learning_rate": [0.05, 0.1],
        "xgboost_subsample": [1.0],
    },
}

FAMILY_LABELS = {
    "naive": "Naive (last value)",
    "seasonal_naive": "Seasonal naive (same month last year)",
    "seasonal_ratio": "Seasonal Ratio Model",
    "ets": "Exponential smoothing (ETS)",
    "arima": "ARIMA",
    "sarima": "Seasonal ARIMA (SARIMA)",
    "prophet": "Prophet",
    "xgboost": "XGBoost (lag features)",
}

# Stability labels from the largest one-at-a-time MAE swing around the tuned
# setting, as a share of the tuned MAE.
STABLE_LIMIT_PCT = 10.0
MODERATE_LIMIT_PCT = 30.0
# A winner is called "clearly ahead" only if it stays first in this share of
# bootstrap resamples of the validation windows.
CLEAR_WINNER_SHARE = 0.80


def default_parameters(family: str, config: dict[str, Any]) -> dict[str, Any]:
    """The setting the production pipeline uses today (before this study)."""

    if family == "seasonal_ratio":
        # The deployed LLM-generated model `seasonal_ratio_trend_elasticnet_tuned`.
        return {
            "seasonal_ratio_regressor": "elasticnet",
            "seasonal_ratio_alpha": 0.01,
            "seasonal_ratio_l1_ratio": 0.5,
        }
    if family == "ets":
        # Production rule with >= 24 training months: additive trend and seasonality.
        return {"ets_trend": "add", "ets_damped_trend": False, "ets_seasonal": "add"}
    if family == "arima":
        return {
            "arima_p": int(config.get("arima_p", 1)),
            "arima_d": None,
            "arima_q": int(config.get("arima_q", 1)),
        }
    if family == "sarima":
        return {
            "arima_p": int(config.get("arima_p", 1)),
            "arima_q": int(config.get("arima_q", 1)),
            "sarima_seasonal_p": int(config.get("sarima_seasonal_p", 1)),
            "sarima_seasonal_q": int(config.get("sarima_seasonal_q", 1)),
        }
    if family == "prophet":
        return {
            "prophet_changepoint_prior_scale": 0.05,
            "prophet_seasonality_prior_scale": 10.0,
            "prophet_seasonality_mode": "additive",
        }
    if family == "xgboost":
        return {
            "xgboost_n_estimators": int(config.get("xgboost_n_estimators", 100)),
            "xgboost_max_depth": int(config.get("xgboost_max_depth", 3)),
            "xgboost_learning_rate": float(config.get("xgboost_learning_rate", 0.05)),
            "xgboost_subsample": 1.0,
        }
    return {}


def _normalise(family: str, params: dict[str, Any]) -> dict[str, Any]:
    """Drop parameters that have no effect so equivalent settings are run once."""

    params = dict(params)
    if family == "seasonal_ratio" and params.get("seasonal_ratio_regressor") != "elasticnet":
        params["seasonal_ratio_l1_ratio"] = None
    if family == "ets" and params.get("ets_trend") is None:
        params["ets_damped_trend"] = False
    return params


def _key(params: dict[str, Any]) -> str:
    return json.dumps(params, sort_keys=True, default=str)


def expand_grid(
    family: str,
    grid: dict[str, list[Any]],
    defaults: dict[str, Any],
) -> list[dict[str, Any]]:
    """All grid combinations plus the production default, without duplicates."""

    names = list(grid)
    combos = [dict(zip(names, values)) for values in itertools.product(*grid.values())]
    combos.append(defaults)
    seen: dict[str, dict[str, Any]] = {}
    for combo in combos:
        normalised = _normalise(family, combo)
        seen.setdefault(_key(normalised), normalised)
    return list(seen.values())


def study_origins(
    series: pd.Series,
    config: dict[str, Any],
    horizon: int,
) -> tuple[list[int], int]:
    """Rolling origins (step 1) on the development data, and its end index."""

    test_horizon = int(config.get("test_horizon", config.get("horizon", 3)))
    seasonal_period = int(config.get("seasonal_period", 12))
    development_end = len(series) - test_horizon
    minimum = int(config.get("minimum_training_observations", 12))
    # Prefer two full seasonal cycles so seasonal models are eligible everywhere.
    preferred = max(minimum, 2 * seasonal_period)
    start = preferred if development_end - horizon - preferred >= 1 else minimum
    origins = list(range(start, development_end - horizon + 1))
    if not origins:
        raise ValueError(
            f"Not enough history for a {horizon}-period study: {len(series)} observations."
        )
    return origins, development_end


def evaluate_setting(
    family: str,
    params: dict[str, Any],
    series: pd.Series,
    base_config: dict[str, Any],
    origins: Iterable[int],
    horizon: int,
) -> dict[str, Any]:
    """Score one family/setting on every origin. Any failed window fails the setting."""

    config = {**base_config, **{k: v for k, v in params.items() if v is not None}}
    if family == "arima" and params.get("arima_d") is None:
        config.pop("arima_d", None)
    window_mae: list[float] = []
    window_rmse: list[float] = []
    window_smape: list[float] = []
    started = time.perf_counter()
    fits = 0
    for origin in origins:
        train = series.iloc[:origin]
        actual = series.iloc[origin : origin + horizon]
        try:
            predicted, _, _, _ = _fit_predict(family, train, actual.index, config)
            predicted = _apply_prediction_floor(predicted, config)
            metrics = calculate_metrics(actual.to_numpy(), predicted)
        except Exception as error:  # noqa: BLE001 - recorded, not hidden
            return {
                "status": "failed",
                "error": f"{type(error).__name__}: {error}",
                "seconds_per_fit": (time.perf_counter() - started) / max(fits, 1),
            }
        fits += 1
        window_mae.append(metrics["mae"])
        window_rmse.append(metrics["rmse"])
        window_smape.append(metrics["smape"])
    elapsed = time.perf_counter() - started
    return {
        "status": "evaluated",
        "mae_mean": float(np.mean(window_mae)),
        "mae_std": float(np.std(window_mae)),
        "rmse_mean": float(np.mean(window_rmse)),
        "smape_mean": float(np.mean(window_smape)),
        "window_mae": window_mae,
        "seconds_total": elapsed,
        "seconds_per_fit": elapsed / max(fits, 1),
    }


def holdout_predictions(
    family: str,
    params: dict[str, Any],
    series: pd.Series,
    base_config: dict[str, Any],
    development_end: int,
) -> np.ndarray:
    """Fit on the development data and forecast the held-out months."""

    config = {**base_config, **{k: v for k, v in params.items() if v is not None}}
    if family == "arima" and params.get("arima_d") is None:
        config.pop("arima_d", None)
    train = series.iloc[:development_end]
    actual = series.iloc[development_end:]
    predicted, _, _, _ = _fit_predict(family, train, actual.index, config)
    return _apply_prediction_floor(predicted, config)


def _holdout_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    metrics = calculate_metrics(actual, predicted)
    total = float(np.sum(actual))
    metrics["bias_pct"] = float(np.sum(predicted - actual) / total * 100) if total else float("nan")
    return metrics


def group_error_analysis(
    config: dict[str, Any],
    citywide: pd.Series,
    development_end: int,
    models: dict[str, tuple[str, dict[str, Any]]],
    dimensions: tuple[str, ...] = ("borough_analysis", "agency"),
) -> pd.DataFrame:
    """Held-out error of each model for every borough, agency and agency x borough.

    Every group ends at the citywide series end and uses the same held-out months.
    Settings are those chosen citywide; they are not re-tuned per group.
    """

    from ml.forecast_engine import resolve_data_path

    frame = pd.read_csv(resolve_data_path(config["data_file"]), low_memory=False)
    test_horizon = len(citywide) - development_end
    groups: list[tuple[str, dict[str, str]]] = []
    for column in dimensions:
        if column in frame.columns:
            for value in sorted(frame[column].dropna().astype(str).unique()):
                groups.append((column, {column: value}))
    if len(dimensions) == 2 and all(column in frame.columns for column in dimensions):
        first, second = dimensions
        pairs = frame[[first, second]].dropna().astype(str).drop_duplicates()
        for a, b in sorted(map(tuple, pairs.to_numpy())):
            groups.append((f"{first} x {second}", {first: a, second: b}))

    records = []
    for level, filters in groups:
        label = " · ".join(filters.values())
        group_config = {
            **config,
            "filters": {**(config.get("filters") or {}), **filters},
            "series_end": citywide.index[-1].isoformat(),
        }
        try:
            series = load_time_series(group_config)
        except Exception as error:  # noqa: BLE001
            records.append({"level": level, "group": label, "status": "no data", "error": str(error)})
            continue
        if series.index[-1] != citywide.index[-1] or len(series) <= test_horizon:
            records.append({"level": level, "group": label, "status": "no recent data", "error": None})
            continue
        group_dev_end = len(series) - test_horizon
        actual = series.iloc[group_dev_end:].to_numpy(dtype=float)
        record: dict[str, Any] = {
            "level": level,
            "group": label,
            "status": "evaluated",
            "observations": len(series),
            "holdout_actual_mean": float(actual.mean()),
            "error": None,
        }
        for key, (family, params) in models.items():
            try:
                predicted = holdout_predictions(family, params, series, group_config, group_dev_end)
                metrics = _holdout_metrics(actual, predicted)
                record[f"{key}_mae"] = metrics["mae"]
                record[f"{key}_smape"] = metrics["smape"]
                record[f"{key}_bias_pct"] = metrics["bias_pct"]
            except Exception as error:  # noqa: BLE001
                record[f"{key}_mae"] = None
                record["error"] = f"{key}: {type(error).__name__}: {error}"
        if record.get("selected_mae") is None:
            record["status"] = "insufficient history"
        records.append(record)
    result = pd.DataFrame(records)
    if "selected_mae" in result and "baseline_mae" in result:
        result["beats_baseline"] = result["selected_mae"] < result["baseline_mae"]
    return result


def score_holdout(
    family: str,
    params: dict[str, Any],
    series: pd.Series,
    base_config: dict[str, Any],
    development_end: int,
) -> dict[str, Any]:
    result = evaluate_setting(
        family, params, series, base_config, [development_end], len(series) - development_end
    )
    if result["status"] != "evaluated":
        return {"test_mae": None, "test_smape": None, "test_error": result["error"]}
    return {"test_mae": result["mae_mean"], "test_smape": result["smape_mean"], "test_error": None}


def _best_row(rows: pd.DataFrame) -> pd.Series:
    """Lowest mean MAE; ties go to lower variation, then to the default setting."""

    ordered = rows.sort_values(
        ["mae_mean", "mae_std", "is_default"], ascending=[True, True, False]
    )
    return ordered.iloc[0]


def _bootstrap_selection(
    grid: pd.DataFrame,
    families: list[str],
    n_windows: int,
    resamples: int,
    seed: int,
) -> dict[str, float]:
    """Share of window resamples in which each family is chosen.

    Tuning is repeated inside every resample (best setting per family is re-picked
    from the resampled windows), so the result reflects tuning plus selection.
    """

    rng = np.random.default_rng(seed)
    matrices = {}
    for family in families:
        rows = grid.loc[(grid["family"] == family) & (grid["status"] == "evaluated")]
        if rows.empty:
            continue
        matrices[family] = np.vstack(rows["window_mae"].to_list())  # settings x windows
    wins = {family: 0 for family in matrices}
    for _ in range(resamples):
        sample = rng.integers(0, n_windows, size=n_windows)
        best_family, best_score = None, math.inf
        for family, matrix in matrices.items():
            score = float(matrix[:, sample].mean(axis=1).min())
            if score < best_score:
                best_family, best_score = family, score
        wins[best_family] += 1
    return {family: count / resamples for family, count in wins.items()}


def _sensitivity(
    grid: pd.DataFrame,
    family: str,
    tuned: dict[str, Any],
) -> pd.DataFrame:
    """One-at-a-time slices: vary one parameter, keep the others at the tuned value."""

    rows = grid.loc[(grid["family"] == family) & (grid["status"] == "evaluated")]
    output = []
    for parameter in tuned:
        others = {k: v for k, v in tuned.items() if k != parameter}
        mask = np.ones(len(rows), dtype=bool)
        for name, value in others.items():
            mask &= rows["params"].map(lambda p, n=name, v=value: p.get(n) == v).to_numpy()
        slice_rows = rows.loc[mask]
        if slice_rows["params"].map(lambda p: p.get(parameter)).nunique(dropna=False) < 2:
            continue
        for _, row in slice_rows.iterrows():
            output.append(
                {
                    "family": family,
                    "parameter": parameter,
                    "value": row["params"].get(parameter),
                    "is_tuned_value": row["params"].get(parameter) == tuned[parameter],
                    "mae_mean": row["mae_mean"],
                    "mae_std": row["mae_std"],
                    "seconds_per_fit": row["seconds_per_fit"],
                }
            )
    return pd.DataFrame(output)


def _selection_reason(
    family: str,
    summary: pd.DataFrame,
    winner: pd.Series,
    best_baseline: pd.Series | None,
    share: dict[str, float],
) -> str:
    row = summary.loc[summary["family"] == family].iloc[0]
    if row["status"] != "evaluated":
        return "Not selected: failed on one or more validation origins."
    chosen = share.get(family, 0.0)
    if family == winner["family"]:
        text = f"Selected: lowest tuned validation MAE ({row['tuned_val_mae']:,.0f})"
        if best_baseline is not None and family not in BASELINES:
            gain = (best_baseline["tuned_val_mae"] - row["tuned_val_mae"]) / best_baseline["tuned_val_mae"] * 100
            text += f"; {gain:.0f}% better than the best baseline"
        return text + f"; chosen in {chosen:.0%} of resamples."
    gap = (row["tuned_val_mae"] - winner["tuned_val_mae"]) / winner["tuned_val_mae"] * 100
    if family in BASELINES:
        return f"Reference baseline (no settings): MAE {gap:.0f}% higher than the selected model."
    text = f"Not selected: tuned MAE {gap:.0f}% higher than the selected model"
    if best_baseline is not None and row["tuned_val_mae"] >= best_baseline["tuned_val_mae"]:
        text += f", and no better than the {best_baseline['family']} baseline"
    return text + f"; chosen in {chosen:.0%} of resamples."


def _stability_label(spread_pct: float | None) -> str:
    if spread_pct is None or not np.isfinite(spread_pct):
        return "not assessed"
    if spread_pct < STABLE_LIMIT_PCT:
        return "stable"
    if spread_pct < MODERATE_LIMIT_PCT:
        return "moderately sensitive"
    return "sensitive"


def _fmt(value: Any, digits: int = 0) -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "n/a"
    return f"{value:,.{digits}f}"


def _value_text(key: str, value: Any) -> Any:
    """None means 'chosen automatically' for ARIMA d, and 'not used' elsewhere."""

    if value is None:
        return "auto" if key == "arima_d" else "none"
    return value


def _params_text(params: dict[str, Any]) -> str:
    if not params:
        return "(no parameters)"
    short = {
        key.replace("seasonal_ratio_", "")
        .replace("xgboost_", "")
        .replace("prophet_", "")
        .replace("ets_", "")
        .replace("sarima_seasonal_", "seasonal_")
        .replace("arima_", ""): _value_text(key, value)
        for key, value in params.items()
        if not (key == "seasonal_ratio_l1_ratio" and value is None)
    }
    return ", ".join(f"{k}={v}" for k, v in short.items())


def run_model_study(
    config: dict[str, Any],
    output_root: Path,
    *,
    families: list[str] | None = None,
    quick: bool = False,
    horizons: tuple[int, ...] = (1, 3, 6),
    resamples: int = 2000,
    seed: int = 42,
    run_label: str = "service_requests",
    include_groups: bool = True,
) -> dict[str, Any]:
    grids = QUICK_GRIDS if quick else FULL_GRIDS
    families = list(families or grids)
    unknown = set(families) - set(grids)
    if unknown:
        raise ValueError(f"Unknown model family: {', '.join(sorted(unknown))}")
    for baseline in BASELINES:
        if baseline not in families:
            families.insert(0, baseline)

    series = load_time_series(config)
    horizon = int(config.get("horizon", 3))
    origins, development_end = study_origins(series, config, horizon)
    run_id = f"{datetime.now():%Y-%m-%d_%H%M%S}_model-study_{run_label}"
    output_dir = Path(output_root) / run_id
    output_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"[study] {len(series)} observations ({series.index[0]:%b %Y}-{series.index[-1]:%b %Y}); "
        f"holdout {series.index[development_end]:%b %Y}-{series.index[-1]:%b %Y}; "
        f"{len(origins)} validation origins, horizon {horizon}.",
        flush=True,
    )

    # 1. Hyperparameter grids on identical validation origins.
    records = []
    for family in families:
        defaults = default_parameters(family, config)
        settings = expand_grid(family, grids[family], defaults)
        print(f"[study] {family}: {len(settings)} setting(s).", flush=True)
        # One untimed fit first, so library imports are not charged to a setting.
        evaluate_setting(family, settings[0], series, config, origins[:1], horizon)
        for number, params in enumerate(settings, start=1):
            result = evaluate_setting(family, params, series, config, origins, horizon)
            records.append(
                {
                    "family": family,
                    "setting": number,
                    "params": params,
                    "params_text": _params_text(params),
                    "is_default": _key(params) == _key(_normalise(family, defaults)),
                    **result,
                }
            )
            if result["status"] != "evaluated":
                print(f"[study]   {_params_text(params)}: failed ({result['error']}).", flush=True)
    grid = pd.DataFrame(records)
    grid["is_default"] = grid["is_default"].astype(bool)

    # 2. Per-family default vs tuned, then holdout scoring (after all choices).
    summaries = []
    tuned_params: dict[str, dict[str, Any]] = {}
    for family in families:
        rows = grid.loc[(grid["family"] == family) & (grid["status"] == "evaluated")]
        if rows.empty:
            summaries.append({"family": family, "status": "failed"})
            continue
        best = _best_row(rows)
        default_rows = rows.loc[rows["is_default"]]
        default = default_rows.iloc[0] if not default_rows.empty else None
        tuned_params[family] = best["params"]
        maes = rows["mae_mean"]
        within_10 = float((maes <= best["mae_mean"] * 1.10).mean())
        tuned_test = score_holdout(family, best["params"], series, config, development_end)
        default_test = (
            score_holdout(family, default["params"], series, config, development_end)
            if default is not None
            else {"test_mae": None, "test_smape": None, "test_error": "default failed"}
        )
        summaries.append(
            {
                "family": family,
                "label": FAMILY_LABELS.get(family, family),
                "status": "evaluated",
                "settings_tested": int(len(grid.loc[grid["family"] == family])),
                "settings_failed": int(
                    (grid.loc[grid["family"] == family, "status"] != "evaluated").sum()
                ),
                "default_params": _params_text(default["params"]) if default is not None else "n/a",
                "default_val_mae": float(default["mae_mean"]) if default is not None else None,
                "tuned_params": best["params_text"],
                "tuned_val_mae": float(best["mae_mean"]),
                "tuned_val_mae_std": float(best["mae_std"]),
                "tuned_val_smape": float(best["smape_mean"]),
                "tuning_gain_pct": (
                    (float(default["mae_mean"]) - float(best["mae_mean"]))
                    / float(default["mae_mean"]) * 100
                    if default is not None and default["mae_mean"]
                    else None
                ),
                "grid_mae_min": float(maes.min()),
                "grid_mae_median": float(maes.median()),
                "grid_mae_max": float(maes.max()),
                "share_within_10pct_of_best": within_10,
                "seconds_per_fit_tuned": float(best["seconds_per_fit"]),
                "default_test_mae": default_test["test_mae"],
                "tuned_test_mae": tuned_test["test_mae"],
                "tuned_test_smape": tuned_test["test_smape"],
                "test_error": tuned_test["test_error"] or default_test["test_error"],
            }
        )
    summary = pd.DataFrame(summaries)
    evaluated = summary.loc[summary["status"] == "evaluated"].sort_values("tuned_val_mae")
    summary["rank_tuned"] = summary["family"].map(
        {family: rank for rank, family in enumerate(evaluated["family"], start=1)}
    )

    # 3. Selection rule and stability of the choice.
    winner = evaluated.iloc[0]
    runner_up = evaluated.iloc[1] if len(evaluated) > 1 else None
    baseline_rows = evaluated.loc[evaluated["family"].isin(BASELINES)]
    best_baseline = baseline_rows.iloc[0] if not baseline_rows.empty else None
    beats_baseline = best_baseline is None or winner["family"] in BASELINES or (
        winner["tuned_val_mae"] < best_baseline["tuned_val_mae"]
    )
    selection_share = _bootstrap_selection(
        grid, list(evaluated["family"]), len(origins), resamples, seed
    )
    summary["bootstrap_selection_share"] = summary["family"].map(selection_share).fillna(0.0)

    def tuned_windows(family: str) -> np.ndarray:
        rows = grid.loc[(grid["family"] == family) & (grid["status"] == "evaluated")]
        return np.asarray(_best_row(rows)["window_mae"], dtype=float)

    paired = None
    if runner_up is not None:
        winner_windows = tuned_windows(winner["family"])
        runner_windows = tuned_windows(runner_up["family"])
        paired = {
            "runner_up": runner_up["family"],
            "windows_won": int((winner_windows < runner_windows).sum()),
            "windows": len(origins),
            "mean_difference": float((runner_windows - winner_windows).mean()),
        }
    clear_winner = selection_share.get(winner["family"], 0.0) >= CLEAR_WINNER_SHARE

    # 4. Sensitivity analysis.
    sensitivity_frames = []
    stability = {}
    for family, params in tuned_params.items():
        if not params:
            continue
        frame = _sensitivity(grid, family, params)
        if frame.empty:
            continue
        sensitivity_frames.append(frame)
        tuned_mae = float(summary.loc[summary["family"] == family, "tuned_val_mae"].iloc[0])
        per_parameter = (
            frame.groupby("parameter")
            .agg(
                mae_min=("mae_mean", "min"),
                mae_max=("mae_mean", "max"),
                sec_min=("seconds_per_fit", "min"),
                sec_max=("seconds_per_fit", "max"),
            )
            .reset_index()
        )
        per_parameter["spread_pct"] = (
            (per_parameter["mae_max"] - per_parameter["mae_min"]) / tuned_mae * 100
        )
        largest = per_parameter.sort_values("spread_pct", ascending=False).iloc[0]
        stability[family] = {
            "max_spread_pct": float(largest["spread_pct"]),
            "most_influential_parameter": str(largest["parameter"]),
            "label": _stability_label(float(largest["spread_pct"])),
            "per_parameter": per_parameter.to_dict("records"),
        }
    sensitivity = (
        pd.concat(sensitivity_frames, ignore_index=True)
        if sensitivity_frames
        else pd.DataFrame()
    )
    summary["stability"] = summary["family"].map(
        {family: info["label"] for family, info in stability.items()}
    ).fillna("no parameters")
    summary["max_oat_spread_pct"] = summary["family"].map(
        {family: info["max_spread_pct"] for family, info in stability.items()}
    )

    # 5. Does the ranking hold at other forecast horizons? (tuned settings fixed)
    horizon_records = []
    for test_horizon in horizons:
        try:
            h_origins, _ = study_origins(series, config, test_horizon)
        except ValueError as error:
            print(f"[study] horizon {test_horizon}: skipped ({error}).", flush=True)
            continue
        print(
            f"[study] horizon {test_horizon}: {len(h_origins)} origins, "
            f"{len(tuned_params)} tuned families.",
            flush=True,
        )
        for family, params in tuned_params.items():
            result = evaluate_setting(family, params, series, config, h_origins, test_horizon)
            horizon_records.append(
                {
                    "horizon": test_horizon,
                    "origins": len(h_origins),
                    "family": family,
                    "status": result["status"],
                    "mae_mean": result.get("mae_mean"),
                    "smape_mean": result.get("smape_mean"),
                    "seconds_per_fit": result.get("seconds_per_fit"),
                }
            )
    horizon_frame = pd.DataFrame(horizon_records)
    if not horizon_frame.empty:
        horizon_frame["rank"] = (
            horizon_frame.loc[horizon_frame["status"] == "evaluated"]
            .groupby("horizon")["mae_mean"]
            .rank(method="min")
        )

    # 6. Data split and a selection reason on every row.
    summary["train_period"] = (
        f"{series.index[0]:%b %Y} to the month before each origin "
        f"({origins[0]}-{origins[-1]} months)"
    )
    summary["validation_period"] = (
        f"{series.index[origins[0]]:%b %Y}-{series.index[origins[-1] + horizon - 1]:%b %Y} "
        f"({len(origins)} origins x {horizon} months)"
    )
    summary["holdout_period"] = f"{series.index[development_end]:%b %Y}-{series.index[-1]:%b %Y}"
    summary["selection_reason"] = summary["family"].map(
        lambda family: _selection_reason(
            family, summary, winner, best_baseline, selection_share
        )
    )

    # 7. Held-out months, month by month: selected (tuned), its default, best baseline.
    holdout_index = series.index[development_end:]
    holdout_actual = series.iloc[development_end:].to_numpy(dtype=float)
    holdout_models: dict[str, tuple[str, dict[str, Any]]] = {
        f"{FAMILY_LABELS.get(winner['family'], winner['family'])} (tuned)": (
            winner["family"], tuned_params[winner["family"]]
        ),
    }
    winner_default = default_parameters(winner["family"], config)
    if _key(_normalise(winner["family"], winner_default)) != _key(tuned_params[winner["family"]]):
        holdout_models[
            f"{FAMILY_LABELS.get(winner['family'], winner['family'])} (default / deployed)"
        ] = (winner["family"], winner_default)
    holdout_models["Seasonal naive (baseline)"] = ("seasonal_naive", {})
    holdout_predictions_by_model: dict[str, np.ndarray] = {}
    holdout_rows = []
    for label, (family, params) in holdout_models.items():
        try:
            predicted = holdout_predictions(family, params, series, config, development_end)
        except Exception as error:  # noqa: BLE001
            print(f"[study] holdout {label}: failed ({error}).", flush=True)
            continue
        holdout_predictions_by_model[label] = predicted
        for timestamp, actual_value, estimate in zip(holdout_index, holdout_actual, predicted):
            holdout_rows.append(
                {
                    "model": label,
                    "month": f"{timestamp:%Y-%m}",
                    "actual": actual_value,
                    "prediction": float(estimate),
                    "error": float(estimate - actual_value),
                    "error_pct": float((estimate - actual_value) / actual_value * 100)
                    if actual_value
                    else None,
                }
            )
    holdout_frame = pd.DataFrame(holdout_rows)

    # 8. Held-out error by borough / agency / agency x borough.
    groups_frame = pd.DataFrame()
    if include_groups and not (config.get("filters") or {}):
        print("[study] Held-out error analysis by borough and agency.", flush=True)
        groups_frame = group_error_analysis(
            config,
            series,
            development_end,
            {
                "selected": (winner["family"], tuned_params[winner["family"]]),
                "deployed": (winner["family"], winner_default),
                "baseline": ("seasonal_naive", {}),
            },
        )

    # 9. Save.
    grid_out = grid.drop(columns=["params"]).copy()
    grid_out["window_mae"] = grid_out["window_mae"].map(
        lambda values: ";".join(f"{v:.1f}" for v in values) if isinstance(values, list) else ""
    )
    grid_out.to_csv(output_dir / "tuning_results.csv", index=False)
    summary.to_csv(output_dir / "family_summary.csv", index=False)
    if not sensitivity.empty:
        sensitivity.to_csv(output_dir / "sensitivity_one_at_a_time.csv", index=False)
    horizon_frame.to_csv(output_dir / "horizon_sensitivity.csv", index=False)
    holdout_frame.to_csv(output_dir / "holdout_by_month.csv", index=False)
    if not groups_frame.empty:
        groups_frame.to_csv(output_dir / "holdout_error_by_group.csv", index=False)
    evaluation_columns = [
        "family", "label", "train_period", "validation_period", "holdout_period",
        "tuned_params", "tuned_val_mae", "tuned_val_mae_std", "tuned_test_mae",
        "default_params", "default_val_mae", "default_test_mae",
        "seconds_per_fit_tuned", "rank_tuned", "bootstrap_selection_share", "selection_reason",
    ]
    summary.sort_values("rank_tuned")[evaluation_columns].to_csv(
        output_dir / "model_evaluation_table.csv", index=False
    )

    # 10. Figures.
    figures: dict[str, str] = {}
    try:
        from ml import model_study_plots as plots

        plots.plot_mae_by_model(summary, FAMILY_LABELS, output_dir / "fig_mae_by_model.png")
        figures["fig_mae_by_model.png"] = "Validation MAE by model, default vs tuned"
        plots.plot_sensitivity(stability, FAMILY_LABELS, output_dir / "fig_sensitivity.png")
        figures["fig_sensitivity.png"] = "One-at-a-time sensitivity (MAE range per setting)"
        plots.plot_horizons(
            horizon_frame, list(evaluated["family"]), FAMILY_LABELS, output_dir / "fig_horizons.png"
        )
        figures["fig_horizons.png"] = "Validation MAE at 1, 3 and 6 months ahead (top 4 models)"
        plots.plot_holdout(
            series, development_end, holdout_predictions_by_model, output_dir / "fig_holdout.png"
        )
        figures["fig_holdout.png"] = "Held-out months: forecast vs actual"
        if not groups_frame.empty:
            plots.plot_group_errors(
                groups_frame,
                output_dir / "fig_group_errors.png",
                f"{FAMILY_LABELS.get(winner['family'], winner['family'])} (tuned)",
            )
            figures["fig_group_errors.png"] = "Held-out sMAPE by borough and agency"
    except Exception as error:  # noqa: BLE001 - figures are optional, results are not
        print(f"[study] Figures skipped: {type(error).__name__}: {error}", flush=True)

    context = {
        "run_id": run_id,
        "config": config,
        "series": series,
        "origins": origins,
        "development_end": development_end,
        "horizon": horizon,
        "quick": quick,
        "resamples": resamples,
        "summary": summary,
        "evaluated": evaluated,
        "winner": winner,
        "runner_up": runner_up,
        "best_baseline": best_baseline,
        "beats_baseline": beats_baseline,
        "selection_share": selection_share,
        "paired": paired,
        "clear_winner": clear_winner,
        "stability": stability,
        "horizon_frame": horizon_frame,
        "grid": grid,
        "holdout_frame": holdout_frame,
        "groups_frame": groups_frame,
        "figures": figures,
    }
    report = build_report(context)
    (output_dir / "study_report.md").write_text(report, encoding="utf-8")
    result = {
        "run_id": run_id,
        "output_directory": str(output_dir),
        "selected_family": winner["family"],
        "selected_params": tuned_params.get(winner["family"]),
        "selected_validation_mae": float(winner["tuned_val_mae"]),
        "selected_test_mae": winner["tuned_test_mae"],
        "clear_winner": bool(clear_winner),
        "bootstrap_selection_share": selection_share,
        "stability": {k: {kk: vv for kk, vv in v.items() if kk != "per_parameter"} for k, v in stability.items()},
        "settings_evaluated": int(len(grid)),
    }
    (output_dir / "study_results.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    print(f"[study] Report: {output_dir / 'study_report.md'}", flush=True)
    return result


def build_report(ctx: dict[str, Any]) -> str:
    series: pd.Series = ctx["series"]
    config = ctx["config"]
    origins: list[int] = ctx["origins"]
    dev_end: int = ctx["development_end"]
    horizon: int = ctx["horizon"]
    summary: pd.DataFrame = ctx["summary"]
    evaluated: pd.DataFrame = ctx["evaluated"]
    winner = ctx["winner"]
    runner_up = ctx["runner_up"]
    best_baseline = ctx["best_baseline"]
    stability: dict[str, Any] = ctx["stability"]
    horizon_frame: pd.DataFrame = ctx["horizon_frame"]
    grid: pd.DataFrame = ctx["grid"]
    share = ctx["selection_share"]
    paired = ctx["paired"]
    target = str(config["target_column"]).replace("_", " ")
    filters = ", ".join(f"{k}={v}" for k, v in (config.get("filters") or {}).items()) or "all groups"
    first_origin = series.index[origins[0]]
    last_window_end = series.index[origins[-1] + horizon - 1]
    winner_label = FAMILY_LABELS.get(winner["family"], winner["family"])
    lines: list[str] = []
    add = lines.append

    add(f"# Forecasting model study: {target} ({filters})")
    add("")
    add(f"Run `{ctx['run_id']}`{' (quick grids)' if ctx['quick'] else ''}. "
        f"{len(grid)} model settings evaluated across {len(summary)} model families.")
    add("")

    # Plain-English summary.
    add("## Summary in plain English")
    add("")
    add(
        f"- We compared {len(evaluated)} forecasting model families using MAE (mean "
        f"absolute error, in {target} per month). After testing a small range of "
        f"settings for each, the **{winner_label}** had the lowest validation MAE "
        f"({_fmt(winner['tuned_val_mae'])})."
    )
    if runner_up is not None:
        add(
            f"- The next best was {FAMILY_LABELS.get(runner_up['family'], runner_up['family'])} "
            f"(MAE {_fmt(runner_up['tuned_val_mae'])})."
        )
    if ctx["clear_winner"]:
        add(
            f"- When the validation months were resampled {ctx['resamples']:,} times "
            f"(re-tuning each time), the {winner_label} was still chosen in "
            f"{share.get(winner['family'], 0):.0%} of cases, so its lead is consistent "
            "within this data."
        )
    else:
        add(
            f"- When the validation months were resampled {ctx['resamples']:,} times "
            f"(re-tuning each time), the {winner_label} was chosen in only "
            f"{share.get(winner['family'], 0):.0%} of cases. Its lead is **not clear-cut**; "
            "the top models should be treated as close."
        )
    add(
        "- This is the best of the models and settings we tested on this data. It is "
        "**not** proof that it is the best possible model. More months of data and "
        "repeated checks on new months are still needed."
    )
    if ctx["winner"]["family"] in stability:
        info = stability[winner["family"]]
        add(
            f"- Sensitivity: changing one setting at a time moved the {winner_label}'s MAE "
            f"by up to {info['max_spread_pct']:.0f}% ({info['label']}; most influential "
            f"setting: `{info['most_influential_parameter']}`)."
        )
    add("")

    # Evaluation data.
    add("## 1. Evaluation data and design")
    add("")
    add(f"- Series: monthly {target}, {filters}; {len(series)} months "
        f"({series.index[0]:%b %Y} to {series.index[-1]:%b %Y}).")
    add(f"- Untouched holdout (final test): {series.index[dev_end]:%b %Y} to "
        f"{series.index[-1]:%b %Y} ({len(series) - dev_end} months). Never used to choose "
        "a setting or a model; scored once after all choices were made.")
    add(f"- Validation: {len(origins)} rolling origins, one month apart, each forecasting "
        f"{horizon} months ahead with an expanding training window. Forecast months "
        f"covered: {first_origin:%b %Y} to {last_window_end:%b %Y}; training sizes "
        f"{origins[0]} to {origins[-1]} months.")
    add("- Every model and setting is scored on exactly the same origins.")
    add("- The production pipeline uses 2 non-overlapping 3-month windows (6 forecast "
        "points). This study uses more origins to reduce the influence of any single month.")
    add("")

    # Candidates.
    add("## 2. Candidate models")
    add("")
    add("| Family | What it does | Settings tested | Failed |")
    add("| --- | --- | ---: | ---: |")
    descriptions = {
        "naive": "Repeats the last month. Reference baseline.",
        "seasonal_naive": "Repeats the same month last year. Reference baseline.",
        "seasonal_ratio": "Same month last year x a predicted year-over-year ratio (regularised linear model on the previous ratio). Matches the deployed LLM-generated model at its default setting.",
        "ets": "Exponential smoothing with optional trend, damping and seasonality.",
        "arima": "Non-seasonal ARIMA(p, d, q).",
        "sarima": "Seasonal ARIMA(p, d, q)(P, 1, Q)12.",
        "prophet": "Additive/multiplicative trend + yearly seasonality (Meta Prophet).",
        "xgboost": "Gradient-boosted trees on lags 1-3, rolling means and month-of-year; recursive multi-step.",
    }
    for _, row in summary.iterrows():
        add(f"| {FAMILY_LABELS.get(row['family'], row['family'])} | "
            f"{descriptions.get(row['family'], '')} | {row.get('settings_tested', 0)} | "
            f"{row.get('settings_failed', 0)} |")
    add("")
    add("Grids searched (the production default is always included):")
    add("")
    grids = QUICK_GRIDS if ctx["quick"] else FULL_GRIDS
    for family in summary["family"]:
        grid_spec = grids.get(family) or {}
        if grid_spec:
            add(f"- **{family}**: " + "; ".join(
                f"`{name}` in {[_value_text(name, v) for v in values]}"
                for name, values in grid_spec.items()
            ))
    add("")

    # Model evaluation table.
    add("## 3. Model evaluation table")
    add("")
    add("Data split (identical for every model):")
    add("")
    add("| Part | Months | Used for |")
    add("| --- | --- | --- |")
    add(f"| Training | {series.index[0]:%b %Y} up to each validation origin "
        f"({origins[0]}-{origins[-1]} months, expanding) | Fitting the model |")
    add(f"| Validation | {first_origin:%b %Y}-{last_window_end:%b %Y} "
        f"({len(origins)} origins x {horizon} months) | Choosing settings and the model |")
    add(f"| Holdout | {series.index[dev_end]:%b %Y}-{series.index[-1]:%b %Y} "
        f"({len(series) - dev_end} months) | Final check only, after all choices |")
    add("")
    add("| Rank | Model | Hyperparameters (tuned) | Validation MAE (std) | Holdout MAE | Run time (s/fit) | Selection reason |")
    add("| ---: | --- | --- | ---: | ---: | ---: | --- |")
    for _, row in summary.sort_values("rank_tuned").iterrows():
        if row["status"] != "evaluated":
            add(f"| - | {FAMILY_LABELS.get(row['family'], row['family'])} | - | failed | - | - | {row['selection_reason']} |")
            continue
        add(
            f"| {int(row['rank_tuned'])} | {FAMILY_LABELS.get(row['family'], row['family'])} | "
            f"{row['tuned_params']} | {_fmt(row['tuned_val_mae'])} ({_fmt(row['tuned_val_mae_std'])}) | "
            f"{_fmt(row['tuned_test_mae'])} | {row['seconds_per_fit_tuned']:.3f} | {row['selection_reason']} |"
        )
    add("")
    if ctx["figures"].get("fig_mae_by_model.png"):
        add("![Validation MAE by model](fig_mae_by_model.png)")
        add("")

    # MAE table.
    add("## 4. Hyperparameter tuning: default vs tuned settings")
    add("")
    add("Validation MAE is the mean over the rolling origins. Holdout MAE is on the "
        "untouched final months (lower is better for both).")
    add("")
    add("| Rank | Family | Default setting | Default val. MAE | Tuned setting | Tuned val. MAE (std) | Tuning gain | Default holdout MAE | Tuned holdout MAE | Sec/fit |")
    add("| ---: | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |")
    for _, row in summary.sort_values("rank_tuned").iterrows():
        if row["status"] != "evaluated":
            add(f"| - | {row['family']} | - | - | - | failed | - | - | - | - |")
            continue
        gain = row["tuning_gain_pct"]
        add(
            f"| {int(row['rank_tuned'])} | {FAMILY_LABELS.get(row['family'], row['family'])} | "
            f"{row['default_params']} | {_fmt(row['default_val_mae'])} | {row['tuned_params']} | "
            f"{_fmt(row['tuned_val_mae'])} ({_fmt(row['tuned_val_mae_std'])}) | "
            f"{'n/a' if gain is None or pd.isna(gain) else f'{gain:.1f}%'} | "
            f"{_fmt(row['default_test_mae'])} | {_fmt(row['tuned_test_mae'])} | "
            f"{row['seconds_per_fit_tuned']:.3f} |"
        )
    add("")
    add("A tuned setting is chosen on the validation origins, so its validation MAE is "
        "slightly optimistic. The holdout column shows whether the gain carries over to "
        "months the tuning never saw.")
    add("")

    # Selection rule.
    add("## 5. Selection rule and how firm the choice is")
    add("")
    add("Rule (fixed before looking at the holdout):")
    add("")
    add("1. Within each family, keep the setting with the lowest mean validation MAE "
        "(ties: lower variation across origins, then the production default).")
    add("2. Across families, choose the lowest tuned validation MAE.")
    add("3. The choice must beat the best simple baseline (naive / seasonal naive); "
        "otherwise the baseline is kept.")
    add("4. Score the holdout once, for reporting only.")
    add("")
    add(f"Result: **{winner_label}** with {winner['tuned_params']} "
        f"(validation MAE {_fmt(winner['tuned_val_mae'])}, holdout MAE "
        f"{_fmt(winner['tuned_test_mae'])}).")
    if best_baseline is not None and winner["family"] not in BASELINES:
        improvement = (best_baseline["tuned_val_mae"] - winner["tuned_val_mae"]) / best_baseline["tuned_val_mae"] * 100
        add(f"It beats the best baseline ({best_baseline['family']}, MAE "
            f"{_fmt(best_baseline['tuned_val_mae'])}) by {improvement:.0f}%."
            if ctx["beats_baseline"] else
            f"It does **not** beat the best baseline ({best_baseline['family']}).")
    add("")
    add("Checks on the choice:")
    add("")
    if paired is not None:
        add(f"- Head-to-head with the runner-up ({paired['runner_up']}): lower MAE on "
            f"{paired['windows_won']} of {paired['windows']} validation origins; average "
            f"advantage {_fmt(paired['mean_difference'])} per month.")
    add(f"- Bootstrap of the validation origins ({ctx['resamples']:,} resamples, tuning "
        "repeated inside each). Share of resamples in which each family is chosen:")
    add("")
    add("| Family | Chosen in |")
    add("| --- | ---: |")
    for family, value in sorted(share.items(), key=lambda item: -item[1]):
        add(f"| {FAMILY_LABELS.get(family, family)} | {value:.0%} |")
    add("")
    verdict = (
        f"The choice is consistent (>= {CLEAR_WINNER_SHARE:.0%} of resamples)."
        if ctx["clear_winner"]
        else f"The choice is not clear-cut (< {CLEAR_WINNER_SHARE:.0%} of resamples); "
        "treat the leading families as close and keep monitoring them."
    )
    add(f"- {verdict}")
    add("")

    # Sensitivity.
    add("## 6. Sensitivity analysis")
    add("")
    add("Each tuned setting was changed **one parameter at a time** across its tested "
        "values while the others stayed fixed. The table shows the MAE range and "
        "run-time range that parameter produced. Spread = (max - min) / tuned MAE. "
        f"Labels: stable < {STABLE_LIMIT_PCT:.0f}%, moderately sensitive < "
        f"{MODERATE_LIMIT_PCT:.0f}%, otherwise sensitive.")
    add("")
    add("| Family | Parameter | MAE min | MAE max | Spread | Sec/fit min-max |")
    add("| --- | --- | ---: | ---: | ---: | --- |")
    for family, info in stability.items():
        for item in sorted(info["per_parameter"], key=lambda r: -r["spread_pct"]):
            add(f"| {family} | `{item['parameter']}` | {_fmt(item['mae_min'])} | "
                f"{_fmt(item['mae_max'])} | {item['spread_pct']:.1f}% | "
                f"{item['sec_min']:.3f}-{item['sec_max']:.3f} |")
    add("")
    if ctx["figures"].get("fig_sensitivity.png"):
        add("![One-at-a-time sensitivity](fig_sensitivity.png)")
        add("")
    add("Spread of validation MAE over each family's whole grid:")
    add("")
    add("| Family | Best | Median | Worst | Settings within 10% of best | Stability |")
    add("| --- | ---: | ---: | ---: | ---: | --- |")
    for _, row in summary.sort_values("rank_tuned").iterrows():
        if row["status"] != "evaluated":
            continue
        add(f"| {FAMILY_LABELS.get(row['family'], row['family'])} | {_fmt(row['grid_mae_min'])} | "
            f"{_fmt(row['grid_mae_median'])} | {_fmt(row['grid_mae_max'])} | "
            f"{row['share_within_10pct_of_best']:.0%} | {row['stability']} |")
    add("")
    if not horizon_frame.empty:
        add("Ranking at other forecast horizons (tuned settings held fixed):")
        add("")
        horizons = sorted(horizon_frame["horizon"].unique())
        add("| Family | " + " | ".join(f"h={h} MAE (rank)" for h in horizons) + " |")
        add("| --- | " + " | ".join("---:" for _ in horizons) + " |")
        for family in evaluated["family"]:
            cells = []
            for h in horizons:
                match = horizon_frame.loc[(horizon_frame["horizon"] == h) & (horizon_frame["family"] == family)]
                if match.empty or match.iloc[0]["status"] != "evaluated":
                    cells.append("failed")
                else:
                    cells.append(f"{_fmt(match.iloc[0]['mae_mean'])} ({int(match.iloc[0]['rank'])})")
            add(f"| {FAMILY_LABELS.get(family, family)} | " + " | ".join(cells) + " |")
        add("")
        origins_text = ", ".join(
            f"h={h}: {int(horizon_frame.loc[horizon_frame['horizon'] == h, 'origins'].iloc[0])}"
            for h in horizons
        )
        add(f"Validation origins per horizon: {origins_text}.")
        add("")
        if ctx["figures"].get("fig_horizons.png"):
            add("![Ranking at other horizons](fig_horizons.png)")
            add("")

    # Stability conclusion.
    add("### Stability conclusion")
    add("")
    winner_info = stability.get(winner["family"])
    if winner_info:
        add(f"- {winner_label}: {winner_info['label']}. The largest one-at-a-time change "
            f"in MAE was {winner_info['max_spread_pct']:.0f}% (from "
            f"`{winner_info['most_influential_parameter']}`).")
    if not horizon_frame.empty:
        ranks = horizon_frame.loc[horizon_frame["family"] == winner["family"], ["horizon", "rank"]]
        ranks = ranks.dropna()
        if not ranks.empty:
            best_everywhere = bool((ranks["rank"] == 1).all())
            add(f"- Across horizons {', '.join(str(int(h)) for h in ranks['horizon'])} its rank was "
                f"{', '.join(str(int(r)) for r in ranks['rank'])}"
                + (" - first at every horizon tested." if best_everywhere
                   else " - it is not first at every horizon, so the choice depends on the horizon."))
    for family, info in stability.items():
        if family == winner["family"]:
            continue
        add(f"- {FAMILY_LABELS.get(family, family)}: {info['label']} "
            f"(max {info['max_spread_pct']:.0f}%, `{info['most_influential_parameter']}`).")
    add("")

    # Held-out months.
    holdout_frame: pd.DataFrame = ctx["holdout_frame"]
    add("## 7. Held-out time-period evaluation")
    add("")
    add(f"Each model below was fitted on {series.index[0]:%b %Y}-{series.index[dev_end - 1]:%b %Y} "
        f"and asked to forecast {series.index[dev_end]:%b %Y}-{series.index[-1]:%b %Y}, "
        "months it never saw. Positive error = over-forecast.")
    add("")
    if not holdout_frame.empty:
        add("| Model | Month | Actual | Forecast | Error | Error % |")
        add("| --- | --- | ---: | ---: | ---: | ---: |")
        for _, row in holdout_frame.iterrows():
            pct = row["error_pct"]
            pct_text = "n/a" if pct is None or pd.isna(pct) else f"{pct:+.1f}%"
            add(f"| {row['model']} | {row['month']} | {_fmt(row['actual'])} | "
                f"{_fmt(row['prediction'])} | {row['error']:+,.0f} | {pct_text} |")
        add("")
        for model, rows in holdout_frame.groupby("model", sort=False):
            over = int((rows["error"] > 0).sum())
            add(f"- {model}: MAE {_fmt(rows['error'].abs().mean())}; over-forecast in "
                f"{over} of {len(rows)} months; total bias "
                f"{rows['error'].sum() / rows['actual'].sum() * 100:+.1f}%.")
        add("")
    if ctx["figures"].get("fig_holdout.png"):
        add("![Held-out months](fig_holdout.png)")
        add("")

    # Group error analysis.
    groups_frame: pd.DataFrame = ctx["groups_frame"]
    add("## 8. Error analysis by borough and service (agency)")
    add("")
    if groups_frame.empty:
        add("Not run (the study was filtered to one group, or `--no-groups` was used).")
        add("")
    else:
        add("The same held-out months, scored separately for every borough, agency (each "
            "agency is one service / complaint type) and agency x borough cell. Each group "
            "uses the settings chosen citywide (not re-tuned per group); the seasonal-naive "
            "baseline is shown for comparison. Bias = total over(+)/under(-) forecast as a "
            "share of actual requests.")
        add("")
        level_names = {
            "borough_analysis": "Borough",
            "agency": "Agency (service)",
            "borough_analysis x agency": "Agency x borough",
        }
        evaluated_groups = groups_frame.loc[groups_frame["status"] == "evaluated"]
        for level in ("borough_analysis", "agency"):
            rows = evaluated_groups.loc[evaluated_groups["level"] == level].sort_values("selected_smape")
            if rows.empty:
                continue
            add(f"**{level_names[level]}**")
            add("")
            add("| Group | Avg actual / month | Selected MAE | sMAPE | Bias | Deployed MAE | Baseline MAE | Beats baseline |")
            add("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
            for _, row in rows.iterrows():
                add(f"| {row['group']} | {_fmt(row['holdout_actual_mean'])} | {_fmt(row['selected_mae'])} | "
                    f"{row['selected_smape']:.1f}% | {row['selected_bias_pct']:+.1f}% | "
                    f"{_fmt(row.get('deployed_mae'))} | {_fmt(row['baseline_mae'])} | "
                    f"{'yes' if row['beats_baseline'] else '**no**'} |")
            add("")
        cells = evaluated_groups.loc[~evaluated_groups["level"].isin(["borough_analysis", "agency"])]
        if not cells.empty:
            wins = int(cells["beats_baseline"].sum())
            add(f"**Agency x borough cells:** {len(cells)} evaluated; the selected model beats "
                f"the baseline in {wins} ({wins / len(cells):.0%}). Median sMAPE "
                f"{cells['selected_smape'].median():.1f}%. Five worst by sMAPE:")
            add("")
            add("| Cell | Avg actual / month | Selected MAE | sMAPE | Bias | Baseline MAE |")
            add("| --- | ---: | ---: | ---: | ---: | ---: |")
            for _, row in cells.sort_values("selected_smape", ascending=False).head(5).iterrows():
                add(f"| {row['group']} | {_fmt(row['holdout_actual_mean'])} | {_fmt(row['selected_mae'])} | "
                    f"{row['selected_smape']:.1f}% | {row['selected_bias_pct']:+.1f}% | {_fmt(row['baseline_mae'])} |")
            add("")
        skipped = groups_frame.loc[groups_frame["status"] != "evaluated"]
        if not skipped.empty:
            add("Not evaluated: " + "; ".join(
                f"{row['group']} ({row['status']})" for _, row in skipped.iterrows()) + ".")
            add("")
        if ctx["figures"].get("fig_group_errors.png"):
            add("![Held-out error by group](fig_group_errors.png)")
            add("")
            add("The figure leaves out groups averaging under 100 requests a month; they are in the tables above.")
            add("")

    # Limitations.
    add("## 9. Limitations")
    add("")
    add(f"- Short history: {len(series)} months, i.e. under three full yearly cycles. "
        "Seasonal patterns are estimated from very few repeats.")
    add(f"- Validation origins overlap (one month apart, {horizon}-month horizon), so their "
        "errors are correlated; the bootstrap treats them as independent and therefore "
        "overstates certainty somewhat.")
    add(f"- The holdout is only {len(series) - dev_end} months; one unusual month moves it a lot.")
    add("- Grids are small and were chosen around library/production defaults. A model "
        "that looks weak here might do better with settings outside these ranges.")
    add("- Tuned validation MAE is optimistic because the best of many settings is kept; "
        "the holdout and bootstrap columns are the fairer comparison.")
    add("- Run times are single-machine wall-clock measurements and are indicative only.")
    add("- Only point accuracy (MAE) drives the choice; interval quality is not compared.")
    add("- Group errors use the citywide-chosen settings; a group-specific model could do "
        "better. Small groups have few requests, so their percentage errors swing widely.")
    add("")
    add("## Files")
    add("")
    add("- `model_evaluation_table.csv` - data split, model, hyperparameters, MAE, run time, selection reason.")
    add("- `holdout_by_month.csv` - held-out forecasts vs actuals.")
    add("- `holdout_error_by_group.csv` - held-out error by borough, agency and cell.")
    add("- `fig_*.png` - figures embedded above.")
    add("- `tuning_results.csv` - every setting, per-origin MAE, run time.")
    add("- `family_summary.csv` - default vs tuned, holdout, stability, bootstrap share.")
    add("- `sensitivity_one_at_a_time.csv` - one-at-a-time slices.")
    add("- `horizon_sensitivity.csv` - ranking at other horizons.")
    add("- `study_results.json` - headline results.")
    add("")
    return "\n".join(lines)
