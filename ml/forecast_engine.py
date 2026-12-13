"""Deterministic time-series validation, model comparison, and forecasting."""

from __future__ import annotations

import importlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config.data_paths import DATA_ROOT


METRICS = ("mae", "rmse", "smape")
MODEL_NAMES = (
    "naive",
    "seasonal_naive",
    "ets",
    "arima",
    "sarima",
    "prophet",
    "xgboost",
    # Deterministic, tunable version of the LLM-generated seasonal-ratio method
    # (year-over-year ratio predicted by a regularised linear model). Not in the
    # default candidate list; used by the model study (ml/model_study.py).
    "seasonal_ratio",
)
# Candidates used when a configuration does not list `candidate_models`.
DEFAULT_CANDIDATE_MODELS = tuple(name for name in MODEL_NAMES if name != "seasonal_ratio")
# Stored model name for algorithms written by the local LLM agent.
GENERATED_MODEL = "llm_generated"
# Earlier name for the same model type; artifacts saved under it still load.
LEGACY_GENERATED_MODELS = frozenset({"gemini_generated"})


def is_generated_model(model_name: str | None) -> bool:
    return model_name == GENERATED_MODEL or model_name in LEGACY_GENERATED_MODELS


@dataclass
class FittedForecastArtifact:
    model_name: str
    estimator: Any
    parameters: dict[str, Any]


def resolve_data_path(data_file: str) -> Path:
    """Resolve absolute paths directly and relative data paths under DATA_ROOT."""

    path = Path(data_file)
    return path if path.is_absolute() else DATA_ROOT / path


def _period_start(values: pd.Series, frequency: str) -> pd.Series:
    parsed = pd.to_datetime(values, errors="coerce")
    if parsed.isna().any():
        raise ValueError(
            f"Date column contains {int(parsed.isna().sum())} invalid value(s)."
        )

    if frequency == "MS":
        return parsed.dt.to_period("M").dt.to_timestamp()
    if frequency == "D":
        return parsed.dt.normalize()
    if frequency == "W-MON":
        return (parsed - pd.to_timedelta(parsed.dt.weekday, unit="D")).dt.normalize()
    raise ValueError("frequency must be one of 'MS', 'D', or 'W-MON'.")


def load_time_series(config: dict[str, Any]) -> pd.Series:
    """Load the existing aggregate without modifying it and build one time series."""

    source = resolve_data_path(config["data_file"])
    if not source.is_file():
        raise FileNotFoundError(f"Configured preprocessed data was not found: {source}")

    frame = pd.read_csv(source, low_memory=False)
    date_column = config["date_column"]
    target_column = config["target_column"]
    missing_columns = {
        column
        for column in (date_column, target_column, *config.get("filters", {}).keys())
        if column not in frame.columns
    }
    if missing_columns:
        raise ValueError(
            f"Preprocessed data is missing configured column(s): "
            f"{', '.join(sorted(missing_columns))}"
        )

    for column, expected in config.get("filters", {}).items():
        frame = frame.loc[frame[column].astype(str) == str(expected)].copy()
    if frame.empty:
        raise ValueError("No data remains after applying the configured filters.")

    frequency = config.get("frequency", "MS")
    frame["_period"] = _period_start(frame[date_column], frequency)
    if config.get("exclude_current_period", True):
        now = pd.Timestamp.now()
        if frequency == "MS":
            current_period = now.to_period("M").start_time
        elif frequency == "W-MON":
            current_period = (now - pd.Timedelta(days=now.weekday())).normalize()
        else:
            current_period = now.normalize()
        frame = frame.loc[frame["_period"] < current_period].copy()
    # Outcome measures (resolution time, closure rates) are incomplete for the
    # newest periods because many of those requests are still open.
    recent_to_exclude = int(config.get("exclude_recent_periods", 0) or 0)
    if recent_to_exclude > 0:
        periods = np.sort(frame["_period"].unique())
        if len(periods) <= recent_to_exclude:
            raise ValueError("exclude_recent_periods removes every period.")
        frame = frame.loc[frame["_period"] < periods[-recent_to_exclude]].copy()

    frame[target_column] = pd.to_numeric(frame[target_column], errors="coerce")
    weight_column = config.get("weight_column")
    if config.get("aggregation") == "weighted_mean" and weight_column in frame.columns:
        # A group-month with zero weight (e.g. no request with a valid resolution
        # time) has an undefined average and contributes nothing to the mean.
        zero_weight = pd.to_numeric(frame[weight_column], errors="coerce").eq(0)
        frame = frame.loc[~(zero_weight & frame[target_column].isna())].copy()
    if frame[target_column].isna().any():
        raise ValueError(
            f"Target column '{target_column}' contains missing or non-numeric values."
        )
    if not np.isfinite(frame[target_column].to_numpy(dtype=float)).all():
        raise ValueError(f"Target column '{target_column}' contains non-finite values.")
    if config.get("non_negative_target", False) and (frame[target_column] < 0).any():
        raise ValueError(
            f"Target column '{target_column}' contains negative values; "
            "configure an explicit data-quality policy before forecasting."
        )

    aggregation = config.get("aggregation", "sum")
    if aggregation == "sum":
        grouped = frame.groupby("_period", sort=True)[target_column].sum(min_count=1)
    elif aggregation == "mean":
        grouped = frame.groupby("_period", sort=True)[target_column].mean()
    elif aggregation == "weighted_mean":
        weight_column = config.get("weight_column")
        if not weight_column or weight_column not in frame.columns:
            raise ValueError(
                "weighted_mean requires an existing configured weight_column."
            )
        weights = pd.to_numeric(frame[weight_column], errors="coerce")
        if weights.isna().any() or (weights < 0).any():
            raise ValueError("Weight column must contain non-negative numeric values.")
        frame["_weighted_target"] = frame[target_column] * weights
        frame["_weight"] = weights
        totals = frame.groupby("_period", sort=True)[
            ["_weighted_target", "_weight"]
        ].sum()
        if (totals["_weight"] <= 0).any():
            raise ValueError("Weighted mean has one or more zero-weight periods.")
        grouped = totals["_weighted_target"] / totals["_weight"]
    else:
        raise ValueError("aggregation must be 'sum', 'mean', or 'weighted_mean'.")

    grouped.index = pd.DatetimeIndex(grouped.index, name="timestamp")
    grouped = grouped.sort_index().astype(float)
    if grouped.index.has_duplicates:
        raise ValueError("Multiple aggregated target values exist for a period.")
    if grouped.empty:
        raise ValueError("No complete observations remain after date filtering.")

    expected_index = pd.date_range(
        start=grouped.index[0],
        end=grouped.index[-1],
        freq=frequency,
        name="timestamp",
    )
    missing_periods = expected_index.difference(grouped.index)
    if len(missing_periods):
        is_filtered_count = (
            bool(config.get("filters"))
            and aggregation == "sum"
            and target_column.endswith("_requests")
        )
        if is_filtered_count:
            grouped = grouped.reindex(expected_index, fill_value=0.0)
        else:
            raise ValueError(
                "Time series has missing periods; refusing to silently fill them: "
                + ", ".join(
                    value.strftime("%Y-%m-%d") for value in missing_periods[:10]
                )
            )
    if grouped.isna().any():
        raise ValueError("Time series contains missing target values.")
    series = grouped.reindex(expected_index).rename_axis("timestamp")
    if config.get("series_end"):
        # The caller already decided where the series ends (multi-level runs align
        # every group to the citywide series).
        return series.loc[: pd.Timestamp(config["series_end"])]
    reason = incomplete_last_period(series, config, source)
    if reason:
        dropped = series.index[-1]
        print(
            f"[forecasting] WARNING: leaving out {dropped:%Y-%m}: {reason} It is not used "
            "for training, testing or scoring until its data is complete.",
            flush=True,
        )
        series = series.iloc[:-1]
        series.attrs["excluded_incomplete_period"] = {
            "period": dropped.isoformat(),
            "reason": reason,
        }
    return series


