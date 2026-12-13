"""Tests for the ML Monitoring stage.

Run from the system folder:  python -m unittest test_ml_monitoring -v
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import ml_monitoring as mlm
import ml_scheduler

from streamlit.testing.v1 import AppTest


HERE = Path(__file__).resolve().parent
REAL_OUTPUTS = mlm.ML_OUTPUTS_DIR


def _render_page(outputs: Path) -> AppTest:
    os.environ["CITYSIGNAL_ML_OUTPUTS"] = str(outputs)
    script = f"""
import importlib, sys
sys.path.insert(0, {str(HERE)!r})
import ml_monitoring, ml_monitoring_page
importlib.reload(ml_monitoring)
importlib.reload(ml_monitoring_page)
ml_monitoring_page.render()
"""
    app = AppTest.from_string(script, default_timeout=60)
    app.run()
    return app


def _texts(app: AppTest) -> str:
    parts = [str(getattr(el, "value", "")) for el in app.main]
    parts += [str(getattr(el, "body", "")) for el in app.main]
    return "\n".join(parts)


class LoaderOnRealOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not REAL_OUTPUTS.is_dir():
            raise unittest.SkipTest("ml_outputs not present")
        cls.snap = mlm.load_snapshot(REAL_OUTPUTS)

    def test_latest_runs_are_selected(self):
        runs = mlm.list_runs(REAL_OUTPUTS)
        for key, kinds in (("selection", ("selection",)), ("forecast", ("selection", "forecast_only")),
                           ("multilevel", ("multilevel",))):
            newest = max((r for r in runs if r["kind"] in kinds), key=lambda r: r["time"])
            self.assertEqual(self.snap[key]["run_id"], newest["run_id"])

    def test_candidates_match_run_results(self):
        table = self.snap["candidates"]
        results = self.snap["selection"]["results"]
        self.assertEqual((table["status"] == "Selected").sum(), 1)
        selected = table[table["status"] == "Selected"].iloc[0]
        self.assertEqual(selected["model"], results["selected_model"])
        self.assertAlmostEqual(
            selected["validation_mae"], results["deployed_validation_metrics"]["mae"]["mean"])
        # The selected candidate has the lowest validation error of all evaluated candidates.
        evaluated = table[table["status"] != "Failed"]
        self.assertEqual(evaluated["validation_mae"].min(), selected["validation_mae"])
        # Failed candidates always carry a reason.
        self.assertTrue(table.loc[table["status"] == "Failed", "error"].map(bool).all())

    def test_forecast_and_holdout_come_from_files(self):
        run = self.snap["forecast"]
        on_disk = mlm._read_csv(run["dir"] / "forecasts.csv")
        self.assertEqual(list(self.snap["future"]["prediction"]), list(on_disk["prediction"]))
        holdout = self.snap["holdout"]
        expected = self.snap["selection"]["results"]["test_metrics"]["mae"]
        self.assertAlmostEqual(holdout["error"].abs().mean(), expected)

    def test_registry_holds_latest_forecast(self):
        registry = self.snap["registry"]
        self.assertIn(self.snap["forecast"]["run_id"], {r["run_id"] for r in registry["runs"]})
        self.assertEqual(registry["active"]["version_id"],
                         self.snap["forecast"]["results"]["model_version"])

    def test_projected_trends(self):
        trends = self.snap["projected_trends"]
        self.assertFalse(trends.empty)
        city = trends[trends["level"] == "citywide"].iloc[0]
        frame = mlm._read_csv(self.snap["multilevel"]["dir"] / "multilevel_forecasts.csv")
        city_rows = frame[frame["group"] == "citywide"]
        self.assertAlmostEqual(city["first_value"], city_rows["reconciled_prediction"].iloc[0])
        self.assertEqual(mlm.group_name("borough_analysis=BRONX, agency=DOT"), "BRONX · DOT")

    def test_registry_opened_read_only(self):
        path = self.snap["registry"]["path"]
        before = path.stat().st_mtime
        mlm.read_registry(path)
        self.assertEqual(before, path.stat().st_mtime)


class LoaderEdgeCases(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_folder(self):
        snap = mlm.load_snapshot(self.tmp / "missing")
        self.assertFalse(snap["root_exists"])

    def test_empty_folder(self):
        snap = mlm.load_snapshot(self.tmp)
        self.assertIsNone(snap["selection"])
        self.assertIsNone(snap["forecast"])
        self.assertIsNone(snap["registry"])
        self.assertIsNone(snap["trend_anomaly"])

    def test_corrupt_results_are_skipped(self):
        run_dir = self.tmp / "artifacts" / "runs" / "broken"
        run_dir.mkdir(parents=True)
        (run_dir / "results.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(mlm.list_runs(self.tmp), [])

    def test_forecast_frames_rebuild_history_through_forecast_origin(self):
        source = self.tmp / "monthly.csv"
        source.write_text(
            "year_month,agency,service_requests\n"
            "2026-01,DOT,11\n"
            "2026-02,DOT,12\n"
            "2026-03,DOT,13\n"
            "2026-02,HPD,200\n",
            encoding="utf-8",
        )
        run = {
            "dir": self.tmp,
            "results": {
                "configuration": {
                    "data_file": str(source),
                    "date_column": "year_month",
                    "target_column": "service_requests",
                    "filters": {"agency": "DOT"},
                    "aggregation": "sum",
                    "frequency": "MS",
                    "exclude_current_period": False,
                },
                "forecast_origin": "2026-02-01T00:00:00",
                "forecasts": [{"timestamp": "2026-03-01T00:00:00", "prediction": 14}],
            },
        }

        history, forecast = mlm.forecast_frames(run)

        self.assertEqual(history["timestamp"].dt.strftime("%Y-%m").tolist(), ["2026-01", "2026-02"])
        self.assertEqual(history["actual"].tolist(), [11.0, 12.0])
        self.assertEqual(forecast["prediction"].tolist(), [14])

    def test_failed_runs_after_selection_are_reported(self):
        if not REAL_OUTPUTS.is_dir():
            self.skipTest("ml_outputs not present")
        shutil.copytree(REAL_OUTPUTS / "artifacts", self.tmp / "artifacts")
        snap = mlm.load_snapshot(self.tmp)
        registry_path = snap["registry"]["path"]
        connection = sqlite3.connect(registry_path)
        connection.execute(
            "INSERT INTO forecast_runs (run_id, started_at, completed_at, status, error) "
            "VALUES ('later-failure', '2099-01-01T00:00:00+00:00', '2099-01-01T00:01:00+00:00', 'failed', 'boom')")
        connection.commit()
        connection.close()
        snap = mlm.load_snapshot(self.tmp)
        self.assertEqual([r["run_id"] for r in snap["later_failures"]], ["later-failure"])

    def test_trend_anomaly_outputs_are_read(self):
        run_dir = self.tmp / "trends_anomalies" / "2026-10-28_120000_trends-anomalies_trend-anomaly_abc123"
        run_dir.mkdir(parents=True)
        findings = {
            "run_id": run_dir.name,
            "findings": {
                "trend": [],
                "anomaly": [{"metric": "request_volume", "group_id": "complaint_type=HEAT/HOT WATER",
                             "classification": "one_month_spike", "meaning": "m", "measured": "x",
                             "sample_caution": None}],
            },
        }
        (run_dir / "findings.json").write_text(json.dumps(findings), encoding="utf-8")
        (run_dir / "anomaly_scan.csv").write_text(
            "analysis,metric,metric_label,priority,group_id,level,classification,latest_month,recent_z_scores\n"
            "anomaly,request_volume,Service request volume,Essential,complaint_type=HEAT/HOT WATER,"
            "complaint_type,one_month_spike,2026-09-01,\"[0.4, 1.1, 3.6]\"\n",
            encoding="utf-8")
        detection = mlm.latest_trend_anomaly(self.tmp)
        self.assertEqual(detection["run_id"], run_dir.name)
        self.assertEqual(mlm.parse_list(detection["scans"]["anomaly"]["recent_z_scores"].iloc[0])[-1], 3.6)


class GeneratedModelNaming(unittest.TestCase):
    def test_weighted_yoy_growth_pattern(self):
        source = (
            "def forecast(series, horizon, seasonal_period):\n"
            "    n = len(series)\n    sp = 12\n    decay = 0.90\n"
            "    weighted_sum = 0.0\n    total_w = 0.0\n"
            "    for i in range(sp, n):\n"
            "        r = series[i] / series[i - sp]\n"
            "        w = decay ** (n - 1 - i)\n"
            "        weighted_sum = weighted_sum + r * w\n        total_w = total_w + w\n"
            "    ratio = weighted_sum / total_w\n"
            "    return [float(series[n + h - 1 - sp] * ratio) for h in range(1, horizon + 1)]\n"
        )
        method = mlm.describe_generated(source)
        self.assertEqual(method["name"], "Weighted year-over-year growth (seasonal)")
        self.assertEqual(method["parameters"], {"sp": 12, "decay": 0.9})
        self.assertIn("12 months earlier", method["summary"])

    def test_library_estimator_is_named(self):
        source = ("from sklearn.linear_model import Ridge\n"
                  "def forecast(series, horizon, seasonal_period):\n"
                  "    model = Ridge(alpha=1.0)\n    return [0.0] * horizon\n")
        self.assertEqual(mlm.describe_generated(source)["name"], "Ridge regression")

    def test_unknown_code_and_missing_source(self):
        self.assertEqual(mlm.describe_generated("def forecast(s, h, p):\n    return [1.0] * h\n")["name"],
                         "Custom forecasting algorithm")
        self.assertIsNone(mlm.describe_generated(None))
        self.assertIsNone(mlm.describe_generated("def broken(:"))

    def test_registry_name_falls_back_to_label(self):
        registry = {"active": {"model_name": "prophet", "method": None}, "versions": []}
        self.assertEqual(mlm.active_model_name(registry), "Prophet")
        self.assertEqual(mlm.active_model_name(None), "—")


class ScheduledMonitoring(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.registry_path = self.tmp / "forecast_registry.sqlite3"
        connection = sqlite3.connect(self.registry_path)
        connection.execute(
            "CREATE TABLE monitoring_configurations (config_key TEXT PRIMARY KEY, interval_minutes INTEGER NOT NULL, "
            "active INTEGER NOT NULL DEFAULT 0, lease_expires REAL NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)")
        connection.commit()
        connection.close()
        self.state_file = ml_scheduler.STATE_FILE
        ml_scheduler.STATE_FILE = self.tmp / "scheduler.json"
        self.registry = {"path": self.registry_path,
                         "configuration": {"target_column": "service_requests", "filters": {"agency": "DOT"},
                                           "aggregation": "sum", "weight_column": None,
                                           "data_file": "processed/x.csv"}}

    def tearDown(self):
        ml_scheduler.STATE_FILE = self.state_file
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _heartbeat(self, lease_offset: float) -> None:
        connection = sqlite3.connect(self.registry_path)
        connection.execute("INSERT OR REPLACE INTO monitoring_configurations VALUES (?, 60, 1, ?, '2026-10-31T10:00:00+00:00')",
                           (ml_scheduler.config_key(), time.time() + lease_offset))
        connection.commit()
        connection.close()

    def test_scope_args_reproduce_registry_scope(self):
        self.assertEqual(ml_scheduler.scope_args(self.registry["configuration"]),
                         ["--target-column", "service_requests", "--filter", "agency=DOT", "--aggregation", "sum"])
        self.assertIsNone(ml_scheduler.scope_args(None))

    def test_status_follows_heartbeat_and_process(self):
        self.assertEqual(ml_scheduler.status(self.registry)["state"], "stopped")
        self._heartbeat(60)
        self.assertEqual(ml_scheduler.status(self.registry)["state"], "external")
        ml_scheduler.STATE_FILE.write_text(json.dumps({"pid": os.getpid(), "started_epoch": time.time()}))
        info = ml_scheduler.status(self.registry)
        self.assertEqual(info["state"], "running")
        self.assertEqual(info["interval_minutes"], 60)
        self._heartbeat(-60)  # lease expired
        self.assertEqual(ml_scheduler.status(self.registry)["state"], "starting")
        ml_scheduler.STATE_FILE.write_text(json.dumps({"pid": 999999, "started_epoch": time.time()}))
        self.assertEqual(ml_scheduler.status(self.registry)["state"], "failed")

    def test_data_folder_is_validated(self):
        (self.tmp / "processed").mkdir()
        self.assertFalse(ml_scheduler.has_data(self.tmp, self.registry["configuration"]))
        (self.tmp / "processed" / "x.csv").write_text("a\n1\n")
        self.assertTrue(ml_scheduler.has_data(self.tmp, self.registry["configuration"]))
        with self.assertRaises(FileNotFoundError):
            ml_scheduler.start(self.registry, str(self.tmp / "missing"))


class PageRendering(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("CITYSIGNAL_ML_OUTPUTS", None)

    def test_renders_real_outputs_without_errors(self):
        if not REAL_OUTPUTS.is_dir():
            self.skipTest("ml_outputs not present")
        app = _render_page(REAL_OUTPUTS)
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
        self.assertEqual(len(app.error), 0, [e.value for e in app.error])
        self.assertEqual([t.label for t in app.tabs],
                         ["Model Selection", "Forecasting", "Trend Prediction", "Anomaly Detection", "Model Health"])
        self.assertGreaterEqual(len(app.dataframe), 6)
        text = _texts(app)
        self.assertNotIn("could not be displayed", text)
        self.assertIn("Is the model getting less accurate on real months?", text)
        self.assertIn("Keep the model checked automatically", text)
        labels = [b.label for b in app.button]
        self.assertTrue(any("scheduled monitoring" in label for label in labels), labels)

    def test_renders_empty_outputs_folder(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            app = _render_page(tmp)
            self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
            text = _texts(app)
            self.assertIn("No model-selection run has been saved yet", text)
            labels = [button.label for button in app.button]
            self.assertIn("Run forecasting pipeline", labels)
            self.assertIn("Run trend & anomaly detection", labels)
            self.assertIn("Run best-model forecast", labels)
            self.assertNotIn("could not be displayed", text)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_renders_missing_outputs_folder(self):
        app = _render_page(Path(tempfile.gettempdir()) / "citysignal-no-such-ml-outputs")
        self.assertEqual(len(app.exception), 0)
        self.assertIn("ML outputs folder not found", _texts(app))


class WorkflowIntegration(unittest.TestCase):
    def _app(self) -> AppTest:
        app = AppTest.from_file(str(HERE / "app.py"), default_timeout=90)
        app.session_state["cs_auth_user"] = "Aya"   # everyone signs in before any page opens
        app.run()
        return app

    def test_existing_pages_still_render(self):
        app = self._app()
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
        radio = app.sidebar.radio[0]
        pages = ["Overview", "ML Monitoring", "Problem Cases", "Decision Case",
                 "Action Tracker", "Outcome Monitoring"]
        self.assertEqual([o.split()[-1] for o in radio.options],
                         [p.split()[-1] for p in pages])
        for page in pages:
            radio.set_value(page).run()
            self.assertEqual(len(app.exception), 0, f"{page}: {[e.value for e in app.exception]}")
            if page == "ML Monitoring":
                self.assertEqual(len(app.tabs), 5)
                self.assertNotIn("could not be displayed", _texts(app))


if __name__ == "__main__":
    unittest.main()
