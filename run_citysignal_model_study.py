"""Model selection study: hyperparameter tuning and sensitivity analysis.

Evaluates every forecasting model family over a small, defined grid of settings,
documents the selection rule and how firm the choice is, and runs a sensitivity
analysis. Saved models, registries and the LLM agent are not touched.

    python .\\run_citysignal_model_study.py
    python .\\run_citysignal_model_study.py --quick
    python .\\run_citysignal_model_study.py --families seasonal_ratio xgboost prophet
    python .\\run_citysignal_model_study.py --filter agency=DOT
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from run_citysignal_forecasting_pipepline import (
    ML_DIR,
    PROJECT_ROOT,
    ensure_environment,
    parse_group_filters,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=ML_DIR / "forecast_config.json")
    parser.add_argument("--target-column")
    parser.add_argument(
        "--filter",
        dest="group_filters",
        action="append",
        default=[],
        metavar="COLUMN=VALUE",
        help="Repeat for each group dimension.",
    )
    parser.add_argument("--aggregation", choices=("sum", "mean", "weighted_mean"))
    parser.add_argument("--weight-column")
    parser.add_argument("--horizon", type=int, help="Validation horizon (default: config).")
    parser.add_argument(
        "--families",
        nargs="+",
        help="Model families to study (baselines are always included).",
    )
    parser.add_argument(
        "--sensitivity-horizons",
        nargs="+",
        type=int,
        default=[1, 3, 6],
        help="Horizons for the ranking check (default: 1 3 6).",
    )
    parser.add_argument("--quick", action="store_true", help="Use reduced grids.")
    parser.add_argument(
        "--no-groups",
        action="store_true",
        help="Skip the held-out error analysis by borough and agency.",
    )
    parser.add_argument("--resamples", type=int, default=2000)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    venv_python = ensure_environment()
    if Path(sys.executable).resolve() != venv_python.resolve():
        command = [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]
        return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode

    import logging

    from ml.forecast_service import OUTPUT_DIR, _configure_target, _scope_label, load_config
    from ml.model_study import run_model_study

    # Prophet/cmdstanpy log every fit; keep the study output readable.
    for name in ("cmdstanpy", "prophet"):
        logging.getLogger(name).setLevel(logging.WARNING)

    config = _configure_target(
        load_config(args.config),
        target_column=args.target_column,
        group_filters=parse_group_filters(args.group_filters),
        aggregation=args.aggregation,
        weight_column=args.weight_column,
    )
    if args.horizon:
        config["horizon"] = args.horizon
        config["test_horizon"] = args.horizon
    result = run_model_study(
        config,
        OUTPUT_DIR / "studies",
        families=args.families,
        quick=args.quick,
        horizons=tuple(args.sensitivity_horizons),
        resamples=args.resamples,
        run_label=_scope_label(config),
        include_groups=not args.no_groups,
    )
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