def coverage_file(data_path: Path) -> Path:
    """Sidecar written by the monthly-aggregate refresh: how far its source data reaches."""

    return data_path.with_name(data_path.stem + ".coverage.json")


def incomplete_last_period(
    series: pd.Series, config: dict[str, Any], source: Path
) -> str | None:
    """Why the newest period looks incomplete, or None.

    A finished month whose data was pulled part-way through looks like a real
    collapse in demand (October 2026 once held 104 requests instead of ~99,000),
    and would then be trained on, used as the holdout test and used to score
    saved forecasts. Two checks:
      1. the refresh's coverage sidecar says the source data stops before the
         period ends;
      2. for counts, the period is below `incomplete_period_ratio` (default 0.2)
         of the median of the six periods before it.
    """

    if len(series) < 2:
        return None
    last = series.index[-1]
    frequency = config.get("frequency", "MS")
    period_end = last + pd.tseries.frequencies.to_offset(frequency) - pd.Timedelta(seconds=1)

    sidecar = coverage_file(source)
    if sidecar.is_file():
        try:
            coverage = json.loads(sidecar.read_text(encoding="utf-8"))
            current = abs(source.stat().st_mtime - float(coverage["data_file_mtime"])) < 1
            last_record = pd.Timestamp(coverage["last_record"])
        except (OSError, ValueError, KeyError, TypeError):
            current = False
        if current and last_record < period_end.normalize():
            return (
                f"its source data stops on {last_record:%Y-%m-%d}, before the period ends."
            )

    ratio = float(config.get("incomplete_period_ratio", 0.2) or 0)
    if ratio > 0 and config.get("aggregation", "sum") == "sum" and len(series) >= 7:
        reference = float(series.iloc[-7:-1].median())
        value = float(series.iloc[-1])
        # Below about 50 a period is too small for a ratio to mean anything.
        if reference >= 50 and value < ratio * reference:
            return (
                f"it holds {value:,.0f}, under {ratio:.0%} of the previous six-period "
                f"median ({reference:,.0f}), which points to a partial data pull."
            )
    return None


def calculate_metrics(actual: Any, predicted: Any) -> dict[str, float]:
    """Calculate MAE, RMSE, and zero-safe sMAPE."""

    actual_values = np.asarray(actual, dtype=float)
    predicted_values = np.asarray(predicted, dtype=float)
    if actual_values.shape != predicted_values.shape or actual_values.size == 0:
        raise ValueError("Metrics require non-empty actual and predicted arrays of equal size.")
    if not np.isfinite(actual_values).all() or not np.isfinite(predicted_values).all():
        raise ValueError("Metrics cannot be calculated from non-finite values.")

    errors = predicted_values - actual_values
    denominator = np.abs(actual_values) + np.abs(predicted_values)
    smape_terms = np.divide(
        2 * np.abs(errors),
        denominator,
        out=np.zeros_like(errors, dtype=float),
        where=denominator != 0,
    )
    return {
        "mae": float(np.mean(np.abs(errors))),
        "rmse": float(np.sqrt(np.mean(np.square(errors)))),
        "smape": float(np.mean(smape_terms) * 100),
    }


