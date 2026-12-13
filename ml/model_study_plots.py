"""Static PNG figures for the model study report.

Colours follow a fixed categorical order (never cycled) with neutral ink for
actual values, thin marks, one y-axis per chart and a legend whenever a chart
has two or more series.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
GRID = "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # blue, orange, aqua, yellow


def _pyplot(output_dir: Path):
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir.parent / ".matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "axes.edgecolor": GRID,
            "axes.labelcolor": INK_SECONDARY,
            "axes.titlecolor": INK,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": INK_SECONDARY,
            "ytick.color": INK_SECONDARY,
            "font.size": 10,
            "legend.frameon": False,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
        }
    )
    return plt


def _thousands(axis) -> None:
    from matplotlib.ticker import FuncFormatter

    axis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}"))


def plot_mae_by_model(summary: pd.DataFrame, labels: dict[str, str], path: Path) -> None:
    plt = _pyplot(path.parent)
    rows = summary.loc[summary["status"] == "evaluated"].sort_values("tuned_val_mae", ascending=False)
    y = np.arange(len(rows))
    height = 0.38
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(rows) + 1.4))
    ax.barh(y + height / 2, rows["default_val_mae"], height=height - 0.04,
            color=SERIES[1], label="Default setting")
    ax.barh(y - height / 2, rows["tuned_val_mae"], height=height - 0.04,
            color=SERIES[0], label="Tuned setting")
    for position, value in zip(y - height / 2, rows["tuned_val_mae"]):
        ax.text(value, position, f" {value:,.0f}", va="center", fontsize=8, color=INK_SECONDARY)
    ax.set_yticks(y, [labels.get(f, f) for f in rows["family"]])
    ax.grid(axis="y", visible=False)
    _thousands(ax.xaxis)
    ax.set_xlabel("Mean validation MAE (requests per month, lower is better)")
    ax.set_title("Validation MAE by model: default vs tuned settings")
    ax.legend(loc="lower right")
    fig.savefig(path)
    plt.close(fig)


def plot_sensitivity(stability: dict[str, Any], labels: dict[str, str], path: Path) -> None:
    """Range chart: for each family x parameter, the MAE span from one-at-a-time changes."""

    plt = _pyplot(path.parent)
    rows = []
    for family, info in stability.items():
        for item in info["per_parameter"]:
            rows.append((family, item["parameter"], item["mae_min"], item["mae_max"], item["spread_pct"]))
    if not rows:
        return
    rows.sort(key=lambda r: (r[0], -r[4]))
    fig, ax = plt.subplots(figsize=(8.5, 0.36 * len(rows) + 1.4))
    y = np.arange(len(rows))[::-1]
    for position, (family, parameter, low, high, spread) in zip(y, rows):
        ax.plot([low, high], [position, position], color=SERIES[0], linewidth=2, solid_capstyle="round")
        ax.plot([low], [position], "o", color=SERIES[0], markersize=5)
        ax.text(high, position, f"  {spread:.0f}%", va="center", fontsize=8, color=INK_SECONDARY)
    ax.set_yticks(
        y,
        [f"{labels.get(f, f)} · {p.replace(f + '_', '').replace('arima_', '').replace('sarima_', '')}"
         for f, p, *_ in rows],
        fontsize=8,
    )
    ax.grid(axis="y", visible=False)
    _thousands(ax.xaxis)
    ax.set_xlabel("Validation MAE across the tested values (dot = tuned value, label = spread)")
    ax.set_title("Sensitivity: changing one setting at a time")
    fig.savefig(path)
    plt.close(fig)


def plot_horizons(horizon_frame: pd.DataFrame, families: list[str], labels: dict[str, str], path: Path) -> None:
    plt = _pyplot(path.parent)
    frame = horizon_frame.loc[horizon_frame["status"] == "evaluated"]
    if frame.empty:
        return
    fig, ax = plt.subplots(figsize=(7, 4))
    for colour, family in zip(SERIES, families[:4]):
        rows = frame.loc[frame["family"] == family].sort_values("horizon")
        ax.plot(rows["horizon"], rows["mae_mean"], color=colour, linewidth=2, marker="o",
                markersize=7, markeredgecolor=SURFACE, markeredgewidth=2,
                label=labels.get(family, family))
    horizons = sorted(frame["horizon"].unique())
    ax.set_xticks(horizons, [f"{h} month{'s' if h > 1 else ''}" for h in horizons])
    _thousands(ax.yaxis)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Validation MAE")
    ax.set_xlabel("Forecast horizon")
    ax.set_title("Does the ranking hold at other horizons?")
    ax.legend(loc="upper left")
    fig.savefig(path)
    plt.close(fig)


def plot_holdout(
    series: pd.Series,
    development_end: int,
    predictions: dict[str, np.ndarray],
    path: Path,
) -> None:
    plt = _pyplot(path.parent)
    history = series.iloc[max(0, development_end - 15):]
    holdout_index = series.index[development_end:]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.axvspan(holdout_index[0] - pd.Timedelta(days=15), holdout_index[-1] + pd.Timedelta(days=15),
               color=GRID, alpha=0.5, linewidth=0)
    ax.plot(history.index, history.values, color=INK, linewidth=2, label="Actual")
    # Lines within 0.5% of an earlier one would be hidden under it: merge their labels.
    merged: list[tuple[str, np.ndarray]] = []
    for label, values in predictions.items():
        for index, (kept_label, kept_values) in enumerate(merged):
            if np.max(np.abs(values - kept_values) / np.maximum(np.abs(kept_values), 1)) < 0.005:
                merged[index] = (f"{kept_label} ≈ {label.split('(')[-1].rstrip(')')}", kept_values)
                break
        else:
            merged.append((label, values))
    for colour, (label, values) in zip(SERIES, merged):
        ax.plot(holdout_index, values, color=colour, linewidth=2, marker="o", markersize=7,
                markeredgecolor=SURFACE, markeredgewidth=2, label=label)
    ax.text(holdout_index[0] - pd.Timedelta(days=12), ax.get_ylim()[1], "held out",
            va="top", fontsize=8, color=INK_SECONDARY)
    _thousands(ax.yaxis)
    ax.set_ylabel("Service requests per month")
    ax.set_title("Held-out months: forecast vs actual")
    ax.legend(loc="upper left")
    fig.autofmt_xdate()
    fig.savefig(path)
    plt.close(fig)


def plot_group_errors(groups: pd.DataFrame, path: Path, selected_label: str) -> None:
    plt = _pyplot(path.parent)
    # Groups under 100 requests a month swing by large percentages and would set
    # the axis; they stay in the report tables.
    rows = groups.loc[
        (groups["status"] == "evaluated")
        & groups["level"].isin(["borough_analysis", "agency"])
        & (groups["holdout_actual_mean"] >= 100)
    ].copy()
    if rows.empty:
        return
    rows = rows.sort_values(["level", "selected_smape"], ascending=[False, True])
    y = np.arange(len(rows))[::-1]
    height = 0.38
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(rows) + 1.4))
    ax.barh(y + height / 2, rows["selected_smape"], height=height - 0.04, color=SERIES[0], label=selected_label)
    ax.barh(y - height / 2, rows["baseline_smape"], height=height - 0.04, color=SERIES[1],
            label="Seasonal naive (baseline)")
    ax.set_yticks(y, rows["group"])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Held-out sMAPE % (lower is better)")
    ax.set_title("Held-out error by borough and agency")
    ax.legend(loc="lower right")
    fig.savefig(path)
    plt.close(fig)
