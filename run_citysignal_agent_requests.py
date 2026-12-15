"""Answer open requests that other agents posted on the agent message board.

    python .\\run_citysignal_agent_requests.py              # answer everything open
    python .\\run_citysignal_agent_requests.py --dry-run    # list open requests only
    python .\\run_citysignal_agent_requests.py --limit 3

* forecast_refresh (to the Forecasting agent): fits the requested group with the
  engine's automatic selection (lowest rolling-validation MAE, naive check,
  held-out test) - no LLM, no model registry changes - and saves a run under
  ml/ml_outputs/artifacts/runs/<date>_<time>_agent-request_<scope>_<id>/ that
  Problem Detection reads on its next run.
* trend_rescan (to the Monitoring agent): runs one deterministic trend & anomaly
  scan (--no-agent) and answers every open re-scan request with it.

Each answer is posted back to the requesting agent, linked to its request.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from run_citysignal_forecasting_pipepline import PROJECT_ROOT, ensure_environment

AGENT_REQUEST_KIND = "agent_request"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--agent-bus", type=Path, help="Message board file (default: agent_bus/agent_messages.sqlite3).")
    parser.add_argument("--dry-run", action="store_true", help="List open requests without answering them.")
    parser.add_argument("--limit", type=int, help="Answer at most this many forecast requests.")
    parser.add_argument("--case-key", action="append", help="Answer requests about this case only (repeatable).")
    parser.add_argument("--config", type=Path, help="Forecast configuration (default: ml/forecast_config.json).")
    return parser.parse_args()


def answer_forecast_request(board, request, config_path) -> dict:
    import numpy as np  # noqa: F401 - forecasting environment check

    from agent_bus.message_board import scope_from_key
    from ml.forecast_engine import evaluate_candidates, forecast_with_model, load_time_series
    from ml.forecast_service import (
        DEFAULT_CONFIG, RUNS_DIR, _configure_target, _output_id, _scope_label, _write_json, load_config,
    )

    scope = scope_from_key(request["case_key"])
    config = _configure_target(
        load_config(config_path or DEFAULT_CONFIG),
        target_column=None, group_filters=scope, aggregation=None, weight_column=None,
    )
    series = load_time_series(config)
    evaluation = evaluate_candidates(series, config)
    selected = evaluation["selected_model"]
    if selected is None:
        raise RuntimeError(evaluation["rationale"])
    forecast, _ = forecast_with_model(
        selected, series, config,
        validation_metrics=evaluation["models"][selected]["validation"],
    )
    run_dir = RUNS_DIR / _output_id("agent-request", _scope_label(config))
    run_dir.mkdir(parents=True, exist_ok=False)
    forecast.assign(timestamp=forecast["timestamp"].dt.strftime("%Y-%m-%d")).to_csv(
        run_dir / "forecasts.csv", index=False
    )
    series.rename("actual").rename_axis("timestamp").reset_index().assign(
        timestamp=lambda frame: frame["timestamp"].dt.strftime("%Y-%m-%d")
    ).to_csv(run_dir / "historical_actuals.csv", index=False)
    created = datetime.now(timezone.utc).isoformat()
    # No "models"/"comparison" keys: the ML Monitoring page must not treat this as a
    # scope's model-selection run. Problem Detection reads configuration/reliable.
    _write_json(run_dir / "results.json", {
        "run_id": run_dir.name,
        "kind": AGENT_REQUEST_KIND,
        "created_at_utc": created,
        "request_id": request["message_id"],
        "requested_by": request["sender"],
        "request_reason": request["payload"].get("reason"),
        "configuration": config,
        "selected_model": selected,
        "reliable": bool(evaluation["reliable"]),
        "rationale": evaluation["rationale"],
        "validation_windows": evaluation["validation_windows"],
        "test_period": evaluation["test_period"],
        "test_metrics": evaluation["test_metrics"],
        "candidate_comparison": evaluation["comparison"],
        "data_quality": {"observations": len(series),
                         "excluded_incomplete_period": series.attrs.get("excluded_incomplete_period")},
    })
    test = evaluation["test_metrics"] or {}
    rows = [
        {"month": f"{row.timestamp:%Y-%m}", "prediction": round(float(row.prediction), 1),
         "lower_95": None if row.lower_95 != row.lower_95 else round(float(row.lower_95), 1),
         "upper_95": None if row.upper_95 != row.upper_95 else round(float(row.upper_95), 1)}
        for row in forecast.itertuples()
    ]
    return {
        "summary": (f"Refreshed forecast for {request['case_key']} with {selected}: "
                    + ", ".join(f"{r['month']} {r['prediction']:,.0f}" for r in rows)
                    + (f"; holdout MAE {test['mae']:,.0f} ({test['smape']:.1f}% sMAPE)" if test else "")),
        "run_directory": str(run_dir.relative_to(PROJECT_ROOT)),
        "selected_model": selected,
        "reliable": bool(evaluation["reliable"]),
        "holdout_mae": test.get("mae"),
        "holdout_smape": test.get("smape"),
        "forecast": rows,
        "data_through": f"{series.index[-1]:%Y-%m}",
    }


def answer_trend_requests(board, requests, python) -> None:
    from ml.trend_anomaly_agent import MONITORING_DIR

    before = set(MONITORING_DIR.glob("*/findings.json")) if MONITORING_DIR.is_dir() else set()
    print(f"[requests] Running one trend & anomaly scan for {len(requests)} request(s).", flush=True)
    result = subprocess.run(
        [str(python), str(PROJECT_ROOT / "run_citysignal_trend_anomaly_detection.py"), "--no-agent"],
        cwd=PROJECT_ROOT, check=False,
    )
    created = sorted(set(MONITORING_DIR.glob("*/findings.json")) - before)
    for request in requests:
        if result.returncode != 0 or not created:
            board.reply(request["message_id"], "monitoring_agent",
                        {"summary": f"Trend & anomaly scan failed (exit {result.returncode})."}, status="failed")
            continue
        findings = json.loads(created[-1].read_text(encoding="utf-8"))
        board.reply(request["message_id"], "monitoring_agent", {
            "summary": f"New trend & anomaly scan {created[-1].parent.name}; Problem Detection uses it on its next run.",
            "run_directory": str(created[-1].parent.relative_to(PROJECT_ROOT)),
            "finding_counts": {key: len(value) if isinstance(value, list) else value
                               for key, value in (findings.get("findings") or {}).items()},
        })


def main() -> int:
    args = parse_args()
    venv_python = ensure_environment()
    if Path(sys.executable).resolve() != venv_python.resolve():
        command = [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]
        return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode

    import logging

    from agent_bus.message_board import DEFAULT_PATH, MessageBoard

    for name in ("cmdstanpy", "prophet"):
        logging.getLogger(name).setLevel(logging.WARNING)
    board = MessageBoard(args.agent_bus or DEFAULT_PATH)
    forecast_requests = board.open_requests("forecasting_agent", "forecast_refresh")
    trend_requests = board.open_requests("monitoring_agent", "trend_rescan")
    if args.case_key:
        forecast_requests = [r for r in forecast_requests if r["case_key"] in args.case_key]
        trend_requests = [r for r in trend_requests if r["case_key"] in args.case_key]
    print(f"[requests] Open: {len(forecast_requests)} forecast refresh, {len(trend_requests)} trend re-scan.",
          flush=True)
    for request in forecast_requests + trend_requests:
        print(f"  {request['message_id']}  {request['topic']:<17} {request['case_key']}  "
              f"from {request['sender']}: {request['payload'].get('reason', '')[:80]}", flush=True)
    if args.dry_run:
        return 0

    failures = 0
    for request in forecast_requests[: args.limit] if args.limit else forecast_requests:
        print(f"[requests] Forecast refresh for {request['case_key']}.", flush=True)
        try:
            payload = answer_forecast_request(board, request, args.config)
            board.reply(request["message_id"], "forecasting_agent", payload, source_run=payload["run_directory"])
            print(f"[requests]   {payload['summary']}", flush=True)
        except Exception as error:  # noqa: BLE001 - reported to the requester
            failures += 1
            board.reply(request["message_id"], "forecasting_agent",
                        {"summary": f"Forecast refresh failed: {type(error).__name__}: {error}"[:500]},
                        status="failed")
            print(f"[requests]   failed: {error}", flush=True)
    if trend_requests:
        answer_trend_requests(board, trend_requests, venv_python)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