def interval_metrics(actual: Any, lower: Any, upper: Any) -> dict[str, float]:
    actual_values = np.asarray(actual, dtype=float)
    lower_values = np.asarray(lower, dtype=float)
    upper_values = np.asarray(upper, dtype=float)
    if (
        actual_values.shape != lower_values.shape
        or actual_values.shape != upper_values.shape
        or actual_values.size == 0
    ):
        raise ValueError("Prediction intervals must match non-empty actual values.")
    if not (
        np.isfinite(actual_values).all()
        and np.isfinite(lower_values).all()
        and np.isfinite(upper_values).all()
    ):
        raise ValueError("Prediction interval metrics require finite values.")
    if np.any(lower_values > upper_values):
        raise ValueError("Prediction interval lower bounds cannot exceed upper bounds.")
    return {
        "coverage": float(
            np.mean((actual_values >= lower_values) & (actual_values <= upper_values))
        ),
        "mean_width": float(np.mean(upper_values - lower_values)),
        "observations": int(actual_values.size),
    }


def _select_validation_candidate(
    outcomes: dict[str, Any],
    metric: str,
    config: dict[str, Any],
) -> tuple[str, str]:
    ordered = sorted(
        outcomes,
        key=lambda name: (
            outcomes[name]["validation"][metric]["mean"],
            outcomes[name]["validation"][metric]["std"],
            name != "naive",
        ),
    )
    best = ordered[0]
    best_score = outcomes[best]["validation"][metric]["mean"]
    tolerance = float(config.get("interval_selection_metric_tolerance", 0.05))
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 1:
        raise ValueError(
            "interval_selection_metric_tolerance must be between 0 and 1."
        )
    comparable = [
        name
        for name in ordered
        if outcomes[name]["validation"][metric]["mean"]
        <= best_score * (1 + tolerance)
    ]
    with_intervals = [
        name
        for name in comparable
        if outcomes[name]["validation"].get("interval_coverage", {}).get("mean")
        is not None
    ]
    if len(with_intervals) < 2:
        return best, (
            f"{best} had the lowest mean rolling validation {metric} "
            f"({best_score:.4f}) among eligible candidates."
        )

    target = 1.0 - float(config.get("prediction_interval_alpha", 0.05))
    selected = min(
        with_intervals,
        key=lambda name: (
            abs(
                outcomes[name]["validation"]["interval_coverage"]["mean"]
                - target
            ),
            (
                outcomes[name]["validation"]["interval_coverage"].get("mean_width")
                if outcomes[name]["validation"]["interval_coverage"].get(
                    "mean_width"
                )
                is not None
                else math.inf
            ),
            outcomes[name]["validation"][metric]["mean"],
            outcomes[name]["validation"][metric]["std"],
            name != "naive",
        ),
    )
    if selected == best:
        return best, (
            f"{best} had the lowest mean rolling validation {metric} "
            f"({best_score:.4f}) among eligible candidates; interval coverage "
            "did not change the selection."
        )
    selected_coverage = outcomes[selected]["validation"]["interval_coverage"][
        "mean"
    ]
    return selected, (
        f"{selected} was within {tolerance:.0%} of the best validation {metric} "
        f"and had interval coverage ({selected_coverage:.1%}) closer to the "
        f"{target:.1%} nominal level than {best}; it was selected for the "
        "better accuracy/coverage trade-off."
    )


def _apply_prediction_floor(predicted: Any, config: dict[str, Any]) -> np.ndarray:
    minimum = config.get("minimum_prediction")
    if minimum is None and config.get("non_negative_target", False):
        minimum = 0.0
    values = np.asarray(predicted, dtype=float)
    return np.maximum(values, float(minimum)) if minimum is not None else values


def _future_index(last_timestamp: pd.Timestamp, horizon: int, frequency: str) -> pd.DatetimeIndex:
    return pd.date_range(
        start=last_timestamp,
        periods=horizon + 1,
        freq=frequency,
        name="timestamp",
    )[1:]


def _xgb_features(values: list[float], timestamp: pd.Timestamp, seasonal_period: int) -> list[float]:
    maximum_lag = max(3, min(seasonal_period, 12))
    features = [float(values[-lag]) for lag in (1, 2, 3)]
    features.extend(
        float(np.mean(values[-window:]))
        for window in (3, 6, maximum_lag)
        if len(values) >= window
    )
    if len(values) < maximum_lag:
        features.extend([float(np.mean(values))] * (3 - len(features) + 3))
    month = timestamp.month
    features.extend(
        [
            math.sin(2 * math.pi * month / 12),
            math.cos(2 * math.pi * month / 12),
        ]
    )
    return features


SEASONAL_RATIO_REGRESSORS = ("ridge", "lasso", "elasticnet")


