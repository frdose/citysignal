"""Isolated worker for one generated forecasting execution."""

from __future__ import annotations

import json
import sys

from ml.forecast_agent import run_generated_forecaster


MAX_REQUEST_BYTES = 1_000_000


def main() -> int:
    request_text = sys.stdin.read(MAX_REQUEST_BYTES + 1)
    if len(request_text) > MAX_REQUEST_BYTES:
        raise ValueError("Forecast execution request exceeds the permitted size.")
    request = json.loads(request_text)
    predictions = run_generated_forecaster(
        request["source"],
        request["series"],
        int(request["horizon"]),
        int(request["seasonal_period"]),
    )
    sys.stdout.write(json.dumps({"predictions": predictions}, allow_nan=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        sys.stdout.write(
            json.dumps(
                {"error": f"{type(error).__name__}: {error}"},
                allow_nan=False,
            )
        )
        raise SystemExit(1) from error
