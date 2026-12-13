"""Start and stop the forecasting pipeline's scheduled monitoring from the dashboard.

The scheduler itself is the pipeline's own ``--serve`` mode
(``ml.forecast_service.start_monitoring``): an APScheduler job that reruns the
forecasting workflow on ``monitoring_interval_minutes`` and a 30-second
heartbeat written to the registry's ``monitoring_configurations`` table. This
module only launches that process in the background, tracks its PID, reads its
heartbeat and stops it again.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ml_monitoring as mlm


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNNER = PROJECT_ROOT / "run_citysignal_forecasting_pipepline.py"
FORECAST_CONFIG = PROJECT_ROOT / "ml" / "forecast_config.json"
if sys.platform == "win32":
    FORECAST_PYTHON = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        / "CitySignal" / "forecasting" / ".venv-py313" / "Scripts" / "python.exe"
    )
else:
    FORECAST_PYTHON = PROJECT_ROOT / "ml" / ".venv-py313" / "bin" / "python"

STATE_DIR = mlm.ML_OUTPUTS_DIR / "monitoring"
STATE_FILE = STATE_DIR / "scheduler.json"
SETTINGS_FILE = STATE_DIR / "settings.json"
LOG_FILE = STATE_DIR / "scheduler.log"

# Time allowed for the environment and Ollama checks before the first heartbeat.
STARTUP_GRACE_SECONDS = 300


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def forecast_config() -> dict[str, Any]:
    return _read_json(FORECAST_CONFIG)


def config_key() -> str:
    # Matches start_monitoring(): the resolved path of the config file.
    return str(FORECAST_CONFIG.resolve())


# ------------------------------------------------------------
# Scope and data folder
# ------------------------------------------------------------

def scope_args(configuration: dict[str, Any] | None) -> list[str] | None:
    """CLI arguments that reproduce the registry's scope, or None if unknown."""
    if not configuration:
        return None
    args: list[str] = []
    if configuration.get("target_column"):
        args += ["--target-column", str(configuration["target_column"])]
    for column, value in (configuration.get("filters") or {}).items():
        args += ["--filter", f"{column}={value}"]
    if configuration.get("aggregation"):
        args += ["--aggregation", str(configuration["aggregation"])]
    if configuration.get("weight_column"):
        args += ["--weight-column", str(configuration["weight_column"])]
    return args


def data_file(configuration: dict[str, Any] | None) -> str:
    return str((configuration or {}).get("data_file") or forecast_config().get("data_file") or "")


def has_data(folder: str | Path | None, configuration: dict[str, Any] | None) -> bool:
    relative = data_file(configuration)
    return bool(folder and relative and (Path(folder) / relative).is_file())


def default_data_dir(configuration: dict[str, Any] | None) -> str:
    """First folder that holds the forecasting data file (CIVICPULSE_DATA_DIR layout)."""
    candidates = [
        _read_json(SETTINGS_FILE).get("data_dir"),
        os.environ.get("CIVICPULSE_DATA_DIR"),
        os.environ.get("CITYSIGNAL_DATA_ROOT"),
        str(PROJECT_ROOT.parent / "CitySignal_Data"),
    ]
    for candidate in candidates:
        if has_data(candidate, configuration):
            return str(candidate)
    return next((str(c) for c in candidates if c), "")


# ------------------------------------------------------------
# Process handling
# ------------------------------------------------------------

def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        try:
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        finally:
            kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _command_line(pid: int) -> str:
    try:
        if sys.platform == "win32":
            return subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
                capture_output=True, text=True, timeout=20, check=False,
            ).stdout
        return Path(f"/proc/{int(pid)}/cmdline").read_bytes().replace(b"\0", b" ").decode()
    except (OSError, subprocess.SubprocessError):
        return ""


def _registry_rows(registry_path: Path | None) -> tuple[dict[str, Any] | None, float | None]:
    """Live monitoring row and next scheduled run time (epoch) from the registry."""
    if not registry_path or not Path(registry_path).is_file():
        return None, None
    try:
        connection = sqlite3.connect(Path(registry_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return None, None
    connection.row_factory = sqlite3.Row
    row = next_run = None
    try:
        try:
            found = connection.execute(
                "SELECT * FROM monitoring_configurations WHERE config_key = ?", (config_key(),)
            ).fetchone()
            row = dict(found) if found else None
        except sqlite3.Error:
            pass
        try:
            found = connection.execute(
                "SELECT next_run_time FROM apscheduler_jobs WHERE id LIKE 'citysignal_forecasting_%' "
                "ORDER BY next_run_time LIMIT 1"
            ).fetchone()
            next_run = float(found["next_run_time"]) if found and found["next_run_time"] is not None else None
        except sqlite3.Error:
            pass
    finally:
        connection.close()
    return row, next_run


def _log_tail(lines: int = 25) -> str:
    try:
        text = LOG_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-lines:])