def _fit_predict_seasonal_ratio(
    values: np.ndarray,
    horizon: int,
    seasonal_period: int,
    config: dict[str, Any],
) -> tuple[np.ndarray, None, None, FittedForecastArtifact]:
    """Seasonal Ratio Model: forecast = same month last year x predicted YoY ratio.

    The year-over-year ratio series r_t = y_t / y_(t-s) is modelled as a linear
    function of r_(t-1) with a regularised regression, then rolled forward. With
    regressor="elasticnet", alpha=0.01, l1_ratio=0.5 and clip 0.5-2.0 this matches
    the deployed LLM-generated model `seasonal_ratio_trend_elasticnet_tuned`.
    """

    linear_model = importlib.import_module("sklearn.linear_model")
    regressor = str(config.get("seasonal_ratio_regressor", "elasticnet")).lower()
    alpha = float(config.get("seasonal_ratio_alpha", 0.01))
    l1_ratio = float(config.get("seasonal_ratio_l1_ratio", 0.5))
    clip_low = float(config.get("seasonal_ratio_clip_min", 0.5))
    clip_high = float(config.get("seasonal_ratio_clip_max", 2.0))
    if regressor not in SEASONAL_RATIO_REGRESSORS:
        raise ValueError(
            f"seasonal_ratio_regressor must be one of {', '.join(SEASONAL_RATIO_REGRESSORS)}."
        )
    if alpha <= 0 or not 0 <= l1_ratio <= 1 or not 0 < clip_low < clip_high:
        raise ValueError("Invalid seasonal-ratio parameters.")
    if len(values) < seasonal_period + 3:
        raise ValueError(
            f"Seasonal ratio requires at least {seasonal_period + 3} observations."
        )

    ratios = [
        values[index] / max(values[index - seasonal_period], 1.0)
        for index in range(seasonal_period, len(values))
    ]
    features = np.asarray(ratios[:-1], dtype=float).reshape(-1, 1)
    targets = np.asarray(ratios[1:], dtype=float)
    if regressor == "ridge":
        model = linear_model.Ridge(alpha=alpha)
    elif regressor == "lasso":
        model = linear_model.Lasso(alpha=alpha)
    else:
        model = linear_model.ElasticNet(alpha=alpha, l1_ratio=l1_ratio)
    model.fit(features, targets)

    history = values.tolist()
    ratio = float(ratios[-1])
    predictions = []
    for _ in range(horizon):
        ratio = float(model.predict(np.asarray([[ratio]]))[0])
        ratio = min(max(ratio, clip_low), clip_high)
        value = history[len(history) - seasonal_period] * ratio
        predictions.append(float(value))
        history.append(value)
    return (
        np.asarray(predictions, dtype=float),
        None,
        None,
        FittedForecastArtifact(
            "seasonal_ratio",
            model,
            {
                "regressor": regressor,
                "alpha": alpha,
                "l1_ratio": l1_ratio if regressor == "elasticnet" else None,
                "ratio_clip": [clip_low, clip_high],
                "seasonal_period": seasonal_period,
            },
        ),
    )


