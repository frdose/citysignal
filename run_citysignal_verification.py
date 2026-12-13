"""Run the Verification agent over the whole CitySignal pipeline.

    python .\\run_citysignal_verification.py
    python .\\run_citysignal_verification.py --stages forecasting decision
    python .\\run_citysignal_verification.py --no-replay          # skip re-running scans / Phase 4
    python .\\run_citysignal_verification.py --explain            # add a Qwen summary (numbers checked)

Writes verification_agent/verification_outputs/<run-id>/ (report.md, checks.csv,
verification.json) and posts failures to the responsible agents on the message
board. Exit code: 0 = PASS or WARN, 2 = FAIL, 1 = the verifier itself failed.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.importer import sync_outputs
from run_citysignal_forecasting_pipepline import PROJECT_ROOT, ensure_environment

STAGE_KEYS = ("data", "forecasting", "monitoring", "problem_detection", "decision", "action",
              "message_board", "lineage")


def latest_failed_report(output_dir: Path) -> tuple[Path, dict[str, Any]] | None:
    latest: tuple[str, Path, dict[str, Any]] | None = None
    for report_path in output_dir.glob("*/verification.json"):
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(report, dict) or report.get("verdict") != "FAIL":
            continue
        run_id = str(report.get("run_id") or report_path.parent.name)
        if latest is None or run_id > latest[0]:
            latest = (run_id, report_path, report)
    return (latest[1], latest[2]) if latest else None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stages", nargs="+", choices=STAGE_KEYS, help="Only these stages (default: all).")
    parser.add_argument("--no-replay", action="store_true", help="Do not replay the scan and Phase 4.")
    parser.add_argument("--agent-bus", type=Path, help="Message board file (default: agent_bus/agent_messages.sqlite3).")
    parser.add_argument("--no-agent-bus", action="store_true", help="Do not read or post agent messages.")
    parser.add_argument("--no-post", action="store_true", help="Read the board but do not post findings.")
    parser.add_argument("--explain", action="store_true", help="Add a Qwen summary (rejected if it adds numbers).")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--output-dir", type=Path,
                        default=PROJECT_ROOT / "verification_agent" / "verification_outputs")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    venv_python = ensure_environment()
    if Path(sys.executable).resolve() != venv_python.resolve():
        command = [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]
        return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode

    import logging

    from agent_bus.message_board import DEFAULT_PATH, MessageBoard
    from verification_agent.verification_agent import Verifier, explain_with_qwen, post_findings, write_reports

    logging.basicConfig(level=logging.WARNING)
    for name in ("cmdstanpy", "prophet"):
        logging.getLogger(name).setLevel(logging.WARNING)
    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S") + "_verification_" + uuid.uuid4().hex[:6]
    board = None if args.no_agent_bus else MessageBoard(args.agent_bus or DEFAULT_PATH)
    try:
        result = Verifier(board=board, replay=not args.no_replay).run(args.stages)
    except Exception as error:  # noqa: BLE001
        print(f"[verify] Verifier failed: {type(error).__name__}: {error}", flush=True)
        return 1
    explanation = None
    if args.explain:
        try:
            explanation = explain_with_qwen(result, args.ollama_url)
            if explanation is None:
                print("[verify] Qwen summary rejected (empty or contained untraceable numbers).", flush=True)
        except Exception as error:  # noqa: BLE001
            print(f"[verify] Qwen summary unavailable: {error}", flush=True)
    destination = args.output_dir / run_id
    posted = post_findings(board, result, run_id) if board is not None and not args.no_post else []
    result["posted_messages"] = posted
    write_reports(result, destination, run_id, explanation)
    try:
        sync_outputs(project_dir=PROJECT_ROOT)
    except (OSError, RuntimeError) as error:
        print(f"[verify] Database sync failed: {error}", file=sys.stderr, flush=True)
        return 1

    print(f"\nVERIFICATION: {result['verdict']}  ({result['critical_failures']} critical failure(s))")
    for stage in result["stages"].values():
        print(f"  {stage['verdict']:<4}  {stage['title']:<48} pass {stage['passed']:>3}  fail {stage['failed']:>2}  "
              f"warn {stage['warnings']:>2}  skip {stage['skipped']:>2}")
    latest_failure = latest_failed_report(args.output_dir)
    if latest_failure:
        failed_report_path, failed_report = latest_failure
        failed_run_id = failed_report.get("run_id") or failed_report_path.parent.name
        print(f"\nLatest failed verification run: {failed_run_id}")
        for check in failed_report.get("checks", []):
            if check.get("status") == "fail":
                print(f"  FAIL [{check.get('severity', 'error')}] {check.get('title', 'Check')}: "
                      f"{str(check.get('detail', ''))[:150]}")
        print(f"Latest failed report: {failed_report_path.parent / 'report.md'}")
    else:
        print("\nNo failed verification runs found.")
    print(f"Current report: {destination / 'report.md'}")
    if posted:
        print(f"Posted {len(posted)} finding message(s) to the responsible agents.")
    return 2 if result["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
