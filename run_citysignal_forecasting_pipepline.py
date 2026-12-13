"""Standalone CitySignal forecasting runner; separate from the main ETL pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
ML_DIR = PROJECT_ROOT / "ml"
if sys.platform == "win32":
    VENV_DIR = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        / "CitySignal"
        / "forecasting"
        / ".venv-py313"
    )
else:
    VENV_DIR = ML_DIR / ".venv-py313"
REQUIREMENTS = ML_DIR / "requirements-forecasting.txt"
FORECASTING_IMPORTS = (
    "numpy",
    "pandas",
    "statsmodels",
    "sklearn",
    "xgboost",
    "prophet",
    "matplotlib.pyplot",
    "apscheduler",
    "sqlalchemy",
    "joblib",
    "dotenv",
)


def get_environment_python() -> Path:
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def check_forecasting_imports(venv_python: Path) -> subprocess.CompletedProcess[str]:
    imports = ", ".join(repr(module) for module in FORECASTING_IMPORTS)
    command = (
        "import importlib; "
        f"[importlib.import_module(module) for module in ({imports},)]"
    )
    return subprocess.run(
        [str(venv_python), "-B", "-c", command],
        check=False,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    )


def ensure_environment() -> Path:
    """Create an isolated Python 3.13 environment and install forecasting packages."""

    venv_python = get_environment_python()
    if not venv_python.exists():
        print("[forecasting] Creating the Python 3.13 environment.", flush=True)
        py_launcher = shutil.which("py")
        python_313 = shutil.which("python3.13")
        if py_launcher:
            command = [py_launcher, "-3.13", "-m", "venv", str(VENV_DIR)]
        elif python_313:
            command = [python_313, "-m", "venv", str(VENV_DIR)]
        elif sys.version_info[:2] == (3, 13):
            command = [sys.executable, "-m", "venv", str(VENV_DIR)]
        else:
            raise RuntimeError(
                "The forecasting pipeline needs Python 3.13. Install Python 3.13 "
                "or provide the `py -3.13` launcher, then rerun this script."
            )
        subprocess.run(command, check=True, cwd=PROJECT_ROOT)

    version = subprocess.run(
        [
            str(venv_python),
            "-c",
            "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')",
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    ).stdout.strip()
    if version != "3.13":
        raise RuntimeError(
            f"Forecast environment is Python {version}; Python 3.13 is required. "
            f"Remove {VENV_DIR} and rerun."
        )

    requirements_hash = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    environment_dir = venv_python.parent.parent
    requirements_marker = environment_dir / ".citysignal-forecasting-requirements.sha256"
    installed_hash = (
        requirements_marker.read_text(encoding="ascii").strip()
        if requirements_marker.is_file()
        else None
    )
    import_check = check_forecasting_imports(venv_python)
    if installed_hash == requirements_hash and import_check.returncode == 0:
        print("[forecasting] Forecasting dependencies are already installed.", flush=True)
    else:
        if import_check.returncode != 0:
            print(
                "[forecasting] A required forecasting library is missing or cannot "
                "be imported; reinstalling the forecasting requirements.",
                flush=True,
            )
        print(
            "[forecasting] Installing/updating forecasting dependencies; "
            "this may take several minutes.",
            flush=True,
        )
        subprocess.run(
            [
                str(venv_python),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "-r",
                str(REQUIREMENTS),
            ],
            check=True,
            cwd=PROJECT_ROOT,
            timeout=600,
        )
        import_check = check_forecasting_imports(venv_python)
        if import_check.returncode != 0:
            details = import_check.stderr.strip() or import_check.stdout.strip()
            raise RuntimeError(
                "Forecasting dependencies were installed, but one or more required "
                "libraries still cannot be imported. Check the installation and "
                f"Python environment:\n{details}"
            )
        requirements_marker.write_text(requirements_hash, encoding="ascii")
        print("[forecasting] Dependency installation completed.", flush=True)
    return venv_python


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run CitySignal model comparison, forecasting, or scheduled monitoring."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=ML_DIR / "forecast_config.json",
        help="JSON forecasting configuration (defaults to ml/forecast_config.json).",
    )
    parser.add_argument("--horizon", type=int, help="Override forecast horizon.")
    parser.add_argument(
        "--target-column",
        help="Numeric prepared-data column to forecast.",
    )
    parser.add_argument(
        "--filter",
        dest="group_filters",
        action="append",
        default=[],
        metavar="COLUMN=VALUE",
        help=(
            "Filter to one group value; repeat for multiple dimensions, e.g. "
            "--filter agency=HPD --filter borough_analysis=BRONX."
        ),
    )
    parser.add_argument(
        "--aggregation",
        choices=("sum", "mean", "weighted_mean"),
        help="How to aggregate the target within each period.",
    )
    parser.add_argument(
        "--weight-column",
        help="Numeric weight column for weighted_mean aggregation.",
    )
    parser.add_argument(
        "--request",
        help="Manager's forecasting request for the LLM agent (quoted text).",
    )
    parser.add_argument(
        "--ollama-url",
        help="Ollama server URL (default: CITYSIGNAL_OLLAMA_URL or http://localhost:11434).",
    )
    parser.add_argument(
        "--ollama-model",
        help="Ollama model for the agent (default: CITYSIGNAL_OLLAMA_MODEL or qwen3:8b).",
    )
    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument(
        "--serve",
        action="store_true",
        help="Start persistent scheduled monitoring and stay running.",
    )
    action_group.add_argument(
        "--status",
        action="store_true",
        help="Show recent runs, active model, and model events.",
    )
    action_group.add_argument(
        "--rollback",
        metavar="VERSION_ID",
        help="Reactivate a previously deployed model version.",
    )
    action_group.add_argument(
        "--forecast-only",
        action="store_true",
        help=(
            "Use the saved active winning model to produce a forecast without "
            "running the LLM agent or model selection."
        ),
    )
    action_group.add_argument(
        "--multilevel",
        action="store_true",
        help=(
            "Forecast citywide plus every group in --dimensions (and their "
            "combination), reconciled to add up. Uses automatic selection, not the agent."
        ),
    )
    parser.add_argument(
        "--dimensions",
        nargs="+",
        default=["borough_analysis", "agency"],
        metavar="COLUMN",
        help="Group columns for --multilevel (default: borough_analysis agency).",
    )
    return parser.parse_args()


def parse_group_filters(values: list[str]) -> dict[str, str]:
    filters: dict[str, str] = {}
    for value in values:
        column, separator, expected = value.partition("=")
        column = column.strip()
        expected = expected.strip()
        if not separator or not column or not expected:
            raise ValueError(
                f"Invalid group filter {value!r}; expected COLUMN=VALUE."
            )
        if column in filters:
            raise ValueError(f"Group filter {column!r} was provided more than once.")
        filters[column] = expected
    return filters


def main() -> int:
    args = parse_args()
    # Set before ml.* is imported; the re-launched venv process inherits them.
    if args.ollama_url:
        os.environ["CITYSIGNAL_OLLAMA_URL"] = args.ollama_url
    if args.ollama_model:
        os.environ["CITYSIGNAL_OLLAMA_MODEL"] = args.ollama_model
    try:
        print("[forecasting] Checking the forecasting Python environment.", flush=True)
        venv_python = ensure_environment()
        current = Path(sys.executable).resolve()
        if current != venv_python.resolve():
            command = [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]
            return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode

        from ml.forecast_service import (
            get_status,
            rollback_model,
            run_forecast_workflow,
            run_saved_model_forecast,
            start_monitoring,
        )

        def sync_results():
            from database.importer import sync_outputs

            print("[forecasting] Importing outputs into the shared CitySignal database.", flush=True)
            sync_outputs(project_dir=PROJECT_ROOT)

        if args.status:
            print(
                json.dumps(
                    get_status(
                        args.config,
                        target_column=args.target_column,
                        group_filters=parse_group_filters(args.group_filters),
                        aggregation=args.aggregation,
                        weight_column=args.weight_column,
                    ),
                    indent=2,
                    default=str,
                )
            )
            return 0
        if args.rollback:
            result = rollback_model(
                args.rollback,
                args.config,
                target_column=args.target_column,
                group_filters=parse_group_filters(args.group_filters),
                aggregation=args.aggregation,
                weight_column=args.weight_column,
            )
            sync_results()
            print(json.dumps(result, indent=2, default=str))
            return 0
        if args.forecast_only:
            result = run_saved_model_forecast(
                args.config,
                horizon=args.horizon,
                target_column=args.target_column,
                group_filters=parse_group_filters(args.group_filters),
                aggregation=args.aggregation,
                weight_column=args.weight_column,
            )
            if result.get("manager_summary"):
                print(result["manager_summary"], flush=True)
            sync_results()
            print(json.dumps(result, indent=2, default=str))
            return 0
        if args.multilevel:
            from ml.forecast_hierarchy import run_multilevel_forecast

            result = run_multilevel_forecast(
                args.config,
                dimensions=tuple(args.dimensions),
                horizon=args.horizon,
                target_column=args.target_column,
                aggregation=args.aggregation,
                weight_column=args.weight_column,
            )
            print(result["summary"], flush=True)
            sync_results()
            print(json.dumps(result, indent=2, default=str))
            return 0
        if args.serve:
            print("[forecasting] Starting scheduled monitoring.", flush=True)
            start_monitoring(
                args.config,
                target_column=args.target_column,
                group_filters=parse_group_filters(args.group_filters),
                aggregation=args.aggregation,
                weight_column=args.weight_column,
            )
            return 0

        print("[forecasting] Starting forecast run.", flush=True)
        result = run_forecast_workflow(
            args.config,
            horizon=args.horizon,
            request=args.request,
            target_column=args.target_column,
            group_filters=parse_group_filters(args.group_filters),
            aggregation=args.aggregation,
            weight_column=args.weight_column,
        )
        if result.get("manager_summary"):
            print(result["manager_summary"], flush=True)
        sync_results()
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("reliable") else 2
    except (
        OSError,
        RuntimeError,
        ValueError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ) as error:
        print(f"CITYSIGNAL FORECASTING STOPPED: {error}", file=sys.stderr)
        return getattr(error, "returncode", 1) or 1


if __name__ == "__main__":
    raise SystemExit(main())