def _fit_predict(
    model_name: str,
    history: pd.Series,
    future_index: pd.DatetimeIndex,
    config: dict[str, Any],
    generated_source: str | None = None,
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None, Any]:
    """Fit one candidate on history and forecast exactly the requested horizon."""

    values = history.to_numpy(dtype=float)
    horizon = len(future_index)
    seasonal_period = int(config.get("seasonal_period", 12))
    interval_alpha = float(config.get("prediction_interval_alpha", 0.05))
    if not 0 < interval_alpha < 1:
        raise ValueError("prediction_interval_alpha must be between zero and one.")

    if is_generated_model(model_name):
        if generated_source is None:
            raise ValueError("LLM-generated model code is required for this candidate.")
        from ml.forecast_executor import run_generated_forecaster_isolated

        predicted = run_generated_forecaster_isolated(
            generated_source,
            values.tolist(),
            horizon,
            seasonal_period,
        )
        return (
            np.asarray(predicted, dtype=float),
            None,
            None,
            FittedForecastArtifact(
                model_name,
                None,
                {
                    "generated_source": generated_source,
                    "forecasting_method": "LLM-generated and sandbox-validated Python",
                },
            ),
        )

    if model_name == "naive":
        prediction = np.repeat(values[-1], horizon)
        return (
            prediction,
            None,
            None,
            FittedForecastArtifact(
                model_name,
                None,
                {"last_value": float(values[-1])},
            ),
        )

    if model_name == "seasonal_naive":
        if len(values) < seasonal_period:
            raise ValueError(
                f"Seasonal naive requires at least {seasonal_period} observations; "
                f"found {len(values)}."
            )
        seasonal_values = values[-seasonal_period:]
        prediction = np.resize(seasonal_values, horizon)
        return (
            prediction,
            None,
            None,
            FittedForecastArtifact(
                model_name,
                None,
                {
                    "seasonal_period": seasonal_period,
                    "last_season": seasonal_values.tolist(),
                },
            ),
        )

    if model_name == "seasonal_ratio":
        return _fit_predict_seasonal_ratio(values, horizon, seasonal_period, config)

    if model_name == "ets":
        module = importlib.import_module("statsmodels.tsa.holtwinters")
        # "auto" (default) keeps the original rule: seasonal once two cycles exist,
        # additive trend once a year of data exists. Explicit values are tuning options.
        seasonal_setting = config.get("ets_seasonal", "auto")
        if seasonal_setting == "auto":
            seasonal = "add" if len(values) >= 2 * seasonal_period else None
        else:
            seasonal = seasonal_setting or None
            if seasonal and len(values) < 2 * seasonal_period:
                raise ValueError(
                    f"Seasonal ETS requires at least {2 * seasonal_period} observations."
                )
        trend_setting = config.get("ets_trend", "auto")
        if trend_setting == "auto":
            trend = "add" if len(values) >= 12 else None
        else:
            trend = trend_setting or None
        damped = bool(config.get("ets_damped_trend", False)) and trend is not None
        if seasonal == "mul" and (values <= 0).any():
            raise ValueError("Multiplicative ETS seasonality requires positive values.")
        model = module.ExponentialSmoothing(
            history,
            trend=trend,
            damped_trend=damped,
            seasonal=seasonal,
            seasonal_periods=seasonal_period if seasonal else None,
            initialization_method="estimated",
        ).fit(optimized=True)
        forecast = model.forecast(horizon)
        return (
            np.asarray(forecast, dtype=float),
            None,
            None,
            FittedForecastArtifact(
                model_name,
                model,
                {
                    "trend": trend,
                    "seasonal": model.model.seasonal,
                    "seasonal_periods": model.model.seasonal_periods,
                    "damped_trend": model.model.damped_trend,
                },
            ),
        )

    if model_name in {"arima", "sarima"}:
        module = importlib.import_module("statsmodels.tsa.arima.model")
        stationarity_module = importlib.import_module("statsmodels.tsa.stattools")
        constant_series = bool(np.all(values == values[0]))
        adf_pvalue = (
            None
            if constant_series
            else float(stationarity_module.adfuller(values, autolag="AIC")[1])
        )
        difference_order = 0 if adf_pvalue is None or adf_pvalue < 0.05 else 1
        # Optional fixed differencing order for tuning; None keeps the ADF rule.
        if config.get("arima_d") is not None:
            difference_order = int(config["arima_d"])
        seasonal_order = (0, 0, 0, 0)
        if model_name == "sarima":
            if len(values) < 2 * seasonal_period:
                raise ValueError(
                    f"SARIMA requires at least {2 * seasonal_period} training observations."
                )
            seasonal_order = (
                int(config.get("sarima_seasonal_p", 1)),
                1,
                int(config.get("sarima_seasonal_q", 1)),
                seasonal_period,
            )
        model = module.ARIMA(
            history,
            order=(
                int(config.get("arima_p", 1)),
                difference_order,
                int(config.get("arima_q", 1)),
            ),
            seasonal_order=seasonal_order,
            enforce_stationarity=False,
            enforce_invertibility=False,
        ).fit()
        forecast = model.get_forecast(steps=horizon)
        predicted = np.asarray(forecast.predicted_mean, dtype=float)
        interval = np.asarray(forecast.conf_int(alpha=interval_alpha), dtype=float)
        return (
            predicted,
            interval[:, 0],
            interval[:, 1],
            FittedForecastArtifact(
                model_name,
                model,
                {
                    "order": tuple(model.model.order),
                    "seasonal_order": tuple(model.model.seasonal_order),
                    "adf_pvalue": adf_pvalue,
                    "nonseasonal_differencing": difference_order,
                    "stationarity_test": (
                        "skipped_constant_series"
                        if constant_series
                        else "adfuller"
                    ),
                },
            ),
        )

    if model_name == "prophet":
        prophet_class = getattr(importlib.import_module("prophet"), "Prophet")
        training = pd.DataFrame({"ds": history.index, "y": values})
        # Same two-cycle rule as seasonal ETS/SARIMA; a day-span test excluded
        # exactly 24 monthly observations (700 days).
        yearly = len(values) >= 2 * seasonal_period
        # Library defaults unless the configuration sets a tuning value.
        changepoint_prior = float(config.get("prophet_changepoint_prior_scale", 0.05))
        seasonality_prior = float(config.get("prophet_seasonality_prior_scale", 10.0))
        seasonality_mode = str(config.get("prophet_seasonality_mode", "additive"))
        model = prophet_class(
            yearly_seasonality=yearly,
            weekly_seasonality=False,
            daily_seasonality=False,
            interval_width=1 - interval_alpha,
            changepoint_prior_scale=changepoint_prior,
            seasonality_prior_scale=seasonality_prior,
            seasonality_mode=seasonality_mode,
        )
        model.fit(training)
        future = pd.DataFrame({"ds": future_index})
        forecast = model.predict(future)
        return (
            forecast["yhat"].to_numpy(dtype=float),
            forecast["yhat_lower"].to_numpy(dtype=float),
            forecast["yhat_upper"].to_numpy(dtype=float),
            FittedForecastArtifact(
                model_name,
                model,
                {
                    "yearly_seasonality": yearly,
                    "weekly_seasonality": False,
                    "daily_seasonality": False,
                    "changepoint_prior_scale": changepoint_prior,
                    "seasonality_prior_scale": seasonality_prior,
                    "seasonality_mode": seasonality_mode,
                },
            ),
        )

    if model_name == "xgboost":
        xgb_class = getattr(importlib.import_module("xgboost"), "XGBRegressor")
        maximum_lag = max(3, min(seasonal_period, 12))
        training_features = []
        training_targets = []
        for target_index in range(maximum_lag, len(values)):
            training_features.append(
                _xgb_features(
                    values[:target_index].tolist(),
                    history.index[target_index],
                    seasonal_period,
                )
            )
            training_targets.append(float(values[target_index]))
        if not training_targets:
            raise ValueError(
                f"XGBoost requires at least {maximum_lag + 1} training observations."
            )

        n_estimators = int(config.get("xgboost_n_estimators", 100))
        max_depth = int(config.get("xgboost_max_depth", 3))
        learning_rate = float(config.get("xgboost_learning_rate", 0.05))
        subsample = float(config.get("xgboost_subsample", 1.0))
        if n_estimators < 1 or max_depth < 1 or learning_rate <= 0:
            raise ValueError("XGBoost parameters must be positive.")
        if not 0 < subsample <= 1:
            raise ValueError("xgboost_subsample must be in (0, 1].")
        model = xgb_class(
            n_estimators=n_estimators,
            max_depth=max_depth,
            learning_rate=learning_rate,
            subsample=subsample,
            objective="reg:squarederror",
            random_state=42,
            n_jobs=1,
        )
        model.fit(np.asarray(training_features), np.asarray(training_targets))
        recursive_values = values.tolist()
        predictions = []
        for timestamp in future_index:
            features = _xgb_features(
                recursive_values,
                timestamp,
                seasonal_period,
            )
            prediction = float(model.predict(np.asarray([features]))[0])
            predictions.append(prediction)
            recursive_values.append(prediction)
        return (
            np.asarray(predictions),
            None,
            None,
            FittedForecastArtifact(
                model_name,
                model,
                {
                    "n_estimators": n_estimators,
                    "max_depth": max_depth,
                    "learning_rate": learning_rate,
                    "subsample": subsample,
                    "lags": [1, 2, 3, maximum_lag],
                    "rolling_windows": [3, 6, maximum_lag],
                    "recursive_multi_step": True,
                },
            ),
        )

    raise ValueError(f"Unknown forecasting model: {model_name}")