def status(registry: dict[str, Any] | None) -> dict[str, Any]:
    """Current scheduler state.

    state: running | starting | stalled | failed | external | stopped
    """
    registry_path = (registry or {}).get("path")
    row, next_run = _registry_rows(registry_path)
    now = time.time()
    heartbeat_ok = bool(row and row.get("active") and float(row.get("lease_expires") or 0) > now)
    interval = (row or {}).get("interval_minutes") or forecast_config().get("monitoring_interval_minutes", 1440)
    info: dict[str, Any] = {
        "interval_minutes": int(interval),
        "last_heartbeat": (row or {}).get("updated_at") if heartbeat_ok else None,
        "next_run": datetime.fromtimestamp(next_run, timezone.utc) if next_run and heartbeat_ok else None,
        "log_file": LOG_FILE,
        "log_tail": "",
    }
    saved = _read_json(STATE_FILE)
    if saved:
        info.update(started_at=saved.get("started_at"), data_dir=saved.get("data_dir"), pid=saved.get("pid"))
        if _pid_alive(int(saved.get("pid") or 0)):
            if heartbeat_ok:
                info["state"] = "running"
            elif now - float(saved.get("started_epoch") or 0) < STARTUP_GRACE_SECONDS:
                info["state"] = "starting"
            else:
                info["state"] = "stalled"
                info["log_tail"] = _log_tail()
        else:
            info["state"] = "failed"
            info["log_tail"] = _log_tail()
    else:
        info["state"] = "external" if heartbeat_ok else "stopped"
    return info


def start(registry: dict[str, Any] | None, data_dir: str) -> dict[str, Any]:
    configuration = (registry or {}).get("configuration")
    args = scope_args(configuration)
    if args is None:
        raise RuntimeError("The registry has no saved scope; run the forecasting pipeline once first.")
    if not has_data(data_dir, configuration):
        raise FileNotFoundError(f"{data_file(configuration)} was not found under {data_dir}.")
    if status(registry)["state"] in {"running", "starting", "stalled", "external"}:
        raise RuntimeError("Scheduled monitoring is already running.")

    python = FORECAST_PYTHON if FORECAST_PYTHON.is_file() else Path(sys.executable)
    command = [str(python), "-u", str(RUNNER), "--serve", *args]
    env = {**os.environ, "CIVICPULSE_DATA_DIR": str(data_dir), "PYTHONUNBUFFERED": "1"}
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    with LOG_FILE.open("a", encoding="utf-8") as log:
        log.write(f"\n=== Started from dashboard {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z} ===\n"
                  f"{' '.join(command)}\n")
        log.flush()
        process = subprocess.Popen(
            command, cwd=PROJECT_ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log,
            stderr=subprocess.STDOUT, creationflags=flags, start_new_session=sys.platform != "win32",
        )
    state = {
        "pid": process.pid,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "started_epoch": time.time(),
        "data_dir": str(data_dir),
        "command": command,
        "registry": str((registry or {}).get("path") or ""),
    }
    _write_json(STATE_FILE, state)
    _write_json(SETTINGS_FILE, {"data_dir": str(data_dir)})
    return state


def stop(registry: dict[str, Any] | None) -> None:
    saved = _read_json(STATE_FILE)
    pid = int(saved.get("pid") or 0)
    # Only kill the PID if it is still the pipeline runner (PIDs can be reused).
    if pid and _pid_alive(pid) and RUNNER.name in _command_line(pid):
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, check=False, timeout=30)
        else:
            import signal

            os.killpg(os.getpgid(pid), signal.SIGTERM)
    # A forced stop skips start_monitoring's own cleanup, so mark the
    # configuration inactive the same way it would.
    registry_path = (registry or {}).get("path") or saved.get("registry")
    if registry_path and Path(registry_path).is_file():
        connection = sqlite3.connect(registry_path, timeout=10)
        try:
            with connection:
                connection.execute(
                    "UPDATE monitoring_configurations SET active = 0, lease_expires = 0, updated_at = ? "
                    "WHERE config_key = ?",
                    (datetime.now(timezone.utc).isoformat(), config_key()),
                )
        except sqlite3.Error:
            pass
        finally:
            connection.close()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as log:
        log.write(f"=== Stopped from dashboard {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z} ===\n")
    STATE_FILE.unlink(missing_ok=True)
