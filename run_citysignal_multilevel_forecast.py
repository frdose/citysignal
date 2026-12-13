"""Forecast citywide, borough, agency, and agency x borough levels that add up."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from run_citysignal_forecasting_pipepline import main as run_forecasting_pipeline


def parse_args(argv: Sequence[str] | None = None) -> list[str]:
    parser = argparse.ArgumentParser(
        description=(
            "Forecast every level of the hierarchy with automatic model selection "
            "and reconcile subgroup forecasts to the citywide total. The LLM agent "
            "is not run and saved models are not changed."
        )
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="JSON forecasting configuration (defaults to ml/forecast_config.json).",
    )
    parser.add_argument("--horizon", type=int, help="Override forecast horizon.")
    parser.add_argument(
        "--target-column",
        help="Numeric prepared-data column to forecast.",
    )
    parser.add_argument(
        "--dimensions",
        nargs="+",
        metavar="COLUMN",
        help="Group columns (default: borough_analysis agency).",
    )
    parser.add_argument(
        "--aggregation",
        choices=("sum", "mean", "weighted_mean"),
        help="How to aggregate the target within each period.",
    )
    parser.add_argument(
        "--weight-column",
        help="Numeric weight column when using weighted_mean aggregation.",
    )
    args = parser.parse_args(argv)

    pipeline_args: list[str] = ["--multilevel"]
    if args.config is not None:
        pipeline_args.extend(["--config", str(args.config)])
    if args.horizon is not None:
        pipeline_args.extend(["--horizon", str(args.horizon)])
    if args.target_column:
        pipeline_args.extend(["--target-column", args.target_column])
    if args.dimensions:
        pipeline_args.extend(["--dimensions", *args.dimensions])
    if args.aggregation:
        pipeline_args.extend(["--aggregation", args.aggregation])
    if args.weight_column:
        pipeline_args.extend(["--weight-column", args.weight_column])
    return pipeline_args


def main(argv: Sequence[str] | None = None) -> int:
    pipeline_args = parse_args(argv)
    previous_argv = sys.argv
    try:
        sys.argv = [str(Path(__file__).resolve()), *pipeline_args]
        return run_forecasting_pipeline()
    finally:
        sys.argv = previous_argv


if __name__ == "__main__":
    raise SystemExit(main())