def evaluate_candidates(
    series: pd.Series,
    config: dict[str, Any],
    generated_source: str | None = None,
    *,
    evaluate_final_test: bool = True,
) -> dict[str, Any]:
    """Compare all configured models on identical rolling-origin validation windows."""

    horizon, test_horizon, windows, development_end, origins = _validation_layout(
        series,
        config,
    )
    seasonal_period = int(config.get("seasonal_period", 12))
    test_actual = series.iloc[development_end:]
    candidates = list(config.get("candidate_models", list(DEFAULT_CANDIDATE_MODELS)))
    if generated_source is not None and not any(is_generated_model(c) for c in candidates):
        candidates.append(GENERATED_MODEL)
    allowed_models = {*MODEL_NAMES, GENERATED_MODEL, *LEGACY_GENERATED_MODELS}
    unknown = set(candidates) - allowed_models
    if unknown:
        raise ValueError(f"Unknown candidate model(s): {', '.join(sorted(unknown))}")

    outcomes: dict[str, Any] = {}
    total_folds = len(origins)
    for candidate_number, model_name in enumerate(candidates, start=1):
        candidate_started_at = time.monotonic()
        print(
            f"[forecasting] Evaluating candidate "
            f"{candidate_number}/{len(candidates)}: {model_name}.",
            flush=True,
        )
        if (
            model_name == "sarima"
            and min(origins) < 2 * seasonal_period
        ):
            outcomes[model_name] = {
                "status": "ineligible",
                "reason": (
                    f"SARIMA requires at least {2 * seasonal_period} training "
                    f"observations (two seasonal cycles); the first shared "
                    f"validation window has {min(origins)}."
                ),
                "windows": [],
            }
            print(
                f"[forecasting] Skipping {model_name}: not enough training history.",
                flush=True,
            )
            continue

        fold_results = []
        errors = []
        relative_errors: list[float] = []
        interval_coverage: list[float] = []
        interval_widths: list[float] = []
        interval_observations = 0
        for window_number, origin in enumerate(origins, start=1):
            train = series.iloc[:origin]
            actual = series.iloc[origin : origin + horizon]
            print(
                f"[forecasting] {model_name}: validation window "
                f"{window_number}/{total_folds} "
                f"({len(train)} training observations).",
                flush=True,
            )
            try:
                if model_name == "sarima" and len(train) < 2 * seasonal_period:
                    raise ValueError(
                        f"SARIMA needs {2 * seasonal_period} training observations; "
                        f"this window has {len(train)}."
                    )
                calibration_errors = list(relative_errors)
                predicted, lower, upper, _ = _fit_predict(
                    model_name,
                    train,
                    actual.index,
                    config,
                    generated_source,
                )
                predicted = _apply_prediction_floor(predicted, config)
                metrics = calculate_metrics(actual.to_numpy(), predicted)
                actual_values = actual.to_numpy(dtype=float)
                if lower is None or upper is None:
                    empirical = empirical_prediction_interval(
                        np.asarray(predicted, dtype=float),
                        {"relative_errors": calibration_errors},
                        float(config.get("prediction_interval_alpha", 0.05)),
                    )
                    if empirical is not None:
                        lower, upper = empirical
                fold_result = {
                    "window": window_number,
                    "training_observations": len(train),
                    "start": actual.index[0].isoformat(),
                    "end": actual.index[-1].isoformat(),
                    **metrics,
                }
                if lower is not None and upper is not None:
                    interval = interval_metrics(actual_values, lower, upper)
                    fold_result["interval_coverage"] = interval["coverage"]
                    fold_result["interval_mean_width"] = interval["mean_width"]
                    fold_result["interval_observations"] = interval["observations"]
                    interval_coverage.append(interval["coverage"])
                    interval_widths.append(interval["mean_width"])
                    interval_observations += interval["observations"]
                relative_errors.extend(
                    round(float((estimate - observed) / observed), 4)
                    for estimate, observed in zip(predicted, actual_values)
                    if observed != 0
                )
                fold_results.append(fold_result)
                print(
                    f"[forecasting] {model_name}: window {window_number} "
                    f"completed (MAE {metrics['mae']:.3f}).",
                    flush=True,
                )
            except Exception as error:
                errors.append(
                    {
                        "window": window_number,
                        "error": f"{type(error).__name__}: {error}",
                    }
                )
                print(
                    f"[forecasting] {model_name}: window {window_number} failed "
                    f"({type(error).__name__}: {error}).",
                    flush=True,
                )

        if errors:
            status = "unavailable" if any(
                "ModuleNotFoundError" in item["error"]
                or "ImportError" in item["error"]
                for item in errors
            ) else "failed"
            outcomes[model_name] = {
                "status": status,
                "error": errors,
                "windows": fold_results,
            }
            print(
                f"[forecasting] Candidate {model_name} {status} after "
                f"{time.monotonic() - candidate_started_at:.1f}s.",
                flush=True,
            )
            continue

        outcome: dict[str, Any] = {
            "status": "evaluated",
            "windows": fold_results,
            "validation": {},
        }
        for metric in METRICS:
            metric_values = [fold[metric] for fold in fold_results]
            outcome["validation"][metric] = {
                "mean": float(np.mean(metric_values)),
                "std": float(np.std(metric_values)),
            }
        outcome["validation"]["interval_coverage"] = {
            "mean": (
                float(np.mean(interval_coverage)) if interval_coverage else None
            ),
            "std": (
                float(np.std(interval_coverage)) if interval_coverage else None
            ),
            "mean_width": (
                float(np.mean(interval_widths)) if interval_widths else None
            ),
            "observations": interval_observations,
            "folds": len(interval_coverage),
            "target": 1.0 - float(config.get("prediction_interval_alpha", 0.05)),
        }
        # Kept with the metrics so saved models can derive a range later.
        outcome["validation"]["relative_errors"] = relative_errors
        outcomes[model_name] = outcome
        print(
            f"[forecasting] Candidate {model_name} evaluated in "
            f"{time.monotonic() - candidate_started_at:.1f}s.",
            flush=True,
        )

    primary_metric = config.get("selection_metric", "mae").lower()
    if primary_metric not in METRICS:
        raise ValueError(f"selection_metric must be one of {', '.join(METRICS)}.")
    eligible = {
        name: result
        for name, result in outcomes.items()
        if result["status"] == "evaluated"
    }
    max_mae = config.get("max_validation_mae")
    quality_eligible = {
        name: result
        for name, result in eligible.items()
        if max_mae is None
        or result["validation"]["mae"]["mean"] <= float(max_mae)
    }

    selected_model = None
    rationale = "No candidate completed validation and passed configured quality thresholds."
    if quality_eligible:
        selected_model, rationale = _select_validation_candidate(
            quality_eligible,
            primary_metric,
            config,
        )
        benchmark_scores = {
            name: quality_eligible[name]["validation"][primary_metric]["mean"]
            for name in ("naive", "seasonal_naive")
            if name in quality_eligible
        }
        best_benchmark = (
            min(benchmark_scores, key=benchmark_scores.get)
            if benchmark_scores
            else None
        )
        if (
            selected_model not in {"naive", "seasonal_naive"}
            and best_benchmark is not None
            and quality_eligible[selected_model]["validation"][primary_metric]["mean"]
            >= benchmark_scores[best_benchmark]
        ):
            selected_model = best_benchmark
            rationale = (
                f"{best_benchmark} remains the strongest baseline: other eligible "
                f"candidates did not improve validation {primary_metric}."
            )

    test_metrics = None
    test_forecasts = []
    if selected_model is not None and evaluate_final_test:
        training = series.iloc[:development_end]
        try:
            predicted, _, _, _ = _fit_predict(
                selected_model,
                training,
                test_actual.index,
                config,
                generated_source,
            )
            predicted = _apply_prediction_floor(predicted, config)
            test_metrics = calculate_metrics(test_actual.to_numpy(), predicted)
            test_forecasts = [
                {
                    "timestamp": timestamp.isoformat(),
                    "actual": float(actual),
                    "prediction": float(estimate),
                }
                for timestamp, actual, estimate in zip(
                    test_actual.index,
                    test_actual.to_numpy(),
                    predicted,
                )
            ]
        except Exception as error:
            outcomes[selected_model]["test_error"] = (
                f"{type(error).__name__}: {error}"
            )
            selected_model = None
            rationale = (
                "The validation-selected model failed on the untouched final test; "
                "no model was deployed."
            )

    comparison_rows = []
    for name, outcome in outcomes.items():
        row: dict[str, Any] = {
            "model": name,
            "status": outcome["status"],
            "selected": name == selected_model,
            "error": (
                outcome.get("error")
                or outcome.get("test_error")
                or outcome.get("reason")
            ),
        }
        for metric in METRICS:
            values = outcome.get("validation", {}).get(metric, {})
            row[f"validation_{metric}_mean"] = values.get("mean")
            row[f"validation_{metric}_std"] = values.get("std")
        interval = outcome.get("validation", {}).get("interval_coverage", {})
        row["validation_interval_coverage"] = interval.get("mean")
        row["validation_interval_mean_width"] = interval.get("mean_width")
        row["validation_interval_observations"] = interval.get("observations", 0)
        if name == selected_model and test_metrics:
            row.update(
                {f"test_{metric}": value for metric, value in test_metrics.items()}
            )
        comparison_rows.append(row)

    return {
        "selected_model": selected_model,
        "selection_metric": primary_metric,
        "validation_windows": windows,
        "validation_origins": [series.index[origin].isoformat() for origin in origins],
        "test_period": {
            "start": test_actual.index[0].isoformat(),
            "end": test_actual.index[-1].isoformat(),
            "observations": len(test_actual),
        },
        "test_metrics": test_metrics,
        "test_forecasts": test_forecasts,
        "rationale": rationale,
        "reliable": selected_model is not None,
        "models": outcomes,
        "comparison": comparison_rows,
    }


