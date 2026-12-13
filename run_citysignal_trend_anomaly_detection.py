"""Standalone CitySignal trend and anomaly detection (separate from forecasting)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from run_citysignal_forecasting_pipepline import PROJECT_ROOT, ensure_environment


METRIC_CHOICES = ("request_volume", "resolution_time", "resolution_satisfaction", "customer_satisfaction")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Detect sustained trends and one-month anomalies in request volume, "
            "resolution time, resolution satisfaction, and customer satisfaction. "
            "The local Qwen agent reviews and explains deterministic results."
        )
    )
    parser.add_argument(
        "--metrics",
        nargs="+",
        choices=METRIC_CHOICES,
        default=list(METRIC_CHOICES),
        help="Metrics to analyse (default: all four).",
    )
    parser.add_argument(
        "--analysis",
        nargs="+",
        choices=("trend", "anomaly"),
        default=["trend", "anomaly"],
        help="Run trend detection, anomaly detection, or both (default: both).",
    )
    parser.add_argument(
        "--no-agent",
        action="store_true",
        help="Run only the deterministic analyses and report, without the LLM agent.",
    )
    parser.add_argument("--ollama-url", help="Ollama server URL (default http://localhost:11434).")
    parser.add_argument("--ollama-model", help="Ollama model (default qwen3:8b).")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.ollama_url:
        os.environ["CITYSIGNAL_OLLAMA_URL"] = args.ollama_url
    if args.ollama_model:
        os.environ["CITYSIGNAL_OLLAMA_MODEL"] = args.ollama_model
    try:
        print("[monitoring] Checking the forecasting Python environment.", flush=True)
        venv_python = ensure_environment()
        if Path(sys.executable).resolve() != venv_python.resolve():
            command = [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]
            return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode

        from ml.trend_anomaly_agent import run_trend_anomaly_detection

        result = run_trend_anomaly_detection(
            metrics=tuple(args.metrics),
            analyses=tuple(args.analysis),
            use_agent=not args.no_agent,
        )
        from database.importer import sync_outputs

        print("[monitoring] Importing outputs into the shared CitySignal database.", flush=True)
        sync_outputs(project_dir=PROJECT_ROOT)
        print(result["summary"], flush=True)
        print(json.dumps({k: v for k, v in result.items() if k not in ("summary", "rules")}, indent=2, default=str))
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"CITYSIGNAL TREND/ANOMALY DETECTION STOPPED: {error}", file=sys.stderr)
        return getattr(error, "returncode", 1) or 1


if __name__ == "__main__":
    raise SystemExit(main())
