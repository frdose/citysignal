import sqlite3
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ml.forecast_engine import interval_metrics, _select_validation_candidate
from ml.forecast_service import _holdout_to_validation_gate
from ml.forecast_store import ForecastStore


class ForecastSafeguardTests(unittest.TestCase):
    def test_holdout_gate_blocks_large_holdout_regression(self):
        result = _holdout_to_validation_gate(
            {"mae": 25.0},
            {"mae": {"mean": 10.0}},
            {"max_holdout_to_validation_mae_ratio": 2.0},
        )

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["ratio"], 2.5)

    def test_inactive_fallback_forecasts_do_not_replace_active_model(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ForecastStore(Path(directory) / "registry.sqlite3")
            validation = {"mae": {"mean": 10.0, "std": 1.0}}
            forecast = pd.DataFrame(
                [
                    {
                        "timestamp": pd.Timestamp("2027-01-01"),
                        "prediction": 12.0,
                        "lower_95": 9.0,
                        "upper_95": 15.0,
                    }
                ]
            )
            history = pd.Series(
                [10.0],
                index=pd.DatetimeIndex(["2026-12-01"], name="timestamp"),
            )
            base_metadata = {"promotion_reason": "Initial model."}
            store.commit_success(
                run_id="active-run",
                started_at="2026-12-01T00:00:00+00:00",
                selected_model="naive",
                deployed_model="naive",
                forecast_model="naive",
                promote=True,
                version_id="active-v1",
                artifact_path=Path(directory) / "active.joblib",
                result={
                    "models": {"naive": {"validation": validation}},
                    "deployed_validation_metrics": validation,
                },
                forecast=forecast,
                history=history,
                metadata={**base_metadata, "deployment_event": "promoted"},
            )

            store.commit_success(
                run_id="fallback-run",
                started_at="2026-12-02T00:00:00+00:00",
                selected_model="ets",
                deployed_model=None,
                forecast_model="ets",
                register_inactive=True,
                promote=False,
                version_id="fallback-v1",
                artifact_path=Path(directory) / "fallback.joblib",
                result={
                    "fallback_used": True,
                    "models": {"ets": {"validation": validation}},
                    "deployed_validation_metrics": validation,
                },
                forecast=forecast,
                history=history,
                metadata={
                    "promotion_reason": "Agent failure fallback.",
                    "deployment_event": "fallback_saved",
                },
            )

            connection = sqlite3.connect(Path(directory) / "registry.sqlite3")
            try:
                active = connection.execute(
                    "SELECT version_id FROM model_versions WHERE active = 1"
                ).fetchone()
                fallback = connection.execute(
                    "SELECT active FROM model_versions WHERE version_id = ?",
                    ("fallback-v1",),
                ).fetchone()
                saved_forecast = connection.execute(
                    "SELECT version_id FROM forecasts WHERE run_id = ?",
                    ("fallback-run",),
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(active[0], "active-v1")
            self.assertEqual(fallback[0], 0)
            self.assertEqual(saved_forecast[0], "fallback-v1")

            actuals = pd.Series(
                [14.0],
                index=pd.DatetimeIndex(["2027-01-01"], name="timestamp"),
            )
            scoring = store.log_actuals(actuals, {})
            self.assertEqual(len(scoring["newly_evaluated"]), 2)

            connection = sqlite3.connect(Path(directory) / "registry.sqlite3")
            try:
                scored_fallback = connection.execute(
                    "SELECT evaluated, absolute_error FROM forecasts WHERE run_id = ?",
                    ("fallback-run",),
                ).fetchone()
            finally:
                connection.close()
            self.assertEqual(scored_fallback[0], 1)
            self.assertEqual(scored_fallback[1], 2.0)

    def test_interval_metrics_measure_coverage_and_width(self):
        result = interval_metrics([1.0, 4.0], [0.0, 2.0], [2.0, 3.0])

        self.assertEqual(result["coverage"], 0.5)
        self.assertEqual(result["mean_width"], 1.5)
        self.assertEqual(result["observations"], 2)

    def test_validation_selection_uses_coverage_for_comparable_mae(self):
        outcomes = {
            "sarima": {
                "validation": {
                    "mae": {"mean": 100.0, "std": 2.0},
                    "interval_coverage": {"mean": 0.3, "mean_width": 100.0},
                }
            },
            "ets": {
                "validation": {
                    "mae": {"mean": 103.0, "std": 3.0},
                    "interval_coverage": {"mean": 1.0, "mean_width": 120.0},
                }
            },
            "prophet": {
                "validation": {
                    "mae": {"mean": 106.0, "std": 1.0},
                    "interval_coverage": {"mean": 0.95, "mean_width": 50.0},
                }
            },
        }

        selected, rationale = _select_validation_candidate(
            outcomes,
            "mae",
            {
                "interval_selection_metric_tolerance": 0.05,
                "prediction_interval_alpha": 0.05,
            },
        )

        self.assertEqual(selected, "ets")
        self.assertIn("coverage", rationale)


if __name__ == "__main__":
    unittest.main()