def _validation_layout(
    series: pd.Series,
    config: dict[str, Any],
) -> tuple[int, int, int, int, list[int]]:
    horizon = int(config.get("horizon", 3))
    test_horizon = int(config.get("test_horizon", horizon))
    requested_windows = int(config.get("validation_windows", 2))
    if horizon < 1 or test_horizon < 1 or requested_windows < 1:
        raise ValueError("Forecast horizons and validation window count must be positive.")

    minimum_training = int(config.get("minimum_training_observations", 12))
    seasonal_period = int(config.get("seasonal_period", 12))
    if len(series) >= 2 * seasonal_period + horizon * (requested_windows + 1):
        minimum_training = max(minimum_training, 2 * seasonal_period)
    available_windows = (len(series) - test_horizon - minimum_training) // horizon
    windows = min(requested_windows, available_windows)
    if windows < 1:
        required = minimum_training + 2 * horizon
        raise ValueError(
            f"Insufficient history: need at least {required} complete observations "
            f"for a training window, validation, and final test; found {len(series)}."
        )
    if len(series) <= test_horizon:
        raise ValueError("Final test horizon must be shorter than the available series.")

    development_end = len(series) - test_horizon
    first_origin = development_end - windows * horizon
    origins = [first_origin + index * horizon for index in range(windows)]
    return horizon, test_horizon, windows, development_end, origins


