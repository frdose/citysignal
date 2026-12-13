"""Run generated forecasting code in a resource-limited worker process."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKER_TIMEOUT_SECONDS = 60
WORKER_MEMORY_LIMIT_BYTES = 2 * 1024 * 1024 * 1024
WORKER_CPU_LIMIT_SECONDS = 45
WORKER_PROCESS_LIMIT = 2


class _WindowsJob:
    def __init__(self, process: subprocess.Popen[str]) -> None:
        import ctypes
        from ctypes import wintypes

        class BasicLimitInformation(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class ExtendedLimitInformation(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimitInformation),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        self._kernel32.AssignProcessToJobObject.argtypes = [
            wintypes.HANDLE,
            wintypes.HANDLE,
        ]
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._handle = self._kernel32.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())

        information = ExtendedLimitInformation()
        information.BasicLimitInformation.PerProcessUserTimeLimit = (
            WORKER_CPU_LIMIT_SECONDS * 10_000_000
        )
        information.BasicLimitInformation.ActiveProcessLimit = WORKER_PROCESS_LIMIT
        information.BasicLimitInformation.LimitFlags = (
            0x00000002 | 0x00000008 | 0x00000100 | 0x00002000
        )
        information.ProcessMemoryLimit = WORKER_MEMORY_LIMIT_BYTES
        if not self._kernel32.SetInformationJobObject(
            self._handle,
            9,
            ctypes.byref(information),
            ctypes.sizeof(information),
        ):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())
        if not self._kernel32.AssignProcessToJobObject(
            self._handle,
            wintypes.HANDLE(int(process._handle)),
        ):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        if self._handle:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None


def _restricted_environment() -> dict[str, str]:
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"}
    environment = {
        name: value for name, value in os.environ.items() if name in allowed
    }
    environment["CITYSIGNAL_FORECAST_WORKER"] = "1"
    return environment


def run_generated_forecaster_isolated(
    source: str,
    series: list[float],
    horizon: int,
    seasonal_period: int,
) -> list[float]:
    request = json.dumps(
        {
            "source": source,
            "series": series,
            "horizon": horizon,
            "seasonal_period": seasonal_period,
        },
        allow_nan=False,
    )
    if len(request.encode("utf-8")) > 1_000_000:
        raise ValueError("Forecast execution request exceeds the permitted size.")

    process = subprocess.Popen(
        [sys.executable, "-B", "-m", "ml.forecast_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=PROJECT_ROOT,
        env=_restricted_environment(),
    )
    job = None
    try:
        if sys.platform == "win32":
            job = _WindowsJob(process)
        else:
            import resource

            resource.prlimit(
                process.pid,
                resource.RLIMIT_CPU,
                (WORKER_CPU_LIMIT_SECONDS, WORKER_CPU_LIMIT_SECONDS + 1),
            )
            resource.prlimit(
                process.pid,
                resource.RLIMIT_AS,
                (WORKER_MEMORY_LIMIT_BYTES, WORKER_MEMORY_LIMIT_BYTES),
            )
        stdout, stderr = process.communicate(
            input=request,
            timeout=WORKER_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        process.kill()
        process.communicate()
        raise TimeoutError(
            f"Generated forecasting worker exceeded "
            f"{WORKER_TIMEOUT_SECONDS} seconds."
        ) from error
    except Exception:
        if process.poll() is None:
            process.kill()
        process.communicate()
        raise
    finally:
        if job is not None:
            job.close()

    try:
        result: dict[str, Any] = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            "Forecast worker returned invalid output: "
            f"{stderr.strip() or stdout[:300]!r}"
        ) from error
    if process.returncode != 0:
        raise ValueError(result.get("error") or stderr.strip() or "Worker failed.")
    predictions = result.get("predictions")
    if not isinstance(predictions, list):
        raise ValueError("Forecast worker returned no prediction list.")
    return predictions