def initial_validation_training_series(
    series: pd.Series,
    config: dict[str, Any],
) -> pd.Series:
    """Return only the first rolling window available for agent code design."""

    _, _, _, _, origins = _validation_layout(series, config)
    return series.iloc[: origins[0]]


MIN_INTERVAL_ERRORS = 3


def empirical_prediction_interval(
    predicted: np.ndarray,
    validation_metrics: dict[str, Any] | None,
    alpha: float,
) -> tuple[np.ndarray, np.ndarray] | None:
    """Approximate range from the model's own rolling-validation errors.

    Uses the (1 - alpha) quantile of absolute relative errors, so the band scales
    with the forecast level. With few validation windows it is a rough guide.
    """

    errors = (validation_metrics or {}).get("relative_errors") or []
    if len(errors) < MIN_INTERVAL_ERRORS:
        return None
    spread = float(np.quantile(np.abs(np.asarray(errors, dtype=float)), 1 - alpha))
    return predicted * (1 - spread), predicted * (1 + spread)


def forecast_with_model(
    model_name: str,
    series: pd.Series,
    config: dict[str, Any],
    horizon: int | None = None,
    generated_source: str | None = None,
    validation_metrics: dict[str, Any] | None = None,
) -> tuple[pd.DataFrame, Any]:
    """Fit the chosen model on the supplied history and return future predictions.

    Models without native intervals get an approximate range from
    ``validation_metrics["relative_errors"]`` when supplied.
    """

    forecast_horizon = int(horizon or config.get("horizon", 3))
    if forecast_horizon < 1:
        raise ValueError("Forecast horizon must be at least one period.")
    future_index = _future_index(
        series.index[-1],
        forecast_horizon,
        config.get("frequency", "MS"),
    )
    predicted, lower, upper, fitted_model = _fit_predict(
        model_name,
        series,
        future_index,
        config,
        generated_source,
    )
    interval_method = "model"
    if lower is None or upper is None:
        empirical = empirical_prediction_interval(
            np.asarray(predicted, dtype=float),
            validation_metrics,
            float(config.get("prediction_interval_alpha", 0.05)),
        )
        if empirical is None:
            interval_method = "none"
        else:
            lower, upper = empirical
            interval_method = "validation_errors"
    minimum = config.get("minimum_prediction")
    if minimum is None and config.get("non_negative_target", False):
        minimum = 0.0
    if minimum is not None:
        predicted = np.maximum(predicted, float(minimum))
        if lower is not None:
            lower = np.maximum(lower, float(minimum))
        if upper is not None:
            upper = np.maximum(upper, float(minimum))
    forecast = pd.DataFrame(
        {
            "timestamp": future_index,
            "prediction": predicted,
            "lower_95": lower if lower is not None else np.nan,
            "upper_95": upper if upper is not None else np.nan,
            "interval_method": interval_method,
        }
    )
    return forecast, fitted_model


def detect_possible_level_shift(series: pd.Series, window: int = 3) -> dict[str, Any]:
    """Return a conservative descriptive level-shift signal, not an auto-exclusion."""

    if len(series) < window + 12:
        return {
            "possible_shift": False,
            "reason": "At least 12 baseline observations plus the recent window are required.",
        }
    baseline = series.iloc[-(window + 12) : -window].to_numpy(dtype=float)
    recent = series.iloc[-window:].to_numpy(dtype=float)
    baseline_median = float(np.median(baseline))
    mad = float(np.median(np.abs(baseline - baseline_median)))
    scale = max(1.4826 * mad, abs(baseline_median) * 0.05, 1.0)
    shift = float(np.median(recent) - baseline_median)
    return {
        "possible_shift": bool(abs(shift) > 3 * scale),
        "baseline_median": baseline_median,
        "recent_median": float(np.median(recent)),
        "robust_scale": scale,
        "shift_in_robust_scales": float(shift / scale),
        "reason": (
            "Possible sustained level shift; investigate data quality and context."
            if abs(shift) > 3 * scale
            else "No level shift exceeded the conservative screening threshold."
        ),
    }
